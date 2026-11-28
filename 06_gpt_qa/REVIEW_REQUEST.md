# External review request

Please independently review the test design and raw-data acquisition/analysis chain linked from the repository root. The user needs an implementable plan for an agent on the actual deployment computer; do not write or run robot commands. Address:

1. Minimum required raw fields, sample timing, coordinate/axis conventions and integrity checks for FLATSTEP and WALK.
2. What angular velocity can be measured by IMU, including the -90 degree biped pose, and how to cross-check rear-wheel differential yaw without treating it as independent ground truth.
3. What planar velocity can be estimated with wheel rolling kinematics, short-window IMU integration and static anchors; identify when each must be marked unresolved. Assess whether fusion is justified now.
4. Concrete changes to `lowCapture`, the CPRO session script, and Windows pullback: SDK 300 s limit, monitor failure propagation, actual callback timestamp, accel, duplicate ticks, file SHA and missing sessions.
5. Operator-only test matrix, command-ramp/steady-window rules, safety/space constraints, post-processing algorithms, plots and output schema.
6. Review numerical pilot conclusions against the supplied metrics and selected raw 50 Hz rows. Separate CONFIRMED/OBSERVED/INFERRED/UNKNOWN and list unresolved questions for the field agent.

Return a revised design document, a ranked implementation checklist, and a data/plot QA specification. State what you read and did not read. No claims of actual ground-speed accuracy or robot motion approval.
