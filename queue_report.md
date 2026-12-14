# Unattended queue: results

Written by run_queue.ps1, last updated 2026-12-14 04:58. Every figure is from simulation, one training run per row.

## Pass marks

- **s1**: stands still: drift <= 2 cm, turn <= 1 deg, feet down >= 98%, knee <= 35% of its limit
- **s2**: settles after a 0.8 m/s shove while standing, >= 95% of robots
- **s3**: starts, stops and turns: >= 99% stay up, speed within 30% of asked (or 0.04 m/s if larger), stops within 1.5 s, >= 98% still at the end
- **s4**: survives a 0.8 m/s shove while walking at 0.3 m/s, >= 90% of robots
- **s6**: walks over 2 cm thresholds, +/-2 cm rough blocks, 2 cm steps up and down, 10 deg ramps up and down
- **s7**: top forward speed >= 1.0 m/s (2.2 mph); was 1.1 in the first queue, which no stock-servo run has reached
- **s5 (get up)**: 90% of robots dropped in a random position are standing after 8 s

## Walking chain attempts

Verdict: **accepted** = met its own mark and kept every earlier accepted mark; **miss** = not used by later stages.

| Part | Stage | Try | Verdict | Marks met | Stand still | Shove standing 0.8 | Start/stop/turn | Shove walking 0.8 | Top speed (m/s) | Threshold (cm) | Rough (cm) | Steps up/down (cm) | Ramp up/down (deg) | Run folder |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| q1 | start | - | start | s1 | yes | 92% | no (97% up) | 87% | 0.96 | 1.5 | 0.5 | 0 / 2 | 5 / 5 | stand_v1 |
| q1 | s2 | 1 | accepted | s1 s2 s4 | yes | 99% | no (77% up) | 98% | 0.97 | 1.5 | 1 | 1 / 2 | 5 / 10 | 2026-12-12_15-36-52_q1_s2_try1 |
| q1 | s3 | 1 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 97% | 0.93 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-12_16-11-30_q1_s3_try1 |
| q1 | s3 | 2 | miss | s1 s2 s4 | yes | 98% | no (100% up) | 97% | 0.98 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-12_16-45-44_q1_s3_try2 |
| q1 | s4 | 1 | accepted | s1 s2 s4 | yes | 100% | no (98% up) | 100% | 0.89 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-12_17-31-45_q1_s4_try1 |
| q1 | s6 | 1 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 99% | 0.61 | 2 | 1 | 2 / 2 | 5 / 10 | 2026-12-12_18-07-12_q1_s6_try1 |
| q1 | s6 | 2 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.55 | 2 | 1 | 1 / 3 | 5 / 10 | 2026-12-12_20-16-52_q1_s6_try2 |
| q1 | s7 | 1 | training failed |  | - | - | - (- up) | - | - | - | - | - / - | - / - | q1_s7_try1 |
| q1 | s7 | 2 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.64 | 1.5 | 1 | 1 / 2 | 5 / 5 | 2026-12-12_23-43-20_q1_s7_try2 |
| q2 | start | - | start | s1 | yes | 92% | no (97% up) | 87% | 0.96 | 1.5 | 0.5 | 0 / 2 | 5 / 5 | stand_v1 |
| q2 | s2 | 1 | accepted | s1 s2 s4 | yes | 100% | no (99% up) | 91% | 0.97 | 2 | 0.5 | 1 / 2 | 5 / 5 | 2026-12-13_04-45-06_q2_s2_try1 |
| q2 | s3 | 1 | miss | s1 s2 s4 | yes | 97% | no (100% up) | 99% | 1 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_05-19-45_q2_s3_try1 |
| q2 | s3 | 2 | miss | s1 s2 s4 | yes | 98% | no (100% up) | 94% | 0.95 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_05-54-04_q2_s3_try2 |
| q2 | s4 | 1 | accepted | s1 s2 s4 | yes | 99% | no (100% up) | 100% | 0.89 | 2 | 1 | 1 / 1 | 5 / 5 | 2026-12-13_06-39-21_q2_s4_try1 |
| r1 | start | - | start | s1 s2 s4 | yes | 99% | no (77% up) | 98% | 0.97 | 1.5 | 1 | 1 / 2 | 5 / 10 | q1_s2_try1 |
| r1 | s3 | 1 | miss | s1 s2 s4 | yes | 97% | no (99% up) | 98% | 0.96 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_09-39-54_r1_s3_try1 |
| r1 | s3 | 2 | miss | s1 s2 s4 | yes | 96% | no (96% up) | 91% | 0.96 | 1.5 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_10-14-07_r1_s3_try2 |
| r1a | s4 | 1 | accepted | s1 s2 s4 | yes | 100% | no (98% up) | 100% | 0.89 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_10-59-04_r1_s4_try1 |
| r1a | s7 | 1 | miss | s1 s2 s4 | yes | 100% | no (99% up) | 100% | 0.79 | 1.5 | 0.5 | 1 / 2 | 5 / 5 | 2026-12-13_11-33-19_r1_s7_try1 |
| r1 | s4 | 1 | accepted | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.57 | 2 | 1 | 1 / 2 | 0 / 5 | 2026-12-13_12-45-39_r1_s4_try1 |
| r1 | s7 | 1 | miss | s1 s2 s4 | yes | 97% | no (100% up) | 100% | 0.83 | 2 | 0.5 | 1 / 1 | 5 / 5 | 2026-12-13_13-20-08_r1_s7_try1 |
| r1 | s7 | 2 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.99 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_14-05-09_r1_s7_try2 |
| r1 | s6 | 1 | miss | s1 s2 s4 | yes | 99% | no (99% up) | 100% | 0.55 | 2 | 1 | 1 / 2 | 5 / 10 | 2026-12-13_15-11-01_r1_s6_try1 |
| r1 | s6 | 2 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.47 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_17-20-32_r1_s6_try2 |
| r2 | start | - | start | s1 s2 s4 | yes | 100% | no (99% up) | 91% | 0.97 | 2 | 0.5 | 1 / 2 | 5 / 5 | q2_s2_try1 |
| r2 | s3 | 1 | accepted | s1 s2 s3 s4 | yes | 97% | yes (100% up) | 98% | 0.95 | 1.5 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_20-05-38_r2_s3_try1 |
| r2 | s4 | 1 | miss (lost s2 s3) | s1 s4 | yes | 93% | no (99% up) | 100% | 0.68 | 1.5 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_20-39-00_r2_s4_try1 |
| r2 | s4 | 2 | accepted | s1 s2 s3 s4 | yes | 100% | yes (100% up) | 100% | 0.8 | 1.5 | 0.5 | 1 / 2 | 5 / 5 | 2026-12-13_21-11-58_r2_s4_try2 |
| r2 | s7 | 1 | miss | s1 s2 s4 | yes | 98% | no (96% up) | 100% | 0.94 | 2 | 1 | 1 / 1 | 5 / 5 | 2026-12-13_21-55-01_r2_s7_try1 |
| r2 | s7 | 2 | miss | s1 s2 s4 | yes | 100% | no (99% up) | 100% | 0.97 | 2 | 1 | 1 / 2 | 5 / 5 | 2026-12-13_22-39-59_r2_s7_try2 |
| r2 | s6 | 1 | miss | s1 s2 s4 | yes | 100% | no (100% up) | 100% | 0.51 | 2 | 1 | 1 / 2 | 5 / 10 | 2026-12-13_23-39-42_r2_s6_try1 |
| r2 | s6 | 2 | miss | s1 s2 s3 s4 | yes | 100% | yes (100% up) | 100% | 0.54 | 2 | 1 | 1 / 3 | 5 / 10 | 2026-12-14_01-42-25_r2_s6_try2 |

## Get up (stage 5)

| Try | Iterations | Standing at the end | Median time (s) | Busiest servo | Verdict | Run folder |
|---|---|---|---|---|---|---|
| 1 | 3000 | 0% | - | left_knee 86% avg, 66% of the time at its limit | miss | 2026-12-13_00-28-13_getup_try1 |
| 2 | 6000 | 0% | - | left_hip_pitch 40% avg, 7% of the time at its limit | miss | 2026-12-13_02-33-03_getup_try2 |

By landing position, last try:

- on its feet: 773 robots, 0% standing
- on its front: 24 robots, 0% standing
- on its back: 88 robots, 0% standing
- on its side: 13 robots, 0% standing
- upside down: 1 robots, 0% standing
- in between: 101 robots, 0% standing

## Notes

- 
- q1: Stage 3: starts, stops and turns missed its mark twice; later stages continue from the last accepted policy.
- q1: Stage 6: household ground missed its mark twice; later stages continue from the last accepted policy.
- q1: Stage 7: fast walking missed its mark twice; later stages continue from the last accepted policy.
- q1: finished. Last accepted policy: C:\isaacsim-projects\open_duck_lab\logs\rsl_rl\open_duck_mini_flat\2026-12-12_17-31-45_q1_s4_try1\model_4994.pt. Marks kept: s1 s2 s4.
- q2: Stage 3: starts, stops and turns missed its mark twice; later stages continue from the last accepted policy.
- r1: Stage 3: starts, stops and turns missed its mark twice; later stages continue from the last accepted policy.
- r1a rows: stage 4 and 7 of r1 before stage 3 was carried forward. Stage 4 started from the same policy, seed and settings as q1 and repeated it exactly.
- r1: Stage 3: starts, stops and turns missed its mark twice; later stages build on try 2 anyway (it kept the earlier marks). The stage itself is not passed.
- r1: Stage 7: fast walking missed its mark twice; later stages continue from the last accepted policy.
- r1: Stage 6: household ground missed its mark twice; later stages continue from the last accepted policy.
- r1: finished. Last accepted policy: C:\isaacsim-projects\open_duck_lab\logs\rsl_rl\open_duck_mini_flat\2026-12-13_12-45-39_r1_s4_try1\model_5893.pt. Marks kept: s1 s2 s4.
- r2: Stage 7: fast walking missed its mark twice; later stages continue from the last accepted policy.
- r2: Stage 6: household ground missed its mark twice; later stages continue from the last accepted policy.
- r2: finished. Last accepted policy: C:\isaacsim-projects\open_duck_lab\logs\rsl_rl\open_duck_mini_flat\2026-12-13_21-11-58_r2_s4_try2\model_5893.pt. Marks kept: s1 s2 s3 s4.
