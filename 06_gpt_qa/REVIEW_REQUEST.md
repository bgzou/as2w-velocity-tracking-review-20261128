# External review request

Please independently review the test design and raw-data acquisition/analysis chain linked from the repository root. The user needs an implementable plan for an agent on the actual deployment computer; do not write or run robot commands. Address:

1. Minimum required raw fields, sample timing, coordinate/axis conventions and integrity checks for FLATSTEP and WALK.
2. What angular velocity can be measured by IMU, including the -90 degree biped pose, and how to cross-check rear-wheel differential yaw without treating it as independent ground truth.
3. Design a practical six-component body-velocity estimator from currently available IMU, joint and wheel feedback. Specify reference point, frames, lever arm, attitude/gravity, contact/rolling observation equations, per-axis observability and confidence states. Evaluate the proposed speed-prior plus robust contact-constraint filter versus a minimal ESKF; distinguish FLATSTEP from WALK. Do not infer lateral speed from zero lateral command or force a moving foot to be static.
4. Concrete changes to `lowCapture`, the CPRO session script, and Windows pullback: SDK 300 s limit, monitor failure propagation, actual callback timestamp, accel, duplicate ticks, file SHA and missing sessions.
5. Operator-only test matrix, command-ramp/steady-window rules, safety/space constraints, post-processing algorithms, plots and output schema.
6. Assess whether the exposed HG LowState IMU and encoder fields suffice for a useful onboard estimate, versus when an external ground-referenced odometry modality is needed for navigation or independent speed-accuracy validation. The optional GO2 SportModeState velocity field exists in the SDK; require a read-only on-device topic, timing and coordinate check before suggesting use. It is not an independent truth source.
7. Review numerical pilot conclusions against the supplied metrics and selected raw 50 Hz rows. Separate CONFIRMED/OBSERVED/INFERRED/UNKNOWN and list unresolved questions for the field agent.

Return a revised design document, a ranked implementation checklist, and a data/plot QA specification. State what you read and did not read. No claims of actual ground-speed accuracy or robot motion approval.
