# 1127 四合一策略归档：踏步行走 + 起身行走 + 落地 + 四足站定

> **用途**：下次要复现 2026-11-27 这次的真机效果时，照本文件 30 分钟内可重新部署并启动。
> **本目录自包含**：源码整包 + ARM64 二进制 + 状态机文档 + 启动脚本 + 本次成功证据 + 全部 SHA。
> **归档日期**：2026-11-27（现场成功当日）。**归档人**：DSH agent（lead）。
> **纪律**：本归档只读；现场 `logs/` 一律不删不移（见根 `AGENTS.md` 2026-11-27 条）。

---

## 1. 一句话说明

一个**发布端二进制**、一条 CPRO 会话、**四个策略**，按遥控器一键一状态循环：

```
趴 --A--> 四足站定(200/4)
            ├--start--> 策略4 踏步(180 s, LX 左右/RX 转向全开) --start--> 四足站定
            └--B--> 策略1 双足起身 --自动2 s--> 策略2 双足滑行 --Y(或长按1 s)--> 策略3 落地
                                                                              --1 s 自动--> 四足站定
任意状态 --Y--> 趴下(FixSquat)　　--X/物理急停--> 被动阻尼
```

状态图见本目录 `状态图_四合一_20261127.png`（也拷在 `03_状态机与文档/`）。

---

## 2. 版本表（复现前先对 SHA）

| 项 | 值 |
|---|---|
| 交付名 / CPRO deploy 名 | `v66glideland-flatstep-factory` / `v66glideland_flatstep_factory` |
| **ARM64 二进制** | `02_CPRO二进制/as2w_v66glideland_flatstep_factory_publish`<br>**`a447b373ee52afa09526c33de92dc67fe314c0e60ed05d94d333dcbd0b2b2e12`** |
| 共享 FSM 源码 | `as2w_publish.cpp` = **`e377f4e2c8d0ad08120a7da2f792695066750d58487f856ffc345339c6514489`** |
| 构建目标 / 宏 | `AS2W_V66GLIDELAND_FLATSTEP=1` → 派生 `AS2W_POLICY_V66GLIDELAND` + `AS2W_POLICY_FLATSTEP_COEXIST`（**绝不定义** `AS2W_POLICY_FLATSTEP`）<br>另加 `AS2W_B14000_ZERO_B_TRIAL=1 AS2W_ENABLE_POLICY_ZERO_B_TRIAL=1 AS2W_FACTORY_STAND_CONTRACT=1` |
| 构建目录 | `/root/as2w_deploy/build-v66glideland-flatstep-factory` |
| 会话脚本 | `tools/run_v66glideland_flatstep_factory_field_session.sh`（`52622ae7…`，见 `01_源码/SHA256_关键文件.txt`） |
| 启动器 | `tools/run_v66glideland_flatstep_factory_trial.sh`（`82035146…`） |
| 模型/配置 | `models/b14000/deploy.yaml`（起身）、`models/glide/deploy.yaml`（滑行）、`models/land/deploy.yaml`（落地）、`models/flatstep/deploy.yaml`（踏步）、`models/factorystand/stand_trajectory_official.csv`（A 磁带 131 帧）、`config/r152_measured.map`（hip sign=+1） |
| 源码整包 | `01_源码/cpp_deploy-as2w.tar.gz` = **`45d39ea6fcc1911f814dcfba3441399acc17b59c069aad467e2773b9e93b3591`**（与 `部署测试/01_现场部署包/` 同源；包内 `as2w_publish.cpp` 已核对 = `e377f4e2…`） |

> 现场 step1 会逐项打印 **21 个 SHA**；与本表不一致 = 拿错二进制，**停止**。

---

## 3. 从零复现（三步）

### 第 1 步：CPRO 侧有源码与构建

若 CPRO 已存在 `/root/as2w_deploy/build-v66glideland-flatstep-factory/…/as2w_v66glideland_flatstep_factory_publish` 且 SHA 对上（上表），**跳过本步**。

否则（新 CPRO / 重装系统）：
```bash
# 1) 把 01_源码/cpp_deploy-as2w.tar.gz 经 hdc 传到 CPRO 并解包到 /root/as2w_deploy
#    （两跳流程见 部署测试/02_现场操作/策略交付到实机全流程/05_CPRO数据同步与远程操作.md）
cd /root/as2w_deploy
AS2W_V66GLIDELAND_FLATSTEP_BUILD=ON \
AS2W_ORT_ROOT=/root/ort122 \
AS2W_SDK2_PREFIX=/root/unitree_sdk2_install \
bash tools/build_on_cpro.sh
# 期望：BUILD_RC=0、CTest 8/8、--offline-audit 打印 FOUR-STAGE AUDIT PASS

# 2) 也可以直接放回本归档里的二进制（省一次 ARM64 编译，SHA 一致即可）
```

### 第 2 步：笔记本侧准备好副本

把 `04_启动脚本/` 整个目录拷到笔记本（含 `hdc/`、`deploy.txt`、`START.cmd`）。
`deploy.txt` 第一行必须是 `v66glideland_flatstep_factory`。

### 第 3 步：发车

```bat
cd /d <04_启动脚本 所在目录>
START.cmd            :: 只读 DryRun：看 FIELD_RC=0 + 两条 AUDIT（THREE-STAGE / FOUR-STAGE）
START.cmd -go        :: 运动：900 s 监测，**启动后 120 s 内必须按 A**
```
> `START` 是 cmd 内置命令，**不要只敲 `START`**；必须 `START.cmd`（或 `.\START.cmd -go`）。
> 也可双击专用入口 `户外启动_V66GLIDELAND_FLATSTEP.cmd`（`-go` 同效）。

**DryRun 必须看到**（否则别发车）：
```
HIP FRAME: map hip sign=1 stored_pose_constants=negated
FACTORY-STAND AUDIT PASS: ... end kp/kd 200/4 ...
FACTORY-STAND DIRECT AUDIT PASS: ...
THREE-STAGE AUDIT PASS: ... NO time cap ... |vx| window 0.3..0.5 ... Y = land-19000 ... LandHold ...
FOUR-STAGE AUDIT PASS: ... FLATSTEP v9 stepping ... AUTO glide 2 s ... zero-speed gate ...
STEPPING ENVELOPE: yaml default 0.8/0.45/0.8 (no CLI narrowing; lateral + yaw live)
```

---

## 4. 键位（现场只需记这一张）

| 当前 | 键 | 去向 | 条件 |
|---|---|---|---|
| 趴 Passive | **A** | 四足站定 200/4 | factorystand 实测磁带 |
| 四足站定 | **start** | 踏步（180 s 上限） | 站姿门（pose/轮速/安静窗/直立/杆回中） |
| 四足站定 | **B** | 双足起身（≤10 s） | 同上 |
| 四足站定 | **Y** | 趴下 | — |
| 双足起身 | 自动 2 s / **B** | 双足滑行（无上限） | 后仰稳（gx≤−0.90、\|gy\|≤0.30）×0.3 s |
| 双足起身 | **A** | RiseDescend 回站 | 后方 ≥1.5 m |
| 双足滑行 | **Y** | 落地 → 四轮站定，**1 s 后自动回四足站定** | 杆回中 + \|轮 dq\|≤2.0 rad/s×0.3 s；**长按 Y ≥1 s 强制落地** |
| 双足滑行 | **A** | RiseDescend 回站 | — |
| 落地中 | — | Y/A 忽略，只有 **X** 能停 | — |
| 四轮站定 LandHold | — | **1 s 自动**回四足站定 200/4 | 1 s 内按 Y 仍直接趴下 |
| 踏步 | **start** | 回四足站定 | 杆回中 + \|轮 dq\|≤0.50 rad/s×0.3 s |
| 踏步 | **B** | 双足起身 → 自动 2 s → 滑行 | 同上 + 站姿误差 ≤0.35 rad |
| 踏步 | **Y** | 趴下 | 无门 |
| 任意 | **X** / 物理急停 | 被动阻尼 | 急停 = LowState 断流硬联锁 |

---

## 5. 时间界限

| 项 | 值 |
|---|---|
| 会话总上限 | **900 s（15 min）**，**每次从四足站定按 B 会重置** → 循环不会被打断 |
| 监测窗口 | **900 s**，但 SDK2 工具只吃 1–300 s，脚本按 **≤300 s 分段追加** |
| 踏步单次 | **180 s**（`--flatstep-cap-seconds` 可调 30–600），到点自动回站 |
| 滑行 | 无上限 |
| 起身 / 落地 | 各 ≤10 s |
| 一次趴下（FixSquat）结束后 | **1 s 自动停发** → 一场会话 = 一次跑完即结束；再测重启 `-go` |
| 启动后等 A | 120 s，否则零动作干净退出 |

---

## 6. 本次成功证据（`05_本次成功证据_20261127-153846/`）

会话 `20261127-153846_v66glideland-flatstep-factory`（`rc=0`，二进制 `a447b373…`），本场 66.9 s：

| t (s) | 状态 | 说明 |
|---|---|---|
| 3.16 | Passive → FixStand | 按 A |
| 5.78 | FixStand → FixedStand | 磁带 131 帧，2.62 s |
| 6.92 | FixedStand → **FlatstepWalk** | 按 start（pose_error 0.042） |
| 21.80 | **FlatstepWalk → PolicyRise** | **在踏步里按 B**（零速 max\|wheel dq\|=0.037 + 站姿 0.032 通过） |
| 24.40 | PolicyRise → **PolicyWalk** | 自动 2 s 切滑行 |
| 36.12 | PolicyWalk → **PolicyLand** | 按 Y（一次通过） |
| 39.14 | PolicyLand → **LandHold** | `landed=1` t=3.02 s |
| **40.16** | **LandHold → ReturnStand（自动）** | **只停了 1.02 s**，日志 `[LandHold] 1s four-wheel hold complete → ReturnStand (auto; factory stand, legs 200/4)` |
| 42.68 | ReturnStand → FixedStand | 2.5 s 混合，腿回 200/4 |
| 44.16 | FixedStand → **FlatstepWalk** | 再按 start 进踏步 |
| 58.84 | FlatstepWalk → **FixSquat** | 按 Y 收工 |
| 66.86 | FixSquat → Passive + Operator exit | `publisher rc=0` |

**保护流**：`low_protection.log` 只有 1 行 `motorstate_or` 非零 —— 那是监控被杀时的**截断半行**（78 字节），不是真实保护事件；全程 `FIELD_SAFETY_HARD` 0 次。
> 大文件（`low_capture_fast.log` 30 MB、`debug_lowcmd.csv` 16 MB、`debug_policy.csv` 4.8 MB）按"不删不移"留在
> `部署测试/07_户外测试/07_户外V66GLIDELAND_FLATSTEP_交付副本/logs/field_sessions/20261127-153846_…/`，
> 需要分析时从那里取。

---

## 7. 已知边界（**不是**本次验证过的能力）

1. **FLATSTEP 从未做过悬空/吊带预演**（交付 BLOCKERS #1），零命令动作反转 22–33 次/s（#2）仍在；本归档的踏步只证明"在平地能站稳走、能进出策略"，不证明复杂地形。
2. **侧移寄生偏航**：`vy=−0.45` 时 −0.204 rad/m（规格 <0.15），长时间侧移会累积航向误差。
3. **落地锁存是 IMU 姿态代理**（`gz≤−0.96`×3 帧），交付合同是四轮 Fz（本机无轮载传感器）。
4. **踏步保护档** `wheel_step 6.0/9.0` 是按真机实测（单帧 4.69，交付磁带 2.42）**放宽过的**；它仍是 runaway catch，不是精细保护。
5. 起步后**前 15 分钟**高频数据完整（分段监测），更长的会话只有发布端 CSV。
6. `start` = 遥控 **bit2**（2026-11-27 只读标定）；换遥控器/固件需重新标定。

---

## 8. 归档内容清单

| 目录 | 内容 |
|---|---|
| `01_源码/` | `cpp_deploy-as2w.tar.gz`（整包）+ `关键文件/`（FSM、两个 CMakeLists、会话脚本、启动器、`build_on_cpro.sh`）+ `SHA256_关键文件.txt` |
| `02_CPRO二进制/` | ARM64 发布端二进制 `a447b373…` + `SHA256_与构建命令.txt` |
| `03_状态机与文档/` | 状态图、四合一现场合同、户外执行要点、四合一实现方案与 start 标定 |
| `04_启动脚本/` | `START.cmd`、`户外启动_V66GLIDELAND_FLATSTEP.cmd`、模板 cmd、`run_outdoor_session.ps1`、`拉取日志.ps1`、`deploy.txt`、户外副本说明、执行流程、`hdc/` |
| `05_本次成功证据_20261127-153846/` | `session.log`、`publisher.log`、笔记本控制台记录、`摘要.md` |
| 根 | `README_复现手册.md`（本文件）、`状态图_四合一_20261127.png`、`SHA256SUMS.txt` |

**校验**：`SHA256SUMS.txt` 覆盖本目录全部文件（含二进制与整包），下次复现前先核对。
