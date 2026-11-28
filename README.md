# AS2-W motion strategy speed-tracking field review

Public, read-only evidence package prepared 2026-11-28 for an external ChatGPT review.
Scope: four-leg stepping (`FLATSTEP`) and rear-wheel biped glide (`WALK`) from the 2026-11-27 four-mode field archive. No external ground-truth pose was available.

## Read in this order

1. [`05_deliverables/test_plan.md`](05_deliverables/test_plan.md) — proposed test and analysis plan; [`05_deliverables/six_axis_velocity_estimator.md`](05_deliverables/six_axis_velocity_estimator.md) — mode-specific six-component body-velocity estimator and external-odometry decision.
2. [`03_field_data/README.md`](03_field_data/README.md) — what raw data exists, what is missing, and quality gates.
3. [`02_analysis/README.md`](02_analysis/README.md) and [`metrics.json`](02_analysis/metrics.json) — measured pilot results and figures.
4. [`01_source/README.md`](01_source/README.md), [`diagnostics.cpp`](01_source/diagnostics.cpp), [`field_session_archived.sh`](01_source/field_session_archived.sh), [`run_outdoor_session_REDACTED.ps1`](01_source/run_outdoor_session_REDACTED.ps1), [`publisher_relevant_excerpts.md`](01_source/publisher_relevant_excerpts.md) — source acquisition path.
5. [`03_field_data/policy_core_143653.csv`](03_field_data/policy_core_143653.csv) and [`policy_core_150541.csv`](03_field_data/policy_core_150541.csv) — every valid 50 Hz policy row, selected raw fields only.

## Evidence labels

`CONFIRMED`: recalculated from available raw rows; `OBSERVED`: directly in logs/source;
`INFERRED`: requires stated assumptions; `UNKNOWN`: data absent. Different binary SHA values are separate sessions.

## Key boundaries

- No independent ground planar velocity or position. Wheel speed is a rolling-contact proxy; IMU short-window integral is delta-v with drift.
- The proposed onboard estimator must label each translation axis as constrained, prediction-only or unobservable. It is not independent ground truth.
- `WALK` pitch is near -90 degrees: raw `gyro_z` is not vertical turning rate. Use a gravity/up-axis projection of gyro, cross-check with rear-wheel differential.
- No session contains a 4 s stable `vx` command plateau. Existing turn plateaus are exploratory, one direction and short.
- Public CSVs omit full targets/actions and high-rate logs. Their source SHA values and omissions are documented. `analyze_original_logs.py` needs the local full log archive to rerun unchanged.
- This repository does not authorize robot motion, modify safety gates, or establish navigation readiness.

`MANIFEST.csv` and `SHA256SUMS.txt` identify every public file. Source-file SHA values in `01_source/README.md` and `03_field_data/README.md` identify the preserved local originals.
