"""The learning problem for the Open Duck Mini, as Isaac Lab tasks.

Files, in the order worth reading:

    walker_task.py   the walking task: what the policy senses, its actions, rewards, commands, when an attempt ends
    getup_task.py    the get-up task, built on the walking one
    rewards.py       reward formulas written for this project (step clock, standing, get-up)
    observations.py  sensor formulas written for this project (foot switch, foot load cell)
    ppo.py           settings of the learning algorithm (PPO)
    params.py        hands duck.toml's settings to the task files
    robot.py, model/ the robot: joints, servos, standing pose, and the 3D model

    train.py         trains a policy through the stages in duck.toml and tests each result
    tests/           the tests: each measures one skill and writes a .json report
    results.py       writes logs/RESULTS.md from those reports
    policy_file.py   reads duck.toml and scores reports against its pass marks

Isaac Lab finds the tasks by the names registered below.
"""

import gymnasium as gym

gym.register(
    id="OpenDuckLab-Velocity-Flat-Open-Duck-Mini",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{__name__}.walker_task:OpenDuckMiniFlatEnvCfg",
        "default_agent": "rsl_rl",
        "rsl_rl_cfg_entry_point": f"{__name__}.ppo:PPORunnerCfg",
    },
)

gym.register(
    id="OpenDuckLab-Getup-Open-Duck-Mini",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{__name__}.getup_task:OpenDuckMiniGetupEnvCfg",
        "default_agent": "rsl_rl",
        "rsl_rl_cfg_entry_point": f"{__name__}.ppo:GetupPPORunnerCfg",
    },
)
