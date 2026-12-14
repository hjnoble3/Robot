# open_duck_lab

Designing a small walking robot in simulation before buying parts.

The starting point is the [Open Duck Mini v2](https://github.com/apirrone/Open_Duck_Mini). A walking policy is
trained for a candidate design with reinforcement learning (Isaac Lab on Isaac Sim's PhysX), the result is
measured with a capability test, the design is changed, and the two are compared.

- **New to this?** Read [LEARNING.md](LEARNING.md): the ideas, the files, the commands, how to read the output,
  what each policy is for, how the learning algorithm works, and the reinforcement learning techniques used.
- **Choosing parts?** Read [PARTS.md](PARTS.md): kinds of servos, batteries, computers and sensors, and what
  the datasheet numbers mean.
- **What each policy must do** is in `policies/`: its goal, training stages and pass marks.
- **Results** are in [RESULTS.md](RESULTS.md), built automatically from the saved tests.
- **Every tunable number** is in [duck_params.toml](duck_params.toml).
- **Every command** goes through `.\duck.ps1` (run it with no arguments for the list).

## Where things stand

The project is on the stock Open Duck Mini v2: stock body, stock servo on every joint. Earlier body and servo
experiments are archived in `experiments/` (results further down). Skills are trained one at a time, in the order
below, and each has a test with a pass mark before the next one starts.

| Stage | Skill | State |
|---|---|---|
| 1 | Standing still | Passed |
| 2 | Standing, bumped (a recovery step is allowed) | Passed on both seeds |
| 3 | Slow walking, with starts, stops and turns | Passed on one seed of two |
| 4 | Walking, bumped | Passed on both seeds |
| 5 | Getting up, and falling safely | Getting up passes (one seed, separate policy); falling safely not started |
| 6 | Household ground: thresholds, rug edges, gentle ramps | Not passed in four attempts; needs a ground sensor |
| 7 | Fast walking | 0.97 to 0.99 m/s (2.2 mph) against a mark of 1.0 |
| Later | Head aiming, crouch and sit, following and navigation | Planned (see Skills plan) |

One policy holds stages 1 to 4 together. Requirements are in `policies/`, numbers in [RESULTS.md](RESULTS.md).

Every stage trains with varied grip, weight and shoves, so the result has a chance of transferring to a real robot.

## How the project is laid out

| Where | What |
|---|---|
| `policies/walker.toml`, `policies/getup.toml` | **What each policy must do.** Its goal, what it senses, its training stages in order, the settings each stage changes, and the requirement (pass marks) each stage must meet. |
| `duck_params.toml` | Shared settings: servos, rewards, physics, sensors. A stage only lists what it changes from these. |
| `scripts/curriculum.py` | **Trains a policy** through the stages in its file, tests each result, retries a miss once, and records the outcome. |
| `scripts/*_test.py` | The tests. Each measures one thing and writes a `.json` report into the run folder. |
| `scripts/results.py` | Builds [RESULTS.md](RESULTS.md) from the policy files and those reports. |
| [RESULTS.md](RESULTS.md) | **Made automatically.** The state of every stage against its requirement, the best policy so far, and every attempt. |
| `duck.ps1` | The one command for all of the above. |
| `src/open_duck_lab/` | The robot model and the task definitions (observations, rewards, when an attempt ends). |
| [LEARNING.md](LEARNING.md), [PARTS.md](PARTS.md) | Guides, written by hand. |
| `experiments/` | Notes on the archived body and servo studies, and the shelved design sheet. |

```
.\duck.ps1 plan                 print the walker's stages and requirements
.\duck.ps1 auto                 train them in order, unattended (hours; safe to stop and start again)
.\duck.ps1 auto -Skill getup    the same for the get-up policy
.\duck.ps1 results              rebuild RESULTS.md
```

To change a requirement, edit the `[stages.pass]` lines in the policy file and run `.\duck.ps1 results`: every
saved run is scored again. To change how a stage is trained, edit its `[stages.settings]` and run
`.\duck.ps1 auto -Stages <id>` with a new seed.

How a chain of stages works: it starts from the policy named under `[start]` and fine-tunes one stage at a time.
A stage is accepted when its own requirement holds and the requirements accepted before it still hold. A miss is
trained once more with the stage's `retry_settings`. If that misses too, the chain carries on from the last
accepted policy. Each seed in the policy file gets its own chain, to show how much of a result is luck.

## What the training runs have shown

Numbers are in [RESULTS.md](RESULTS.md). The lessons:

| Stage | Outcome | What was learned |
|---|---|---|
| 2 Standing, shoved | Passed on both seeds | Settling after a 0.8 m/s shove went from 92% of robots to 99-100%. |
| 3 Starts, stops, turns | Passed on one seed of two | Nobody falls, but turning on the spot delivered about half the asked rate: the turn reward tolerated 0.4 rad/s of error. A stricter, heavier turn reward fixed it on seed 7. Seed 42 turned well but 4% of robots fell. |
| 4 Walking, shoved | Passed on both seeds | Survives a 0.8 m/s shove mid-stride. Shove training lowers top speed, by 0.1 to 0.4 m/s depending on the run. |
| 5 Get up | Passed (one seed) | The first reward produced a robot that stood tall but leaned 20 degrees: it paid for height and "roughly upright". A bonus for being truly level and a height reward that peaks at standing height fixed it. |
| 6 Household ground | Missed, four attempts | 2 cm thresholds and steps down are fine; rough blocks stop at 1 cm, steps up at 1-2 cm, ramps up at 5 degrees. Longer training did not help and flat top speed fell to about 0.5 m/s. The robot walks blind, so this needs a ground sensor, not more iterations. |
| 7 Fast walking | 0.97 and 0.99 m/s against a mark of 1.0 | The speed reward only paid within 0.1 m/s of the asked speed, so an unreachable speed paid nothing and the policy gave up. Widening it to 0.2 m/s fixed that. About 1.0 m/s (2.2 mph) looks like the stock robot's ceiling. |

Extra measurements on the seed-42 stage-4 policy (one run, not part of the staged tests):

- **Staged training against one run from scratch.** 4,000 iterations from scratch with the same final settings did
  slightly worse: top speed 0.53 against 0.57 m/s, and 90% against 100% settling after a standing shove.
- **Payload at 0.5 m/s:** every load up to 4 kg (8.8 lb) stayed up. That is twice the robot's weight; simulated
  servos do not heat or sag, so do not read it as a real limit.
- **Facing the same way after a shove** (`.\duck.ps1 stand -FaceBack`, a heading hold outside the policy): ends
  within 2 degrees of where it started for shoves up to 1 m/s.
- **Slippery floor** (grip 0.2 to 1.0): stays up at every level. This check has given erratic distances before.

## Stock baseline

`logs/rsl_rl/open_duck_mini_flat/2026-12-12_12-04-31_stock_baseline`: the stock robot trained for speeds up to
0.9 m/s with a 0.45 s step cycle. One run; tests use 1,000 or more robots.

| Test (`duck.ps1 ...`) | Result |
|---|---|
| `capability`: top speed | 0.96 m/s forward (2.1 mph), 0.29 m/s sideways, 0.19 m/s backward, turning 1.6 rad/s |
| `capability`: servo load at speed | Knee at its torque limit 36% of the time, hip at its speed limit 30% |
| Payload, walking at 0.5 m/s | 3 kg (94% stay up); 31% stay up with 4 kg |
| Shove, walking | 0.8 m/s |
| `terrain`: ramps | Down 5°; up it stays upright to 20° but barely climbs past 5° |
| `terrain`: steps | Down 2 cm, up 1 cm |
| `terrain`: threshold, rough blocks | 1.5 cm; ±1 cm |
| `stand`: told to stand for 10 s | Stays up, but marches on the spot: both feet down 41% of the time, 52 foot lift-offs, drifts 9 cm, knee at 74% of its limit |
| `stand`: shoved while standing | Settles after 0.6 m/s |

Stage 1 pass marks (`policies/walker.toml`): 99% stay up, drift under 2 cm in 10 s, both feet down 98% of the
time, busiest servo under 35% of its torque limit (a rule of thumb for what a hobby servo holds without overheating).
### Stage 1: standing still (passed)

`stand_v1` (`logs/rsl_rl/open_duck_mini_flat/2026-12-12_12-41-40_stand_v1`) is the stock baseline fine-tuned for
600 iterations with: the step clock reading zero when told to stand, 25% of robots told to stand (was 10%), and
penalties while standing for a foot off the ground, joint movement and servo torque (`[rewards] stand_*`).

| Told to stand for 10 s | Baseline | `stand_v1` | Pass mark |
|---|---|---|---|
| Stay up | 100% | 100% | 99% |
| Drift | 9.4 cm | 0.0 cm | 2 cm |
| Both feet down | 41% of the time | 100% | 98% |
| Foot lift-offs | 52 | 0 | - |
| Busiest servo (knee) | 74% of limit | 28% | 35% |
| Torque summed over the leg servos | 13.0 N·m | 3.0 N·m | - |
| Knee load with 1 / 2 / 3 kg on board | 78 / 80 / 81% | 36 / 43 / 52% | - |
| Settles after a shove of | 0.6 m/s | 0.8 m/s (92%); 46% at 1.0 m/s | - |

Walking was not hurt: top speed 0.96 m/s, payload 3 kg, turning 1.6 rad/s. The shove survived while walking slowly
read 0.6 m/s against 0.8 m/s for the baseline, a one-step difference on single runs.

Turning while standing: 0.1° in 10 s, with the feet sliding 0.01 cm (pass mark 1°). An earlier figure of about 6°
was a measurement error: the test added up the simulator's angular-velocity readout, which is slightly non-zero
for a body resting on contacts, instead of comparing the heading at the start and end. Open point: with more than
1 kg on board the knee is above the 35% mark, so a loaded robot would want a straighter standing pose or a stronger knee.

**Facing the same way after a shove (heading hold).** The policy has no sense of direction, so after recovery steps
it stays facing wherever it ended up. A small controller outside the policy fixes that: when the robot faces more
than 3° away from its starting direction it is given a turn command until it is within 1° again. No retraining.
Run it with `.\duck.ps1 stand -FaceBack`.

| Shove | Furthest it turned | Ends off by, no hold | Ends off by, with hold |
|---|---|---|---|
| 0.4 m/s | 2.6° | 2.7° | 1.4° |
| 0.6 m/s | 4.7° | 5.6° | 1.6° |
| 0.8 m/s | 8.3° | 10.1° | 1.5° |
| 1.0 m/s | 15.2° | 18.4° | 1.4° |

Every robot that stayed up ended within 3°. The cost is more stepping after a shove (about 10 foot lift-offs against
3). It does not walk back to where it stood: after a 0.8 m/s shove it ends about 14 cm (5.5 in) away. In simulation
the heading is exact; on a real robot it comes from the IMU's gyro, which drifts slowly, so a camera landmark or a
compass would be needed to correct it over minutes. Compasses are unreliable indoors and next to servo motors.

## Design plan

Worked through one topic at a time. Each topic ends with decisions written here.

| # | Topic | Question it answers | Status |
|---|---|---|---|
| 1 | Needs | What is the robot for, and what matters most? | Drafted, to confirm |
| 2 | Parts | Which servos, battery, computer and sensors are available, and what do they weigh? | In discussion |
| 3 | Score | How are the needs turned into one number per design? | Not started |
| 4 | Design dials | Which dimensions may change (leg lengths, hip width, scale, part placement)? | Decided for version 1, see below |
| 5 | Parametric robot | Generating the robot model from those dials instead of a fixed file | Not started |
| 6 | Quick checks | Physics checks that reject bad designs without training | Not started |
| 7 | Evaluating a design | Fine-tune per design, or one policy that handles many bodies | Not started |
| 8 | Search | How the next design to try is chosen | Not started |
| 9 | Confirming the winner | Full training, all skills, margins for real-world losses | Not started |

### Topic 1 - Needs

**Purpose.** A learning platform and companion robot that follows its owner and takes pictures.
Look: an expressive two-legged droid in the style of the Open Duck Mini (head on a neck, bird-like legs), with room in
the body for battery and computer.

**Two versions.** A cheap first build at about 40 cm tall, then a more capable, more expensive one.

| Need | Version 1 (cheap, about 40 cm) | Version 2 (later) |
|---|---|---|
| Follow a person | At a slow stroll, about 1 mph (0.45 m/s) | Keep up with the owner's normal walk, 3-4 mph (1.3-1.8 m/s). Jogging is a stretch goal. |
| Ground | Hard floors, carpet, door thresholds (1-2 cm), gentle outdoor ground | Stairs, rougher outdoor ground |
| Carry | Head camera, on-board computer, battery, some spare payload | Same, with longer runtime |
| Skills | Walk, turn, crouch, aim head, get up | Run, climb steps, jump |

**Known tensions** (to be put into numbers by the capability test):

- *Keeping up with a normal walk (the main version 2 goal).* 3-4 mph is 1.3-1.8 m/s; a relaxed jog is about 2.5 m/s. The stock duck walks at about 0.3 m/s, and its leg
  length and servo speed cap it near 0.5 m/s. A 15 cm (6 in) leg cannot walk faster than about 0.85 m/s (1.9 mph) with any actuator; beyond that
  it must run. So version 2 needs longer legs, fast brushless actuators, or both. The first question for the design
  search: what leg length and actuator speed reach 1.3-1.8 m/s, and what does that robot weigh and cost?
- *Stairs.* A household stair rises 17-19 cm; the stock leg is about 15 cm long. Not reachable at 40 cm.
- *Long runtime, computer and payload* all add weight, and the stock knees are already near their limit.
  Payload capacity is therefore the first thing to design for in version 1.

**What version 1 is scored on, in order:** carries its payload with servo margin; stable and hard to knock
over; walking speed; crossing thresholds and gentle rough ground; low cost.

### Topic 2 - Parts

Background: [PARTS.md](PARTS.md).

**Proposed brain layout for version 1** (to confirm): the walking policy runs on a small on-board board
(Raspberry Pi Zero 2 W class); camera vision and following run on the laptop over WiFi, which sends speed and
head commands. No heavy on-board computer. Limits: works only within WiFi range; the robot must stop and stand
if the link drops.

_Servo, battery and frame choices go here._

### Topic 4 - Design dials (version 1)

- **May change:** upper leg length, lower leg length, hip width, foot length and width, knee servo spec.
- **Stays fixed:** joint layout (5 servos per leg, 4 in the neck and head, 2 antennas), body and head.
- **Look:** somewhere between the Open Duck Mini and a BDX-style droid, so proportions are free but the layout is not.
- **Knee direction:** not a dial for now. It does not change how high the foot lifts; it changes what bumps the step edge. To be tested once, when step training exists (stage 4b).
- **Servo placement (servos moved up to the hip):** left for version 2.
- **How designs are judged:** must reach about 1.5 to 2 mph (0.7 to 0.9 m/s), then the design with the most servo margin under payload and the best stability wins.
- **Method:** a script edits the existing robot description (stretches segments, moves joints, recomputes weights) and re-converts it. The unchanged output must first reproduce the baseline numbers.
- **First comparison:** leg length x1.0, x1.25 and x1.5 with the stronger knee; then hip width and foot size on the best of those.

## Skills plan

The order of the first stages is now the one in "Where things stand". The detail below still applies to the later skills.

One skill at a time, each starting from the previous good state, then combined.

| Stage | Skill | Good state before moving on |
|---|---|---|
| 0 | Skill-ready walker: inputs for head targets and body height added, commands at zero | Matches today's walking scores |
| 1 | Head aiming | Head within a few degrees of target; walking unchanged |
| 2 | Crouch | Holds commanded height; still walks and takes shoves |
| 3 | Faster walking | Top speed found; servo load recorded |
| 4 | Surfaces and rough ground, by feel: standing and walking on slopes, carpet-like soft ground, slippery floors, bumps and thresholds | Limits measured for each: steepest slope it can stand and walk on, softest and most slippery floor, tallest bump |
| 4b | Elevation traversal, by sight: ramps, thresholds, curbs and steps, using a height map of the ground ahead | Climbs steps the blind walker in stage 4 cannot; places feet on treads, not edges |
| 5 | Get-up and sit-down (separate policy) | Stands from random lying poses |
| 6 | Jump (separate policy, experimental) | Leaves the ground and lands standing |
| 7 | Combine | Switch between walker, get-up and jump; optionally one distilled policy |

### Behaviours on top of the walker

These are trained as a second, "navigator" policy. It does not move joints. A few times a second it reads where
the target and obstacles are and outputs the commands the walker already understands: forward speed, sideways
speed, turn rate, head direction. The walker stays frozen underneath. On the real robot the navigator runs on
the laptop over WiFi, so it is trained with delayed and occasionally dropped commands.

| Stage | Behaviour | How it is trained | Good state |
|---|---|---|---|
| 8 | Go to a point | Random goal positions; reward for progress and for arriving | Reaches goals within a set time, without falling |
| 9 | Avoid obstacles | Boxes and walls in the way; the navigator sees distances to nearby things | Reaches goals without collisions |
| 10 | Follow a person | The goal moves like a walking person and must be kept at a set distance | Stays within range of a moving target |
| 11 | Decide where to look | The navigator only sees inside the head's field of view, so it must turn the head to find the target, check corners and look down at steps | Does as well with a narrow view as stage 9 did with a full view |
| 12 | Take pictures | Mostly a rule, not training: shoot when the target is centred and the head is steady. Keeping the target centred is trained in stages 10-11. | Target in frame in a set share of shots |

| 13 | Semantic navigation | Not reinforcement learning. A map of the home is built as the robot explores, and a ready-made vision-language model labels places and objects in it (kitchen, couch, charger). A request such as "go to the kitchen" or "find my keys" is turned into a goal point for stage 8. | Reaches named places and objects in a simulated home |

Needs stages 1 (head aiming) and 4 (rough ground) first.

**Elevation traversal changes two earlier decisions:**

- *Inputs.* A policy that looks at the ground needs a height-map input from the start, because a policy's inputs
  cannot be changed later. Stage 0 therefore includes it (all zeros on flat ground), or stage 4b is trained as a
  teacher with perfect height data and distilled into the final policy.
- *Parts.* The real robot needs a sensor that measures the ground ahead, read on the robot, not over WiFi, because
  foot placement cannot wait for a delayed packet. **Decision: keep it light and cheap.** A multi-zone
  time-of-flight sensor (VL53L5CX class: an 8x8 grid of distances, a few grams, roughly 10-25 USD) aimed down and
  forward gives a coarse height map that a Raspberry Pi Zero can read directly. A depth camera would give far more
  detail but costs and weighs much more and needs a bigger computer. The simulated sensor is built to match the
  cheap one: 64 distances, noisy, about 15 readings per second.

*Size limit (agreed).* With 15 cm (6 in) legs the targets are ramps, door thresholds and steps of a few
centimetres (1-2 in). A household stair (17-19 cm, about 7 in) is taller than the leg and stays a version 2 goal.

### Surface tests to add to the capability test

| Test | How it is simulated | Reported as |
|---|---|---|
| Stand on a slope | Ground tilted in steps, facing uphill, downhill and sideways | Steepest angle held for 10 s |
| Walk on a slope | Same, walking at 0.1 m/s | Steepest angle walked |
| Slippery floor | Ground friction lowered in steps | Lowest friction walked without falling |
| Carpet | Soft, springy, high-friction contact (an approximation: real carpet also snags feet) | Softest setting walked |
| Bump / threshold | A ridge of increasing height across the path | Tallest ridge crossed |

Today's walker was trained on a hard flat floor with friction 0.6-1.0, so these first measure how far it already
copes, then stage 4 trains on what it fails.

Two parts are not trained here:

- **Recognising a person in camera images.** A ready-made vision model on the laptop does that and reports
  "person at this direction and distance". In simulation the navigator is given that answer directly.
- **Turning camera pixels into obstacle distances.** Training on rendered camera images is possible but limits
  simulation to a few hundred robots on this GPU. Training on distances (as a depth or range sensor would give)
  keeps thousands. Which real sensor supplies those distances is a parts decision (topic 2).

## Archived experiments: results

The runs from these studies are in `logs/rsl_rl/archive/`. Their scripts were removed from the repository on 2026-12-14 because they do not apply to the stock robot; they are in the git history before that date.

Each row is one trained policy, scored by `scripts/capability_test.py` on 1,024 robots. Single runs: differences
of a few percent are within run-to-run luck.

| Policy | Forward (m/s) | Sideways (m/s) | Turn (rad/s) | Shove survived (m/s) | Payload (kg) |
|---|---|---|---|---|---|
| IMU only, 0.2 m/s shoves | 0.34 | 0.16 | 1.73 | 0.2 | 1.5 |
| Foot switches, 0.2 m/s shoves | 0.27 | 0.17 | 1.80 | 0.2 | 2.0 |
| Foot load cells, 0.2 m/s shoves | 0.28 | 0.24 | 1.69 | 0.2 | 2.0 |
| IMU only, 0.5 m/s shoves | 0.35 | 0.31 | 1.31 | 0.5 | 3.0+ |
| Foot switches, 0.5 m/s shoves | 0.32 | 0.25 | 1.67 | 0.5 | 1.5 |

| Foot switches, 0.5 m/s shoves, +600 iterations (knee study, stock knee) | 0.35 | 0.28 | 1.68 | 0.6 | 1.5 |
| Same, strong knee (5.0 N·m, 8.0 rad/s) | 0.28 | 0.23 | 1.78 | 0.6 | 3.0+ |

Finding: with stock servos the knee is at its torque limit about 30% of the time while walking unloaded.

Knee study finding: the stronger knee doubles the payload (1.5 kg to 3.0 kg or more, the heaviest tested) and cuts time at the knee torque limit from 26% to 12%. It did not make the robot faster: top forward speed was 0.28 m/s against 0.35 m/s, in a single run each, so that gap may be run-to-run noise. Shove resistance was the same (0.6 m/s).

### Speed study (done)

Question: how fast can a robot of this size walk, and is the limit the training, the step rhythm or the servo?
Goal for a house companion: 1.5-2 mph (0.7-0.9 m/s).

`speed_study.ps1` fine-tuned the foot-switch walker for 600 iterations three ways, commanding forward speeds up to
0.6 m/s (1.3 mph), then tested each up to 1.0 m/s (2.2 mph). One run each, 1,024 robots per test.

| Variant | Servos | Step cycle | Top forward | Payload | Shove | Knee at torque limit |
|---|---|---|---|---|---|---|
| Before (knee study, stock) | Stock (3.23 N·m, 5.24 rad/s) | 0.6 s | 0.35 m/s (0.8 mph) | 1.5 kg | 0.6 m/s | 26% |
| `speed_stock` | Stock | 0.6 s | 0.66 m/s (1.5 mph) | 2.0 kg | 0.6 m/s | 22% |
| `speed_quick_steps` | Stock | 0.45 s | 0.77 m/s (1.7 mph) | 2.0 kg | 0.6 m/s | 10% |
| `speed_fast_servo` | Speed-geared what-if (2.2 N·m, 8.0 rad/s) | 0.45 s | 0.67 m/s (1.5 mph) | 3.0 kg+ | 0.6 m/s | 45% |

Findings:

- Most of the gain came from simply training for speed; the earlier policies were never asked for more than 0.2 m/s.
- Quicker steps on stock servos gave the best result, 1.7 mph, with the knee under less strain. That is inside the house goal with no hardware change.
- The speed-geared servo did not help. Its speed limit is rarely reached (3% of the time) but its knee is at the torque limit 45% of the time: on this robot the legs run out of torque before they run out of speed.
- Above the top speed the robots start to fall rather than level off, so the usable speed is a little below these figures.
- Backward (0.2 m/s) and sideways (0.25 m/s) speeds did not change; they were not trained for speed.

Next: longer legs with the stronger knee (design topic 4), and an even quicker step cycle. Both done below.

### Leg, hip and step-rhythm study (done)

Question: with the stronger knee (5.0 N·m, 8.0 rad/s), do longer legs, wider hips or quicker steps make the small
robot faster or sturdier?

`leg_study.ps1` and `overnight_study.ps1` fine-tuned `speed_quick_steps` for 600 iterations per variant, commanding
forward speeds up to 0.9 m/s (2.0 mph), then tested up to 1.4 m/s. Robot variants come from `make_robot.ps1`.
One run each, 1,024 robots per test. "Top forward" is the fastest speed at which 90% or more stay up.

| Variant | Change | Weight | Top forward | Sideways | Turning | Shove |
|---|---|---|---|---|---|---|
| `legs_100` | Stock legs (control) | 2.06 kg | 0.99 m/s (2.2 mph) | 0.26 m/s | 1.57 rad/s | 0.8 m/s |
| `legs_125` | Both leg segments 25% longer | 2.11 kg | 1.06 m/s (2.4 mph) | 0.30 m/s | 1.84 rad/s | 0.8 m/s |
| `legs_150` | Both leg segments 50% longer | 2.15 kg | 1.06 m/s (2.4 mph) | 0.36 m/s | 1.92 rad/s | 0.8 m/s |
| `femur_125` | Upper leg only 25% longer | 2.10 kg | 1.03 m/s (2.3 mph) | 0.25 m/s | 1.86 rad/s | 0.8 m/s |
| `shin_125` | Lower leg only 25% longer | 2.07 kg | 1.00 m/s (2.2 mph) | 0.27 m/s | 1.72 rad/s | 0.8 m/s |
| `hips_10mm` | Hips 1 cm wider each side | 2.06 kg | 0.99 m/s (2.2 mph) | 0.24 m/s | 1.73 rad/s | 0.8 m/s |
| `hips_20mm` | Hips 2 cm wider each side | 2.06 kg | 0.99 m/s (2.2 mph) | 0.24 m/s | 1.72 rad/s | 0.8 m/s |
| `steps_040` | Stock legs, 0.40 s step cycle | 2.06 kg | 1.00 m/s (2.2 mph) | 0.25 m/s | 1.63 rad/s | 0.8 m/s |
| `steps_035` | Stock legs, 0.35 s step cycle | 2.06 kg | 1.03 m/s (2.3 mph) | 0.28 m/s | 1.66 rad/s | 0.8 m/s |
| `legs_100_long` | `legs_100` + 1,000 iterations | 2.06 kg | 1.03 m/s (2.3 mph) | 0.25 m/s | 1.78 rad/s | 0.6 m/s |
| `legs_125_long` | `legs_125` + 1,000 iterations | 2.11 kg | 1.04 m/s (2.3 mph) | 0.31 m/s | 1.93 rad/s | 0.6 m/s |
| `legs_150_long` | `legs_150` + 1,000 iterations | 2.15 kg | 1.05 m/s (2.4 mph) | 0.23 m/s | 2.11 rad/s | 0.6 m/s |

Findings:

- Every variant reaches about 1.0 m/s (2.2 mph), above the 1.5-2 mph house goal. The step from 0.77 to 1.0 m/s came
  from the stronger knee plus training for higher speeds, not from the body changes.
- Longer legs add little top speed: about 7% for 25% longer, and nothing more at 50%. The spread between variants
  (0.99-1.06 m/s) is close to what repeat runs of one design would give, so only the leg-length trend is worth trusting.
- Longer legs do help sideways speed and turning.
- Wider hips and quicker step cycles changed nothing measurable on flat ground.
- 1,000 more iterations did not raise top speed, and shove recovery dropped from 0.8 to 0.6 m/s. The 600-iteration
  policies are the ones to keep.
- At top speed the ankle and hip-pitch servos are at their torque or speed limit 15-25% of the time. Those two, still
  stock, are now the limit, not the knee.
- The payload figures in these runs' `capability.json` are not valid. That trial commands 0.1 m/s, and the
  speed-trained policies creep below the pass mark at that command without falling, even with 3 kg.

Payload re-test (`payload_retest.ps1`, `capability_walk.json`): the same policies walking at 0.5 m/s (1.1 mph)
with extra mass on the body, and shoved at that speed. "Carries" is the heaviest load with 90% or more staying up.

| Variant | Carries | Stay up at 3 kg | Stay up at 4 kg | Shove |
|---|---|---|---|---|
| `legs_100` | 2 kg | 86% | 16% | 0.8 m/s |
| `legs_125` | 3 kg | 96% | 55% | 0.6 m/s |
| `legs_150` | 3 kg | 100% | 0% | 0.6 m/s |
| `femur_125` | 3 kg | 98% | 7% | 0.8 m/s |
| `shin_125` | 4 kg | 97% | 95% | 0.6 m/s |
| `hips_10mm` | 3 kg | 99% | 88% | 0.8 m/s |
| `hips_20mm` | 4 kg | 99% | 96% | 0.8 m/s |
| `steps_040` | 4 kg | 100% | 97% | 0.6 m/s |
| `steps_035` | 3 kg | 100% | 89% | 0.6 m/s |
| `legs_100_long` | 2 kg | 49% | 20% | 0.6 m/s |
| `legs_125_long` | 3 kg | 99% | 73% | 0.8 m/s |
| `legs_150_long` | 3 kg | 97% | 10% | 0.6 m/s |

- Every variant carries at least 2 kg, about its own weight. Payload is not the tight constraint on flat ground.
- Wider hips give the most payload without losing shove recovery. Stock legs with stock hips carry the least.
- Single runs: a one-step difference in "Carries" or "Shove" between two variants is within run-to-run spread.
### Difficult-ground test (done)

Question: where does the flat-floor walker stop coping, and does the body shape move that point?

`terrain_test.ps1` puts 60 robots on each tile of a strip of fixed-difficulty ground (`scripts/terrain_test.py`),
walks them at 0.3 m/s for 10 s, then repeats with a stop-and-stand. The policies have only ever trained on a flat
hard floor and cannot sense the ground ahead. Figures are the share of robots still up after the walk.

| Ground | Level | `legs_100` | `legs_125` | `legs_150` | `femur_125` | `shin_125` | `hips_20mm` |
|---|---|---|---|---|---|---|---|
| Ramp down | 5° | 98% | 98% | 98% | 93% | 100% | 100% |
| Ramp down | 10° | 83% | 92% | 95% | 85% | 87% | 73% |
| Ramp down | 15° | 5% | 22% | 8% | 8% | 3% | 13% |
| Ramp up | 10° | 97% | 100% | 100% | 97% | 98% | 100% |
| Ramp up | 20° | 97% | 97% | 95% | 92% | 83% | 95% |
| Ramp up | 30° | 57% | 75% | 65% | 82% | 42% | 73% |
| Stairs down | 2 cm | 95% | 100% | 97% | 95% | 88% | 95% |
| Stairs down | 3 cm | 68% | 48% | 73% | 57% | 43% | 53% |
| Stairs down | 4 cm | 17% | 20% | 42% | 15% | 22% | 20% |
| Stairs up | 1 cm | 97% | 98% | 90% | 95% | 93% | 98% |
| Stairs up | 2 cm | 67% | 75% | 92% | 68% | 33% | 55% |
| Stairs up | 3 cm | 0% | 3% | 12% | 3% | 2% | 2% |
| Threshold | 2 cm | 90% | 93% | 98% | 95% | 62% | 93% |
| Threshold | 3 cm | 23% | 17% | 53% | 35% | 8% | 40% |
| Threshold | 4 cm | 5% | 2% | 0% | 5% | 0% | 7% |
| Rough blocks | ±1 cm | 85% | 95% | 98% | 98% | 93% | 92% |
| Rough blocks | ±2 cm | 10% | 38% | 50% | 23% | 20% | 23% |
| Rough blocks | ±3 cm | 0% | 3% | 3% | 5% | 3% | 2% |

Findings:

- Every body fails at about the same place: ramps down steeper than 10°, steps of 3 cm, thresholds of 3 cm,
  rough ground of ±2 cm. The policy, not the body, sets these limits.
- Going uphill the robots stay up but barely climb: about 1.1 m in 10 s on anything steeper than 10°, against
  3.2 m on the flat. Going downhill they speed up and run away before falling.
- The 50% longer legs are a little better on steps, thresholds and rough blocks. The longer lower leg alone is the
  worst. Wider hips made no clear difference.
- With 60 robots per tile, differences under about 15 points are noise.
- Slippery flat floor (`terrain_grip_*.json`): nobody fell down to a grip of 0.2, but the distance walked jumps
  around between grip levels with no pattern. Those figures need checking before they are used.
- Not tested: soft ground (carpet). Real household stairs (about 18 cm) are as tall as this robot's hips.
## Setup

Requires Isaac Lab 3.0 checked out next to this folder (`..\IsaacLab`), `uv`, and an NVIDIA GPU.
`pyproject.toml` points at the Isaac Lab checkout with relative paths; update `[tool.uv.sources]` if it moves.

```powershell
cd C:\isaacsim-projects\open_duck_lab
.\duck.ps1 test      # 5 iterations, checks everything runs
.\duck.ps1 train     # full training run
.\duck.ps1 play      # watch the newest policy
```

Training logs and checkpoints are written to `logs\` and are not stored in git.

## Credits

Robot model: Open Duck Mini v2 by Antoine Pirrone (Apache-2.0). Servo parameters from Open Duck Playground.
Project layout generated from the Isaac Lab external-project template.
