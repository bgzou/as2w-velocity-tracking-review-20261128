# 户外测试标准入口（笔记本 USB/WiFi -> CPRO）
# 通用化：-DeployName 选择 CPRO 上的会话入口 tools/run_<DeployName>_field_session.sh。
#         CPRO 换烧不同控制程序后，笔记本只需换 -DeployName，本脚本与日志链路不用改。
#         -DeployName auto = 从本包根 deploy.txt 第一行读部署名（固定入口 START.cmd 用，换部署只改那一行）。
# 默认部署由 deploy.txt 第一行决定（本包 = v66glideland_flatstep_factory，四合一）：A = factorystand 起身（200/4 磁带，末段 5 s 降 55/2）；
#   B = 门控后 0.5 s 交接进入 RISE63 零指令策略（保持上限 10 s）；
#   Y = 立即趴下；策略中 A = RiseDescend 下法；X/物理急停 = Passive
# 启动前自动做网络预检（cpro_host_net.sh apply，恢复 CPRO 重启后丢失的 eth0 地址），
#   可用 -SkipNetApply 跳过。列出可用部署：-ListDeploys。
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$ConfirmMotion,
    [switch]$Detach,
    [int]$MonitorSeconds = 180,
    [string]$Target = '<CPRO_TARGET>',
    [ValidateSet('descend', 'x', 'squat')][string]$RiseExit = 'descend',
    [string]$DeployName = 'rise63-factory',
    [switch]$ListDeploys,
    [switch]$SkipNetApply,
    # 2026-11-26 现场规则：默认【不再】自动重启本机 hdc 服务，由操作员手动
    #   .\hdc\hdc.exe kill -r  →  .\hdc\hdc.exe start -r
    # 需要自动重启时才显式加 -RestartHdc。
    [switch]$RestartHdc,
    # 兼容旧入口（START.cmd / 旧文档）保留，现在是无副作用的空开关。
    [switch]$SkipHdcRestart
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$HdcDir = Join-Path $Root 'hdc'
$Hdc = Join-Path $HdcDir 'hdc.exe'
$LogRoot = Join-Path $Root 'logs'

if (-not (Test-Path $Hdc)) { throw "缺少 $Hdc" }
$env:PATH = $HdcDir + ';' + $env:PATH
$script:HdcRestarted = $false

# -DeployName auto：从本包根目录 deploy.txt 第一行读当前部署名（固定入口 START.cmd 使用；
# 换部署只改 deploy.txt 第一行，笔记本脚本与入口文件不用改）。显式 -DeployName 时本文件不被读取。
if ($DeployName -eq 'auto') {
    $deployFile = Join-Path $Root 'deploy.txt'
    if (-not (Test-Path -LiteralPath $deployFile)) {
        throw "缺少 $deployFile：-DeployName auto 需要它（第一行写部署名，如 a400_wide；或显式传 -DeployName <部署名>）"
    }
    $line = ([System.IO.File]::ReadAllLines($deployFile, [System.Text.Encoding]::UTF8) | Select-Object -First 1)
    $line = ("$line").Trim().TrimStart([char]0xFEFF).Trim()
    if (-not $line) { throw "deploy.txt 第一行为空：写一个部署名，例如 a400_wide（-ListDeploys 可列出 CPRO 上可用的部署名）" }
    $DeployName = $line
    Write-Host "deploy.txt 第一行读取的部署名：$DeployName"
}

# 部署名 -> CPRO 会话入口脚本（标准契约，见《户外测试标准流程》文档）
if ($DeployName -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') { throw "DeployName 含非法字符：$DeployName" }
$SessionScript = "tools/run_${DeployName}_field_session.sh"

function Get-TargetLines {
    @(& $Hdc list targets -v 2>&1 | ForEach-Object { ([string]$_).Trim() } | Where-Object { $_ })
}

# 2026-11-26 FIELD RULE (operator request): this script does NOT restart the
# local hdc server by itself. On site the laptop regularly fails to see the
# CPRO over HDC, and the automatic `hdc kill -r` + `hdc start -r` prelude made
# it worse -- so the operator now restarts hdc by hand and re-runs this entry.
# The restart below is therefore OPT-IN ONLY (-RestartHdc); the default path is
# a plain read of the current target list. A stale USB "Offline" entry also no
# longer triggers a kill: Clear-StaleTarget prints the manual commands instead.
function Restart-HdcServer {
    Write-Host 'HDC 服务重启（kill -r + start -r）...' -ForegroundColor Cyan
    & $Hdc kill -r 2>&1 | Out-Null
    Start-Sleep -Milliseconds 800
    & $Hdc start -r 2>&1 | Out-Null
    Start-Sleep -Seconds 2
    for ($i = 0; $i -lt 8; $i++) {
        $hit = Get-TargetLines | Where-Object { $_ -match [regex]::Escape($Target) }
        if ($hit -and (($hit -join ' ') -match 'Connected')) {
            Write-Host "HDC 重启后目标已 Connected：$($hit -join ' ')" -ForegroundColor DarkGray
            return
        }
        Start-Sleep -Seconds 1
    }
    $after = Get-TargetLines | Where-Object { $_ -match [regex]::Escape($Target) }
    if ($after) {
        Write-Host "HDC 重启后目标状态：$($after -join ' ')" -ForegroundColor Yellow
    } else {
        Write-Host "HDC 重启后仍未看到目标 $Target（检查 USB 数据线/口与 CPRO 电源）" -ForegroundColor Yellow
    }
}

# 2026-11-25 standard step: an unplugged/replugged CPRO leaves a stale
# "<CPRO_TARGET> USB Offline" entry. This hdc version cannot remove an
# Offline entry with `tconn -remove` (returns "No target available"), so:
#   1) if the requested target is present and Connected -> do nothing;
#   2) if present but Offline -> try `tconn <key> -remove`, then, if the stale
#      entry survives, restart the hdc server with `kill -r` (kill + restart)
#      and poll up to 5 s for the target to come back;
#   3) USB re-enumerates automatically after the restart; a TCP target is
#      re-connected by Ensure-Target's tconn below.
# `kill -r` is used ONLY for this stale-target case; `hdc tmode` is never used.
function Clear-StaleTarget {
    param([string]$Key)
    $lines = Get-TargetLines
    $hit = $lines | Where-Object { $_ -match [regex]::Escape($Key) }
    if (-not $hit) { return }
    if (($hit -join ' ') -match 'Connected') { return }
    if ($script:HdcRestarted) { return }  # 本次启动已重启过服务，避免二次 kill

    # TCP targets never restart the server: `tconn` below refreshes them. Killing
    # the server for a TCP entry would also drop the other (possibly working)
    # channel, so the kill path is reserved for a stale USB entry only.
    if ($Key -match ':\d+$') {
        Write-Host "检测到 TCP 目标 Offline：$Key，稍后由 tconn 重连（不重启 hdc）。" -ForegroundColor Yellow
        return
    }

    # 2026-11-26 现场规则：本脚本对 hdc 完全只读 —— 不 kill、不 start、不 tconn -remove。
    # 目标 Offline 时只报告状态并给出人工恢复步骤，由操作员决定何时重启 hdc。
    Write-Host "检测到 USB 目标 Offline：$Key（脚本不自动重启 hdc，也不清理目标表）" -ForegroundColor Yellow
    if ((($hit -join ' ')) -notmatch 'Connected') {
        Write-Host '  离线项无法单删。请手动重启 hdc，然后重新运行本入口：' -ForegroundColor Yellow
        Write-Host '      .\hdc\hdc.exe kill -r' -ForegroundColor Yellow
        Write-Host '      .\hdc\hdc.exe start -r' -ForegroundColor Yellow
        Write-Host '      .\hdc\hdc.exe list targets -v      # 应看到 <CPRO_TARGET>  USB  Connected' -ForegroundColor Yellow
    }
    $after = Get-TargetLines | Where-Object { $_ -match [regex]::Escape($Key) }
    if ($after) { Write-Host "清理后目标状态：$($after -join ' ')" -ForegroundColor DarkGray }
}

function Ensure-Target {
    Clear-StaleTarget -Key $Target
    $lines = Get-TargetLines
    $hit = $lines | Where-Object { $_ -match [regex]::Escape($Target) }
    $needsConnect = (-not $hit) -or (($hit -join ' ') -notmatch 'Connected')
    if ($needsConnect -and $Target -match ':\d+$') {
        Write-Host "连接目标 tconn $Target ..."
        & $Hdc tconn $Target 2>&1 | ForEach-Object { if ($_) { Write-Host "  $_" } }
        Start-Sleep -Seconds 2
        $lines = Get-TargetLines
        $hit = $lines | Where-Object { $_ -match [regex]::Escape($Target) }
    }
    if (-not $hit) {
        Write-Host ($lines -join "`n")
        throw "HDC 目标 $Target 不在线。脚本不会自动重启 hdc：请手动执行 hdc.exe kill -r → hdc.exe start -r（或换数据线/口、确认 CPRO 上电）后重跑。"
    }
    if (($hit -join ' ') -notmatch 'Connected') {
        throw "HDC 目标存在但未 Connected：$($hit -join ' ')。脚本不会自动重启 hdc：请手动执行 hdc.exe kill -r → hdc.exe start -r 后重跑。"
    }
}

Write-Host ''
if ($RestartHdc) {
    Restart-HdcServer
    $script:HdcRestarted = $true
} else {
    Write-Host 'HDC 不自动重启（2026-11-26 现场规则）。若下面报"目标不在线"，请手动执行：' -ForegroundColor DarkGray
    Write-Host '    .\hdc\hdc.exe kill -r' -ForegroundColor DarkGray
    Write-Host '    .\hdc\hdc.exe start -r' -ForegroundColor DarkGray
    Write-Host '    .\hdc\hdc.exe list targets -v    # 确认 <CPRO_TARGET>  USB  Connected' -ForegroundColor DarkGray
    Write-Host '  然后重新双击 START.cmd（或重跑本脚本）。' -ForegroundColor DarkGray
}
Write-Host '=== 户外测试标准入口（笔记本 -> CPRO） ===' -ForegroundColor Cyan
if ($DeployName -eq 'v66glideland_factory' -or $DeployName -eq 'v66glideland-factory') {
    Write-Host '  A   = factorystand 起身（200/4 磁带，保持 200/4，末态四轮站姿）' -ForegroundColor Yellow
    Write-Host '  B#1 = 门控通过后同帧直切 B14000(V6.6)，起身到双后轮（40/1，上限 10 s）' -ForegroundColor Yellow
    Write-Host '  B#2 = 同帧直切 glide-26000 滑行：LY=前后 速度窗 0.30-0.50 m/s（可后退、回中=0） RX=转向(<=0.5)' -ForegroundColor Yellow
    Write-Host '        滑行没有时间上限（60 s 已取消），一直滑到按 Y；会话绝对上限 900 s' -ForegroundColor Yellow
    Write-Host '        B#2 只在后仰站姿已稳后被接受；控制台出现 -> PolicyWalk (B#2 accepted 才算进入' -ForegroundColor Yellow
    Write-Host '        不按 B#2：10 s 后冻结双后轮站姿 5 s，然后自动下法回站' -ForegroundColor Yellow
    Write-Host '  Y#1 = land-19000 落地（双后轮 -> 四轮承重），上限 10 s -> LandHold（四轮站姿，轮目标斜降 0）' -ForegroundColor Yellow
    Write-Host '        Y 只在后仰站姿稳定时被接受；出现 Y deferred = 被拒，继续滑行再按' -ForegroundColor Red
    Write-Host '  Y#2 = LandHold 内再按 Y = FixSquat 趴下；LandHold 内 start/B = 回四足站定后进策略，A 忽略；X / 物理急停 = 立即 Passive' -ForegroundColor Yellow
    Write-Host '  合同偏差：landed 锁存用 IMU 姿态代理（交付是四轮 Fz，实机没有轮载传感器）' -ForegroundColor Red
    Write-Host '  第一次户外节奏：A->Y#1->Y#2；A->B#1（不按 B#2）；A->B#1->B#2 约 0.30 m/s -> Y#1 -> Y#2' -ForegroundColor Yellow
} elseif ($DeployName -eq 'v66glideland_flatstep_factory' -or $DeployName -eq 'v66glideland-flatstep-factory') {
    Write-Host '  A     = factorystand 起身（200/4 磁带，保持 200/4，末态四足站姿）' -ForegroundColor Yellow
    Write-Host '  start = FLATSTEP v9 四足踏步（腿 55/2、轮 0/2）：LY=前后 LX=侧移 RX=转向，回中=站住' -ForegroundColor Yellow
    Write-Host '          再按 start = 回四足站定（2.5 s 过渡）；要求杆回中 + 轮速<=0.50 rad/s 保持 0.3 s' -ForegroundColor Red
    Write-Host '          踏步 60 s 上限 -> 自动回四足站定；踏步中按 Y = 直接趴下' -ForegroundColor Yellow
    Write-Host '  B     = 门控通过后同帧直切 B14000(V6.6) 起身到双后轮（40/1，上限 10 s）' -ForegroundColor Yellow
    Write-Host '          起身站稳后【自动 2 s】进滑行，不需要再按一次 B；B 仍可立即提前切' -ForegroundColor Yellow
    Write-Host '          （踏步中按 B 也可以进起身，要求零速 + 站姿；否则打印 B deferred）' -ForegroundColor Yellow
    Write-Host '  glide = glide-26000 滑行：LY=前后 速度窗 0.30-0.50 m/s（可后退、回中=0） RX=转向(<=0.5)' -ForegroundColor Yellow
    Write-Host '          滑行没有时间上限（60 s 已取消），一直滑到按 Y；会话绝对上限 900 s' -ForegroundColor Yellow
    Write-Host '  Y     = land-19000 落地（双后轮 -> 四轮承重），上限 10 s -> LandHold（四轮站姿）' -ForegroundColor Red
    Write-Host '          Y 要同时满足：后仰站姿稳定 + 杆回中 + 轮速<=2.00 rad/s 保持 0.3 s；等不及就长按 Y 1 s 强制落地' -ForegroundColor Red
    Write-Host '          出现 Y deferred = 被拒（写明是哪一道门），松杆停稳后再按' -ForegroundColor Red
    Write-Host '  Y#2   = LandHold 内再按 Y = FixSquat 趴下；LandHold 内 start/B = 回四足站定后进策略，A 忽略；X / 物理急停 = 立即 Passive' -ForegroundColor Yellow
    Write-Host '  合同偏差：landed 锁存用 IMU 姿态代理（交付是四轮 Fz，实机没有轮载传感器）' -ForegroundColor Red
    Write-Host '  零速门门限已按 11-27 14:15 实测重定（踏步 0.50 / 滑行 2.00 rad/s，均需杆回中）；要改时用' -ForegroundColor Yellow
    Write-Host '    会话脚本参数 --glide-exit-wheel-dq / --flatstep-exit-wheel-dq（上限 2.0 rad/s）' -ForegroundColor Yellow
    Write-Host '  第一次户外节奏：A->start->start（踏步回站）；A->B（看自动 2 s 进滑行）；' -ForegroundColor Yellow
    Write-Host '    再 A->B->glide(约0.30 m/s)->Y(停稳)->Y#2；踏步首次单独一场、空场 >=1.5 m' -ForegroundColor Yellow
} elseif ($DeployName -eq 'v66glide_factory' -or $DeployName -eq 'v66glide-factory') {
    Write-Host '  A   = factorystand 起身（200/4 磁带，保持 200/4，末态四轮站姿）' -ForegroundColor Yellow
    Write-Host '  B#1 = 门控通过后同帧直切 B14000(V6.6)，起身到双后轮（40/1，上限 10 s）' -ForegroundColor Yellow
    Write-Host '        后轮目标**不做任何夹紧**（保护完全复用 11-25）；后轮可被命令到 69 rad/s，注意 wheelie' -ForegroundColor Red
    Write-Host '  B#2 = 同帧直切 glide-26000 滑行：LY=前后 速度窗 0.30-0.50 m/s（可后退、回中=0） RX=转向(<=0.5)，上限 60 s' -ForegroundColor Yellow
    Write-Host '        B#2 只在后仰站姿已稳后被接受；控制台出现 -> PolicyWalk (B#2 accepted 才算进入' -ForegroundColor Yellow
    Write-Host '        不按 B#2：10 s 后冻结双后轮站姿 5 s，然后自动下法回站' -ForegroundColor Yellow
    Write-Host '  Y   = 立即趴下；A（策略中）= RiseDescend 下法；X / 物理急停 = 立即 Passive' -ForegroundColor Yellow
    Write-Host '  第一次户外节奏：第1场 A->Y；第2场 A->B#1；第3场 A->B#1->B#2 只给约 0.30 m/s' -ForegroundColor Yellow
} elseif ($DeployName -eq 'rise63-factory') {
    Write-Host '  A = 起身（factorystand：200/4 磁带，末段 5 s 降到 55/2）'
    Write-Host '  B = 门控通过后 0.5 s 交接，进入 RISE63 零指令策略（保持上限 10 s）'
    Write-Host '  Y = 立即趴下（FixSquat -> Passive）'
    Write-Host '  A（策略中）= RiseDescend 回站；X / 物理急停 = 立即 Passive'
} else {
    Write-Host "  部署 $DeployName 的按键说明以会话脚本 step6 打印为准"
}
Write-Host "  部署=$DeployName  会话入口=$SessionScript"
Write-Host "  目标=$Target  监测=${MonitorSeconds}s  rise-exit=$RiseExit  dry-run=$DryRun  detach=$Detach"
Write-Host ''

if ($ListDeploys) {
    Ensure-Target
    $files = @(& $Hdc -t $Target shell "/data/local/tmp/as2w_field/cpro_ubuntu.sh /bin/bash -lc 'ls -1 /root/as2w_deploy/tools'" 2>&1 |
        ForEach-Object { ([string]$_).Trim() } |
        Where-Object { $_ -match '^run_.*_field_session\.sh$' })
    Write-Host 'CPRO 上可用的部署（启动用 -DeployName <部署名>）：' -ForegroundColor Cyan
    if ($files) {
        foreach ($f in $files) {
            $name = $f -replace '^run_', '' -replace '_field_session\.sh$', ''
            $mark = if ($name -eq $DeployName) { '   <- 当前默认' } else { '' }
            Write-Host ("  -DeployName {0}{1}" -f $name, $mark)
        }
    } else {
        Write-Host '  （CPRO 上没有找到 run_*_field_session.sh，部署可能不完整）'
    }
    exit 0
}

if (-not $DryRun -and -not $ConfirmMotion) {
    Write-Host '未加 -ConfirmMotion：拒绝启动运动会话。只读检查请加 -DryRun。' -ForegroundColor Yellow
    exit 2
}
if ($DryRun -and ($MonitorSeconds -lt 10 -or $MonitorSeconds -gt 300)) { throw 'dry-run 监测秒数需 10..300' }
$motionFloor = 90
if ($DeployName -eq 'v66glideland_factory' -or $DeployName -eq 'v66glideland-factory') {
    # 三段链路：A 起身 + 起身 <=10 s + RearHold <=5 s + 滑行（无上限）+ 落地 <=10 s
    # + LandHold + 趴下；会话脚本要求运动监控 >=300 s（默认 300）。
    $motionFloor = 300
} elseif ($DeployName -eq 'v66glideland_flatstep_factory' -or $DeployName -eq 'v66glideland-flatstep-factory') {
    # Four-stage chain: A rise + stepping <=60 s + rise <=10 s + AUTO 2 s + glide (no cap)
    # + landing <=10 s + LandHold + prone; the session script requires exactly 300 s.
    $motionFloor = 300
} elseif ($DeployName -eq 'v66glide_factory' -or $DeployName -eq 'v66glide-factory') {
    # 两段链路：A 起身 + 起身 <=10 s + RearHold <=5 s + 滑行 <=60 s + 下法 + 站姿/趴下，
    # 会话脚本要求运动监控 >=150 s（默认 180）。
    $motionFloor = 150
}
if (-not $DryRun -and ($MonitorSeconds -lt $motionFloor -or $MonitorSeconds -gt 1800)) {
    throw "运动监测秒数需 $motionFloor..1800（当前部署 $DeployName；四段链路默认 900 = 15 min）"
}
if ($Detach -and $DryRun) { throw '-Detach 只用于运动会话' }

Ensure-Target

# 网络预检（默认自动）：恢复 CPRO 重启后丢失的 eth0 机器人子网地址（幂等，不碰机器人）
if (-not $SkipNetApply) {
    Write-Host '网络预检：应用 eth0 机器人子网配置（cpro_host_net.sh apply）...'
    $net = @(& $Hdc -t $Target shell "/data/local/tmp/as2w_field/cpro_ubuntu.sh /bin/bash -lc 'sh /root/as2w_deploy/tools/cpro_host_net.sh apply'" 2>&1 |
        ForEach-Object { [string]$_ })
    $net | Where-Object { $_ -match '^(eth0 |PING |64 bytes|---|[0-9]+ packets|rtt)' } | ForEach-Object { Write-Host "  $_" }
    if (($net -join "`n") -match '100% packet loss') {
        Write-Warning '机器人主控 ping 不通：机器人可能没上电或链路异常（会话 step2 也会再次拦截）。'
    }
}

# 会话入口存在性检查：部署名拼错/未部署时给出明确指引
$probe = @(& $Hdc -t $Target shell "/data/local/tmp/as2w_field/cpro_ubuntu.sh /bin/bash -lc 'test -f /root/as2w_deploy/$SessionScript && echo SESSION_SCRIPT_OK || echo SESSION_SCRIPT_MISSING'" 2>&1 |
    ForEach-Object { [string]$_ })
if (($probe -join ' ') -notmatch 'SESSION_SCRIPT_OK') {
    throw "CPRO 上没有 $SessionScript。先运行 -ListDeploys 查看 CPRO 上可用的 -DeployName。"
}

$sessionMode = if ($DryRun) { "${DeployName}-dry-run" } else { $DeployName }
if ($Detach) {
    $inner = "cd /root/as2w_deploy || exit 4`n" +
        "mkdir -p /root/field_sessions`n" +
        "STAMP=`$(date +%Y%m%d-%H%M%S)`n" +
        "LOG=/root/field_sessions/live_`${STAMP}.log`n" +
        "setsid nohup bash $SessionScript $sessionMode $MonitorSeconds --debug --rise-exit $RiseExit > `"`$LOG`" 2>&1 &`n" +
        "echo `"DETACHED_PID=`$!`"`n" +
        "echo `"DETACHED_LOG=`$LOG`"`n"
} else {
    $inner = "cd /root/as2w_deploy || exit 4`n" +
        "bash $SessionScript $sessionMode $MonitorSeconds --debug --rise-exit $RiseExit`n" +
        "rc=`$?`n" +
        "echo `"FIELD_RC=`$rc`"`n" +
        "exit `$rc`n"
}

$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($inner))
$remote = "/data/local/tmp/as2w_field/cpro_ubuntu.sh /bin/bash -lc 'echo $b64 | base64 -d > /tmp/as2w_laptop_entry.sh; bash /tmp/as2w_laptop_entry.sh'"

if ($Detach) {
    $out = @(& $Hdc -t $Target shell $remote 2>&1 | ForEach-Object { [string]$_ })
    $out | ForEach-Object { $_ }
    $liveLog = $null
    foreach ($line in $out) {
        if ($line -match 'DETACHED_LOG=(/root/field_sessions/live_[^ ]+)') { $liveLog = $Matches[1] }
    }
    Write-Host ''
    Write-Host '已在 CPRO 后台启动（setsid/nohup）。' -ForegroundColor Green
    if ($liveLog) {
        Write-Host "  CPRO 日志：$liveLog"
    }
    Write-Host "  实时/回拉：.\拉取日志.ps1 -Target $Target -Live"
    if ($DeployName -ne 'rise63-factory') { Write-Host "  回拉最新会话：.\拉取日志.ps1 -Target $Target -Filter $DeployName" }
    Write-Host '  拔掉 USB 不会杀掉后台会话；策略仍受二进制 10 s 上限约束。'
    exit 0
}

New-Item -ItemType Directory -Force -Path $LogRoot | Out-Null
$localLog = Join-Path $LogRoot ((Get-Date -Format 'yyyyMMdd-HHmmss') + '_laptop_console.log')
$output = New-Object 'System.Collections.Generic.List[string]'
& $Hdc -t $Target shell $remote 2>&1 | ForEach-Object {
    $line = [string]$_
    $output.Add($line)
    $line
} | Tee-Object -FilePath $localLog
$hdcRc = $LASTEXITCODE

$sessionDir = $null
foreach ($line in $output) {
    if ($line -match 'dir=(/root/field_sessions/[^ ]+)') { $sessionDir = $Matches[1]; break }
}
if (-not $sessionDir) {
    $raw = & $Hdc -t $Target shell "/data/local/tmp/as2w_field/cpro_ubuntu.sh /bin/bash -lc 'ls -1dt /root/field_sessions/*${sessionMode}* 2>/dev/null | head -1'" 2>&1
    $lastLine = $raw | Select-Object -Last 1
    $cand = if ($null -eq $lastLine) { '' } else { ([string]$lastLine).Trim() }
    if ($cand.StartsWith('/root/field_sessions/')) { $sessionDir = $cand }
}

if ($sessionDir) {
    $sessionName = Split-Path -Leaf $sessionDir
    $fieldRoot = Join-Path $LogRoot 'field_sessions'
    New-Item -ItemType Directory -Force -Path $fieldRoot | Out-Null
    $hostPath = $sessionDir -replace '^/root/', '/data/ubuntu_in_hm/ubuntu_rootfs/root/'
    Write-Host "拉取 CPRO 会话：$hostPath"
    & $Hdc -t $Target file recv $hostPath $fieldRoot
    if ($LASTEXITCODE -eq 0) {
        Write-Host "本地会话：$(Join-Path $fieldRoot $sessionName)" -ForegroundColor Green
    } else {
        $pullHint = ".\拉取日志.ps1 -Target $Target"
        if ($DeployName -ne 'rise63-factory') { $pullHint += " -Filter $DeployName" }
        Write-Warning "自动拉取失败。稍后可运行：$pullHint"
    }
}

$fatal = $output | Where-Object { $_ -match '(^|\s)FATAL:' }
if ($fatal) { Write-Warning ($fatal -join "`n") }
if ($hdcRc -ne 0) { Write-Warning "hdc 退出码 $hdcRc；完整控制台记录：$localLog" }
Write-Host "控制台记录：$localLog"