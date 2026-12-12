"""Capability test: measure what a trained Open Duck policy can actually do.

Runs one checkpoint through three scripted trials in simulation and writes a JSON report:

* speed    - commanded forward / backward / sideways / turning speeds, including faster than it was
             trained for; reports the speed actually achieved and how many robots stayed up.
* push     - a sudden shove of increasing strength while walking.
* payload  - extra mass bolted to the body while walking.

Servo margin (peak torque and peak joint speed against the servo limits) is recorded in every trial.

Usage (from the project folder; ``duck.ps1 capability`` wraps this)::

    uv run --extra isaacsim python scripts/capability_test.py --task <task> --checkpoint <model.pt> \
        --num_envs 1024 --out report.json physics=isaacsim_physx

The settings file in use (``OPEN_DUCK_PARAMS`` or ``duck_params.toml``) must match the one the checkpoint
was trained with.
"""

import os

os.environ["OPEN_DUCK_FLAT"] = "1"  # measure on a flat floor whatever ground the policy was trained on

import warp as wp

wp.config.enable_backward = False

import argparse  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402

import torch  # noqa: E402

FORWARD = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]  # [m/s]
BACKWARD = [0.10, 0.20]  # [m/s]
SIDEWAYS = [0.10, 0.20, 0.30]  # [m/s]
TURNING = [0.5, 1.0, 1.5, 2.0]  # [rad/s]
PUSHES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]  # [m/s] sudden change of body velocity
PAYLOADS = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]  # [kg] added to the body
WALK_SPEED = 0.1  # [m/s] forward command used during the push and payload trials
PASS = 0.9  # share of robots that must stay up for a condition to count as "can do"
KEEP_SPEED = 0.7  # share of the commanded walking speed a loaded robot must still reach
AT_LIMIT = 0.95  # a servo counts as "at its limit" above this fraction of its torque or speed limit


def main() -> int:
    own = argparse.ArgumentParser(add_help=False)
    own.add_argument("--out", required=True, help="Path of the JSON report to write.")
    own.add_argument("--payloads", default="", help="Comma-separated payload masses [kg] to try instead of the defaults.")
    own.add_argument("--forward", default="", help="Comma-separated forward speeds [m/s] to try instead of the defaults.")
    own.add_argument("--walk-speed", type=float, default=None, help="Forward speed [m/s] commanded during the push and payload trials.")
    own.add_argument("--label", default="", help="Name of this design variant, stored in the report.")
    own_args, rest = own.parse_known_args(sys.argv[1:])

    from isaaclab.app import launch_simulation
    from isaaclab.utils.assets import retrieve_file_path

    from isaaclab_rl.entrypoints.backends import cli_args_rsl_rl as cli_args
    from isaaclab_rl.entrypoints.backends import play_rsl_rl as backend
    from isaaclab_rl.entrypoints.common import apply_env_overrides, close_env, create_isaaclab_env
    from isaaclab_rl.rsl_rl import (
        RslRlVecEnvWrapper,
        check_rsl_rl_version,
        create_rsl_rl_runner,
        handle_deprecated_rsl_rl_cfg,
    )
    from isaaclab_tasks.utils import resolve_task_config

    import open_duck_lab.tasks  # noqa: F401  (registers the duck task)

    if own_args.forward:
        FORWARD[:] = [float(x) for x in own_args.forward.split(",")]
    if own_args.walk_speed is not None:
        global WALK_SPEED
        WALK_SPEED = own_args.walk_speed
    if own_args.payloads:
        PAYLOADS[:] = [float(x) for x in own_args.payloads.split(",")]
    args_cli = backend._parse_args(rest)
    installed_version = check_rsl_rl_version()
    env_cfg, agent_cfg = resolve_task_config(args_cli.task, args_cli.agent, play_mode=True)

    # Trial conditions are scripted below, so switch off the training-time randomness that would blur them.
    # Sensor noise and per-robot ground friction stay on.
    env_cfg.events.push_robot = None
    env_cfg.events.base_external_force_torque = None
    env_cfg.events.add_base_mass = None
    env_cfg.episode_length_s = 1.0e5
    command_cfg = env_cfg.commands.base_velocity
    command_cfg.resampling_time_range = (1.0e6, 1.0e6)
    command_cfg.rel_standing_envs = 0.0
    command_cfg.rel_heading_envs = 0.0
    command_cfg.heading_command = False
    command_cfg.debug_vis = False

    with launch_simulation(env_cfg, args_cli):
        agent_cfg = cli_args.update_rsl_rl_cfg(agent_cfg, args_cli)
        agent_cfg = handle_deprecated_rsl_rl_cfg(agent_cfg, installed_version)
        apply_env_overrides(args_cli, env_cfg)
        env_cfg.seed = agent_cfg.seed
        checkpoint = retrieve_file_path(args_cli.checkpoint)

        env = create_isaaclab_env(args_cli.task, env_cfg, args_cli, convert_marl_to_single_agent=False)
        # Closing the simulation ends the process, so the report is written and printed before that, and a
        # failure is printed here instead of being lost.
        try:
            env = RslRlVecEnvWrapper(env, clip_actions=agent_cfg.clip_actions)
            runner = create_rsl_rl_runner(env, agent_cfg)
            runner.load(checkpoint)
            policy = runner.get_inference_policy(device=env.unwrapped.device)
            report = run_trials(env, policy)
            report["label"] = own_args.label
            report["checkpoint"] = str(checkpoint)
            with open(own_args.out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
            print_summary(report)
            print(f"[capability] report written to {own_args.out}", flush=True)
        except Exception:
            traceback.print_exc()
            print("[capability] FAILED", flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            raise
        finally:
            close_env(env)
    return 0

def run_trials(env, policy) -> dict:
    """Run the speed, push and payload trials and return the raw results."""
    from open_duck_lab.assets.open_duck_mini import BASE_BODY, KNEE_SPEED_LIMIT, KNEE_TORQUE_LIMIT, LEG_JOINTS
    from open_duck_lab.params import P

    base = env.unwrapped
    device = base.device
    num_envs = base.num_envs
    dt = base.step_dt
    robot = base.scene["robot"]
    command_term = base.command_manager.get_term("base_velocity")
    all_envs = torch.arange(num_envs, device=device)
    leg_ids, leg_names = robot.find_joints(LEG_JOINTS)
    trunk_ids, _ = robot.find_bodies(BASE_BODY)
    # per-joint servo limits: the knees may use a different servo ([servo_knee] in duck_params.toml)
    is_knee = torch.tensor(["knee" in name for name in leg_names], device=device)
    torque_limit = torch.where(is_knee, float(KNEE_TORQUE_LIMIT), float(P.servo.torque_limit))
    speed_limit = torch.where(is_knee, float(KNEE_SPEED_LIMIT), float(P.servo.speed_limit))

    def run(commands: torch.Tensor, seconds: float, settle: float, on_step=None) -> dict:
        """Walk every robot under its own fixed command; a robot that falls is counted out for the trial."""
        env.reset()
        fell = torch.zeros(num_envs, dtype=torch.bool, device=device)
        vel_sum = torch.zeros(num_envs, 3, device=device)
        samples = 0
        # per joint: sum of squares (for the RMS load) and number of samples spent at the servo limit
        torque_sq = torch.zeros(num_envs, len(leg_ids), device=device)
        speed_sq = torch.zeros(num_envs, len(leg_ids), device=device)
        torque_maxed = torch.zeros(num_envs, len(leg_ids), device=device)
        speed_maxed = torch.zeros(num_envs, len(leg_ids), device=device)

        def hold_commands():
            command_term.is_standing_env[:] = False
            command_term.is_heading_env[:] = False
            command_term.vel_command_b[:] = commands

        hold_commands()
        obs = env.get_observations()
        for step in range(int(seconds / dt)):
            if on_step is not None:
                on_step(step)
            with torch.inference_mode():
                obs, _, dones, _ = env.step(policy(obs))
                policy.reset(dones)
            hold_commands()
            fell |= base.termination_manager.terminated.clone()
            if step * dt >= settle:
                up = (~fell).unsqueeze(-1)
                lin = robot.data.root_lin_vel_b.torch[:, :2]
                yaw = robot.data.root_ang_vel_b.torch[:, 2:3]
                vel_sum += torch.cat((lin, yaw), dim=1) * up
                samples += 1
                torque = robot.data.applied_torque.torch[:, leg_ids].abs()
                speed = robot.data.joint_vel.torch[:, leg_ids].abs()
                torque_sq += torque**2 * up
                speed_sq += speed**2 * up
                torque_maxed += (torque >= AT_LIMIT * torque_limit) * up
                speed_maxed += (speed >= AT_LIMIT * speed_limit) * up
        count = max(samples, 1)
        return {
            "fell": fell,
            "mean_vel": vel_sum / count,
            "torque_rms": (torque_sq / count).sqrt() / torque_limit,
            "speed_rms": (speed_sq / count).sqrt() / speed_limit,
            "torque_maxed": torque_maxed / count,
            "speed_maxed": speed_maxed / count,
        }

    def servo_use(result: dict, mask: torch.Tensor) -> dict:
        """Servo load over the robots in ``mask`` that stayed up, for the hardest-working leg joint.

        ``*_load`` is the RMS torque or joint speed as a fraction of the servo limit (sustained effort, which
        is what heats a servo). ``*_time_at_limit`` is the share of time that joint spent at the limit.
        """
        keep = mask & ~result["fell"]
        if not keep.any():
            return {}
        torque_rms = result["torque_rms"][keep].mean(dim=0)
        speed_rms = result["speed_rms"][keep].mean(dim=0)
        torque_joint = int(torque_rms.argmax())
        speed_joint = int(speed_rms.argmax())
        return {
            "torque_load": round(float(torque_rms[torque_joint]), 3),
            "torque_rms_nm": round(float(torque_rms[torque_joint] * torque_limit[torque_joint]), 3),
            "torque_limit_nm": round(float(torque_limit[torque_joint]), 3),
            "torque_time_at_limit": round(float(result["torque_maxed"][keep].mean(dim=0).max()), 3),
            "torque_joint": leg_names[torque_joint],
            "speed_load": round(float(speed_rms[speed_joint]), 3),
            "speed_time_at_limit": round(float(result["speed_maxed"][keep].mean(dim=0).max()), 3),
            "speed_joint": leg_names[speed_joint],
        }

    def group_of(count: int) -> torch.Tensor:
        return all_envs % count

    report: dict = {"robots": num_envs, "pass_share": PASS, "walk_speed": WALK_SPEED, "trained_commands": vars(P.commands)}

    # -- speed ----------------------------------------------------------------------------------------
    conditions = (
        [("forward", v, (v, 0.0, 0.0)) for v in FORWARD]
        + [("backward", v, (-v, 0.0, 0.0)) for v in BACKWARD]
        + [("sideways", v, (0.0, v, 0.0)) for v in SIDEWAYS]
        + [("turning", v, (0.0, 0.0, v)) for v in TURNING]
    )
    group = group_of(len(conditions))
    commands = torch.tensor([c[2] for c in conditions], device=device)[group]
    result = run(commands, seconds=12.0, settle=3.0)
    axis_index = {"forward": 0, "backward": 0, "sideways": 1, "turning": 2}
    rows = []
    for i, (kind, value, _) in enumerate(conditions):
        mask = group == i
        up = mask & ~result["fell"]
        achieved = float(result["mean_vel"][up, axis_index[kind]].mean().abs()) if up.any() else 0.0
        rows.append(
            {
                "kind": kind,
                "commanded": value,
                "achieved": round(achieved, 3),
                "stayed_up": round(float((~result["fell"][mask]).float().mean()), 3),
                "servo": servo_use(result, mask),
            }
        )
    report["speed"] = rows
    report["top_speed"] = {
        kind: max((r["achieved"] for r in rows if r["kind"] == kind and r["stayed_up"] >= PASS), default=0.0)
        for kind in ("forward", "backward", "sideways", "turning")
    }
    trained_forward = max(P.commands.forward_speed)
    in_range = torch.tensor(
        [kind == "forward" and value <= trained_forward + 1e-6 for kind, value, _ in conditions], device=device
    )[group]
    report["servo_normal_walking"] = servo_use(result, in_range)

    # -- push -----------------------------------------------------------------------------------------
    group = group_of(len(PUSHES))
    strength = torch.tensor(PUSHES, device=device)[group]
    angle = torch.rand(num_envs, device=device) * 2.0 * torch.pi
    shove = torch.stack((strength * torch.cos(angle), strength * torch.sin(angle)), dim=1)
    walk = torch.tensor([WALK_SPEED, 0.0, 0.0], device=device).repeat(num_envs, 1)
    push_step = int(3.0 / dt)

    def push(step: int):
        if step == push_step:
            velocity = robot.data.root_vel_w.torch.clone()
            velocity[:, :2] += shove
            robot.write_root_velocity_to_sim_index(root_velocity=velocity, env_ids=all_envs)

    result = run(walk, seconds=8.0, settle=0.0, on_step=push)
    rows = [
        {"push": value, "stayed_up": round(float((~result["fell"][group == i]).float().mean()), 3)}
        for i, value in enumerate(PUSHES)
    ]
    report["push"] = rows
    report["push_limit"] = largest_passing(rows, "push")

    # -- payload --------------------------------------------------------------------------------------
    group = group_of(len(PAYLOADS))
    extra = torch.tensor(PAYLOADS, device=device)[group]
    original = robot.data.body_mass.torch.clone()
    loaded = original.clone()
    loaded[:, trunk_ids] += extra.unsqueeze(-1)
    robot.set_masses_index(masses=loaded[:, trunk_ids], body_ids=trunk_ids, env_ids=all_envs)
    result = run(walk, seconds=10.0, settle=3.0)
    robot.set_masses_index(masses=original[:, trunk_ids], body_ids=trunk_ids, env_ids=all_envs)
    rows = []
    for i, value in enumerate(PAYLOADS):
        mask = group == i
        up = mask & ~result["fell"]
        rows.append(
            {
                "payload": value,
                "stayed_up": round(float((~result["fell"][mask]).float().mean()), 3),
                "achieved": round(float(result["mean_vel"][up, 0].mean()), 3) if up.any() else 0.0,
                "servo": servo_use(result, mask),
            }
        )
    report["payload"] = rows
    # carrying a load only counts if the robot still walks at a useful share of the commanded speed
    walking = [dict(r, stayed_up=r["stayed_up"] if r["achieved"] >= KEEP_SPEED * WALK_SPEED else 0.0) for r in rows]
    report["payload_limit"] = largest_passing(walking, "payload")
    report["robot_mass"] = round(float(original[0].sum()), 3)
    return report


def largest_passing(rows: list[dict], key: str) -> float:
    """Largest value such that it and every smaller value passed."""
    best = 0.0
    for row in rows:
        if row["stayed_up"] < PASS:
            break
        best = row[key]
    return best


def print_summary(report: dict) -> None:
    top = report["top_speed"]
    servo = report.get("servo_normal_walking", {})
    print("\n[capability] ===== summary =====")
    print(f"[capability] robot mass            {report['robot_mass']} kg")
    print(f"[capability] top forward speed     {top['forward']} m/s")
    print(f"[capability] top backward speed    {top['backward']} m/s")
    print(f"[capability] top sideways speed    {top['sideways']} m/s")
    print(f"[capability] top turning rate      {top['turning']} rad/s")
    print(f"[capability] push it survives      {report['push_limit']} m/s")
    print(f"[capability] payload it carries    {report['payload_limit']} kg")
    if servo:
        print(f"[capability] servo torque load     {servo['torque_load']:.0%} of limit, at the limit "
              f"{servo['torque_time_at_limit']:.0%} of the time ({servo['torque_joint']})")
        print(f"[capability] servo speed load      {servo['speed_load']:.0%} of limit, at the limit "
              f"{servo['speed_time_at_limit']:.0%} of the time ({servo['speed_joint']})")

if __name__ == "__main__":
    raise SystemExit(main())
