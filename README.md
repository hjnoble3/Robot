# open_duck_lab

Designing a small walking robot in simulation before buying parts.

The starting point is the [Open Duck Mini v2](https://github.com/apirrone/Open_Duck_Mini). A walking policy is
trained for a candidate design with reinforcement learning (Isaac Lab on Isaac Sim's PhysX), the result is
measured with a capability test, the design is changed, and the two are compared.

This repository is also a place to learn reinforcement learning (RL) by doing it: every idea in the guide below
can be tried by changing one line of one file and watching what the robot does.

| If you want to | Go to |
|---|---|
| Understand how the repository works | [How the project is laid out](#how-the-project-is-laid-out) |
| Learn RL from the beginning | [Learning guide](#learning-guide-teaching-the-open-duck-mini-to-walk), sections 1 to 15 |
| See the whole field and where this project sits | [16. The map of reinforcement learning](#16-the-map-of-reinforcement-learning) |
| Know the ways a skill can be taught | [17. Training strategies](#17-training-strategies-ways-to-teach-a-skill) |
| Learn by breaking things | [18. Experiments to run here](#18-experiments-to-run-here-one-idea-at-a-time) |
| Know what to read next | [19. A study path](#19-a-study-path) |
| See what the robot can do so far | [Where things stand](#where-things-stand) and [RESULTS.md](logs/RESULTS.md) |
| Choose parts for a real robot | [Parts guide](#parts-guide-what-a-small-walking-robot-is-made-of) |

Two things to remember: **everything you edit is in [duck.toml](duck.toml)**, and **every command goes through
`.\duck.ps1`** (run it with no arguments for the list).

## Contents

**Start here**

- [How the project is laid out](#how-the-project-is-laid-out)

**Part 1: Learning reinforcement learning**

- [Learning guide](#learning-guide-teaching-the-open-duck-mini-to-walk)
  - 1 to 10: the idea, the words, the files, the commands, rewards, sensors, reading the output
  - 11 to 15: the policies, how PPO works, techniques used and not used, reading a result
  - 16 to 19: the map of the field, training strategies, experiments to run, a study path

**Part 2: What the training has shown**

- [Where things stand](#where-things-stand)
- [What the training runs have shown](#what-the-training-runs-have-shown)
- [Stock baseline](#stock-baseline)
- [Archived experiments: results](#archived-experiments-results)

**Part 3: The robot**

- [Skills plan](#skills-plan)
- [Design plan](#design-plan)
- [Parts guide](#parts-guide-what-a-small-walking-robot-is-made-of)

**Reference**

- [Setup](#setup)
- [Credits](#credits)

## How the project is laid out

The repository is organised around reinforcement learning, in three questions:

| Question | Where | What is there |
|---|---|---|
| **What should the policies be able to do?** | `duck.toml` | One file for everything, and the only place you edit. Top to bottom: **shared settings** (every number: reward weights, servo limits, command ranges, shoves, the learning algorithm); then for each policy (`[walker]`, `[getup]`) its goal, its **tests** (how each skill is measured) and its **stages** in training order, each listing the settings it changes and the requirement (pass marks) it must meet. |
| **What is the learning problem?** | `duck_rl/` | `walker_task.py` and `getup_task.py`: what the policy senses, what it outputs, what it is rewarded for, when an attempt ends. `rewards.py` and `observations.py`: the formulas written for this project. `ppo.py`: the learning algorithm's settings. `robot.py` and `model/`: the robot itself, rarely touched. |
| **How is it trained and measured?** | `duck_rl/train.py` | Trains a policy through its stages, tests each result, retries a miss once, and records the outcome. |
| | `duck_rl/tests/` | The tests. Each measures one thing and writes a `.json` report into the run folder. |
| | `duck_rl/results.py` | Builds [RESULTS.md](logs/RESULTS.md) from `duck.toml` and those reports. |
| **What happened?** | [RESULTS.md](logs/RESULTS.md) | Made automatically: every stage against its requirement, the best policy so far, every attempt. |

Everything is run through one command, `duck.ps1`, with the policy's name first:

```
.\duck.ps1                    list the policies and the commands
.\duck.ps1 walker             create or update the walker: train what is missing or changed, test, write logs\RESULTS.md
.\duck.ps1 walker plan        print its stages and requirements, and what an update would train now
.\duck.ps1 walker play        watch the best walker so far
.\duck.ps1 getup              the same for the get-up policy
.\duck.ps1 results            rebuild logs\RESULTS.md
```

**Changing what a policy must do.** Edit its part of `duck.toml` and run `.\duck.ps1 <policy>` again:

- *A higher or lower requirement* (the `[stages.pass]` lines): the saved runs are scored again. Training starts
  only if a stage no longer has a run that meets it.
- *A stage trained differently* (its `[stages.settings]` or iterations): that stage is trained again, and so is
  everything built on it.
- *A new skill*: add a `[[stages]]` block at the end. It is trained on top of the last accepted policy, and must
  keep every requirement accepted before it.
- *Nothing changed*: nothing is trained.

A stage that has missed twice is left alone until its settings change or a new seed is added (`-Seed 123`).

**How a chain of stages works.** The first stage is trained from scratch and every later one fine-tunes the
policy accepted before it. A stage is accepted when its own requirement holds and the requirements accepted
before it still hold. A miss is trained once more with the stage's `retry_settings`. If that misses too, the
chain carries on from the last accepted policy. Each seed listed for the policy in `duck.toml` gets its own chain, to show how
much of a result is luck.

# Part 1: Learning reinforcement learning

## Learning guide: teaching the Open Duck Mini to walk

This part explains what the project does, the ideas behind it, what each file and script is for, and how to read
the numbers that scroll past during training. Read it top to bottom once; after that the tables are for lookup.

Sections 1 to 10 cover the project and its files. Sections 11 to 15 cover the policies, how the learning
algorithm works, and the techniques used here. Sections 16 to 19 widen the view: the whole field, the ways a
skill can be taught, experiments to run yourself, and what to read next.

### 1. The idea in one page

We want a small program, called a **policy**, that reads the robot's sensors 50 times a second and decides
where each leg servo should move. Nobody writes that program by hand. Instead:

1. Thousands of copies of the robot are simulated at once on the graphics card.
2. Each copy tries things, at first randomly, and gets a **score** (the reward) for every moment:
   points for moving at the speed it was asked to, for stepping left-right, for staying upright;
   penalties for falling, sliding its feet, or straining the servos.
3. After every short batch of experience the policy is nudged so that actions which led to higher scores
   become more likely.
4. Repeat about 2,000 times. Roughly 200 million simulated steps later, the policy walks.

This is **reinforcement learning (RL)**. The robot is never told *how* to walk, only *what is good*.
That is why the reward design matters so much: the policy finds whatever scores best, including loopholes.
We hit one: a reward for "one foot higher than the other" taught it to stand on one leg forever.
The fix was a **gait clock** (section 5).

The goal for this project is to **design the robot in simulation before buying parts**: train a policy for a
candidate design, measure what it can do, change the design, and compare.

### 2. Words you will see

| Word | Meaning |
|---|---|
| Policy | The trained controller: sensor readings in, servo targets out. A small neural network. |
| Observation | What the policy is given each step (its "sensors"). |
| Action | What the policy outputs: a target angle offset for each of the 10 leg servos. |
| Reward | The score for one step. The sum of many small terms, each with a weight. |
| Episode | One attempt: up to 20 seconds, ending early if the robot falls. |
| Iteration | One round of "collect experience from all robots, then improve the policy". |
| Checkpoint | A saved copy of the policy (`model_1999.pt` = after iteration 1999). |
| PPO | The learning algorithm used here (Proximal Policy Optimization). The standard choice for walking robots. |
| Critic | A second network used only during training. It predicts how well things are going, which steadies learning. It is thrown away afterwards. |
| Privileged critic | Letting the critic see exact values a real robot cannot measure (true speed, foot forces). Safe, because the critic never runs on the robot. |
| Domain randomization | Varying friction, mass and shoves between robots so the policy does not depend on one exact world. |
| Fine-tuning | Starting training from an existing checkpoint instead of from scratch. |
| Sim-to-real | Getting a policy trained in simulation to work on real hardware. |
| PhysX | Isaac Sim's physics engine; the one used here. |
| Isaac Sim | NVIDIA's robot simulator (the 3D application). |
| Isaac Lab | The training framework that runs on top of Isaac Sim. |

### 3. Where things are

Everything lives in `C:\isaacsim-projects\`.

| Folder | What it is |
|---|---|
| `open_duck_lab\` | **This project.** Everything below is inside it. |
| `IsaacLab\` | The Isaac Lab framework. Not edited. |
| `Open_Duck_Mini\` | The original robot design files, downloaded from GitHub. |
| `open_duck_mini_usd\` | The robot converted for viewing in the Isaac Sim application. |
| `C:\isaacsim\` | The Isaac Sim application itself. |

Inside `open_duck_lab\`:

| File or folder | What it does |
|---|---|
| `duck.toml` | **Everything, and the only file you edit**: the shared settings (every tunable number, each with a comment), then each policy's goal, tests, training stages and pass marks. |
| `logs\RESULTS.md` | Made automatically: every stage against its pass marks, and every attempt. |
| `duck.ps1` | The command you run. See section 4. |
| `duck_rl\walker_task.py` | **The walking task**: what the policy senses, its actions, its rewards, the commands it is given, when an attempt ends. The file to read to see an RL problem written down. |
| `duck_rl\getup_task.py` | The get-up task, built on the walking one. |
| `duck_rl\rewards.py` | Reward formulas written for this project (step clock, foot lift, standing, get-up). |
| `duck_rl\observations.py` | Sensor formulas written for this project (foot switch, foot load cell). |
| `duck_rl\ppo.py` | Hands the learning algorithm its settings (the numbers are in `[ppo]` and `[training]` of `duck.toml`). |
| `duck_rl\params.py` | Hands `duck.toml`'s settings to the files above can use the values. |
| `model\` | The robot itself: its 3D model with joints and masses. |
| `duck_rl\robot.py` | Tells the simulator how to use the model: standing pose, servo strength. |
| `duck_rl\train.py` | Trains a policy's stages one after another without supervision and tests each. |
| `duck_rl\results.py` | Builds `logs\RESULTS.md` from `duck.toml` and the saved tests. |
| `duck_rl\policy_file.py` | Reads `duck.toml` and scores test reports against the pass marks. |
| `duck_rl\tests\capability_test.py` | The measuring stick: top speed, shove limit, payload, servo load. |
| `duck_rl\tests\stand_test.py` | Standing still and recovering from shoves. |
| `duck_rl\tests\transition_test.py` | Starts, stops and turns. |
| `duck_rl\tests\terrain_test.py` | Bumps, steps, ramps and slippery floors. |
| `duck_rl\tests\getup_test.py` | Getting up from random positions. |
| `logs\rsl_rl\open_duck_mini_flat\` | One folder per walker training run: checkpoints, the settings used, the test reports. |
| `logs\rsl_rl\open_duck_mini_getup\` | The same for the get-up policy. |
| `logs\console\` | Text output of the training runs and the settings file each used. |
| `logs\train.log` | Progress of an update. |

All the code is in `duck_rl`. The first group of files defines the learning problem; `train.py`, `results.py`,
`policy_file.py` and `tests\` are the programs that train and measure it.

### 4. The commands

Open PowerShell, then `cd C:\isaacsim-projects\open_duck_lab`. The policy's name comes first.

| Command | What it does |
|---|---|
| `.\duck.ps1` | Lists the policies and the commands. |
| `.\duck.ps1 walker` | Creates or updates the walker: trains every stage that is missing or changed, tests each result, rewrites `logs\RESULTS.md`. Hours; safe to stop and start again. |
| `.\duck.ps1 walker plan` | Prints the stages and pass marks, and what an update would train now. Trains nothing. |
| `.\duck.ps1 walker play` | Watch the best walker so far: 4 robots at real-time speed. |
| `.\duck.ps1 walker test` | Runs the tests again on the best walker. |
| `.\duck.ps1 walker check` | 3 iterations with 64 robots, to check nothing is broken. About 2 minutes. |
| `.\duck.ps1 walker graphs` | Reward curves in the browser (TensorBoard). |
| `.\duck.ps1 getup ...` | The same commands for the get-up policy. |
| `.\duck.ps1 results` | Rebuilds `logs\RESULTS.md`. |
| `.\duck.ps1 status` | Graphics card state. |
| `.\duck.ps1 edit` | Opens `duck.toml` in Notepad. |

Options: `-Seed 123` and `-Stage s7,s6` for an update or a plan; `-Run <folder>` to play or test a particular
run; `-Robots 16` for play.

**Rules of thumb**

- Never run `play` or open Isaac Sim while training. They fight over the graphics card and the viewer freezes.
- Keep the laptop plugged in. On battery or a small charger the graphics card is throttled.
- A policy can only be played with the settings it was trained with. Each run folder stores the full list it used
  (`settings.toml`), and `play` and the tests use that automatically.

### 5. What the robot is rewarded for

Weights are in the `[rewards]` section of `duck.toml`. Positive is encouraged, negative is penalized.

| Reward | Why it is there |
|---|---|
| `track_forward_side_speed`, `track_turn_rate` | The main job: move at the commanded speed and turn rate. |
| `gait_contact` | Follow the gait clock: each foot has a scheduled turn to be in the air (0.225 s per step). |
| `foot_lift` | Lift the foot whose turn it is, about 3 cm. Stops shuffling. |
| `feet_slide` | Penalty for a foot that moves while touching the ground. |
| `fall` | Large penalty for falling over. |
| `tilt`, `bounce`, `wobble` | Keep the body level and steady. |
| `torque`, `joint_acceleration`, `action_jitter` | Move smoothly and do not strain the servos. |
| `joint_limits`, `hip_splay` | Stay away from the ends of joint travel and keep the legs under the body. |
| `stand_still_pose`, `stand_feet_down`, `stand_joint_speed`, `stand_torque` | When told to stand: hold the standing pose, keep both feet down, stop moving, and relax the servos. |

**The gait clock.** A timer runs from 0 to 1 every 0.45 seconds. The left foot's turn is the first 40% of the
cycle, the right foot's turn starts half a cycle later. The policy is shown the clock, so it knows whose turn
it is. This removes the one-leg loophole because holding one foot up is wrong half the time. The price is that
the step rhythm is chosen by us (`[gait]` in the params file) instead of discovered by the policy.

### 6. What the robot can sense

Set in `[sensors]`. Changing any of these changes the policy's inputs, so it needs training from scratch.

| Input | Real-world part | Status |
|---|---|---|
| Rotation rate and tilt | IMU (a small motion sensor chip) | Always on |
| Joint angles and speeds | Reported by the servos themselves | Always on |
| The speed command | From the remote or a higher-level program | Always on |
| Its own previous action | Free | Always on |
| Gait clock | Free (a timer) | Always on |
| `foot_contact` | On/off switch under each foot | Optional |
| `foot_load` | Load cell under each foot | Optional |
| `true_body_velocity` | Nothing: a real robot cannot measure this directly | Keep off |

### 7. Reading the training output

Each iteration prints a block. The lines worth watching:

| Line | Good sign |
|---|---|
| `Learning iteration 850/2000` | Progress. `ETA` is the time left. |
| `Steps per second` | Simulation speed. About 47,000 with 4,096 robots on this laptop. |
| `Mean reward` | Rises and then flattens. Compare only between runs with the same reward weights. |
| `Mean episode length` | Rises toward 1,000 (= 20 s at 50 steps per second). Short means falling early. |
| `Episode_Termination/time_out` | Share of robots that lasted the full 20 s. Above 0.9 is good. |
| `Episode_Termination/bad_orientation`, `base_contact` | Share that fell. Should shrink. |
| `Metrics/base_velocity/error_vel_xy` | Speed error in m/s. Below about 0.08 is good here. |
| `Metrics/base_velocity/error_vel_yaw` | Turning error in rad/s. |
| `Episode_Reward/gait_contact` | Near its weight (2.0) means the feet follow the clock. |

Typical shape of a run: the first 100 iterations look terrible (it is falling in new ways), survival climbs
between 100 and 500, and the rest is slow polishing.

### 8. The capability test

Training numbers say how the policy did on the practice it was given. The capability test asks harder
questions, on 1,024 robots, with randomization switched off:

| Test | How it works | A level "passes" when |
|---|---|---|
| Top speed | Command a speed for 12 s; repeat for higher speeds, in each direction | 90% stay up and reach 70% of the command |
| Shove | While walking, kick the body sideways at a given speed | 90% stay up |
| Payload | Add weight to the body and walk | 90% stay up and keep 70% of the walking speed |
| Servo load | Record torque and speed of every leg servo while walking | (reported, no pass mark) |

Servo load has two numbers: the average effort as a share of the servo's limit, and the share of time spent
at the limit. A servo at its limit a third of the time has no reserve for recovering from a stumble, and on a
real robot it would run hot.

What simulation cannot tell you: real servos have gear slop, voltage sag and heat, so real limits are lower.
Use these numbers to **compare designs**, not as guarantees.

### 9. What has been done so far

| Step | What happened | Lesson |
|---|---|---|
| First run | Walked by shuffling, never lifting its feet. | No reward asked for stepping. |
| Foot-lift reward | Stood on one leg and circled. | A reward with a loophole will be exploited. |
| Gait clock | Clean left-right stepping. | Scheduling each foot closes the loophole. |
| Sensor study | IMU only, foot switches, foot load cells: all walk, results within noise of each other on flat ground. | Exact body speed is not needed. Foot sensors are not decisive on flat ground. |
| Stronger shoves (0.5 m/s) | Both sensor sets now survive shoves 2.5 times harder. | Train with the disturbances you want to survive. |
| Finding | Knee servos are at their torque limit about 30% of the time. | The knee is the weak point of the design. |
| Knee study | Stock knee against a 5 N·m, 8 rad/s knee. | Done; results are under "Archived experiments: results". |
| Back to stock, skills in order | Standing, shoves, starts and stops, fast walking, get-up, each with a pass mark. | See sections 11 and 13. |

Each row is one trained policy per variant. Training has some luck in it, so differences of a few percent
between two runs are not meaningful.

### 10. Why starting from an earlier policy is faster

A new run from scratch spends most of its time rediscovering how to stand and step. If the new experiment
keeps the same sensors, it can start from a finished policy and only needs to adapt: about 600 iterations
(25 minutes) instead of 2,000 (over an hour).

When it works: changing servo strength, reward weights, shove strength, speed range, mass, terrain.

When it does not: changing `[sensors]`, the gait clock inputs, or the network size. Those change the shape of
the policy's inputs, so the old policy cannot be loaded.

Two cautions. A fine-tuned policy keeps old habits, so it may not fully exploit a big design change.
And comparisons are only fair if both sides got the same treatment, which is why the knee study fine-tunes
the stock knee for the same number of iterations as the strong one.

### 11. The policies in this project and what each is for

A policy is trained for one job. Its job is fixed by four things: what it senses, what it outputs, what it is
rewarded for, and how each practice attempt starts and ends. Change any of the four and you have a different
policy.

| | Walker | Get-up | Navigator (planned) |
|---|---|---|---|
| Goal in one line | Move the body at the speed and turn rate it is told, or stand still, without falling | From any position on the floor, end up standing still | Decide where to go and where to look |
| Senses | Tilt and rotation rate (IMU), joint angles and speeds, its last action, the speed command, the step clock, foot switches | Tilt and rotation rate, joint angles and speeds, its last action | Where the target and obstacles are, inside the head's field of view |
| Outputs | A target angle for each leg servo, 50 times a second | The same | A speed and turn command for the walker, and a head direction, a few times a second |
| Each attempt starts | Standing, then given a random command | Dropped in a random orientation with random joint angles | Standing, with a random goal |
| Each attempt ends | After 20 s, or early on a fall | After 8 s (falling does not end it; it is already down) | On arrival, collision or time-out |
| Task name | `OpenDuckLab-Velocity-Flat-Open-Duck-Mini` | `OpenDuckLab-Getup-Open-Duck-Mini` | Not written yet |
| Status | Stages 1 to 4 passed by one policy; top speed about 1.0 m/s (2.2 mph) | Passes: 100% standing after 8 s (one seed) | Planned |

Why separate policies: walking and getting up pull in opposite directions. The walker is punished heavily for
falling and its attempts end when it falls, so it never practises being on the floor. The get-up policy spends
all its time on the floor. One policy for both is possible but much harder to train and to debug. On the robot,
a simple rule picks which one runs: if the body is tilted past a limit, hand over to get-up; once standing
still, hand back to the walker.

#### The walker's stages

The walker is one policy that is improved in stages. Each stage changes the practice (commands, shoves, ground)
and has a test with a pass mark. The exact settings and marks are under `[walker]` in `duck.toml`; this table is a summary. A later stage must also keep the earlier marks, otherwise it is rejected.

| Stage | What the practice adds | What the test checks |
|---|---|---|
| 1 Standing still | A share of robots are told "zero speed" | Feet stay down, no drifting or turning, little servo effort |
| 2 Standing, bumped | Shoves while standing | After a 0.8 m/s shove it takes a step if needed and settles back to still |
| 3 Starts, stops, turns | Commands change every 2 to 6 s; stricter turning reward | Reaches the new speed, turns at the rate asked, stands still at the end, 99% stay up |
| 4 Walking, bumped | Harder and more frequent shoves while walking | Stays up after a 0.8 m/s shove mid-stride |
| 6 Household ground | Thresholds, rug edges, gentle ramps | Crosses bumps and ramps of set sizes |
| 7 Fast walking | A wider range of speed commands | Top speed of 1.0 m/s (2.2 mph) with 90% staying up |

Stage 5 is the get-up policy. Stage 6 has missed on every attempt so far: the walker cannot see the ground, so
it can only react after a foot hits something.

### 12. How the learning works (PPO, step by step)

The algorithm is PPO (Proximal Policy Optimization). The settings are in the `[ppo]` and `[training]`
sections of `duck.toml`. One iteration does this:

1. **Collect.** Every robot acts for 24 control steps (about half a second). With 4,096 robots that is 98,304
   steps of experience. The policy does not output one exact action. It outputs a preferred action plus some
   random variation, and that variation is how it tries new things.
2. **Score.** Each step gets its reward. A step is also credited with part of the rewards that followed it,
   because a good action often pays off later (a well-placed foot prevents a fall a second afterwards).
3. **Judge against expectation.** A second network, the **critic**, predicts how much total reward to expect
   from each situation. The useful signal is the difference: did this action turn out better or worse than
   expected? That difference is called the **advantage**.
4. **Update.** Actions with a positive advantage are made more likely, negative ones less likely. The same
   batch is reused 5 times, split into 4 parts each time.
5. **Do not move too far.** The update is limited so the new policy stays close to the old one. A big jump
   based on half a second of data can destroy a working gait. This limit is the "proximal" in the name.
6. Throw the batch away and collect a fresh one with the updated policy.

The settings, and what each one does:

| Setting | Value here | What it controls | If too low | If too high |
|---|---|---|---|---|
| `num_robots` | 4,096 | Experience per iteration | Noisy, unreliable updates | Slower iterations, more memory |
| `steps_per_iteration` | 24 | How long robots act before each update | Too little data per update | Policy updates rarely |
| Discount (`gamma`) | 0.99 | How far ahead rewards count. 0.99 at 50 steps a second is roughly 2 seconds | Short-sighted: will not accept a small cost now for a later gain | Slow to learn; blames actions for things long after |
| `lam` | 0.95 | How much the advantage trusts real outcomes against the critic's guess | Relies on a critic that may be wrong | Noisy |
| Clip (`clip_param`) | 0.2 | The limit in step 5 | Learns slowly | Gaits can collapse mid-training |
| `learning_rate` | 0.001, adaptive | Size of each update. It is raised or lowered automatically to keep the policy change near a target (`desired_kl` 0.01) | Slow | Unstable |
| `entropy` | 0.008 | A small bonus for keeping the actions varied | Settles early on a poor habit (for example, standing still) | Stays jittery |
| `hidden_layers` | 256, 128, 128 | Size of the network | Cannot represent the skill | Slower, no gain |

PPO is called **on-policy**: it only learns from experience collected by the current policy. That wastes data,
but simulation makes data cheap, and PPO is stable and simple. That is why nearly all walking robots trained in
simulation use it.

### 13. Techniques used in this project

Each of these is a standard method. The table says what it is, where it appears here, and what it cost or
taught us.

| Technique | What it is | Where it is used here | What we learned |
|---|---|---|---|
| Reward shaping | Building the reward from many small terms that guide the policy toward the behaviour | `[rewards]` in `duck.toml` | The policy maximises the reward exactly as written. A foot-height reward produced one-legged standing; a "be tall and upright" reward produced a robot leaning at 20 degrees on straight legs. |
| Tolerance on tracking rewards | A tracking reward pays in full when the error is near zero and fades to nothing outside a tolerance | `track_forward_side_tolerance`, `track_turn_tolerance` | With a narrow tolerance, a speed the robot cannot reach pays nothing whether it tries or not, so it learned to give up. Widening it from 0.1 to 0.2 m/s fixed fast walking. |
| Command conditioning | The command is an input, so one policy covers a range of speeds and directions | `[commands]` | The policy is only good inside the range it practised. |
| Phase clock | A timer input that schedules each foot's turn | `[gait]` | Closes the one-leg loophole. The price is that we choose the step rhythm. |
| Early termination | End the attempt at a fall | `[termination]` | Stops the policy wasting practice on hopeless states. It also means the walker never learns to recover from the floor. |
| Domain randomization | Vary grip, mass and shoves between robots | `[disturbances]` | Policies survive what they practised. Shove training also lowered top speed, by 0.1 to 0.4 m/s depending on the run. |
| Privileged critic | The critic sees exact values the robot cannot measure. Also called asymmetric actor-critic | `privileged_critic = true` | Steadier training at no cost on the robot, because the critic is discarded. |
| Observation noise | Add noise to simulated sensors | Sensor terms in the task files | Prepares for real, imperfect sensors. |
| Curriculum | Practise easy versions first, harder ones later | The stage order; terrain difficulty levels in stage 6 | Skills trained in order are kept more reliably than all at once. |
| Fine-tuning | Start from a saved policy | Every stage after the first, in `duck.toml` | About 25 minutes a stage instead of over an hour. A fine-tuned policy keeps old habits. |
| Pass marks and regression tests | Every stage has a test, and a new policy must still pass the old tests | `duck.toml`, `duck_rl\train.py`, the `duck_rl\tests\*_test.py` files | Several stages improved their own skill while breaking an earlier one. Without the old tests this would have gone unnoticed. |
| Repeat seeds | Train the same thing again with a different random seed | The `seeds` line of each policy: chains `seed42` and `seed7` | One seed missed stage 3 twice; the other passed first try. A single run does not tell you whether a change helped. |
| Diagnostics before retraining | Measure why a test failed before changing anything | `getup_test.py` reports tall, level, feet down and still separately | Get-up scored 0% standing. The breakdown showed 100% tall and still but 0% level, which pointed straight at the reward. |

One more fact worth knowing: starting from the same policy with the same seed and settings gives exactly the
same result. A repeat only tells you something new if the seed or a setting is different.

### 14. Techniques not used yet, and when they would help

| Technique | What it is | When we would use it |
|---|---|---|
| Teacher-student distillation | Train a "teacher" that sees everything (exact ground heights, forces), then train a "student" with only real sensors to copy it | Stage 6. A teacher that sees the ground learns to step over things; the student learns to do it from a cheap distance sensor. |
| History or memory inputs | Give the policy its last several readings, or a network with memory, so it can infer what it cannot measure (grip, payload, slope) | Slippery floors, carrying loads, and moving to the real robot |
| Imitation of reference motion | Reward the policy for resembling a recorded or animated motion | A more natural, character-like walk. The original Open Duck project trains this way. |
| Hierarchical control | A slow policy gives commands to a fast one | The navigator on top of the walker |
| Off-policy methods (SAC, TD3) | Reuse old experience many times | When data is expensive, such as learning on the real robot. In simulation PPO is simpler. |
| Model-based methods | Learn a model of how the world responds and plan inside it | Same case: scarce real-world data |
| Population-based training | Run many trainings with different settings, copy the best ones and vary them | Automatic tuning of reward weights. Needs many times the computer time. |
| Automated reward design | A language model writes and revises reward code from the results | An option when hand-tuning rewards stalls |
| System identification | Measure the real servos and robot, and set the simulation to match | Before building. The servo values here already come from the Open Duck project's measurements. |

### 15. How to read a result and decide what to do next

1. Start with the test, not the training reward. Reward tells you the policy got better at what you paid for.
   The test tells you whether that is what you wanted.
2. If a test fails, find which part failed. "Fell over", "stood but leaning" and "walked but too slowly" have
   different causes.
3. Check whether the robot could do it at all. A servo at its limit most of the time is a hardware limit, and
   no reward change will fix it.
4. If it could, ask what the policy was paid for instead. Most failures here were the policy doing exactly what
   the reward said.
5. Change one thing, retrain from the last good policy, and run every earlier test again.
6. Before believing a small difference, repeat with another seed.

Where results are kept: `logs\RESULTS.md` (every stage and every attempt), each run folder under `logs\rsl_rl\`
(`capability.json`, `stand.json`, `transition.json`, `terrain.json` and the settings used), and the
"Where things stand" table at the top of this file.

### 16. The map of reinforcement learning

Sections 1 to 15 describe one corner of the field: PPO training a walking policy in simulation. This section
shows where that corner sits, so the names you meet in papers and videos have a place to go.

#### The problem every method solves

An **agent** (here: the policy) sees an **observation**, picks an **action**, and the **environment** (the
simulated robot and floor) answers with a new observation and a **reward**. The agent's aim is the largest
total reward over time, not the largest reward right now. Everything else is detail about how to get there.

The ideas to learn, in the order they build on each other:

| Idea | Plain meaning | Where you can see it in this project |
|---|---|---|
| Return | The total reward from now to the end of the attempt | "Mean reward" in the training output |
| Discount | Later rewards count a little less than sooner ones, so the sum stays finite and the agent prefers results soon | `discount` in `[ppo]` |
| Value | The return to expect from a situation, if the current policy keeps acting | What the critic network predicts |
| Advantage | How much better an action turned out than the value predicted | Step 3 of section 12; it is the signal PPO learns from |
| Bootstrapping | Estimating a value from the next value estimate, not from waiting for the attempt to end | `lam` in `[ppo]` mixes this with real outcomes |
| Credit assignment | Working out which earlier action deserves the credit for a later reward | Why a fall is blamed on the misplaced foot a second before |
| Exploration against exploitation | Trying new actions to find better ones, against repeating what already scores well | `entropy` and `start_noise` |
| Sample efficiency | How much experience a method needs | PPO needs a lot; here experience is cheap |
| Generalization | Doing well in situations not practised | Shoves, payloads and floors the policy never saw in training |

#### Three questions that sort the algorithms

1. **What does it learn?** A table or network of values (which action is worth most), a policy directly, both
   at once (an **actor** that acts and a **critic** that judges: "actor-critic"), or a model of the world to
   plan inside.
2. **Whose experience can it learn from?** **On-policy** methods only use experience collected by the current
   policy, then throw it away. **Off-policy** methods keep old experience in a store (a "replay buffer") and
   reuse it many times.
3. **Does it learn how the world works?** **Model-free** methods learn only what to do. **Model-based**
   methods also learn to predict what happens next, and practise or plan inside that prediction.

#### The main families

| Family | Examples | How it works in one line | Best when | Relevance here |
|---|---|---|---|---|
| Value-based | Q-learning, DQN | Learn the worth of each action in each situation; act by picking the best | Few, separate actions (game buttons) | Poor fit: the walker outputs 10 continuous servo targets |
| Policy gradient | REINFORCE | Make actions that led to high return more likely | Simple to state; too noisy alone | The ancestor of PPO |
| On-policy actor-critic | A2C, TRPO, **PPO** | Policy gradient, with a critic to cut the noise and a limit on each update | Simulation, where experience is cheap and stability matters | **What this project uses** |
| Off-policy actor-critic | DDPG, TD3, SAC | Actor-critic that reuses stored experience many times | Experience is expensive: a real robot | An option for fine-tuning on hardware later |
| Model-based | Dreamer, MBPO, TD-MPC | Learn to predict the world, then practise or plan inside the prediction | Very little real experience available | Same case; more moving parts to get right |
| Imitation | Behaviour cloning, DAgger, GAIL, AMP | Learn from demonstrations, alone or mixed with reward | A good example motion exists | The original Open Duck project imitates reference walking motions |
| Offline RL | CQL, IQL | Learn only from a fixed log of past experience, with no new practice | Practising is unsafe or impossible | Not needed while simulation is available |
| Evolution strategies | CMA-ES, OpenAI-ES | Try many slightly different policies, keep what scores best; no gradients | Small policies, or scores with no usable gradient | A natural fit for searching body dimensions (leg length, hip width) |

#### Why PPO for walking robots

On a graphics card, 4,096 robots produce about 100,000 steps of experience for every update, in seconds. When experience
is that cheap, the wasteful-but-steady method wins: the limit is how fast you can turn experience into stable
updates, not how much experience you have. Off-policy and model-based methods save experience at the price of
more settings and more ways to go wrong. That trade reverses on a real robot, where every minute of practice
wears out servos.

### 17. Training strategies: ways to teach a skill

An algorithm is only part of training. Most of the work, here and in published walking robots, is in **how the
practice is set up**. The strategies below are grouped by the problem each one solves. "Here" says whether this
project uses it.

#### Problem A: the policy never discovers the behaviour

Random trying will not stumble on a walk, a get-up or a jump by luck. These make the behaviour findable.

| Strategy | What it is | Here |
|---|---|---|
| Reward shaping | Extra reward terms that pay for partial progress (upright, feet alternating), so there is a slope to climb | Yes: `[rewards]` |
| Sparse reward | The opposite: pay only for the finished goal. Honest, but usually too hard to find without help | No |
| Manual curriculum | Easier versions first, harder ones later, in an order you choose | Yes: the stages |
| Automatic curriculum | The training raises the difficulty by itself: a robot that crosses its terrain is moved to a harder one, one that fails is moved back. The same is done with speed commands | Partly: terrain levels in stage 6 |
| Start-state design | Begin attempts in useful places, not always the same one. A get-up policy that always starts standing never practises getting up | Yes: the get-up task drops robots in random positions |
| Reference motion | Reward resembling a recorded or animated motion (DeepMimic), or resembling its style without copying it step by step (AMP) | No. The original Open Duck does |
| Entropy bonus and action noise | Keep the actions varied so new things keep being tried | Yes: `entropy`, `start_noise` |
| Curiosity (intrinsic reward) | A bonus for reaching situations the agent has not seen before | No. Rarely needed for walking |

#### Problem B: the policy finds a loophole

The policy maximises the reward as written, not as meant (one-legged standing, leaning on straight legs).

| Strategy | What it is | Here |
|---|---|---|
| Fix the term | Rewrite the reward so the loophole no longer pays | Yes: the step clock replaced the foot-height reward |
| Regularizing penalties | Small costs on torque, jerky actions, joint limits and foot sliding, so the cheapest way to score is also a gentle one | Yes |
| Terminations as hard limits | End the attempt when a line is crossed (body on the floor), instead of pricing it | Yes: `[termination]` |
| Constrained RL | Declare limits ("torque stays below X") separately from the reward, and let the algorithm balance them | No. An alternative to hand-tuned penalty weights |
| Style from examples | Let a reference motion define "natural", in place of many hand-written penalties | No |
| Test what you meant | A test that measures the behaviour directly, so a loophole shows up as a failed test and not a high reward | Yes: every stage has a test |

#### Problem C: it works in simulation but would not on the real robot

| Strategy | What it is | Here |
|---|---|---|
| Domain randomization | Vary grip, mass, shoves and motor strength between robots, so the policy cannot rely on one exact world | Yes: `[disturbances]` |
| System identification | Measure the real servos and body, and make the simulation match | Partly: servo values come from the Open Duck project's measurements |
| Actuator model | Model the servo itself, with its delay, speed limit and torque curve, by formula or by a small network trained on real servo data | Partly: torque and speed limits, by formula |
| Sensor noise and delay | Corrupt and delay the simulated sensors the way real ones are | Noise yes, delay no |
| Asymmetric actor-critic | Give the critic exact information the robot will not have. Safe, because the critic is discarded | Yes: `privileged_critic` |
| Teacher-student | Train a teacher that sees everything, then train a student with real sensors to copy it | Planned for stage 6 |
| Memory | Feed the policy its recent readings, or use a network with memory, so it can infer grip, load and slope from how the body responds | No |
| Online adaptation | A second small network estimates the hidden conditions from recent readings and passes them to the policy (known as RMA) | No |
| Fine-tuning on hardware | Finish training on the real robot, usually with an off-policy method | Far future |

#### Problem D: one robot, many skills

| Strategy | What it is | Here |
|---|---|---|
| Command conditioning | The command is an input, so one policy covers a range of speeds and turns | Yes |
| Stage by stage with regression tests | Add one skill at a time by fine-tuning, and reject any result that loses an earlier skill | Yes: this is the stage system |
| Rehearsal | Keep practising the old skills while learning the new one, so they are not forgotten | Yes: each stage keeps the earlier stages' commands and shoves |
| Separate policies and a switch | One policy per job, and a simple rule that picks which one runs | Yes: walker and get-up |
| Hierarchy | A slow policy decides where to go and commands a fast one that moves the legs | Planned: the navigator |
| Distillation | Train an expert per skill, then train one policy to copy all of them | No. The route to "one policy for everything" |

Forgetting is the central risk of the stage-by-stage approach: fine-tuning for speed lowered shove resistance,
and shove training lowered speed. The regression tests exist to catch exactly that.

#### Problem E: tuning takes too long

| Strategy | What it is | Here |
|---|---|---|
| Repeat seeds | Run the same settings with different random seeds, to see how much of a result is luck | Yes: two seeds |
| Sweep | Try a grid or random set of values for a setting and compare | By hand so far |
| Bayesian optimisation | A tool picks the next settings to try from the results so far (for example Optuna) | No |
| Population-based training | Many trainings at once; the weak ones copy the strong ones and vary their settings | No. Needs many times the computer time |
| Automated reward design | A language model writes reward code, reads the results and revises it (Eureka) | No |
| Co-design | Treat body dimensions as settings too, and search them together with the policy | The archived leg and hip studies did this by hand |

#### Problem F: experience is expensive

In simulation this problem does not exist. It appears the moment learning happens on real hardware.

| Strategy | What it is |
|---|---|
| Off-policy learning | Reuse every recorded step many times (SAC, TD3) |
| Model-based learning | Learn to predict the robot, practise inside the prediction |
| Offline RL | Learn from logs alone, with no new practice |
| Residual learning | Keep a hand-written or simulated controller and learn only a small correction on top |

### 18. Experiments to run here, one idea at a time

Reading about a setting teaches less than breaking it. Each experiment below changes one line of `duck.toml`
and shows one idea from sections 12, 16 and 17.

**How to run one**

1. Write down what you expect to happen. This is the step that makes it stick.
2. Change the one value in `duck.toml`.
3. Train a single stage under a seed number you have not used:
   `.\duck.ps1 walker -Stage s2 -Seed 101`. Stage 2 fine-tunes the saved stage-1 walker, so it is the shortest
   run available (about 25 minutes on the laptop's own charger). A new seed keeps the experiment apart from the
   main chains.
4. Watch the curves with `.\duck.ps1 walker graphs` and compare the attempt's row in `logs\RESULTS.md` with
   the seed 42 and seed 7 rows for the same stage.
5. Put the value back. The saved main runs match the file again and nothing is retrained.

Change one thing per run. For any difference you care about, repeat with a second seed (section 15).

| # | Change in `duck.toml` | Idea | What to look for |
|---|---|---|---|
| 1 | `[training] entropy` from 0.008 to 0, then to 0.03 | Exploration against exploitation | At 0 the action noise shrinks early and learning can stall on a habit; at 0.03 the robot stays jittery and the action penalties grow |
| 2 | `[ppo] discount` from 0.99 to 0.95 | How far ahead the agent cares | At 0.95 the horizon is about 0.4 s: it reacts to shoves late, because the fall that follows is too far away to matter |
| 3 | `[training] num_robots` from 4096 to 256 | Noise in the update | A ragged reward curve, and a result that differs much more between seeds |
| 4 | `[ppo] clip` from 0.2 to 0.5 | Why PPO limits each update | Faster early progress, then sudden drops in reward when an update goes too far |
| 5 | `[training] learning_rate` 10 times smaller, then 10 times larger | Step size | Slow and smooth, against fast and unstable. The adaptive schedule pulls it back toward its target, which is itself worth seeing |
| 6 | `[ppo] epochs` from 5 to 1, then to 15 | Reusing a batch | 1 wastes experience; 15 overfits each batch, and the automatic schedule responds by shrinking the learning rate |
| 7 | `[sensors] privileged_critic` to false | What the critic is for | A less accurate value estimate (higher value loss) and slower, noisier learning |
| 8 | `[network] hidden_layers` to [32, 32] | Capacity | Whether a small network can hold the skill at all, and where it gives up first |
| 9 | One weight in `[rewards]` set to 0 | Reward shaping | Which behaviour disappears. The policy still maximises the rest; what it does with the freedom shows what that term was holding in place |
| 10 | The stage's shove speed set to 0 | Domain randomization | The training reward goes up, and the shove rows of the test go down: easier practice, weaker policy |
| 11 | Nothing; only a new `-Seed` | Variance | How different two runs of identical settings are. This is the yardstick for every other comparison |

Experiments 1 to 6 are about the algorithm (section 12). Experiments 7 to 10 are about how practice is set up
(section 17). Number 11 comes first if you only do one.

Experiments 7 and 8 change what the networks look like, so they cannot start from the saved stage-1 walker.
Run those on the get-up policy, which trains from scratch: `.\duck.ps1 getup -Seed 101` (about 2 hours).

### 19. A study path

A workable order, using this project as the lab. Each step names the part of this guide that covers it and the
standard source for going deeper.

| Step | Learn | In this guide | Go deeper |
|---|---|---|---|
| 1 | The problem: observation, action, reward, return | Sections 1, 2, 16 | Sutton and Barto, *Reinforcement Learning: An Introduction*, chapters 1 and 3 |
| 2 | Value and advantage: judging an action against expectation | Sections 12, 16 | Sutton and Barto, chapter 6; Schulman et al., "High-Dimensional Continuous Control Using Generalized Advantage Estimation" |
| 3 | Policy gradients and PPO | Section 12; experiments 1 to 6 | OpenAI, *Spinning Up in Deep RL*; Schulman et al., "Proximal Policy Optimization Algorithms" |
| 4 | Reward design and its loopholes | Sections 5, 13, 17B; experiment 9 | Rudin et al., "Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning" |
| 5 | Curriculum and staged training | Sections 10, 11, 17A, 17D | The same paper, for its automatic terrain curriculum |
| 6 | Making it survive reality | Sections 13, 17C; experiment 10 | Tobin et al., "Domain Randomization for Transferring Deep Neural Networks from Simulation to the Real World"; Hwangbo et al., "Learning Agile and Dynamic Motor Skills for Legged Robots" |
| 7 | Sensing what cannot be measured | Sections 14, 17C | Lee et al., "Learning Quadrupedal Locomotion over Challenging Terrain"; Kumar et al., "RMA: Rapid Motor Adaptation for Legged Robots" |
| 8 | Learning from example motion | Sections 14, 17A | Peng et al., "DeepMimic" and "AMP: Adversarial Motion Priors" |
| 9 | When experience is expensive | Sections 16, 17F | Haarnoja et al., "Soft Actor-Critic"; Hafner et al., "Mastering Diverse Domains through World Models" |
| 10 | Automating the tuning | Section 17E | Ma et al., "Eureka: Human-Level Reward Design via Coding Large Language Models" |

Steps 1 to 5 can all be practised with what is already in this repository. Steps 6 to 8 are where the walker's
open problems are: stage 6 (household ground) is waiting on step 7.

# Part 2: What the training has shown

## Where things stand

The project is on the stock Open Duck Mini v2: stock body, stock servo on every joint. Earlier body and servo
experiments are written up further down. Skills are trained one at a time, in the order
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

One policy holds stages 1 to 4 together. Requirements are in `duck.toml`, numbers in [RESULTS.md](logs/RESULTS.md).

Every stage trains with varied grip, weight and shoves, so the result has a chance of transferring to a real robot.

## What the training runs have shown

Numbers are in [RESULTS.md](logs/RESULTS.md). The lessons:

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
- **Facing the same way after a shove** (a heading hold outside the policy; `duck_rl/tests/stand_test.py --face-back`): ends
  within 2 degrees of where it started for shoves up to 1 m/s.
- **Slippery floor** (grip 0.2 to 1.0): stays up at every level. This check has given erratic distances before.

## Stock baseline

`logs/rsl_rl/open_duck_mini_flat/2026-12-12_12-04-31_stock_baseline`: the stock robot trained for speeds up to
0.9 m/s with a 0.45 s step cycle. One run; tests use 1,000 or more robots.

| Test | Result |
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

Stage 1 pass marks (`[walker]` in `duck.toml`): 99% stay up, drift under 2 cm in 10 s, both feet down 98% of the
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
It is the `--face-back` option of `duck_rl/tests/stand_test.py`.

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

## Archived experiments: results

The trained runs from these studies were deleted on 2026-12-14; only the written results below remain. Their scripts were removed from the repository on 2026-12-14 because they do not apply to the stock robot; they are in the git history before that date.

Each row is one trained policy, scored by `duck_rl/tests/capability_test.py` on 1,024 robots. Single runs: differences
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
forward speeds up to 0.9 m/s (2.0 mph), then tested up to 1.4 m/s. Robot variants came from a script that has since been removed.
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

The terrain test puts 60 robots on each tile of a strip of fixed-difficulty ground (`duck_rl/tests/terrain_test.py`),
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

# Part 3: The robot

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

Background: the [Parts guide](#parts-guide-what-a-small-walking-robot-is-made-of).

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

## Parts guide: what a small walking robot is made of

A primer on the kinds of parts, what the numbers on a datasheet mean, and how each choice shows up in the
simulation. Figures are typical ranges to show the scale of things. **Check the datasheet of the exact part
before buying**; models and prices change.

### 1. The five systems

| System | Job | Typical parts |
|---|---|---|
| Actuators | Move the joints | Servos |
| Power | Feed everything | Battery, protection, voltage converters |
| Brain | Run the walking policy and higher-level behaviour | Microcontroller and/or small computer |
| Senses | Tell the brain what is happening | IMU, servo feedback, foot switches, camera |
| Body | Hold it together | 3D-printed or cut frame, bearings, screws, wiring |

For a walking robot the actuators dominate cost, weight and capability. Choose them first.

### 2. Servos

A servo is a motor, a gearbox, a position sensor and a small controller in one box. You tell it an angle; it
goes there and holds.

#### Kinds

| Kind | How you talk to it | Tells you its position? | Rough price each | Good for |
|---|---|---|---|---|
| Hobby PWM servo (e.g. MG996R class) | One signal wire per servo | No | 5-15 USD | Antennas, head, toys. Not legs of a learning-based walker. |
| Serial bus "smart" servo (e.g. Feetech STS/SCS, Hiwonder) | One shared data cable, daisy-chained | Yes: angle, speed, load, temperature | 15-40 USD | Budget walking robots. The Open Duck Mini uses Feetech STS3215. |
| Dynamixel (Robotis) | Shared data cable, daisy-chained | Yes, with better accuracy and control modes | 25-300+ USD | Research robots; reliable, well documented, costly. |
| Brushless "quasi direct drive" actuator | CAN bus | Yes, including real torque | 100-500+ USD | Running and jumping robots. Fast, strong, can absorb impacts. Needs higher voltage and more electronics. |

A walking policy needs to know every joint angle 50 times a second, so **feedback is not optional**. That rules
out plain hobby servos for the legs.

#### Reading a servo datasheet

| Number | Meaning | Watch out for |
|---|---|---|
| Stall torque | The most twisting force it can make, at zero speed, briefly | Advertised in kg·cm. Divide by about 10.2 for N·m (20 kg·cm is about 2 N·m). It cannot be held for long: the motor overheats. |
| Rated / continuous torque | What it can hold all day | Often not stated. As a rule of thumb, a quarter to a third of stall. |
| No-load speed | How fast it turns with nothing attached | Given as seconds per 60 degrees or RPM. 0.2 s/60° is about 5.2 rad/s, or 50 RPM. Real speed under load is lower. |
| Voltage | What it must be fed | The same servo is stronger and faster at higher voltage. Sets your battery choice. |
| Stall current | Current drawn at stall torque | Sizes the battery and wiring. Ten servos stalling together can pull tens of amps. |
| Gear material | Plastic, metal, or steel | Walking robots fall. Use metal gears in the legs. |
| Backlash | Free play in the gears | Makes the robot wobble and makes simulation less accurate. Cheaper servos have more. |
| Weight | | Leg servos are carried by other leg servos, so weight low on the leg costs the most. |

Torque and speed trade against each other: a gearbox that doubles torque halves speed. "Strong and fast" means a
bigger motor, more voltage, or a more expensive servo.

#### In the simulation

`[servo]` in `duck.toml` holds the servo's numbers; `[servo_knee]` overrides them for the knees only.

| Setting | Datasheet source |
|---|---|
| `torque_limit` [N·m] | Stall torque at your voltage. Use a lower figure to leave margin. |
| `speed_limit` [rad/s] | No-load speed at your voltage |
| `stiffness`, `damping` | How firmly the servo's own controller holds position. Best measured on a real servo. |
| `armature`, `friction` | Inertia and drag of the motor and gears. Best measured; otherwise keep the STS3215 values as a starting guess. |

The capability test reports how often each joint is at its torque or speed limit. That is how the simulation
tells you a servo is too small.

### 3. Batteries

#### Kinds

| Kind | Volts per cell | Strengths | Weaknesses |
|---|---|---|---|
| LiPo (lithium polymer) pouch pack | 3.7 nominal (4.2 full, about 3.3 empty) | Light, delivers very high current | Fire risk if punctured, over-charged or over-discharged. Needs a proper charger and care. |
| Li-ion cylindrical cells (18650, 21700) | 3.6-3.7 nominal | Most energy per gram, robust metal can, long life | Lower peak current than LiPo; packs need a protection board |
| LiFePO4 | 3.2 nominal | Very safe, very long life | Heavier for the same energy |
| NiMH | 1.2 | Simple, safe | Heavy, low current. Largely obsolete for this. |
| USB power bank | 5 V output | Easy way to power a small computer | Cannot power leg servos |

Packs are described as **"2S", "3S"**, etc.: the number of cells in series. 2S is about 7.4 V, 3S about 11.1 V.

#### Reading a battery label

| Number | Meaning |
|---|---|
| Voltage (V) or cell count (S) | Must match what the servos accept |
| Capacity (mAh or Ah) | How much charge it holds |
| Energy (Wh) | Volts x amp-hours. The honest measure of "how much battery". |
| C rating | Maximum safe current as a multiple of capacity. 2 Ah at 20C can deliver 40 A. |
| Weight | Roughly 5-7 g per Wh for LiPo and Li-ion |

**Runtime estimate:** runtime (hours) = battery energy (Wh) / average power (W). A 2 kg walker with ten small
servos, a small computer and a camera might average 15-30 W while walking, so a 3S 2200 mAh pack (about 24 Wh,
about 180 g) gives very roughly an hour. More runtime means more weight, which means more power: it does not
scale evenly.

#### What goes with the battery

- **Protection (BMS) or low-voltage cutoff:** stops the cells being drained too far, which ruins them.
- **Fuse or breaker:** a stalled robot can draw enough current to burn wiring.
- **Step-down converter ("buck" or "BEC"):** turns battery voltage into a steady 5 V for the computer.
  Servo current spikes cause voltage dips that reset computers, so give the computer its own converter.
- **Main switch**, and a charger made for the battery chemistry.

#### In the simulation

The battery is weight and where that weight sits. The payload trial in the capability test is the stand-in
today; a parametric robot (design topic 5) will place it properly. Voltage sag and heating are not simulated.

### 4. Brains

| Kind | Examples | Can do | Cannot do | Weight / power |
|---|---|---|---|---|
| Microcontroller | ESP32, Teensy, Arduino-class | Talk to servos and sensors with precise timing; ESP32 has WiFi and Bluetooth | Run camera vision | A few grams, well under 1 W |
| Small Linux computer | Raspberry Pi Zero 2 W, Raspberry Pi 4/5 | All of the above, plus run the walking policy comfortably, stream a camera, simple vision | Heavy vision models at speed | 10-50 g, 1-8 W |
| Edge AI computer | NVIDIA Jetson Orin Nano class | Real-time vision (detect and track a person), mapping | | 150-250 g with cooling, 7-25 W |
| Your laptop, over WiFi | | Anything, including large vision models | Be on the robot | 0 g on the robot |

The walking policy itself is tiny: a few small matrix multiplications 50 times a second. The original
Open Duck Mini runs it on a Raspberry Pi Zero 2 W. Vision is what needs real computing power.

### 5. Can the robot run over WiFi with no on-board computer?

**Partly, and it is a good plan for a cheap first build.** Split the brain in two:

| Layer | Runs | Speed needed | Tolerates WiFi delay? |
|---|---|---|---|
| Balance and walking (the trained policy) | **On the robot** | 50 times a second, every time | No. A delayed or dropped packet for a tenth of a second can mean a fall. |
| Seeing, following, deciding where to go and where to look | **On the laptop, over WiFi** | A few times a second is enough | Yes. A late "turn left a bit" just means turning slightly late. |

So the robot still needs a small brain on board, but only a cheap, light one (a Pi Zero 2 W class board, or
possibly an ESP32). It streams the camera to the laptop; the laptop runs the vision and sends back simple
commands: walk this fast, turn this much, look there. That is exactly the interface the walking policy is
already trained with.

What you gain: no Jetson to buy, carry or power. Less weight on knees that are already near their limit.

What you give up:

- **Range.** The robot only works where the WiFi reaches. Outdoors you would need a phone hotspot or to carry
  the laptop.
- **Independence.** If the link drops, the robot should stop and stand, which needs to be built in.
- **Video delay.** Camera frames arrive 100-300 ms late. Fine for following at walking pace; a limit for
  anything fast.

Putting the walking policy itself on the laptop is possible in a lab with a cable, and is sometimes done
for first tests, but over WiFi it is the wrong side of the split.

**In the simulation** this can be tested before buying anything: add a delay and occasional dropped commands
between the "laptop" layer and the walker and see how following degrades.

### 6. Senses

| Sensor | What it gives | Typical part | Needed? |
|---|---|---|---|
| IMU | Tilt and rotation rate of the body | BNO055 / BNO085 (fused output), MPU6050-class (raw, cheaper) | Yes |
| Servo feedback | Joint angles and speeds | Built into bus servos | Yes |
| Foot switch | Whether each foot is on the ground | Microswitch or pressure pad | Optional on flat ground; expected to help on rough ground |
| Foot load cell | How much weight is on each foot | Small load cell + amplifier | Optional; no clear gain measured so far |
| Camera | Pictures; seeing people and obstacles | Raspberry Pi camera, USB webcam, ESP32-CAM | Yes, for following and photos |
| Distance sensor | Range to obstacles | Single-point time-of-flight sensor | Optional helper for avoiding things |
| Multi-zone distance sensor | A coarse grid of distances (8x8), enough to see a step or ramp ahead | VL53L5CX-class time-of-flight sensor: a few grams, roughly 10-25 USD, read over I2C by a small board | Planned, for stepping over things by sight |
| Depth camera | A detailed distance image | Intel RealSense, Luxonis OAK-D class: 60-100+ g, 150+ USD, needs a real computer | Not planned for version 1 |
| Battery monitor | Voltage and current | INA219-class board | Recommended |

Where the IMU sits matters: mount it rigidly on the body, near the centre, and tell the simulation the same
place.

### 7. Body

- **3D printing (PLA, PETG):** the normal choice. PLA is stiff and easy; PETG survives falls better.
  Parts must fit the printer's build volume, which limits body and leg size.
- **Bearings** at joints that carry load on the side opposite the servo, so the servo shaft is not the only
  support.
- **Wiring:** bus servos daisy-chain, which keeps leg wiring to one cable. Leave slack at joints.
- **Weight budget:** add up every part before printing. The simulation needs the same total and roughly where
  the heavy parts sit.

### 8. How the choices connect

```
servo torque + speed  --->  how heavy and how fast the robot can be
servo voltage         --->  battery cell count
total weight          --->  servo torque needed  (a loop: heavier needs stronger, stronger is heavier)
runtime wanted        --->  battery size  --->  weight
vision on board?      --->  computer size --->  weight and power
```

The loop in the middle is why design is done in simulation: change one part, and the capability test shows
whether the rest still copes.

### 9. A reference point: the stock Open Duck Mini v2

Roughly 40 cm tall and 2 kg. Fourteen Feetech STS3215 servos (ten in the legs), a Raspberry Pi Zero 2 W, a
BNO055 IMU, foot switches, and a small LiPo-class battery pack. Verify against the project's own parts list
before ordering: https://github.com/apirrone/Open_Duck_Mini

# Reference

## Setup

Requires Isaac Lab 3.0 checked out next to this folder (`..\IsaacLab`), `uv`, and an NVIDIA GPU.
`pyproject.toml` points at the Isaac Lab checkout with relative paths; update `[tool.uv.sources]` if it moves.

```powershell
cd C:\isaacsim-projects\open_duck_lab
.\duck.ps1 walker check    # 3 iterations, checks everything runs
.\duck.ps1 walker          # create or update the walker
.\duck.ps1 walker play     # watch the best one
```

Training logs and checkpoints are written to `logs\` and are not stored in git.

## Credits

Robot model: Open Duck Mini v2 by Antoine Pirrone (Apache-2.0). Servo parameters from Open Duck Playground.
Started from the Isaac Lab external-project template; the layout has since been flattened.
