# Learning guide: teaching the Open Duck Mini to walk

This explains what the project does, the ideas behind it, what each file and script is for, and how to read
the numbers that scroll past during training. Read it top to bottom once; after that the tables are for lookup.

## 1. The idea in one page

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

## 2. Words you will see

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

## 3. Where things are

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
| `duck_params.toml` | **The one file you edit.** Every tunable number, each with a comment. |
| `duck.ps1` | The command you run: train, play, measure. See section 4. |
| `sensor_study.ps1` | Trains the same robot with different sensor sets and measures each. |
| `knee_study.ps1` | Trains with the stock knee servo and with a stronger one, and measures each. |
| `scripts\capability_test.py` | The measuring stick: top speed, shove limit, payload, servo load. |
| `src\open_duck_lab\assets\open_duck_mini.py` | The robot description: joints, standing pose, servo strength. |
| `src\...\velocity\config\open_duck_mini\env_cfg.py` | The task: what the robot senses, is rewarded for, and when an episode ends. |
| `src\...\velocity\mdp\rewards.py` | Our own reward formulas (gait clock, foot lift). |
| `src\...\velocity\mdp\observations.py` | Our own sensor formulas (foot switch, foot load cell). |
| `src\...\agents\rsl_rl_ppo_cfg.py` | Settings of the learning algorithm. |
| `src\open_duck_lab\params.py` | Reads `duck_params.toml` so the files above can use the values. |
| `logs\rsl_rl\open_duck_mini_flat\` | One folder per training run: checkpoints, the settings used, the capability report. |
| `variants\` | The settings files the study scripts generated. |
| `train*.log`, `*_study.log` | Text output of training runs and study progress. |

## 4. The commands

Open PowerShell, then `cd C:\isaacsim-projects\open_duck_lab`.

| Command | What it does |
|---|---|
| `.\duck.ps1` | Lists the commands. |
| `.\duck.ps1 status` | Graphics card state and the list of runs. |
| `.\duck.ps1 params` | Opens `duck_params.toml` in Notepad. |
| `.\duck.ps1 test` | A 5-iteration run to check nothing is broken. About 2 minutes. |
| `.\duck.ps1 train` | A full training run from scratch using `duck_params.toml`. |
| `.\duck.ps1 train -From <model.pt> -Iterations 600` | Fine-tune: continue from an existing policy. Much quicker. |
| `.\duck.ps1 play` | Watch the newest policy: 4 robots at real-time speed. |
| `.\duck.ps1 play -Checkpoint <model.pt>` | Watch a specific one. |
| `.\duck.ps1 capability` | Measure the newest policy and write `capability.json` in its run folder. |
| `.\duck.ps1 graphs` | Reward curves in the browser (TensorBoard). |
| `.\duck.ps1 runs` | List runs and checkpoints. |

Useful options: `-Robots 512`, `-Iterations 300` for training; `-Robots 16` for play.

**Rules of thumb**

- Never run `play` or open Isaac Sim while training. They fight over the graphics card and the viewer freezes.
- Keep the laptop plugged in. On battery or a small charger the graphics card is throttled.
- A policy can only be played with the settings it was trained with. Each run folder stores its own copy of
  `duck_params.toml`, and `play` uses that automatically.

## 5. What the robot is rewarded for

Weights are in the `[rewards]` section of `duck_params.toml`. Positive is encouraged, negative is penalized.

| Reward | Why it is there |
|---|---|
| `track_forward_side_speed`, `track_turn_rate` | The main job: move at the commanded speed and turn rate. |
| `gait_contact` | Follow the gait clock: each foot has a scheduled turn to be in the air (0.3 s per step). |
| `foot_lift` | Lift the foot whose turn it is, about 3 cm. Stops shuffling. |
| `feet_slide` | Penalty for a foot that moves while touching the ground. |
| `fall` | Large penalty for falling over. |
| `tilt`, `bounce`, `wobble` | Keep the body level and steady. |
| `torque`, `joint_acceleration`, `action_jitter` | Move smoothly and do not strain the servos. |
| `joint_limits`, `hip_splay` | Stay away from the ends of joint travel and keep the legs under the body. |
| `stand_still_pose` | When told to stand, actually stand. |

**The gait clock.** A timer runs from 0 to 1 every 0.6 seconds. The left foot's turn is the first 40% of the
cycle, the right foot's turn starts half a cycle later. The policy is shown the clock, so it knows whose turn
it is. This removes the one-leg loophole because holding one foot up is wrong half the time. The price is that
the step rhythm is chosen by us (`[gait]` in the params file) instead of discovered by the policy.

## 6. What the robot can sense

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

## 7. Reading the training output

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

## 8. The capability test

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

## 9. What has been done so far

| Step | What happened | Lesson |
|---|---|---|
| First run | Walked by shuffling, never lifting its feet. | No reward asked for stepping. |
| Foot-lift reward | Stood on one leg and circled. | A reward with a loophole will be exploited. |
| Gait clock | Clean left-right stepping. | Scheduling each foot closes the loophole. |
| Sensor study | IMU only, foot switches, foot load cells: all walk, results within noise of each other on flat ground. | Exact body speed is not needed. Foot sensors are not decisive on flat ground. |
| Stronger shoves (0.5 m/s) | Both sensor sets now survive shoves 2.5 times harder. | Train with the disturbances you want to survive. |
| Finding | Knee servos are at their torque limit about 30% of the time. | The knee is the weak point of the design. |
| Knee study | Stock knee against a 5 N·m, 8 rad/s knee. | (in progress) |

Each row is one trained policy per variant. Training has some luck in it, so differences of a few percent
between two runs are not meaningful.

## 10. Why starting from an earlier policy is faster

A new run from scratch spends most of its time rediscovering how to stand and step. If the new experiment
keeps the same sensors, it can start from a finished policy and only needs to adapt: about 600 iterations
(25 minutes) instead of 2,000 (over an hour).

When it works: changing servo strength, reward weights, shove strength, speed range, mass, terrain.

When it does not: changing `[sensors]`, the gait clock inputs, or the network size. Those change the shape of
the policy's inputs, so the old policy cannot be loaded.

Two cautions. A fine-tuned policy keeps old habits, so it may not fully exploit a big design change.
And comparisons are only fair if both sides got the same treatment, which is why the knee study fine-tunes
the stock knee for the same number of iterations as the strong one.

## 11. Roadmap

1. Knee servo choice (now).
2. Head joints the policy can aim, and a crouch/sit height command.
3. Faster walking: widen the commanded speed range in stages.
4. Slopes and rough ground. This is where foot sensors are expected to matter.
5. Scaling the robot up or down, and re-checking servo loads at each size.
6. An Isaac Sim scene with a head camera; go-to, follow and avoid behaviours on top of the walking policy.
7. Getting up after a fall; jumping (experimental).
8. Real robot: sensor noise, delays, and transfer tests.
