# Learning guide: teaching the Open Duck Mini to walk

This explains what the project does, the ideas behind it, what each file and script is for, and how to read
the numbers that scroll past during training. Read it top to bottom once; after that the tables are for lookup.

Sections 1 to 10 cover the project and its files. Sections 11 to 15 cover the policies, how the learning
algorithm works, and the reinforcement learning techniques used here.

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
| `policies\walker.toml`, `policies\getup.toml` | **What each policy must do**: goal, training stages, the settings each stage changes, and its pass marks. |
| `duck_params.toml` | The shared settings: every tunable number, each with a comment. |
| `RESULTS.md` | Made automatically: every stage against its pass marks, and every attempt. |
| `duck.ps1` | The command you run: train, play, measure. See section 4. |
| `scripts\curriculum.py` | Trains a policy's stages one after another without supervision and tests each (`.\duck.ps1 auto`). |
| `scripts\results.py` | Builds `RESULTS.md` from the policy files and the saved tests (`.\duck.ps1 results`). |
| `scripts\policy_file.py` | Reads the policy files and scores test reports against the pass marks. |
| `scripts\capability_test.py` | The measuring stick: top speed, shove limit, payload, servo load. |
| `scripts\stand_test.py` | Standing still and recovering from shoves. |
| `scripts\transition_test.py` | Starts, stops and turns. |
| `scripts\terrain_test.py` | Bumps, steps, ramps and slippery floors. |
| `scripts\getup_test.py` | Getting up from random positions. |
| `experiments\` | Notes on the archived studies (sensors, knee, speed, leg length) and the shelved design sheet. |
| `src\open_duck_lab\assets\open_duck_mini.py` | The robot description: joints, standing pose, servo strength. |
| `src\...\velocity\config\open_duck_mini\env_cfg.py` | The task: what the robot senses, is rewarded for, and when an episode ends. |
| `src\...\velocity\mdp\rewards.py` | Our own reward formulas (gait clock, foot lift, standing, get-up). |
| `src\...\open_duck_mini\getup_env_cfg.py` | The get-up task. |
| `src\...\velocity\mdp\observations.py` | Our own sensor formulas (foot switch, foot load cell). |
| `src\...\agents\rsl_rl_ppo_cfg.py` | Settings of the learning algorithm. |
| `src\open_duck_lab\params.py` | Reads `duck_params.toml` so the files above can use the values. |
| `logs\rsl_rl\open_duck_mini_flat\` | One folder per training run: checkpoints, the settings used, the capability report. |
| `logs\console\` | Text output of the staged training runs and the settings file each used. |
| `logs\curriculum.log` | Progress of the staged training. |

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
| `.\duck.ps1 plan` | Print a policy's stages and pass marks (from `policies\`). |
| `.\duck.ps1 auto` | Train those stages in order, unattended, testing each one. |
| `.\duck.ps1 results` | Rebuild `RESULTS.md`. |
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
| Knee study | Stock knee against a 5 N·m, 8 rad/s knee. | Done; results are in the README under archived experiments. |
| Back to stock, skills in order | Standing, shoves, starts and stops, fast walking, get-up, each with a pass mark. | See sections 11 and 13. |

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

## 11. The policies in this project and what each is for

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

### The walker's stages

The walker is one policy that is improved in stages. Each stage changes the practice (commands, shoves, ground)
and has a test with a pass mark. The exact settings and marks are in `policies\walker.toml`; this table is a summary. A later stage must also keep the earlier marks, otherwise it is rejected.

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

## 12. How the learning works (PPO, step by step)

The algorithm is PPO (Proximal Policy Optimization). The settings are in `agents\rsl_rl_ppo_cfg.py` and the
`[training]` section of `duck_params.toml`. One iteration does this:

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
| `num_robots` | 2,048 to 4,096 | Experience per iteration | Noisy, unreliable updates | Slower iterations, more memory |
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

## 13. Techniques used in this project

Each of these is a standard method. The table says what it is, where it appears here, and what it cost or
taught us.

| Technique | What it is | Where it is used here | What we learned |
|---|---|---|---|
| Reward shaping | Building the reward from many small terms that guide the policy toward the behaviour | `[rewards]` in the params file | The policy maximises the reward exactly as written. A foot-height reward produced one-legged standing; a "be tall and upright" reward produced a robot leaning at 20 degrees on straight legs. |
| Tolerance on tracking rewards | A tracking reward pays in full when the error is near zero and fades to nothing outside a tolerance | `track_forward_side_tolerance`, `track_turn_tolerance` | With a narrow tolerance, a speed the robot cannot reach pays nothing whether it tries or not, so it learned to give up. Widening it from 0.1 to 0.2 m/s fixed fast walking. |
| Command conditioning | The command is an input, so one policy covers a range of speeds and directions | `[commands]` | The policy is only good inside the range it practised. |
| Phase clock | A timer input that schedules each foot's turn | `[gait]` | Closes the one-leg loophole. The price is that we choose the step rhythm. |
| Early termination | End the attempt at a fall | `[termination]` | Stops the policy wasting practice on hopeless states. It also means the walker never learns to recover from the floor. |
| Domain randomization | Vary grip, mass and shoves between robots | `[disturbances]` | Policies survive what they practised. Shove training also lowered top speed, by 0.1 to 0.4 m/s depending on the run. |
| Privileged critic | The critic sees exact values the robot cannot measure. Also called asymmetric actor-critic | `privileged_critic = true` | Steadier training at no cost on the robot, because the critic is discarded. |
| Observation noise | Add noise to simulated sensors | Sensor terms in the task files | Prepares for real, imperfect sensors. |
| Curriculum | Practise easy versions first, harder ones later | The stage order; terrain difficulty levels in stage 6 | Skills trained in order are kept more reliably than all at once. |
| Fine-tuning | Start from a saved policy | `.\duck.ps1 train -From ...` | About 25 minutes a stage instead of over an hour. A fine-tuned policy keeps old habits. |
| Pass marks and regression tests | Every stage has a test, and a new policy must still pass the old tests | `policies\*.toml`, `scripts\curriculum.py`, the `scripts\*_test.py` files | Several stages improved their own skill while breaking an earlier one. Without the old tests this would have gone unnoticed. |
| Repeat seeds | Train the same thing again with a different random seed | Chains `r1` (seed 42) and `r2` (seed 7) | One seed missed stage 3 twice; the other passed first try. A single run does not tell you whether a change helped. |
| Diagnostics before retraining | Measure why a test failed before changing anything | `getup_test.py` reports tall, level, feet down and still separately | Get-up scored 0% standing. The breakdown showed 100% tall and still but 0% level, which pointed straight at the reward. |

One more fact worth knowing: starting from the same policy with the same seed and settings gives exactly the
same result. A repeat only tells you something new if the seed or a setting is different.

## 14. Techniques not used yet, and when they would help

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

## 15. How to read a result and decide what to do next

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

Where results are kept: `RESULTS.md` (every stage and every attempt), each run folder under `logs\rsl_rl\`
(`capability.json`, `stand.json`, `transition.json`, `terrain.json` and the settings used), and the README's
"Where things stand" table.

## 16. Roadmap

The current order of work and the state of each stage are in [README.md](README.md), under "Where things stand"
and "Skills plan".
