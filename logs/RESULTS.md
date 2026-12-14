# Results

Written by `duck_rl/results.py`. Do not edit: run `.\duck.ps1 results` to rebuild it.

Every figure is from simulation, on the stock Open Duck Mini. Real servos have gear slop, voltage sag and
heat, so real limits are lower. A policy is tested on 100 to 1,000 robots at once; a share such as 96% is the
share of those robots.

## Walker

**Goal:** Move the body at the speed and turn rate it is told, or stand still, without falling.

- Senses: Tilt and rotation rate (IMU), joint angles and speeds, its last action, the speed command, the step clock, foot switches.
- Outputs: A target angle for each of the 10 leg servos, 50 times a second.
- Each practice attempt: Starts standing and is given a random command. Ends after 20 s, or early when it falls.
- Requirements and training stages: the `[walker]` part of `duck.toml`

### Stages

| Stage | Requirement | Status | Measured | Run |
|---|---|---|---|---|
| s1 Standing still | Standing: robots still up at least 99%<br>Standing: drift at most 2 cm<br>Standing: turned at most 1 deg<br>Standing: time with both feet down at least 98%<br>Standing: busiest servo, share of its torque limit at most 35% | **Passed** | 100%<br>0.02 cm<br>0.09 deg<br>100%<br>25% | `2026-12-14_01-42-25_r2_s6_try2` |
| s2 Standing, shoved | Shoved at 0.8 m/s while standing: settled again at least 95% | **Passed** | 100% | `2026-12-14_01-42-25_r2_s6_try2` |
| s3 Starts, stops and turns | Starts, stops, turns: robots still up at least 99%<br>Starts, stops, turns: speed error / allowed error at most 1<br>Time to stop at most 1.5 s<br>Standing still at the end at least 98% | **Passed** | 100%<br>0.61<br>0.55 s<br>100% | `2026-12-14_01-42-25_r2_s6_try2` |
| s4 Walking, shoved | Shoved at 0.8 m/s while walking: still up at least 90% | **Passed** | 100% | `2026-12-14_01-42-25_r2_s6_try2` |
| s7 Fast walking | Top forward speed at least 1 m/s | **Passed** | 1 m/s | `2026-12-13_05-19-45_q2_s3_try1` |
| s6 Household ground | Tallest threshold crossed at least 2 cm<br>Roughest blocks crossed at least 2 cm<br>Tallest step up at least 2 cm<br>Tallest step down at least 2 cm<br>Steepest ramp up at least 10 deg<br>Steepest ramp down at least 10 deg | Not passed (closest run shown) | 2 cm<br>1 cm (miss)<br>2 cm<br>2 cm<br>5 deg (miss)<br>10 deg | `2026-12-12_18-07-12_q1_s6_try1` |

### Best policy so far

`2026-12-14_01-42-25_r2_s6_try2` meets the most stages: s1, s2, s3, s4. Ties go to the run that holds more
individual requirements, then to the newest.

File: `logs\rsl_rl\open_duck_mini_flat\2026-12-14_01-42-25_r2_s6_try2\model_7892.pt`

- Standing: robots still up: 100%
- Standing: drift: 0.02 cm
- Standing: turned: 0.09 deg
- Standing: time with both feet down: 100%
- Standing: busiest servo, share of its torque limit: 25%
- Shoved at 0.8 m/s while standing: settled again: 100%
- Shoved at 1.0 m/s while standing: settled again: 99%
- Starts, stops, turns: robots still up: 100%
- Starts, stops, turns: speed error / allowed error: 0.61
- Time to stop: 0.55 s
- Standing still at the end: 100%
- Top forward speed: 0.54 m/s
- Top sideways speed: 0.25 m/s
- Top turn rate: 1.47 rad/s
- Shoved at 0.8 m/s while walking: still up: 100%
- Hardest shove survived while walking: 1 m/s
- Heaviest load carried while walking: 2 kg
- Tallest threshold crossed: 2 cm
- Roughest blocks crossed: 1 cm
- Tallest step up: 1 cm
- Tallest step down: 3 cm
- Steepest ramp up: 5 deg
- Steepest ramp down: 10 deg

### Every attempt

Accepted = met its own requirement and kept the ones accepted before it. One training run per row.
Shoves are 0.8 m/s. Speed error is the error divided by the allowed error (1 or less passes); a dash means
the run was tested before that measurement existed.

| Run | Chain | Stage | Try | Seed | Verdict | Stages met | Shove standing | Start/stop: up | Speed error | Shove walking | Top speed | Threshold | Step up | Ramp up |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `2026-12-12_12-41-40_stand_v1` | all-seeds | s1 | 1 | 42 | accepted | s1 | 92% | 97% | - | 83% | 0.96 m/s | 1.5 cm | 0 cm | 5 deg |
| `2026-12-12_15-36-52_q1_s2_try1` | seed42 | s2 | 1 | 42 | accepted | s1 s2 s4 | 99% | 77% | - | 98% | 0.97 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-12_16-11-30_q1_s3_try1` | first-queue-42 | s3 | 1 | 42 | miss | s1 s2 s4 | 100% | 100% | - | 97% | 0.93 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-12_16-45-44_q1_s3_try2` | first-queue-42 | s3 | 2 | 42 | miss | s1 s2 s4 | 98% | 100% | - | 97% | 0.98 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-12_17-31-45_q1_s4_try1` | first-queue-42 | s4 | 1 | 42 | accepted | s1 s2 s4 | 100% | 98% | - | 100% | 0.89 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-12_18-07-12_q1_s6_try1` | first-queue-42 | s6 | 1 | 42 | miss | s1 s2 s4 | 100% | 100% | - | 99% | 0.61 m/s | 2 cm | 2 cm | 5 deg |
| `2026-12-12_20-16-52_q1_s6_try2` | first-queue-42 | s6 | 2 | 42 | miss | s1 s2 s4 | 100% | 100% | - | 100% | 0.55 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-12_23-43-20_q1_s7_try2` | first-queue-42 | s7 | 2 | 42 | miss | s1 s2 s4 | 100% | 100% | - | 100% | 0.64 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_04-45-06_q2_s2_try1` | seed7 | s2 | 1 | 7 | accepted | s1 s2 s4 | 100% | 99% | - | 91% | 0.97 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_05-19-45_q2_s3_try1` | first-queue-7 | s3 | 1 | 7 | miss | s1 s2 s4 s7 | 97% | 100% | - | 99% | 1 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_05-54-04_q2_s3_try2` | first-queue-7 | s3 | 2 | 7 | miss | s1 s2 s4 | 98% | 100% | - | 94% | 0.95 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_06-39-21_q2_s4_try1` | first-queue-7 | s4 | 1 | 7 | accepted | s1 s2 s4 | 99% | 100% | - | 100% | 0.89 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_09-39-54_r1_s3_try1` | seed42 | s3 | 1 | 42 | miss | s1 s2 s4 | 97% | 99% | 1.23 | 98% | 0.96 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_10-14-07_r1_s3_try2` | seed42 | s3 | 2 | 42 | miss | s1 s2 s4 | 96% | 96% | 0.76 | 91% | 0.95 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_10-59-04_r1_s4_try1` | seed42-before-carry | s4 | 1 | 42 | accepted | s1 s2 s4 | 100% | 98% | 2.53 | 100% | 0.89 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_11-33-19_r1_s7_try1` | seed42-before-carry | s7 | 1 | 42 | miss | s1 s2 s4 | 100% | 99% | 1.69 | 100% | 0.79 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_12-45-39_r1_s4_try1` | seed42 | s4 | 1 | 42 | accepted | s1 s2 s4 | 100% | 100% | 1.83 | 100% | 0.57 m/s | 2 cm | 1 cm | 0 deg |
| `2026-12-13_13-20-08_r1_s7_try1` | seed42 | s7 | 1 | 42 | miss | s1 s2 s4 | 97% | 100% | 1.23 | 100% | 0.83 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_14-05-09_r1_s7_try2` | seed42 | s7 | 2 | 42 | miss | s1 s2 s4 | 100% | 100% | 1.49 | 100% | 0.99 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_15-11-01_r1_s6_try1` | seed42 | s6 | 1 | 42 | miss | s1 s2 s4 | 99% | 99% | 1.62 | 100% | 0.55 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_17-20-32_r1_s6_try2` | seed42 | s6 | 2 | 42 | miss | s1 s2 s4 | 100% | 100% | 1.03 | 100% | 0.47 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_20-05-38_r2_s3_try1` | seed7 | s3 | 1 | 7 | accepted | s1 s2 s3 s4 | 97% | 100% | 0.95 | 98% | 0.95 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_20-39-00_r2_s4_try1` | seed7 | s4 | 1 | 7 | miss (lost s2 s3) | s1 s4 | 93% | 99% | 3.17 | 100% | 0.68 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_21-11-58_r2_s4_try2` | seed7 | s4 | 2 | 7 | accepted | s1 s2 s3 s4 | 100% | 100% | 0.94 | 100% | 0.8 m/s | 1.5 cm | 1 cm | 5 deg |
| `2026-12-13_21-55-01_r2_s7_try1` | seed7 | s7 | 1 | 7 | miss | s1 s2 s4 | 98% | 96% | 1.08 | 100% | 0.94 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_22-39-59_r2_s7_try2` | seed7 | s7 | 2 | 7 | miss | s1 s2 s4 | 100% | 99% | 1.56 | 100% | 0.97 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-13_23-39-42_r2_s6_try1` | seed7 | s6 | 1 | 7 | miss | s1 s2 s4 | 100% | 100% | 1.05 | 100% | 0.51 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-14_01-42-25_r2_s6_try2` | seed7 | s6 | 2 | 7 | miss | s1 s2 s3 s4 | 100% | 100% | 0.61 | 100% | 0.54 m/s | 2 cm | 1 cm | 5 deg |
| `2026-12-14_04-58-42_scratch_final` | from-scratch | all | 1 | 42 | comparison | s1 s4 | 90% | 47% | 1.05 | 100% | 0.53 m/s | - | - | - |

### Notes

- `2026-12-12_12-41-40_stand_v1`: Trained by hand; every chain starts from it.
- `2026-12-12_16-11-30_q1_s3_try1`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-12_16-45-44_q1_s3_try2`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-12_17-31-45_q1_s4_try1`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-12_18-07-12_q1_s6_try1`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-12_20-16-52_q1_s6_try2`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-12_23-43-20_q1_s7_try2`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-13_05-19-45_q2_s3_try1`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-13_05-54-04_q2_s3_try2`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-13_06-39-21_q2_s4_try1`: First queue, before the turning and speed-tolerance fixes.
- `2026-12-13_10-59-04_r1_s4_try1`: Started from the stage-2 policy because stage 3 was rejected; repeated the first queue's run exactly.
- `2026-12-13_11-33-19_r1_s7_try1`: Started from the stage-2 policy because stage 3 was rejected; repeated the first queue's run exactly.
- `2026-12-14_04-58-42_scratch_final`: One 4,000-iteration run from scratch with the final seed-42 settings. Its ground test timed out.

## Get-up

**Goal:** From any position on the floor, end up standing still.

- Senses: Tilt and rotation rate (IMU), joint angles and speeds, its last action. No speed command and no step clock.
- Outputs: A target angle for each of the 10 leg servos, 50 times a second.
- Each practice attempt: Dropped in a random orientation with random joint angles. Lasts 8 s; falling does not end it.
- Requirements and training stages: the `[getup]` part of `duck.toml`

### Stages

| Stage | Requirement | Status | Measured | Run |
|---|---|---|---|---|
| s5 Get up | Standing 8 s after being dropped at least 90% | **Passed** | 100% | `2026-12-13_08-39-03_getup_v2` |

### Best policy so far

`2026-12-13_08-39-03_getup_v2` meets the most stages: s5. Ties go to the run that holds more
individual requirements, then to the newest.

File: `logs\rsl_rl\open_duck_mini_getup\2026-12-13_08-39-03_getup_v2\model_7400.pt`

- Standing 8 s after being dropped: 100%
- Median time to stand: 0.9 s

### Every attempt

Accepted = met its own requirement and kept the ones accepted before it. One training run per row.
Shoves are 0.8 m/s. Speed error is the error divided by the allowed error (1 or less passes); a dash means
the run was tested before that measurement existed.

| Run | Chain | Stage | Try | Seed | Verdict | Stages met | Standing | Time to stand |
|---|---|---|---|---|---|---|---|---|
| `2026-12-13_00-28-13_getup_try1` | seed42-old-reward | s5 | 1 | 42 | miss | - | 0% | - |
| `2026-12-13_02-33-03_getup_try2` | seed42-old-reward | s5 | 2 | 42 | miss | - | 0% | - |
| `2026-12-13_08-39-03_getup_v2` | seed42 | s5 | 1 | 42 | accepted | s5 | 100% | 0.9 s |

### Notes

- `2026-12-13_00-28-13_getup_try1`: First reward: tall and still but leaning about 20 degrees.
- `2026-12-13_02-33-03_getup_try2`: Same reward, 3,000 more iterations.
- `2026-12-13_08-39-03_getup_v2`: Reward rewritten (level bonus, height peak at standing); 1,400 iterations on top of the old try 2.
