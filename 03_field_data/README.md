# Field data available to the external reviewer

The two `policy_core_*.csv` files contain every valid 50 Hz `DEBUG_POLICY` row,
with selected raw fields and time shifted to start at zero. No filtering or interpolation was applied.

Original full debug CSVs and high-rate logs remain in the local project archive;
the public bundle contains their SHA256, small excerpts, analysis and quality findings.

| Session | Exported 50 Hz rows | Original `debug_policy.csv` SHA256 | Status |
|---|---:|---|---|
| 143653 | 3710 | `c7db2b8a3fe2f7be8766afe8bb8f475d16bc611acf39ec4010d28f7fba1861c6` | publisher rc=1 after stale LowState |
| 150541 | 7582 | `65a2eeccbb285f413dc399b695c6d8015f68c6de99e2ff8af5e7bd84870554fe` | publisher rc=0; independent monitors failed |

## Column order and meaning

`q_0..15` and `dq_0..15` follow the loaded policy joint order: four hips
(FL,FR,RL,RR), four thighs, four calves, four wheels. Wheel speeds are
`dq_12..15`; rear left/right are `dq_14`/`dq_15`. The source CSV also has
remote fields, observations, actions and targets omitted from this public core export.
Use the full source schema in `01_source/publisher_relevant_excerpts.md` when reviewing acquisition.

## Quality boundaries

- 14:36: high-rate `low_capture_fast.log` has 62,742 valid samples, 3 empty packets,
  877 adjacent repeated ticks, age P95 1 ms/max 33 ms; publisher later ended on stale LowState.
  Original high-rate file SHA256 `cbff7588900eb852156af0f304039ba446ae71fa148cf2add98ae1175a7a9d51`; only first 60 sample lines are included here.
- 15:05: `low_capture_fast.log` and `low_protection.log` each contain only
  `Seconds must be 1..300` because the actual CPRO session passed 900 s to the SDK tool.
- 15:19: only laptop console was received; its claimed debug CSVs are absent from this batch.
- 15:38 success archive points to large outdoor logs not received in this project tree.
- No independent ground velocity/pose truth. 50 Hz IMU acceleration can support
  short-window delta-v diagnostics, not an accepted steady planar-speed error.
- The two sessions ran different publisher binary SHA values and must not be pooled.

`02_analysis/analyze_original_logs.py` documents the local calculation and needs
the original full log directory, including 14:36 high-rate capture, to run as-is.
The public CSVs are for independent review of the 50 Hz signals.
