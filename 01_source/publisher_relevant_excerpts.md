Source: `部署测试/02_现场操作/1127_踏步行走_起身行走_落地_四合一状态控制_归档/01_源码/关键文件/as2w_publish.cpp`
Original SHA256: `e377f4e2c8d0ad08120a7da2f792695066750d58487f856ffc345339c6514489`
Line numbers refer to the unchanged original file. This is an excerpt for review.

### Original lines 225–248
```cpp
  225: using active_policy::Targets;
  226: using active_policy::Vector3;
  227:
  228: #if defined(AS2W_POLICY_TWO_STAGE)
  229: // C1GLIDE keeps TWO controllers with their own SensorState / Targets types
  230: // (separate namespaces, identical layout). Convert at the single handover
  231: // point so the shared logging, guard and publisher plumbing stays unchanged.
  232: glide_policy::SensorState to_glide_sensors(const SensorState& s) {
  233:     glide_policy::SensorState g{};
  234:     g.gyro = s.gyro;
  235:     g.body_to_world_wxyz = s.body_to_world_wxyz;
  236:     g.position = s.position;
  237:     g.velocity = s.velocity;
  238:     g.axle_xy = {0.f, 0.f};
  239:     g.world_velocity_xy = {0.f, 0.f};
  240:     // No calibrated world-frame odometry on the real robot. This flag only
  241:     // ever ENABLES the delivered parking position term and deploy.yaml keeps
  242:     // park_position_hold false, so the term stays exactly 0.
  243:     g.pose_valid = false;
  244:     return g;
  245: }
  246: Targets to_publish_targets(const glide_policy::Targets& g) {
  247:     Targets t{};
  248:     t.active = g.active;
```

### Original lines 1058–1152
```cpp
 1058: #endif
 1059:
 1060: #if defined(AS2W_POLICY_TWO_STAGE)
 1061: // C1GLIDE glide stick map (2026-11-26 operator envelope).
 1062: //   LY -> vx WINDOW: |ly| <= 0.05 -> 0; otherwise |vx| ramps from
 1063: //        kC1GlideVxFloor (0.30 m/s) at the dead-zone edge to kC1GlideVxLimit
 1064: //        (0.50 m/s) at |ly| >= 0.85, clamped into the window. Sign preserved,
 1065: //        so reverse gets the same 0.30..0.50 window. The operator asked for
 1066: //        "滑行速度做安全限制（0.3m/s~0.5m/s）" -- a corridor, not a ceiling.
 1067: //   RX -> wz: dead zone 0.05, then linear to +-wz_limit, no floor (measured P6
 1068: //        sign: RX right positive; model +wz is counter-clockwise).
 1069: //   LX/RY ignored: the delivery has no lateral channel (vy fixed to 0).
 1070: // The publisher additionally slews the command at kFieldSafety.command_accel
 1071: // (0.2 m/s^2), so a 0 -> 0.30 m/s request takes ~1.5 s and never reaches the
 1072: // actuator as a step.
 1073: Vector3 map_c1glide_joystick_command(const RemoteInput& r, float vx_limit,
 1074:                                      float wz_limit) {
 1075:     Vector3 cmd{};
 1076:     const float ly = r.ly();
 1077:     if (std::abs(ly) > kC1GlideStickDeadzone) {
 1078:         const float span = kC1GlideStickFullScale - kC1GlideStickDeadzone;
 1079:         const float t = std::clamp(
 1080:             (std::abs(ly) - kC1GlideStickDeadzone) / span, 0.f, 1.f);
 1081:         const float floor_v = std::min(kC1GlideVxFloor, vx_limit);
 1082:         const float mag = std::clamp(floor_v + t * (vx_limit - floor_v),
 1083:                                      floor_v, vx_limit);
 1084:         cmd[0] = std::copysign(mag, ly);
 1085:     }
 1086:     if (std::abs(r.rx()) > kC1GlideStickDeadzone)
 1087:         cmd[2] = std::clamp(-r.rx() * wz_limit / kC1GlideStickFullScale,
 1088:                             -wz_limit, wz_limit);
 1089:     return cmd;
 1090: }
 1091: #endif
 1092:
 1093: #if defined(AS2W_R2000A_JOYSTICK_CANDIDATE)
 1094: // R2000A bounded joystick map: LY -> vx, LX -> vy. Lateral is a delivered
 1095: // sim2sim-verified capability of this policy (LEFT/RIGHT 0.30 m/s survive
 1096: // 8 s in the closed-loop MuJoCo harness), unlike every earlier candidate,
 1097: // so LX maps to a real vy channel. P6 measured signs: ly forward +,
 1098: // lx RIGHT +; model +vy is leftward, hence the minus. RX yaw is
 1099: // CONTRACT-LOCKED OFF: pure-yaw and mixed commands diverge in roll in the
 1100: // delivered MuJoCo sim2sim (YAWL/YAWR/MIX fall in 5.2-7.3 s;
 1101: // evidence/sim2sim_gap_report_20261120.md) and the handoff gates yaw off
 1102: // on hardware until retrained. The map never emits wz and the controller
 1103: // disarms on any nonzero wz, so a mapping bug cannot silently re-open
 1104: // the failing domain.
 1105: Vector3 map_r2000a_joystick_command(const RemoteInput& r, float vx_limit, float vy_limit) {
 1106:     Vector3 cmd{};
 1107:     if (std::abs(r.ly()) > .05f)
 1108:         cmd[0] = std::clamp(r.ly() * vx_limit / .85f, -vx_limit, vx_limit);
 1109:     if (std::abs(r.lx()) > .05f)
 1110:         cmd[1] = std::clamp(-r.lx() * vy_limit / .85f, -vy_limit, vy_limit);
 1111:     return cmd;
 1112: }
 1113: #endif
 1114:
 1115: #if defined(AS2W_POLICY_FLATSTEP) || defined(AS2W_POLICY_FLATSTEP_COEXIST)
 1116: // FLATSTEP v9 joystick map: LY -> vx, LX -> vy, RX -> wz, linear with a 0.05
 1117: // dead zone and 0.85 full scale per axis (the delivery specifies a linear map
 1118: // with no dead zone; the dead zone is a deployment addition so a resting stick
 1119: // does not jitter the command). Signs follow the P6 convention documented above
 1120: // map_remote_command: lx/right positive and model +vy leftward, rx/right
 1121: // positive and model +wz counter-clockwise, hence the two minus signs.
 1122: Vector3 map_flatstep_joystick_command(const RemoteInput& r, float vx_limit,
 1123:                                       float vy_limit, float wz_limit) {
 1124:     constexpr float kDead = .05f, kFull = .85f;
 1125:     Vector3 cmd{};
 1126:     if (std::abs(r.ly()) > kDead)
 1127:         cmd[0] = std::clamp(r.ly() * vx_limit / kFull, -vx_limit, vx_limit);
 1128:     if (std::abs(r.lx()) > kDead)
 1129:         cmd[1] = std::clamp(-r.lx() * vy_limit / kFull, -vy_limit, vy_limit);
 1130:     if (std::abs(r.rx()) > kDead)
 1131:         cmd[2] = std::clamp(-r.rx() * wz_limit / kFull, -wz_limit, wz_limit);
 1132:     return cmd;
 1133: }
 1134: #endif
 1135:
 1136: #if defined(AS2W_ARMD_JOYSTICK_CANDIDATE)
 1137: // armD bounded joystick map: LY -> vx within +-vx_limit (straight fwd/bwd
 1138: // are the dual-simulator verified envelope); RX -> RIGHT yaw only
 1139: // (wz <= 0, arc_right is the only steering case that passes both
 1140: // simulators; pure turns and left arcs are banned), and yaw is admitted
 1141: // only while commanding forward motion >= 0.10 m/s so the closed loop
 1142: // always stays inside the verified arc regime. LX/RY ignored: vy was
 1143: // never trained.
 1144: Vector3 map_armd_joystick_command(const RemoteInput& r, float vx_limit, float wz_limit) {
 1145:     Vector3 cmd{};
 1146:     if (std::abs(r.ly()) > .05f)
 1147:         cmd[0] = std::clamp(r.ly() * vx_limit / .85f, -vx_limit, vx_limit);
 1148:     if (cmd[0] >= .20f && r.rx() > .05f)
 1149:         cmd[2] = -std::clamp(r.rx() * wz_limit / .85f, 0.f, wz_limit);
 1150:     return cmd;
 1151: }
 1152: #endif
```

### Original lines 4160–4180
```cpp
 4160:         std::ofstream debug_policy;
 4161:         unsigned debug_policy_lines = 0;
 4162:         if (debug_capture) {
 4163:             debug_lowcmd.start();
 4164:             debug_policy.open("debug_policy.csv", std::ios::out | std::ios::trunc);
 4165:             if (!debug_policy) throw std::runtime_error("Cannot open debug_policy.csv");
 4166:             debug_policy << std::setprecision(9)
 4167:                 << "DEBUG_POLICY_SCHEMA,mono_ns,phase,tick,age_s,cmd_xyz,"
 4168:                    "remote_valid,remote_buttons,remote_axes_5,gyro_xyz,quat_wxyz,"
 4169:                    "imu_accel_xyz,"
 4170:                    "sensor_q_16,sensor_dq_16,obs_count,obs_values,state_count,"
 4171:                    "state_values,raw_action_16,wrapped_action_16,"
 4172:                    "requested_targets(q,dq,kp,kd)x16,applied_targets(q,dq,kp,kd)x16\n";
 4173:             std::cout << "DEBUG_CAPTURE enabled: 50Hz policy inputs/targets +"
 4174:                          " 500Hz final LowCmd; independent LowState monitor required\n";
 4175:         }
 4176:         std::cout << "POLICY_LOWPASS tau_ms=" << policy_lowpass_ms
 4177:                   << " wheels=" << policy_lowpass_wheels
 4178:                   << " (0=OFF; enabled only for isolated candidate builds)\n";
 4179:
 4180:         // ── Shared state (g_abort is global for signal handler) ──
```

### Original lines 4398–4465
```cpp
 4398: #endif
 4399: #if defined(AS2W_POLICY_R1199) || defined(AS2W_POLICY_R4000)
 4400:         // Per-policy-frame diagnostics (50 Hz) to a LOCAL file so the hdc
 4401:         // stdout pipe can never block the publish loop. Captures the full
 4402:         // chain raw ONNX -> wrapped action -> final targets -> wrapper
 4403:         // internals for splitting inference/wrapper/hardware issues; the
 4404:         // actual joint side stays in the 10 ms low_capture_fast.log and is
 4405:         // aligned via the LowState tick.
 4406:         std::ofstream policy_diag{"policy_diag.log"};
 4407:         unsigned policy_diag_lines = 0;
 4408:         if (policy_diag.is_open())
 4409:             policy_diag << "POLICY_DIAG_SCHEMA,phase,t_since_walk_s,cmd_vx,cmd_vy,cmd_wz,tick,"
 4410:                            "raw_0..15,wrapped_0..15,target_q_0..11,target_dq_12..15,"
 4411:                            "stand_bias_0..11,bias_scale,hold_frames\n";
 4412:         auto log_policy_diag = [&](const char* phase, const Vector3& cmd,
 4413:                                    const Targets& targets) {
 4414:             if (!policy_diag.is_open() || !targets.active) return;
 4415:             uint32_t diag_tick = 0;
 4416:             { std::lock_guard<std::mutex> lock(state_mutex);
 4417:               diag_tick = latest_frame.tick(); }
 4418:             const float since_walk = policy_walk_entered != Clock::time_point{}
 4419:                 ? std::chrono::duration<float>(Clock::now() -
 4420:                     policy_walk_entered).count() : 0.f;
 4421:             policy_diag << "POLICY_DIAG," << phase << ',' << since_walk
 4422:                         << ',' << cmd[0] << ',' << cmd[1] << ',' << cmd[2]
 4423:                         << ',' << diag_tick;
 4424:             for (auto v : controller.last_raw_action()) policy_diag << ',' << v;
 4425:             for (auto v : targets.action) policy_diag << ',' << v;
 4426:             for (std::size_t i = 0; i < LegCount; ++i)
 4427:                 policy_diag << ',' << targets.motors[i].q;
 4428:             for (std::size_t i = LegCount; i < MotorCount; ++i)
 4429:                 policy_diag << ',' << targets.motors[i].dq;
 4430:             for (std::size_t i = 0; i < LegCount; ++i)
 4431:                 policy_diag << ',' << controller.last_stand_bias()[i];
 4432:             policy_diag << ',' << controller.last_bias_scale()
 4433:                         << ',' << controller.hold_frames() << '\n';
 4434:             if (++policy_diag_lines % 250 == 0) policy_diag.flush();
 4435:         };
 4436: #endif
 4437: #if defined(AS2W_POLICY_T15)
 4438:         // Per-policy-frame diagnostics (50 Hz) for the T15 layered chain:
 4439:         // raw ONNX (legs + the policy's raw wheel channels), the EFFECTIVE
 4440:         // action (controller-overwritten u_common/u_yaw), final targets and
 4441:         // the wheel-controller internals (u values, served vx, watchdog,
 4442:         // zero-command flag) so inference-side vs wrapper-side vs
 4443:         // hardware-side jitter can be split from one file.
 4444:         std::ofstream policy_diag{"policy_diag.log"};
 4445:         unsigned policy_diag_lines = 0;
 4446:         if (policy_diag.is_open())
 4447:             policy_diag << "T15_POLICY_DIAG_SCHEMA,phase,t_since_walk_s,cmd_vx,cmd_vy,"
 4448:                            "cmd_wz,tick,raw_0..13,effective_0..13,target_q_0..11,"
 4449:                            "target_dq_12..15,u_common,u_yaw,vx_served,"
 4450:                            "watchdog_expired,zero_command\n";
 4451:         auto log_policy_diag = [&](const char* phase, const Vector3& cmd,
 4452:                                    const Targets& targets) {
 4453:             if (!policy_diag.is_open() || !targets.active) return;
 4454:             uint32_t diag_tick = 0;
 4455:             { std::lock_guard<std::mutex> lock(state_mutex);
 4456:               diag_tick = latest_frame.tick(); }
 4457:             const float since_walk = policy_walk_entered != Clock::time_point{}
 4458:                 ? std::chrono::duration<float>(Clock::now() -
 4459:                     policy_walk_entered).count() : 0.f;
 4460:             policy_diag << "T15_DIAG," << phase << ',' << since_walk
 4461:                         << ',' << cmd[0] << ',' << cmd[1] << ',' << cmd[2]
 4462:                         << ',' << diag_tick;
 4463:             for (std::size_t i = 0; i < 14; ++i)
 4464:                 policy_diag << ',' << controller.last_raw_action()[i];
 4465:             for (std::size_t i = 0; i < 14; ++i)
```

### Original lines 4545–4587
```cpp
 4545:                         << ',' << controller.last_phase();
 4546:             for (std::size_t i = 0; i < LegCount; ++i)
 4547:                 policy_diag << ',' << targets.motors[i].q;
 4548:             for (std::size_t i = LegCount; i < MotorCount; ++i)
 4549:                 policy_diag << ',' << targets.motors[i].dq;
 4550:             policy_diag << '\n';
 4551:             if (++policy_diag_lines % 250 == 0) policy_diag.flush();
 4552:         };
 4553: #endif
 4554:         // obs_data / raw_action are for the FOUR-IN-ONE build's FlatstepWalk
 4555:         // state, whose observations come from the fourth controller while the
 4556:         // CSV schema stays identical (obs count is written explicitly).
 4557:         auto log_debug_policy = [&](const char* phase, const SensorState& sensors,
 4558:                                     uint32_t sensor_tick,
 4559:                                     const std::array<float, 3>& imu_accel,
 4560:                                     float age, const Vector3& cmd,
 4561:                                     const Targets& requested,
 4562:                                     const Targets& applied,
 4563:                                     const float* obs_data = nullptr,
 4564:                                     std::size_t obs_size = 0,
 4565:                                     const float* raw_action = nullptr) {
 4566:             if (!debug_capture || !requested.active) return;
 4567:             const auto mono_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
 4568:                 Clock::now().time_since_epoch()).count();
 4569:             debug_policy << "DEBUG_POLICY," << mono_ns << ',' << phase
 4570:                          << ',' << sensor_tick << ',' << age;
 4571:             for (auto v : cmd) debug_policy << ',' << v;
 4572:             debug_policy << ',' << remote_snapshot.valid
 4573:                          << ',' << remote_snapshot.buttons;
 4574:             for (auto v : remote_snapshot.axes) debug_policy << ',' << v;
 4575:             for (auto v : sensors.gyro) debug_policy << ',' << v;
 4576:             for (auto v : sensors.body_to_world_wxyz) debug_policy << ',' << v;
 4577:             for (auto v : imu_accel) debug_policy << ',' << v;
 4578:             for (auto v : sensors.position) debug_policy << ',' << v;
 4579:             for (auto v : sensors.velocity) debug_policy << ',' << v;
 4580:             const auto& obs_own = controller.last_observation();
 4581:             const float* obs_ptr = obs_data ? obs_data : obs_own.data();
 4582:             const std::size_t obs_n = obs_data ? obs_size : obs_own.size();
 4583:             debug_policy << ',' << obs_n;
 4584:             for (std::size_t i = 0; i < obs_n; ++i)
 4585:                 debug_policy << ',' << obs_ptr[i];
 4586: #if !defined(AS2W_POLICY_R1199) && !defined(AS2W_POLICY_R4000) && \
 4587:     !defined(AS2W_POLICY_GETUP1199) && !defined(AS2W_POLICY_UNITREE58) && \
```

### Original lines 6332–6420
```cpp
 6332:             case State::FlatstepWalk: {
 6333:                 // Stage 4: FLATSTEP v9 flat-ground stepping (57 obs / 16 act,
 6334:                 // 50 Hz, legs 55/2, wheels 0/2, NO clip / tanh / filter /
 6335:                 // history beyond the delivered last_action). The model is the
 6336:                 // 2026-11-26 delivery, unchanged.
 6337:                 //   command  LY -> vx, LX -> vy, RX -> wz (deploy.yaml envelope,
 6338:                 //            linear, 0.05 dead zone, 0.85 full scale)
 6339:                 //   start    -> ReturnStand (four-foot stand)   [zero speed]
 6340:                 //   B        -> PolicyRise (B14000 rise) -> AUTO glide
 6341:                 //                                               [zero speed]
 6342:                 //   Y        -> FixSquat (prone)
 6343:                 //   60 s cap -> ReturnStand
 6344:                 //   disarm (fall detector / stale state) -> EmergencyDamping
 6345:                 //   X        -> EmergencyDamping (global, above)
 6346:                 SensorState sensors;
 6347:                 Clock::time_point received{};
 6348:                 uint32_t sensor_tick = 0;
 6349:                 std::array<float, 3> imu_accel{};
 6350:                 {
 6351:                     std::lock_guard<std::mutex> lock(state_mutex);
 6352:                     received = latest_received;
 6353:                     sensor_tick = latest_frame.tick();
 6354:                     const auto& imu = latest_frame.imu_state();
 6355:                     imu_accel = imu.accelerometer();
 6356:                     std::copy(imu.gyroscope().begin(), imu.gyroscope().end(),
 6357:                               sensors.gyro.begin());
 6358:                     std::copy(imu.quaternion().begin(), imu.quaternion().end(),
 6359:                               sensors.body_to_world_wxyz.begin());
 6360:                     for (std::size_t i = 0; i < MotorCount; ++i) {
 6361:                         sensors.position[i] = mapping[i].sign *
 6362:                             (latest_frame.motor_state()[mapping[i].index].q() -
 6363:                              mapping[i].zero);
 6364:                         sensors.velocity[i] = mapping[i].sign *
 6365:                             (latest_frame.motor_state()[mapping[i].index].dq());
 6366:                     }
 6367:                 }
 6368:                 const float age = std::chrono::duration<float>(
 6369:                     Clock::now() - received).count();
 6370:                 const auto now = Clock::now();
 6371:                 const float elapsed = flatstep_walk_entered == Clock::time_point{}
 6372:                     ? 0.f
 6373:                     : std::chrono::duration<float>(now - flatstep_walk_entered)
 6374:                           .count();
 6375:                 const bool request_start = button_pressed(RemoteInput::BTN_START);
 6376:                 const bool request_b = button_pressed(RemoteInput::BTN_B);
 6377:                 const bool request_y = button_pressed(RemoteInput::BTN_Y);
 6378:                 const bool cap = elapsed >= flatstep_cap_seconds;
 6379:                 // Zero-speed dwell shared by BOTH exits. FLATSTEP's zero
 6380:                 // command means "stand + zero wheel speed", so releasing the
 6381:                 // stick is enough; the gate exists so an exit can never fire
 6382:                 // mid-stride. The stick must ALSO be centred (a held stick can
 6383:                 // never satisfy it, 2026-11-27 field fix).
 6384:                 float max_wheel_dq = 0.f;
 6385:                 for (std::size_t i = LegCount; i < MotorCount; ++i)
 6386:                     max_wheel_dq = std::max(max_wheel_dq,
 6387:                                             std::abs(sensors.velocity[i]));
 6388:                 const bool exit_stick_centered =
 6389:                     std::abs(remote_snapshot.ly()) < kExitStickDeadzone &&
 6390:                     std::abs(remote_snapshot.lx()) < kExitStickDeadzone &&
 6391:                     std::abs(remote_snapshot.rx()) < kExitStickDeadzone;
 6392:                 const bool quiet = exit_stick_centered &&
 6393:                                    max_wheel_dq <= flatstep_exit_wheel_dq;
 6394:                 if (quiet) {
 6395:                     if (flatstep_exit_quiet_since == Clock::time_point{})
 6396:                         flatstep_exit_quiet_since = now;
 6397:                 } else {
 6398:                     flatstep_exit_quiet_since = Clock::time_point{};
 6399:                 }
 6400:                 const bool zero_speed =
 6401:                     flatstep_exit_quiet_since != Clock::time_point{} &&
 6402:                     now - flatstep_exit_quiet_since >=
 6403:                         std::chrono::milliseconds(static_cast<int>(
 6404:                             kFlatstepExitDwellS * 1000.f));
 6405:                 // Command: zero on every exit tick so the published targets
 6406:                 // already decay before the state flips.
 6407:                 Vector3 cmd{};
 6408:                 if (!request_start && !request_b && !request_y && !cap) {
 6409:                     cmd = map_flatstep_joystick_command(
 6410:                         remote_snapshot,
 6411:                         vx_limit_given ? std::min(vx_limit, flatstep_config.vx_limit)
 6412:                                        : flatstep_config.vx_limit,
 6413:                         vy_limit_given ? std::min(vy_limit, flatstep_config.vy_limit)
 6414:                                        : flatstep_config.vy_limit,
 6415:                         wz_limit_given ? std::min(wz_limit, flatstep_config.wz_limit)
 6416:                                        : flatstep_config.wz_limit);
 6417:                 }
 6418:                 auto targets = to_publish_targets(flatstep_controller->step(
 6419:                     to_flatstep_sensors(sensors), cmd, age));
 6420:                 if (!targets.active) {
```

### Original lines 6510–6558
```cpp
 6510:             case State::PolicyWalk: {
 6511:                 SensorState sensors;
 6512:                 Clock::time_point received{};
 6513:                 uint32_t sensor_tick = 0;
 6514:                 std::array<float, 3> imu_accel{};
 6515:                 {
 6516:                     std::lock_guard<std::mutex> lock(state_mutex);
 6517:                     received = latest_received;
 6518:                     sensor_tick = latest_frame.tick();
 6519:                     const auto& imu = latest_frame.imu_state();
 6520:                     imu_accel = imu.accelerometer();
 6521:                     std::copy(imu.gyroscope().begin(), imu.gyroscope().end(), sensors.gyro.begin());
 6522:                     std::copy(imu.quaternion().begin(), imu.quaternion().end(),
 6523:                               sensors.body_to_world_wxyz.begin());
 6524:                     for (std::size_t i = 0; i < MotorCount; ++i) {
 6525:                         sensors.position[i] = mapping[i].sign *
 6526:                             (latest_frame.motor_state()[mapping[i].index].q() - mapping[i].zero);
 6527:                         sensors.velocity[i] = mapping[i].sign *
 6528:                             latest_frame.motor_state()[mapping[i].index].dq();
 6529:                     }
 6530:                 }
 6531:                 const float age = std::chrono::duration<float>(
 6532:                     Clock::now() - received).count();
 6533:                 const bool request_a = button_pressed(RemoteInput::BTN_A);
 6534:                 const bool request_y = button_pressed(RemoteInput::BTN_Y);
 6535: #if defined(AS2W_R4000_JOYSTICK_CANDIDATE)
 6536:                 // Bounded trial cap for the R4000 candidate; A remains the
 6537:                 // operator's early brake, this cap is the backstop.
 6538:                 const auto walk_cap = std::chrono::seconds(120);
 6539: #elif defined(AS2W_R2000A_JOYSTICK_CANDIDATE)
 6540:                 // R2000A bounded trial backstop: 30 s per B cycle (the
 6541:                 // delivery's closed-loop MuJoCo evidence runs 8 s; the
 6542:                 // sim2sim-verified lateral domain is included but yaw is
 6543:                 // contract-locked off). A remains the operator's early
 6544:                 // brake; this cap fires Brake/ReturnStand/Y automatically.
 6545:                 const auto walk_cap = std::chrono::seconds(30);
 6546: #elif defined(AS2W_R1199_JOYSTICK_CANDIDATE)
 6547:                 // A filtered field trial is deliberately shorter than the
 6548:                 // established unfiltered joystick cycle. A is still an early
 6549:                 // operator brake; this cap is the independent backstop.
 6550:                 const auto walk_cap = policy_lowpass_ms > 0.f
 6551:                     ? std::chrono::seconds(30) : std::chrono::seconds(60);
 6552: #elif defined(AS2W_POLICY_R1199)
 6553:                 const auto walk_cap = std::chrono::milliseconds(2000);
 6554: #elif defined(AS2W_POLICY_R284)
 6555:                 const auto walk_cap = zero_b_trial
 6556:                     ? std::chrono::milliseconds(2000) : std::chrono::seconds(30);
 6557: #elif defined(AS2W_POLICY_R270)
 6558:                 const auto walk_cap = zero_b_trial
```

### Original lines 6630–6742
```cpp
 6630:                     Clock::now() - policy_walk_entered >= walk_cap;
 6631:                 // Bounded candidates do not permit a free-running PolicyWalk.
 6632:                 Vector3 desired_cmd{};
 6633:                 if (!request_a && !request_y && !time_cap) {
 6634: #if defined(AS2W_POLICY_FLATSTEP)
 6635:                     // FLATSTEP v9: all three axes live (vx / vy / wz) inside the
 6636:                     // deploy.yaml envelope. zero_b_trial is off for this build,
 6637:                     // so the sticks are authoritative.
 6638:                     // The envelope comes from deploy.yaml (0.8 / 0.45 / 0.8),
 6639:                     // NOT from the CLI defaults -- those are 0.2 for vy and are
 6640:                     // only a narrowing knob. Using them here silently capped the
 6641:                     // stick well below the yaml envelope.
 6642:                     desired_cmd = map_flatstep_joystick_command(
 6643:                         remote_snapshot,
 6644:                         vx_limit_given ? std::min(vx_limit, config.vx_limit)
 6645:                                        : config.vx_limit,
 6646:                         vy_limit_given ? std::min(vy_limit, config.vy_limit)
 6647:                                        : config.vy_limit,
 6648:                         wz_limit_given ? std::min(wz_limit, config.wz_limit)
 6649:                                        : config.wz_limit);
 6650: #elif defined(AS2W_R1199_FORWARD_CANDIDATE)
 6651:                     // Deterministic first nonzero trial. Sticks are ignored;
 6652:                     // later hand-control testing needs a separate build.
 6653:                     if (zero_b_trial)
 6654:                         desired_cmd[0] = vx_limit;
 6655:                     else
 6656:                         desired_cmd = map_remote_command(remote_snapshot, vx_limit);
 6657: #elif defined(AS2W_R4000_JOYSTICK_CANDIDATE)
 6658:                     if (zero_b_trial)
 6659:                         desired_cmd = map_r1199_joystick_command(
 6660:                             remote_snapshot, r4000_vx_limit, r4000_wz_limit);
 6661:                     else
 6662:                         desired_cmd = map_remote_command(remote_snapshot, vx_limit);
 6663: #elif defined(AS2W_R1199_JOYSTICK_CANDIDATE)
 6664:                     if (zero_b_trial)
 6665:                         desired_cmd = map_r1199_joystick_command(
 6666:                             remote_snapshot, r1199_vx_limit, r1199_wz_limit);
 6667:                     else
 6668:                         desired_cmd = map_remote_command(remote_snapshot, vx_limit);
 6669: #elif defined(AS2W_POLICY_ARMD)
 6670: #if defined(AS2W_ARMD_JOYSTICK_CANDIDATE)
 6671:                     // Bounded joystick trial: sticks drive within the
 6672:                     // deploy.yaml envelope (LY vx +-0.25; RX right yaw only,
 6673:                     // -0.05 while vx >= 0.10; LX/left-yaw ignored). Zero-b
 6674:                     // gate off means the operator brakes with A/Y or center
 6675:                     // sticks.
 6676:                     desired_cmd = zero_b_trial
 6677:                         ? map_armd_joystick_command(remote_snapshot, armd_vx_limit, armd_wz_limit)
 6678:                         : Vector3{};
 6679: #elif defined(AS2W_ARMD_FORWARD_CANDIDATE)
 6680:                     // Deterministic bounded forward trial (sticks ignored),
 6681:                     // mirroring the R1199 forward candidate. The base armD
 6682:                     // build keeps commands at exactly zero: sticks never
 6683:                     // command motion in either armD build.
 6684:                     if (zero_b_trial)
 6685:                         desired_cmd[0] = vx_limit;
 6686:                     else
 6687:                         desired_cmd = Vector3{};
 6688: #else
 6689:                     desired_cmd = Vector3{};
 6690: #endif
 6691: #elif defined(AS2W_POLICY_T15)
 6692: #if defined(AS2W_T15_JOYSTICK_CANDIDATE)
 6693:                     // T15 bounded trial: sticks drive within the deploy.yaml
 6694:                     // envelope (LY vx, RX wz, both signs -- the dual-engine
 6695:                     // verified domain); centered sticks give the contract's
 6696:                     // native zero-command parking. The plain zero-B build
 6697:                     // never maps sticks.
 6698:                     desired_cmd = zero_b_trial
 6699:                         ? map_r1199_joystick_command(remote_snapshot, t15_vx_limit, t15_wz_limit)
 6700:                         : Vector3{};
 6701: #else
 6702:                     desired_cmd = Vector3{};
 6703: #endif
 6704: #elif defined(AS2W_R2000A_JOYSTICK_CANDIDATE)
 6705:                     // R2000A bounded joystick trial: LY -> vx, LX -> vy
 6706:                     // (lateral is a delivered sim2sim-verified capability),
 6707:                     // both clamped inside the deploy.yaml envelope; RX yaw
 6708:                     // is contract-locked OFF (the map never emits wz and
 6709:                     // the controller disarms on any nonzero wz). Without
 6710:                     // the zero-B trial flag the sticks never command
 6711:                     // motion.
 6712:                     desired_cmd = zero_b_trial
 6713:                         ? map_r2000a_joystick_command(remote_snapshot, r2000a_vx_limit, r2000a_vy_limit)
 6714:                         : Vector3{};
 6715: #elif defined(AS2W_POLICY_TWO_STAGE)
 6716:                     // Glide stick: LY -> vx (|vx| <= 0.5 m/s, reverse allowed,
 6717:                     // linear in travel), RX -> wz (|wz| <= 0.5 rad/s). The
 6718:                     // delivery's own heading/parking wrapper inside the
 6719:                     // controller turns this intent into the actor command.
 6720:                     desired_cmd = map_c1glide_joystick_command(
 6721:                         remote_snapshot, kC1GlideVxLimit, kC1GlideWzLimit);
 6722: #elif defined(AS2W_POLICY_RISE63) || defined(AS2W_POLICY_B14000) || defined(AS2W_POLICY_TWO_STAGE) || \
 6723:     defined(AS2W_POLICY_V66GLIDE)
 6724:                     // No command channel exists for this policy: the sticks
 6725:                     // are never mapped (a nonzero command would disarm the
 6726:                     // controller). The still-stick requirement is not needed
 6727:                     // either -- the whole cycle is operator-independent.
 6728:                     desired_cmd = Vector3{};
 6729: #elif defined(AS2W_POLICY_UNITREE58)
 6730: #if defined(AS2W_UNITREE58_JOY)
 6731:                     // A400 joystick candidate: LY vx / LX vy / RX wz inside
 6732:                     // the deploy.yaml envelope, sticks live only during the
 6733:                     // single bounded B cycle.
 6734:                     desired_cmd = zero_b_trial
 6735:                         ? map_unitree58_joystick_command(
 6736:                               remote_snapshot, unitree58_vx_limit,
 6737:                               unitree58_vy_limit, unitree58_wz_limit)
 6738:                         : Vector3{};
 6739: #else
 6740:                     // Zero-B build: the policy always sees a zero command.
 6741:                     desired_cmd = Vector3{};
 6742: #endif
```
