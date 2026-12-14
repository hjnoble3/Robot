"""Get-up test (stage 5): can a trained get-up policy stand the Open Duck up from wherever it lands?

Drops 1,000 robots onto a flat floor in random orientations with their legs in random poses (the same start
the policy trained on), lets the policy run for 8 s, and reports by how each robot was lying when it landed:

* standing     share of robots standing at the end: body level, at standing height, both feet down, still
* time_s       how long the ones that made it took, from the drop until they were standing for good (median)
* servo        busiest servo: its average torque as a share of its limit, and the share of time at its limit

The stage-5 pass mark is 90% of all robots standing at the end. Usage (``.\\duck.ps1 getup test`` runs it)::

    uv run --extra isaacsim python duck_rl/tests/getup_test.py getup [run folder]

The policy name is the only argument needed. The task, the checkpoint (the best run unless one is named), the
settings it was trained with and this test's own numbers (``[getup.tests.getup]``) all come from
``duck.toml`` and the run folder. The report is written to ``<run folder>/getup.json``.
"""

import warp as wp

wp.config.enable_backward = False

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402

import torch  # noqa: E402

from duck_rl.policy_file import stage_marks, test_setup  # noqa: E402

# Run as:  getup_test.py <policy> [run folder]. Every number below is in [getup.tests.getup] of duck.toml.
T = test_setup("getup")
ROBOTS = T["robots"]
SECONDS = T["seconds"]
LANDED_AT = T["landed_at"]
STILL_SPEED = T["still_speed"]
AT_LIMIT = T["at_limit"]
PASS_SHARE = stage_marks(os.environ["DUCK_POLICY"], "s5", prefix="getup_")["standing"][1]  # the stage's requirement


def main() -> int:
    own = argparse.ArgumentParser(add_help=False)  # filled in by test_setup
    own.add_argument("--out", required=True)
    own.add_argument("--label", default="")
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

    import duck_rl  # noqa: F401  (registers the duck tasks)

    args_cli = backend._parse_args(rest)
    installed_version = check_rsl_rl_version()
    env_cfg, agent_cfg = resolve_task_config(args_cli.task, args_cli.agent, play_mode=True)
    env_cfg.events.add_base_mass = None
    env_cfg.events.base_external_force_torque = None
    env_cfg.episode_length_s = 1.0e5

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
            print(f"[getup] report written to {own_args.out}", flush=True)
        except Exception:
            traceback.print_exc()
            print("[getup] FAILED", flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            raise
        finally:
            close_env(env)
    return 0


def run_trial(env, policy) -> dict:
    from duck_rl.getup_task import (
        GETUP_JOINTS,
        LYING_HEIGHT,
        STANDING_HEIGHT,
    )
    from duck_rl.params import P
    from duck_rl.robot import FOOT_BODIES, KNEE_TORQUE_LIMIT

    base = env.unwrapped
    device = base.device
    num_envs = base.num_envs
    dt = base.step_dt
    robot = base.scene["robot"]
    contact_sensor = base.scene.sensors["contact_forces"]
    foot_ids, _ = contact_sensor.find_bodies(FOOT_BODIES)
    joint_ids, joint_names = robot.find_joints(GETUP_JOINTS)
    is_knee = torch.tensor(["knee" in name for name in joint_names], device=device)
    torque_limit = torch.where(is_knee, float(KNEE_TORQUE_LIMIT), float(P.servo.torque_limit))

    env.reset()
    obs = env.get_observations()
    zeros = lambda *shape: torch.zeros(num_envs, *shape, device=device)  # noqa: E731
    lying = torch.zeros(num_envs, dtype=torch.long, device=device)
    kinds = ["on its feet", "on its front", "on its back", "on its side", "upside down", "in between"]
    last_not_standing = zeros()
    torque_sq, at_limit = zeros(len(joint_ids)), zeros(len(joint_ids))
    standing_end, end_n = zeros(), 0
    why = {k: zeros() for k in ("tall", "level", "feet_down", "still")}
    end_height, end_pose_dev, start_gravity_z = zeros(), zeros(), None
    steps = int(SECONDS / dt)
    for step in range(steps):
        t = step * dt
        with torch.inference_mode():
            obs, _, dones, _ = env.step(policy(obs))
            policy.reset(dones)
        gravity = robot.data.projected_gravity_b.torch
        if step == 0:
            start_gravity_z = gravity[:, 2].clone()
        if step == int(LANDED_AT / dt):
            lying[:] = 5
            lying[gravity[:, 2] < -0.8] = 0
            lying[gravity[:, 0] > 0.7] = 1  # gravity pointing out of its chest: face down
            lying[gravity[:, 0] < -0.7] = 2
            lying[gravity[:, 1].abs() > 0.7] = 3
            lying[gravity[:, 2] > 0.7] = 4
        height = robot.data.root_pos_w.torch[:, 2] - base.scene.env_origins[:, 2]
        tall = (height - LYING_HEIGHT) / (STANDING_HEIGHT - LYING_HEIGHT) > 0.85
        level = gravity[:, 2] < -0.94  # within about 20 degrees of level
        feet_down = (contact_sensor.data.current_contact_time.torch[:, foot_ids] > 0.0).all(dim=1)
        still = robot.data.root_lin_vel_b.torch[:, :2].norm(dim=1) < STILL_SPEED
        standing = tall & level & feet_down & still
        last_not_standing[~standing] = t + dt
        torque = robot.data.applied_torque.torch[:, joint_ids]
        torque_sq += torque**2
        at_limit += (torque.abs() > AT_LIMIT * torque_limit).float()
        if t >= SECONDS - 1.0:
            standing_end += standing.float()
            for k, v in (("tall", tall), ("level", level), ("feet_down", feet_down), ("still", still)):
                why[k] += v.float()
            end_height += height
            end_pose_dev += (robot.data.joint_pos.torch[:, joint_ids] - robot.data.default_joint_pos.torch[:, joint_ids]).abs().mean(dim=1)
            end_n += 1

    made_it = standing_end / max(end_n, 1) > 0.9
    torque_rms = (torque_sq / steps).sqrt()

    def row(name: str, mask: torch.Tensor) -> dict:
        r = {"lying": name, "robots": int(mask.sum())}
        if not mask.any():
            return r
        ok = mask & made_it
        r["standing"] = round(float(made_it[mask].float().mean()), 3)
        r["time_s"] = round(float(last_not_standing[ok].median()), 2) if ok.any() else None
        r["time_s_slowest"] = round(float(last_not_standing[ok].quantile(0.95)), 2) if ok.any() else None
        load = torque_rms[mask].mean(dim=0) / torque_limit
        joint = int(load.argmax())
        r["servo_joint"] = joint_names[joint]
        r["servo_load"] = round(float(load[joint]), 3)
        r["servo_time_at_limit"] = round(float((at_limit[mask] / steps).mean(dim=0).max()), 3)
        return r

    n = max(end_n, 1)
    last_second = {k: round(float((v / n).mean()), 3) for k, v in why.items()}
    last_second["height_m"] = round(float((end_height / n).mean()), 3)
    last_second["standing_height_m"] = STANDING_HEIGHT
    last_second["joint_offset_rad"] = round(float((end_pose_dev / n).mean()), 3)
    last_second["started_upright"] = round(float((start_gravity_z < -0.8).float().mean()), 3)
    print(f"[getup] last second, share of robots meeting each condition: {last_second}")
    rows = [row(name, lying == i) for i, name in enumerate(kinds)]
    everyone = row("all", torch.ones(num_envs, dtype=torch.bool, device=device))
    return {
        "robots": num_envs,
        "seconds": SECONDS,
        "rows": rows,
        "all": everyone,
        "last_second": last_second,
        "stage_5": {"pass": bool(everyone["standing"] >= PASS_SHARE), "standing": everyone["standing"], "mark": f">= {PASS_SHARE}"},
    }


def print_summary(report: dict) -> None:
    print("[getup] ===== summary =====", flush=True)
    print("[getup] landed           robots  standing  time[s]  slowest[s]  busiest servo (avg load, time at limit)")
    for r in [*report["rows"], report["all"]]:
        if "standing" not in r:
            print(f"[getup] {r['lying']:<15} {r['robots']:>6}", flush=True)
            continue
        time = f"{r['time_s']:.2f}" if r["time_s"] is not None else "-"
        slow = f"{r['time_s_slowest']:.2f}" if r["time_s_slowest"] is not None else "-"
        print(
            f"[getup] {r['lying']:<15} {r['robots']:>6}  {100 * r['standing']:>7.0f}%  {time:>7}  {slow:>10}"
            f"  {r['servo_joint']} {100 * r['servo_load']:.0f}%, {100 * r['servo_time_at_limit']:.0f}%",
            flush=True,
        )
    stage = report["stage_5"]
    print(
        f"[getup] stage 5 (get up): {'PASS' if stage['pass'] else 'NOT YET'} - {100 * stage['standing']:.0f}% standing"
        f" at the end (mark {stage['mark']})",
        flush=True,
    )


if __name__ == "__main__":
    sys.exit(main())
