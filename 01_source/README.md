# Acquisition source map and observed script gap

These are review copies, not deployable replacements. The PowerShell default device target is redacted.

| Review file | Original project path | Original SHA256 | Why it matters |
|---|---|---|---|
| `diagnostics.cpp` | `部署参考/cpp_deploy-as2w/deploy/robots/as2w/src/diagnostics.cpp` | `9c35e78bef796af39767099e489a0a810d9534df7248613820efc7e70fbfb0c6` | `seconds()` rejects >300 s at original line 49; `lowCapture` starts near line 228. Its old schema lacks accel and a per-callback timestamp. |
| `field_session_archived.sh` | `部署测试/02_现场操作/1127_踏步行走_起身行走_落地_四合一状态控制_归档/01_源码/关键文件/run_v66glideland_flatstep_factory_field_session.sh` | `52622ae7b5f9c5efa742c8e8392c8732abdb37712be0a6fe8048be1752118923` | Archived source already chunks monitor windows at original lines 328–350, but `wait ... || true` at 342–343/415 can hide monitor failure. Actual CPRO 15:05/15:19 execution still passed 900 s. Check deployed script SHA. |
| `run_outdoor_session_REDACTED.ps1` | `部署测试/02_现场操作/1127_踏步行走_起身行走_落地_四合一状态控制_归档/04_启动脚本/run_outdoor_session.ps1` | `bf3101199aeec9acc4ac51bac716cae3ad9bda4d212b4fe14e4ca084ba58e02a` | HDC pull near original lines 335–345 checks command status but not per-file size/SHA/completeness. The default device target was replaced with a placeholder. |
| `publisher_relevant_excerpts.md` | `部署测试/02_现场操作/1127_踏步行走_起身行走_落地_四合一状态控制_归档/01_源码/关键文件/as2w_publish.cpp` | `e377f4e2c8d0ad08120a7da2f792695066750d58487f856ffc345339c6514489` | Command mapping, 50 Hz debug schema, sensor/phase handling. Line-numbered excerpts only; no full publisher or model weights. |

The local original is authoritative for implementation. A field agent should verify deployed CPRO script/binary/model/config SHA before changing collection; no motion authorization is implied.
