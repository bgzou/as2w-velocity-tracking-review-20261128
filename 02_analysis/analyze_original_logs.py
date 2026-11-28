"""Read-only pilot analysis of the 2026-11-27 AS2-W field logs.

Outputs figures and metrics in this directory. It never changes source logs.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "field_sessions"
S1 = ROOT / "20261127-143653_v66glideland-flatstep-factory"
S2 = ROOT / "20261127-150541_v66glideland-flatstep-factory"
R_NOM = 0.086
G = 9.81

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 130,
        "savefig.dpi": 180,
    }
)


def load_policy(path: Path) -> pd.DataFrame:
    rows = []
    with path.open(encoding="utf-8", errors="replace", newline="") as f:
        next(f)
        for x in csv.reader(f):
            if not x or x[0] != "DEBUG_POLICY" or len(x) < 57:
                continue
            try:
                rows.append(
                    (
                        int(x[1]),
                        x[2],
                        int(x[3]),
                        *map(float, x[5:8]),
                        *map(float, x[15:18]),
                        *map(float, x[18:22]),
                        *map(float, x[22:25]),
                        *map(float, x[53:57]),
                        *map(float, (x[27], x[28], x[31], x[32], x[35], x[36])),
                    )
                )
            except ValueError:
                continue
    columns = [
        "mono_ns", "phase", "tick", "cmd_vx", "cmd_vy", "cmd_wz",
        "gyro_x", "gyro_y", "gyro_z", "quat_w", "quat_x", "quat_y", "quat_z",
        "accel_x", "accel_y", "accel_z", "dq_FL", "dq_FR", "dq_RL", "dq_RR",
        "q_RL_hip", "q_RR_hip", "q_RL_thigh", "q_RR_thigh", "q_RL_calf", "q_RR_calf",
    ]
    df = pd.DataFrame(rows, columns=columns)
    df["t_s"] = (df.mono_ns - df.mono_ns.iloc[0]) / 1e9
    q = df[["quat_w", "quat_x", "quat_y", "quat_z"]].to_numpy()
    w, x, y, z = q.T
    df["roll"] = np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    df["pitch"] = np.arcsin(np.clip(2 * (w * y - z * x), -1, 1))
    a = df[["accel_x", "accel_y", "accel_z"]].to_numpy()
    u, v, k = a.T
    df["a_world_x"] = (1 - 2 * (y * y + z * z)) * u + 2 * (x * y - w * z) * v + 2 * (x * z + w * y) * k
    df["a_world_y"] = 2 * (x * y + w * z) * u + (1 - 2 * (x * x + z * z)) * v + 2 * (y * z - w * x) * k
    df["a_world_z"] = 2 * (x * z - w * y) * u + 2 * (y * z + w * x) * v + (1 - 2 * (x * x + y * y)) * k - G
    df["wheel_equiv_vx"] = R_NOM * (df.dq_RL + df.dq_RR) / 2
    return df


def quiet_spans(df: pd.DataFrame, min_duration: float = 3.0) -> list[pd.DataFrame]:
    cmd = df[["cmd_vx", "cmd_vy", "cmd_wz"]].abs().max(axis=1)
    gyro = df[["gyro_x", "gyro_y", "gyro_z"]].abs().max(axis=1)
    wheels = df[["dq_FL", "dq_FR", "dq_RL", "dq_RR"]].abs().max(axis=1)
    mask = df.phase.isin(["FLATSTEP", "WALK"]) & (cmd < 0.005) & (gyro < 0.05) & (wheels < 0.2)
    # Include leg speeds from source data only if the parser is extended; here
    # the quiet label is a candidate, never asserted as independent truth.
    groups = ((mask != mask.shift(fill_value=False)) | (df.t_s.diff().fillna(0) > 0.05)).cumsum()
    result = []
    for _, part in df[mask].groupby(groups[mask]):
        if part.t_s.iloc[-1] - part.t_s.iloc[0] >= min_duration:
            result.append(part)
    return result


def longest_pure_plateau(df: pd.DataFrame, phase: str, axis: str, tol: float = 0.03) -> pd.DataFrame:
    axes = ["cmd_vx", "cmd_vy", "cmd_wz"]
    others = [a for a in axes if a != axis]
    best: list[int] = []
    run: list[int] = []
    for i, row in df.iterrows():
        valid = row.phase == phase and abs(row[axis]) >= 0.05 and all(abs(row[a]) <= 0.03 for a in others)
        if valid and run:
            first = df.loc[run[0]]
            last = df.loc[run[-1]]
            valid = row.t_s - last.t_s <= 0.05 and abs(row[axis] - first[axis]) <= tol
        if not valid:
            if len(run) > len(best):
                best = run
            run = []
        if row.phase == phase and abs(row[axis]) >= 0.05 and all(abs(row[a]) <= 0.03 for a in others):
            # Start a new run after the prior one was ended by the tolerance.
            if not run or valid:
                run.append(i)
    if len(run) > len(best):
        best = run
    return df.loc[best].copy()


def longest_nonzero_run(df: pd.DataFrame, phase: str, axis: str) -> pd.DataFrame:
    part = df[df.phase == phase]
    mask = part[axis].abs() > 0.05
    groups = ((mask != mask.shift(fill_value=False)) | (part.t_s.diff().fillna(0) > 0.05)).cumsum()
    spans = [x for _, x in part[mask].groupby(groups[mask])]
    return max(spans, key=len) if spans else part.iloc[:0]


def longest_axis_plateau(df: pd.DataFrame, phase: str, axis: str, tol: float = 0.03) -> pd.DataFrame:
    # Ignore the other two command axes to test whether their variation was
    # hiding a usable single-axis plateau.
    part = df[df.phase == phase]
    best: list[int] = []
    run: list[int] = []
    for i, row in part.iterrows():
        qualifies = abs(row[axis]) > 0.05
        if qualifies and run:
            first, last = df.loc[run[0]], df.loc[run[-1]]
            qualifies = row.t_s - last.t_s <= 0.05 and abs(row[axis] - first[axis]) <= tol
        if not qualifies:
            if len(run) > len(best):
                best = run
            run = []
        if abs(row[axis]) > 0.05 and (not run or qualifies):
            run.append(i)
    if len(run) > len(best):
        best = run
    return df.loc[best].copy()


def load_low_capture(path: Path) -> pd.DataFrame:
    rows = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("LOW_SAMPLE,"):
                continue
            x = line.rstrip("\n").split(",")
            if len(x) < 14 + 35 * 6:
                continue
            try:
                rows.append(
                    (
                        int(x[1]), int(x[3]), int(x[4]),
                        float(x[14 + 14 * 6 + 1]),  # RR: DDS slot 14
                        float(x[14 + 15 * 6 + 1]),  # RL: DDS slot 15
                    )
                )
            except ValueError:
                continue
    return pd.DataFrame(rows, columns=["elapsed_ms", "age_ms", "tick", "dq_RR", "dq_RL"])


def cumulative_trapz(t: np.ndarray, values: np.ndarray) -> np.ndarray:
    d = np.diff(t)
    incr = (values[1:] + values[:-1]) * d[:, None] / 2
    return np.vstack([np.zeros(values.shape[1]), np.cumsum(incr, axis=0)])


def main() -> None:
    d1, d2 = load_policy(S1 / "debug_policy.csv"), load_policy(S2 / "debug_policy.csv")
    quiet2 = quiet_spans(d2)
    early, late = quiet2[0], quiet2[-1]
    early_bias = early[["a_world_x", "a_world_y"]].mean().to_numpy()
    late_bias = late[["a_world_x", "a_world_y"]].mean().to_numpy()
    gyro_bias = d2.loc[
        (d2[["cmd_vx", "cmd_vy", "cmd_wz"]].abs().max(axis=1) < 0.005)
        & (d2[["dq_FL", "dq_FR", "dq_RL", "dq_RR"]].abs().max(axis=1) < 0.1)
        & (d2[["gyro_x", "gyro_y", "gyro_z"]].abs().max(axis=1) < 0.03),
        ["gyro_x", "gyro_y", "gyro_z"],
    ].median().to_numpy()
    d2["yaw_rate_euler"] = (
        np.sin(d2.roll) * (d2.gyro_y - gyro_bias[1])
        + np.cos(d2.roll) * (d2.gyro_z - gyro_bias[2])
    ) / np.cos(d2.pitch)
    q = d2[["quat_w", "quat_x", "quat_y", "quat_z"]].to_numpy()
    w, x, y, z = q.T
    gyro = d2[["gyro_x", "gyro_y", "gyro_z"]].to_numpy() - gyro_bias
    d2["world_vertical_spin"] = (
        2 * (x * z - w * y) * gyro[:, 0]
        + 2 * (y * z + w * x) * gyro[:, 1]
        + (1 - 2 * (x * x + y * y)) * gyro[:, 2]
    )
    d2.loc[np.abs(np.cos(d2.pitch)) < 0.2, "yaw_rate_euler"] = np.nan
    d2["turn_rate_imu"] = np.where(
        d2.phase == "WALK", d2.world_vertical_spin, d2.yaw_rate_euler
    )
    d2.loc[~d2.phase.isin(["FLATSTEP", "WALK"]), "turn_rate_imu"] = np.nan

    yaw = longest_pure_plateau(d2, "FLATSTEP", "cmd_wz")
    glide_turn = longest_pure_plateau(d2, "WALK", "cmd_wz")
    lateral = longest_pure_plateau(d2, "FLATSTEP", "cmd_vy")
    if yaw.empty or glide_turn.empty or lateral.empty:
        raise RuntimeError("Expected exploratory plateaus not found")

    # Figure 1: phase/command/yaw and wheel-equivalent velocity overview.
    fig, ax = plt.subplots(3, 1, figsize=(15, 9), sharex=True, constrained_layout=True)
    ax[0].plot(d2.t_s, d2.cmd_vx, lw=0.8, label="command vx")
    ax[0].plot(d2.t_s, d2.cmd_vy, lw=0.8, label="command vy")
    ax[0].plot(d2.t_s, d2.cmd_wz, lw=0.8, label="command wz")
    ax[0].set_ylabel("command (m/s or rad/s)")
    ax[0].legend(ncol=3, loc="upper right")
    ax[1].plot(d2.t_s, d2.cmd_wz, lw=0.8, label="command wz")
    ax[1].plot(d2.t_s, d2.turn_rate_imu.rolling(10, center=True, min_periods=1).mean(), lw=1, label="IMU turn rate, 0.2 s mean")
    ax[1].set_ylabel("turn rate (rad/s)")
    ax[1].set_ylim(-1.25, 1.25)
    ax[1].legend(loc="upper right")
    ax[2].plot(d2.t_s, d2.cmd_vx.where(d2.phase == "WALK"), lw=0.8, label="WALK command vx")
    ax[2].plot(d2.t_s, d2.wheel_equiv_vx.where(d2.phase == "WALK").rolling(10, center=True, min_periods=1).mean(), lw=1, label="WALK rear wheel equivalent vx")
    ax[2].set_ylabel("vx (m/s)")
    ax[2].set_xlabel("time since first policy row (s)")
    ax[2].legend(loc="upper right")
    for a in ax:
        a.axvspan(yaw.t_s.iloc[0], yaw.t_s.iloc[-1], color="orange", alpha=0.13)
        a.axvspan(lateral.t_s.iloc[0], lateral.t_s.iloc[-1], color="purple", alpha=0.08)
        a.grid(alpha=0.2)
    for a in ax:
        walk = d2[d2.phase == "WALK"]
        a.axvspan(walk.t_s.min(), walk.t_s.max(), color="gray", alpha=0.07)
    fig.suptitle("15:05 session | FLATSTEP: Euler yaw rate; WALK: world-vertical gyro projection")
    fig.savefig(HERE / "01_150541_overview.png")
    plt.close(fig)

    # Figure 2: two turn plateaus. WALK is pitched close to -90 deg, where
    # Euler yaw derivatives are ill-conditioned; use world vertical spin.
    fig, axes = plt.subplots(2, 1, figsize=(11, 8), constrained_layout=True)
    yt = yaw.t_s.to_numpy() - yaw.t_s.iloc[0]
    gt = glide_turn.t_s.to_numpy() - glide_turn.t_s.iloc[0]
    for ax, part, t, measured, title in [
        (axes[0], yaw, yt, "yaw_rate_euler", "FLATSTEP Euler yaw rate"),
        (axes[1], glide_turn, gt, "world_vertical_spin", "WALK world-vertical angular velocity"),
    ]:
        ax.plot(t, part.cmd_wz, color="black", lw=2, label="command wz")
        ax.plot(t, part[measured], color="#1f77b4", lw=0.8, alpha=0.45, label="IMU raw 50 Hz")
        ax.plot(t, part[measured].rolling(10, center=True, min_periods=1).mean(), color="#1f77b4", lw=2, label="IMU 0.2 s mean")
        ax.set(xlabel="time in selected pulse (s)", ylabel="turn rate (rad/s)")
        ax.set_title(f"{title} | {t[-1]:.2f} s | cmd {part.cmd_wz.mean():.3f}, IMU {part[measured].mean():.3f} rad/s")
        ax.grid(alpha=0.25)
        ax.legend(loc="lower right")
    fig.suptitle("15:05 single-axis turning examples; WALK pitch is near -90 deg")
    fig.savefig(HERE / "02_150541_yaw_segment.png")
    plt.close(fig)

    # Figure 3: apparent velocity on two near-quiet intervals, and a lateral
    # pulse as delta-v only. No initial body velocity or ground truth is known.
    fig, ax = plt.subplots(2, 2, figsize=(14, 8), constrained_layout=True)
    for j, (name, part) in enumerate([("early", early), ("late", late)]):
        t = part.t_s.to_numpy() - part.t_s.iloc[0]
        a = part[["a_world_x", "a_world_y"]].to_numpy()
        v_raw = cumulative_trapz(t, a)
        v_cal = cumulative_trapz(t, a - early_bias)
        ax[0, j].plot(t, v_raw[:, 0], label="raw apparent delta-vx")
        ax[0, j].plot(t, v_raw[:, 1], label="raw apparent delta-vy")
        ax[0, j].plot(t, v_cal[:, 0], ls="--", label="after early-window bias: delta-vx")
        ax[0, j].plot(t, v_cal[:, 1], ls="--", label="after early-window bias: delta-vy")
        ax[0, j].set(title=f"{name} near-quiet candidate, {t[-1]:.2f} s", xlabel="time (s)", ylabel="apparent delta-v (m/s)")
        ax[0, j].grid(alpha=0.2)
    t = lateral.t_s.to_numpy() - lateral.t_s.iloc[0]
    a = lateral[["a_world_x", "a_world_y"]].to_numpy()
    dv_early = cumulative_trapz(t, a - early_bias)
    dv_late = cumulative_trapz(t, a - late_bias)
    ax[1, 0].plot(t, dv_early[:, 0], label="delta-vx, early bias")
    ax[1, 0].plot(t, dv_early[:, 1], label="delta-vy, early bias")
    ax[1, 0].plot(t, dv_late[:, 0], ls="--", label="delta-vx, late bias")
    ax[1, 0].plot(t, dv_late[:, 1], ls="--", label="delta-vy, late bias")
    ax[1, 0].set(title=f"pure lateral command pulse, {t[-1]:.2f} s; initial velocity unknown", xlabel="time (s)", ylabel="IMU delta-v (m/s)")
    ax[1, 0].grid(alpha=0.2)
    ax[1, 1].plot(t, lateral.a_world_x, alpha=0.7, label="gravity-corrected ax")
    ax[1, 1].plot(t, lateral.a_world_y, alpha=0.7, label="gravity-corrected ay")
    ax[1, 1].set(title="same pulse: horizontal acceleration", xlabel="time (s)", ylabel="acceleration (m/s²)")
    ax[1, 1].grid(alpha=0.2)
    for a in ax.flat:
        a.legend(fontsize=8)
    fig.suptitle("15:05 IMU integration illustrates drift and baseline sensitivity, not ground velocity")
    fig.savefig(HERE / "03_150541_imu_integral.png")
    plt.close(fig)

    # Figure 4: independent 2 ms LowState wheel feedback, aligned by tick to
    # the 50 Hz policy clock. This is the most complete received field session.
    low = load_low_capture(S1 / "low_capture_fast.log")
    p = d1.drop_duplicates("tick").sort_values("tick")
    lo = low[(low.tick >= p.tick.min()) & (low.tick <= p.tick.max())].copy()
    lo["t_s"] = np.interp(lo.tick, p.tick.to_numpy(), p.t_s.to_numpy())
    lo["wheel_equiv_vx"] = R_NOM * (lo.dq_RL + lo.dq_RR) / 2
    walk = d1[d1.phase == "WALK"]
    lo = lo[(lo.t_s >= walk.t_s.min()) & (lo.t_s <= walk.t_s.max())]
    fig, ax = plt.subplots(2, 1, figsize=(15, 7), sharex=True, constrained_layout=True)
    ax[0].plot(walk.t_s, walk.cmd_vx, color="black", lw=1.1, label="command vx, 50 Hz")
    ax[0].plot(lo.t_s, lo.wheel_equiv_vx.rolling(50, center=True, min_periods=1).mean(), color="#2ca02c", lw=1, label="rear wheel equivalent vx, 2 ms log, 0.1 s mean")
    ax[0].set_ylabel("vx (m/s)")
    ax[0].legend(loc="upper right")
    ax[1].plot(lo.t_s, R_NOM * lo.dq_RL, lw=0.7, alpha=0.7, label="RL wheel equivalent")
    ax[1].plot(lo.t_s, R_NOM * lo.dq_RR, lw=0.7, alpha=0.7, label="RR wheel equivalent")
    ax[1].set(xlabel="time since first policy row (s)", ylabel="wheel equivalent (m/s)")
    ax[1].legend(loc="upper right")
    for a in ax:
        a.grid(alpha=0.2)
    fig.suptitle("14:36 WALK | high-rate wheel feedback; equivalent speed assumes rolling contact/no slip")
    fig.savefig(HERE / "04_143653_wheel_response.png")
    plt.close(fig)

    # Figure 5: why these exploratory sessions do not measure steady vx.
    entries = []
    for label, df in [("14:36", d1), ("15:05", d2)]:
        for phase in ["FLATSTEP", "WALK"]:
            for axis in ["cmd_vx", "cmd_vy", "cmd_wz"]:
                if phase == "WALK" and axis == "cmd_vy":
                    continue
                seg = longest_pure_plateau(df, phase, axis)
                duration = 0 if seg.empty else seg.t_s.iloc[-1] - seg.t_s.iloc[0]
                entries.append((label, phase, axis, float(duration)))
    labels = [f"{e[0]} {e[1]} {e[2][-2:]}" for e in entries]
    values = [e[3] for e in entries]
    fig, ax = plt.subplots(figsize=(12, 5), constrained_layout=True)
    bars = ax.barh(labels, values, color=["#d95f02" if v < 4 else "#1b9e77" for v in values])
    ax.axvline(4, color="black", ls="--", label="test plan: at least 4 s command plateau")
    ax.bar_label(bars, fmt="%.2f", padding=3)
    ax.set(xlabel="longest pure nonzero command plateau (s)", title="Existing sessions have almost no sustained pure vx command")
    ax.invert_yaxis()
    ax.legend()
    ax.grid(axis="x", alpha=0.2)
    fig.savefig(HERE / "05_command_plateau_lengths.png")
    plt.close(fig)

    # Figure 6: dedicated biped WALK response, including the longest actual
    # nonzero forward/reverse command in each session. These are ramps, not
    # steady plateaus, so wheel-equivalent speed is compared dynamically only.
    fig, axes = plt.subplots(3, 1, figsize=(12, 10), constrained_layout=True)
    walk_stats = {}
    for ax, label, df in [(axes[0], "14:36", d1), (axes[1], "15:05", d2)]:
        run = longest_nonzero_run(df, "WALK", "cmd_vx")
        focus = df[(df.phase == "WALK") & (df.t_s >= run.t_s.iloc[0] - 0.7) & (df.t_s <= run.t_s.iloc[-1] + 0.7)]
        tx = focus.t_s - run.t_s.iloc[0]
        ax.plot(tx, focus.cmd_vx, color="black", lw=1.6, label="actual policy command vx")
        ax.plot(tx, focus.wheel_equiv_vx, color="#2ca02c", lw=0.6, alpha=0.4, label="rear wheel equivalent, raw")
        ax.plot(tx, focus.wheel_equiv_vx.rolling(5, center=True, min_periods=1).mean(), color="#2ca02c", lw=1.5, label="rear wheel equivalent, 0.1 s mean")
        ax.axvspan(0, run.t_s.iloc[-1] - run.t_s.iloc[0], color="orange", alpha=0.12)
        ax.set(ylabel="vx (m/s)", title=f"{label} WALK: longest |cmd vx|>0.05 run {run.t_s.iloc[-1]-run.t_s.iloc[0]:.2f} s; max |cmd| {run.cmd_vx.abs().max():.3f} m/s")
        ax.set_ylim(-0.8, 0.8)
        ax.grid(alpha=0.2)
        ax.legend(loc="lower left", fontsize=8)
        all_moving = df[(df.phase == "WALK") & (df.cmd_vx.abs() > 0.05)]
        plateau = longest_axis_plateau(df, "WALK", "cmd_vx")
        walk_stats[label] = {
            "longest_nonzero_cmd_run_s": float(run.t_s.iloc[-1] - run.t_s.iloc[0]),
            "longest_vx_plateau_any_other_axes_s": float(plateau.t_s.iloc[-1] - plateau.t_s.iloc[0]),
            "max_abs_cmd_vx_m_s": float(df.loc[df.phase == "WALK", "cmd_vx"].abs().max()),
            "moving_rows": len(all_moving),
            "wheel_equiv_mae_to_cmd_m_s": float((all_moving.wheel_equiv_vx - all_moving.cmd_vx).abs().mean()),
            "wheel_equiv_corr_to_cmd": float(all_moving.wheel_equiv_vx.corr(all_moving.cmd_vx)),
        }
    ax = axes[2]
    ax.plot(gt, glide_turn.cmd_wz, color="black", lw=1.6, label="WALK command wz")
    ax.plot(gt, glide_turn.world_vertical_spin, color="#1f77b4", lw=1, alpha=0.5, label="IMU world-vertical spin, raw")
    ax.plot(gt, glide_turn.world_vertical_spin.rolling(10, center=True, min_periods=1).mean(), color="#1f77b4", lw=1.8, label="IMU 0.2 s mean")
    ax.set(xlabel="relative time (s)", ylabel="turn rate (rad/s)", title="15:05 WALK: 1.54 s pure yaw segment; pitch near -90 deg")
    ax.grid(alpha=0.2)
    ax.legend(loc="lower right", fontsize=8)
    fig.suptitle("Dedicated biped WALK analysis | wheel velocity is a proxy, not measured body speed")
    fig.savefig(HERE / "06_walk_dedicated.png")
    plt.close(fig)

    # Figure 7: the body pitches close to 90 degrees in WALK. The world-up
    # direction therefore aligns with IMU/body x, not body z. Rear-wheel
    # differential is a separate actuator-direction cross-check, not a
    # measurement of chassis angular velocity under possible slip.
    qw, qx, qy, qz = glide_turn[["quat_w", "quat_x", "quat_y", "quat_z"]].to_numpy().T
    up_body = np.column_stack((
        2 * (qx * qz - qw * qy),
        2 * (qy * qz + qw * qx),
        1 - 2 * (qx * qx + qy * qy),
    ))
    # Nominal rear wheel-center track from canonical AS2-W model geometry:
    # hip y=+/-0.06 m, thigh lateral offset +/-0.1054 m, wheel-center
    # lateral offset +/-0.0546 m, thigh/calf lengths 0.212 m each.
    # This is a model-based rolling estimate, not a measured contact track.
    def rear_wheel_center_y(part: pd.DataFrame, side: str) -> np.ndarray:
        sign = 1 if side == "RL" else -1
        hip = part[f"q_{side}_hip"].to_numpy()
        thigh = part[f"q_{side}_thigh"].to_numpy()
        calf = part[f"q_{side}_calf"].to_numpy()
        z_before_hip = -0.212 * np.cos(thigh) - 0.212 * np.cos(thigh + calf)
        return sign * 0.06 + sign * 0.16 * np.cos(hip) - z_before_hip * np.sin(hip)
    rear_track = rear_wheel_center_y(glide_turn, "RL") - rear_wheel_center_y(glide_turn, "RR")
    wheel_yaw_proxy = R_NOM * (glide_turn.dq_RR.to_numpy() - glide_turn.dq_RL.to_numpy()) / rear_track
    glide_turn_1436 = longest_pure_plateau(d1, "WALK", "cmd_wz")
    rear_track_1436 = rear_wheel_center_y(glide_turn_1436, "RL") - rear_wheel_center_y(glide_turn_1436, "RR")
    wheel_yaw_proxy_1436 = R_NOM * (
        glide_turn_1436.dq_RR.to_numpy() - glide_turn_1436.dq_RL.to_numpy()
    ) / rear_track_1436
    static_1436 = (
        (d1[["cmd_vx", "cmd_vy", "cmd_wz"]].abs().max(axis=1) < 0.005)
        & (d1[["dq_FL", "dq_FR", "dq_RL", "dq_RR"]].abs().max(axis=1) < 0.1)
        & (d1[["gyro_x", "gyro_y", "gyro_z"]].abs().max(axis=1) < 0.03)
    )
    gyro_bias_1436 = d1.loc[static_1436, ["gyro_x", "gyro_y", "gyro_z"]].median().to_numpy()
    qw1, qx1, qy1, qz1 = glide_turn_1436[["quat_w", "quat_x", "quat_y", "quat_z"]].to_numpy().T
    up_body_1436 = np.column_stack((
        2 * (qx1 * qz1 - qw1 * qy1),
        2 * (qy1 * qz1 + qw1 * qx1),
        1 - 2 * (qx1 * qx1 + qy1 * qy1),
    ))
    imu_yaw_1436 = np.sum(
        up_body_1436 * (glide_turn_1436[["gyro_x", "gyro_y", "gyro_z"]].to_numpy() - gyro_bias_1436),
        axis=1,
    )
    fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True, constrained_layout=True)
    axes[0].plot(gt, glide_turn.cmd_wz, color="black", lw=2, label="command wz")
    for col, label in [("gyro_x", "gyro x"), ("gyro_y", "gyro y"), ("gyro_z", "gyro z")]:
        axes[0].plot(gt, glide_turn[col], lw=1, label=label)
    axes[0].plot(gt, glide_turn.world_vertical_spin, lw=2, ls="--", label="world-vertical projection")
    axes[0].plot(gt, wheel_yaw_proxy, color="purple", lw=1.5, label="rear-wheel yaw proxy")
    axes[0].set_ylabel("angular rate (rad/s)")
    axes[0].legend(ncol=3, fontsize=8)
    for i, name in enumerate(["body x", "body y", "body z"]):
        axes[1].plot(gt, up_body[:, i], label=f"world up along {name}")
    axes[1].set_ylabel("unit vector component")
    axes[1].legend(ncol=3, fontsize=8)
    axes[2].plot(gt, glide_turn.dq_RL, label="rear left measured dq")
    axes[2].plot(gt, glide_turn.dq_RR, label="rear right measured dq")
    axes[2].plot(gt, glide_turn.dq_RR - glide_turn.dq_RL, ls="--", label="right - left dq")
    axes[2].set(xlabel="time in pure WALK turn (s)", ylabel="wheel speed (rad/s)")
    axes[2].legend(ncol=3, fontsize=8)
    for ax in axes:
        ax.grid(alpha=0.2)
    fig.suptitle("15:05 WALK turn: wheel-differential yaw proxy versus IMU vertical spin")
    fig.savefig(HERE / "07_walk_turn_axes_and_wheels.png")
    plt.close(fig)

    moving = walk[walk.cmd_vx.abs() > 0.05]
    metrics = {
        "input_sessions": [S1.name, S2.name],
        "nominal_wheel_radius_m": R_NOM,
        "rows_policy": {"14:36": len(d1), "15:05": len(d2)},
        "gyro_bias_15_05_rad_s": gyro_bias.tolist(),
        "yaw_segment_15_05": {
            "duration_s": float(yt[-1]),
            "n": len(yaw),
            "cmd_mean_rad_s": float(yaw.cmd_wz.mean()),
            "imu_mean_rad_s": float(yaw.yaw_rate_euler.mean()),
            "imu_std_rad_s": float(yaw.yaw_rate_euler.std(ddof=0)),
            "error_mean_rad_s": float((yaw.yaw_rate_euler - yaw.cmd_wz).mean()),
            "error_mae_rad_s": float((yaw.yaw_rate_euler - yaw.cmd_wz).abs().mean()),
            "error_abs_p95_rad_s": float(np.percentile((yaw.yaw_rate_euler - yaw.cmd_wz).abs(), 95)),
        },
        "glide_turn_segment_15_05": {
            "duration_s": float(gt[-1]),
            "n": len(glide_turn),
            "pitch_median_deg": float(np.degrees(d2.loc[d2.phase == "WALK", "pitch"]).median()),
            "body_up_unit_mean_xyz": up_body.mean(axis=0).tolist(),
            "gyro_raw_mean_xyz_rad_s": glide_turn[["gyro_x", "gyro_y", "gyro_z"]].mean().tolist(),
            "rear_wheel_dq_mean_RL_RR_rad_s": glide_turn[["dq_RL", "dq_RR"]].mean().tolist(),
            "rear_wheel_dq_right_minus_left_mean_rad_s": float((glide_turn.dq_RR - glide_turn.dq_RL).mean()),
            "model_rear_wheel_center_track_mean_m": float(rear_track.mean()),
            "wheel_yaw_proxy_mean_rad_s": float(wheel_yaw_proxy.mean()),
            "wheel_yaw_proxy_mae_to_cmd_rad_s": float(np.mean(np.abs(wheel_yaw_proxy - glide_turn.cmd_wz.to_numpy()))),
            "wheel_yaw_proxy_mae_to_imu_rad_s": float(np.mean(np.abs(wheel_yaw_proxy - glide_turn.world_vertical_spin.to_numpy()))),
            "cmd_mean_rad_s": float(glide_turn.cmd_wz.mean()),
            "world_vertical_spin_mean_rad_s": float(glide_turn.world_vertical_spin.mean()),
            "world_vertical_spin_std_rad_s": float(glide_turn.world_vertical_spin.std(ddof=0)),
            "error_mean_rad_s": float((glide_turn.world_vertical_spin - glide_turn.cmd_wz).mean()),
            "error_mae_rad_s": float((glide_turn.world_vertical_spin - glide_turn.cmd_wz).abs().mean()),
        },
        "glide_turn_segment_14_36": {
            "duration_s": float(glide_turn_1436.t_s.iloc[-1] - glide_turn_1436.t_s.iloc[0]),
            "n": len(glide_turn_1436),
            "cmd_mean_rad_s": float(glide_turn_1436.cmd_wz.mean()),
            "model_rear_wheel_center_track_mean_m": float(rear_track_1436.mean()),
            "wheel_yaw_proxy_mean_rad_s": float(wheel_yaw_proxy_1436.mean()),
            "imu_vertical_spin_mean_rad_s": float(imu_yaw_1436.mean()),
            "wheel_proxy_mae_to_imu_rad_s": float(np.mean(np.abs(wheel_yaw_proxy_1436 - imu_yaw_1436))),
            "gyro_bias_rad_s": gyro_bias_1436.tolist(),
        },
        "quiet_15_05": {
            "early_duration_s": float(early.t_s.iloc[-1] - early.t_s.iloc[0]),
            "late_duration_s": float(late.t_s.iloc[-1] - late.t_s.iloc[0]),
            "early_horizontal_accel_mean_m_s2": early_bias.tolist(),
            "late_horizontal_accel_mean_m_s2": late_bias.tolist(),
        },
        "lateral_pulse_15_05": {
            "duration_s": float(t[-1]),
            "cmd_mean_vy_m_s": float(lateral.cmd_vy.mean()),
            "imu_delta_v_early_bias_m_s": dv_early[-1].tolist(),
            "imu_delta_v_late_bias_m_s": dv_late[-1].tolist(),
            "initial_velocity_known": False,
        },
        "wheel_response_14_36": {
            "high_rate_rows_in_walk": len(lo),
            "policy_walk_rows": len(walk),
            "moving_cmd_samples": len(moving),
            "wheel_proxy_mae_to_cmd_m_s": float((moving.wheel_equiv_vx - moving.cmd_vx).abs().mean()),
            "wheel_proxy_corr_to_cmd": float(moving.wheel_equiv_vx.corr(moving.cmd_vx)),
            "ground_speed_verified": False,
        },
        "walk_by_session": walk_stats,
        "longest_pure_plateaus_s": {label: val for label, val in zip(labels, values)},
        "limitations": [
            "No independent planar velocity or position truth.",
            "Most command pulses lack a stable plateau.",
            "14:36 ends with stale LowState / publisher rc=1.",
            "15:05 high-rate LowState and protection monitors failed (23-byte error files).",
            "IMU integral is delta-v only unless an initial zero velocity is established.",
        ],
    }
    (HERE / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
