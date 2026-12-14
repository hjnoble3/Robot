"""Transition test (stage 3): can a trained Open Duck policy start, walk slowly, turn and stop cleanly?

Every robot follows the same timeline on a flat floor:

    0 - 3 s    told to stand
    3 - 8 s    given its group's command (a slow walk, a sidestep, a turn on the spot, ...)
    8 - 14 s   told to stand again

and each group of robots gets a different command. Reported per group:

* stayed_up    share of robots that never fell
* start_s      time from the command until the robot reaches 70% of the asked speed (median)
* tracking     speed actually held over the last 3 s of the command, as a share of the asked speed (allowed error: 30%, or 0.04 m/s if larger)
* stop_s       time from the stop command until the robot is still and stays still (mean)
* stop_cm      how far it travelled after the stop command (mean)
* still_end    share of robots standing still with both feet down over the last 2 s

Stage-3 pass marks are in ``PASS_MARKS``. Usage (from the project folder; ``duck.ps1 transition`` wraps this)::

    uv run --extra isaacsim python scripts/transition_test.py --task <task> --checkpoint <model.pt> \
        --out transition.json physics=isaacsim_physx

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

# name -> (forward [m/s], sideways [m/s], turn [rad/s])
COMMANDS = {
    "forward 0.1": (0.1, 0.0, 0.0),
    "forward 0.2": (0.2, 0.0, 0.0),
    "forward 0.3": (0.3, 0.0, 0.0),
    "forward 0.6": (0.6, 0.0, 0.0),
    "backward 0.1": (-0.1, 0.0, 0.0),
    "left 0.1": (0.0, 0.1, 0.0),
    "right 0.1": (0.0, -0.1, 0.0),
    "turn left 0.5": (0.0, 0.0, 0.5),
    "turn right 0.5": (0.0, 0.0, -0.5),
    "forward 0.3 + turn 0.5": (0.3, 0.0, 0.5),
}
ROBOTS_PER_GROUP = 100
GO_AT = 3.0  # [s]
STOP_AT = 8.0  # [s]
SECONDS = 14.0
TRACK_WINDOW = 3.0  # [s] at the end of the command, used for "tracking"
STILL_SPEED = 0.05  # [m/s]
STILL_TURN = 0.15  # [rad/s]
REACHED = 0.7  # share of the asked speed that counts as "started"
# Allowed speed error: 30% of the asked speed, but never less than 0.04 m/s. Without that floor a 0.1 m/s
# command failed for being 0.03 m/s off, which is too small to matter. Turn rates use the 30% alone.
TRACK_SHARE = 0.3
TRACK_FLOOR = 0.04  # [m/s]


def tracking_miss(tracking: float, asked: float, is_turn: bool) -> float:
    """Speed error divided by the allowed error; at or below 1.0 is within the mark."""
    allowed = TRACK_SHARE * asked if is_turn else max(TRACK_SHARE * asked, TRACK_FLOOR)
    return abs(tracking - 1.0) * asked / allowed

# Stage-3 pass marks, applied to every group (the worst group decides).
# They are set in policies/walker.toml (stage s3). tracking_miss is the speed error as a share of what is
# allowed (see TRACK_SHARE, TRACK_FLOOR).
from policy_file import stage_marks  # noqa: E402

PASS_MARKS = stage_marks("walker", "s3", prefix="transition_")


def main() -> int:
    own = argparse.ArgumentParser(add_help=False)
    own.add_argument("--out", required=True, help="Path of the JSON report to write.")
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

    args_cli = backend._parse_args(["--num_envs", str(len(COMMANDS) * ROBOTS_PER_GROUP), *rest])
    installed_version = check_rsl_rl_version()
    env_cfg, agent_cfg = resolve_task_config(args_cli.task, args_cli.agent, play_mode=True)

    # Commands are scripted below, so switch off the training-time randomness that would blur them.
    # Sensor noise and per-robot ground friction stay on.
    env_cfg.events.push_robot = None
    env_cfg.events.base_external_force_torque = None
    env_cfg.events.add_base_mass = None
    env_cfg.episode_length_s = 1.0e5
    command_cfg = env_cfg.commands.base_velocity
    command_cfg.resampling_time_range = (1.0e6, 1.0e6)
    command_cfg.rel_standing_envs = 1.0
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
            report = run_trial(env, policy)
            report["label"] = own_args.label
            report["checkpoint"] = str(checkpoint)
            with open(own_args.out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
            print_summary(report)
            print(f"[transition] report written to {own_args.out}", flush=True)
        except Exception:
            traceback.print_exc()
            print("[transition] FAILED", flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            raise
        finally:
            close_env(env)
    return 0


def run_trial(env, policy) -> dict:
    """Run the stand - command - stand timeline and return the measurements per group."""
    from open_duck_lab.assets.open_duck_mini import FOOT_BODIES

    base = env.unwrapped
    device = base.device
    num_envs = base.num_envs
    dt = base.step_dt
    robot = base.scene["robot"]
    contact_sensor = base.scene.sensors["contact_forces"]
    command_term = base.command_manager.get_term("base_velocity")
    foot_ids, _ = contact_sensor.find_bodies(FOOT_BODIES)
    names = list(COMMANDS)
    group = torch.arange(num_envs, device=device) % len(names)
    asked = torch.tensor([COMMANDS[n] for n in names], device=device)[group]  # (num_envs, 3)
    wrap = lambda a: torch.atan2(torch.sin(a), torch.cos(a))  # noqa: E731

    def hold_commands(go: bool):
        command_term.is_heading_env[:] = False
        command_term.is_standing_env[:] = not go
        command_term.vel_command_b[:] = asked if go else 0.0

    env.reset()
    hold_commands(False)
    obs = env.get_observations()
    fell = torch.zeros(num_envs, dtype=torch.bool, device=device)
    zeros = lambda *shape: torch.zeros(num_envs, *shape, device=device)  # noqa: E731
    # which part of the command each robot is scored on: its largest component, scaled so they compare
    scale = torch.tensor([1.0, 1.0, 0.2], device=device)  # 1 rad/s of turning weighs like 0.2 m/s
    axis = (asked.abs() * scale).argmax(dim=1)
    asked_main = asked.gather(1, axis.unsqueeze(1)).squeeze(1)
    start_s = torch.full((num_envs,), float("nan"), device=device)
    track_sum, track_n = zeros(3), 0
    last_moving = torch.full((num_envs,), STOP_AT, device=device)  # last time it was not still, after the stop
    stop_from = robot.data.root_pos_w.torch[:, :2].clone()
    position = stop_from.clone()
    planted_end, end_n = zeros(), 0
    speed_end = zeros()
    heading_prev = robot.data.heading_w.torch.clone()

    for step in range(int(SECONDS / dt)):
        t = step * dt
        go = GO_AT <= t < STOP_AT
        hold_commands(go)
        with torch.inference_mode():
            obs, _, dones, _ = env.step(policy(obs))
            policy.reset(dones)
        hold_commands(go)
        fell |= base.termination_manager.terminated.clone()
        up = ~fell
        heading = robot.data.heading_w.torch.clone()
        turn_rate = wrap(heading - heading_prev) / dt
        heading_prev = heading
        velocity = torch.cat((robot.data.root_lin_vel_b.torch[:, :2], turn_rate.unsqueeze(1)), dim=1)
        position[up] = robot.data.root_pos_w.torch[up, :2]
        down = contact_sensor.data.current_contact_time.torch[:, foot_ids] > 0.0
        if go:
            now_main = velocity.gather(1, axis.unsqueeze(1)).squeeze(1)
            reached = (now_main / asked_main > REACHED) & start_s.isnan() & up
            start_s[reached] = t - GO_AT
            if t >= STOP_AT - TRACK_WINDOW:
                track_sum += velocity * up.unsqueeze(1)
                track_n += 1
            stop_from[up] = position[up]
        elif t >= STOP_AT:
            moving = (velocity[:, :2].norm(dim=1) > STILL_SPEED) | (velocity[:, 2].abs() > STILL_TURN) | ~down.all(dim=1)
            last_moving[moving & up] = t + dt
            if t >= SECONDS - 2.0:
                planted_end += down.all(dim=1) * up
                speed_end += velocity[:, :2].norm(dim=1) * up
                end_n += 1

    tracked = (track_sum / max(track_n, 1)).gather(1, axis.unsqueeze(1)).squeeze(1) / asked_main
    stop_s = last_moving - STOP_AT
    stop_cm = 100.0 * (position - stop_from).norm(dim=1)
    still_end = up & (speed_end / max(end_n, 1) < STILL_SPEED) & (planted_end / max(end_n, 1) >= 0.98)

    rows = []
    for i, name in enumerate(names):
        mask = group == i
        keep = mask & ~fell
        row = {"command": name, "robots": int(mask.sum()), "stayed_up": round(float((~fell[mask]).float().mean()), 3)}
        row["still_end"] = round(float(still_end[mask].float().mean()), 3)
        if keep.any():
            started = start_s[keep]
            started = started[~started.isnan()]
            row.update(
                {
                    "started": round(float(len(started)) / float(keep.sum()), 3),
                    "start_s": round(float(started.median()), 2) if len(started) else None,
                    "tracking": round(float(tracked[keep].mean()), 3),
                    "asked": round(float(asked_main[mask][0].abs()), 3),
                    "is_turn": bool(axis[mask][0] == 2),
                    "stop_s": round(float(stop_s[keep].mean()), 2),
                    "stop_s_worst": round(float(stop_s[keep].quantile(0.95)), 2),
                    "stop_cm": round(float(stop_cm[keep].mean()), 1),
                }
            )
        if "tracking" in row:
            row["tracking_miss"] = round(tracking_miss(row["tracking"], row["asked"], row["is_turn"]), 3)
        rows.append(row)

    worst = {
        "tracking_miss": max(r.get("tracking_miss", 9.9) for r in rows),
        "stayed_up": min(r["stayed_up"] for r in rows),
        "tracking_low": min(r.get("tracking", 0.0) for r in rows),
        "tracking_high": max(r.get("tracking", 9.9) for r in rows),
        "stop_s": max(r.get("stop_s", 99.0) for r in rows),
        "still_end": min(r["still_end"] for r in rows),
    }
    checks = {}
    for key, (op, mark) in PASS_MARKS.items():
        value = worst[key]
        checks[key] = {"value": value, "mark": f"{op} {mark}", "pass": bool(value >= mark if op == ">=" else value <= mark)}
    return {
        "robots": num_envs,
        "timeline": {"go_at": GO_AT, "stop_at": STOP_AT, "seconds": SECONDS},
        "rows": rows,
        "stage_3": {"pass": all(c["pass"] for c in checks.values()), "checks": checks},
    }


def print_summary(report: dict) -> None:
    print("[transition] ===== summary =====", flush=True)
    print("[transition] command                    up  started  start[s]  tracking  stop[s]  worst[s]  stop[cm]  still at end")
    for r in report["rows"]:
        if "tracking" not in r:
            print(f"[transition] {r['command']:<24} {100 * r['stayed_up']:>4.0f}%", flush=True)
            continue
        start = f"{r['start_s']:.2f}" if r["start_s"] is not None else "never"
        print(
            f"[transition] {r['command']:<24} {100 * r['stayed_up']:>4.0f}%  {100 * r['started']:>5.0f}%  {start:>8}  {100 * r['tracking']:>7.0f}%"
            f"  {r['stop_s']:>7.2f}  {r['stop_s_worst']:>8.2f}  {r['stop_cm']:>8.1f}  {100 * r['still_end']:>10.0f}%",
            flush=True,
        )
    stage = report["stage_3"]
    marks = ", ".join(f"{k} {c['value']} ({c['mark']}) {'ok' if c['pass'] else 'MISS'}" for k, c in stage["checks"].items())
    print(f"[transition] stage 3 (starts, stops, turns): {'PASS' if stage['pass'] else 'NOT YET'} - {marks}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
