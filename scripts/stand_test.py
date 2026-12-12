"""Standing test: how well does a trained Open Duck policy stand still?

Every robot is told to stand (zero speed command) for 12 s on flat ground. The robots are split into groups,
one condition each:

* still    - nothing else happens. This is the stage-1 pass mark.
* payload  - extra mass bolted to the body [kg].
* shove    - a sudden sideways-or-any-direction change of body velocity [m/s] at 4 s (stage 2: standing, bumped).

Measured from 2 s to the end, over the robots that stayed up:

* drift          how far the body moved [cm] and turned [deg]
* feet planted   share of the time both feet are on the ground, and foot lift-offs per robot
* tilt, sway     mean lean of the body [deg] and RMS roll/pitch rate [deg/s]
* servo effort   RMS torque of the hardest-working leg servo as a share of its limit, and the RMS torque
                 summed over the ten leg servos [N*m] (what heats the servos and drains the battery)
* settled        for shoves: share of robots that are up and still (under 5 cm/s) over the last 2 s

Usage (from the project folder; ``duck.ps1 stand`` wraps this)::

    uv run --extra isaacsim python scripts/stand_test.py --task <task> --checkpoint <model.pt> \
        --out stand.json physics=isaacsim_physx

The settings file in use (``OPEN_DUCK_PARAMS`` or ``duck_params.toml``) must match the one the checkpoint
was trained with.
"""

import os

os.environ["OPEN_DUCK_FLAT"] = "1"  # measure on a flat floor whatever ground the policy was trained on

import warp as wp

wp.config.enable_backward = False

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402

import torch  # noqa: E402

PAYLOADS = [0.5, 1.0, 2.0, 3.0]  # [kg]
SHOVES = [0.2, 0.4, 0.6, 0.8, 1.0]  # [m/s]
ROBOTS_PER_GROUP = 100
SECONDS = 12.0
SETTLE = 2.0  # [s] ignored at the start while the robot settles from its reset pose
SHOVE_AT = 4.0  # [s]
STILL_SPEED = 0.05  # [m/s] a robot slower than this over the last 2 s counts as still again

# Heading hold (--face-back): a small controller outside the policy. When the robot faces more than START away
# from where it faced at the start, it is given a turn command until it is within STOP again. On a real robot
# the heading would come from the IMU's gyro (or a compass or the camera); the policy itself is unchanged.
FACE_BACK = False
FACE_START = math.radians(3.0)
FACE_STOP = math.radians(1.0)
FACE_GAIN = 2.0  # [1/s] turn rate asked for per radian of error
FACE_MIN_RATE, FACE_MAX_RATE = 0.3, 0.8  # [rad/s] below about 0.2 rad/s the policy treats a command as "stand"

# Stage-1 pass marks for the "still" group. The servo figure is a rule of thumb: hobby servos overheat when
# held much above a third of their stall torque.
PASS_MARKS = {
    "stayed_up": (">=", 0.99),
    "drift_cm": ("<=", 2.0),
    "turn_deg": ("<=", 1.0),
    "feet_planted": (">=", 0.98),
    "servo_load": ("<=", 0.35),
}


def main() -> int:
    own = argparse.ArgumentParser(add_help=False)
    own.add_argument("--out", required=True, help="Path of the JSON report to write.")
    own.add_argument("--label", default="", help="Name of this design variant, stored in the report.")
    own.add_argument("--face-back", action="store_true", help="Turn back to the starting heading after a shove.")
    own_args, rest = own.parse_known_args(sys.argv[1:])
    global FACE_BACK, SECONDS
    FACE_BACK = own_args.face_back
    if FACE_BACK:
        SECONDS = 16.0  # leave time to turn back after the recovery steps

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

    groups = [("still", 0.0)] + [("payload", v) for v in PAYLOADS] + [("shove", v) for v in SHOVES]
    args_cli = backend._parse_args(["--num_envs", str(len(groups) * ROBOTS_PER_GROUP), *rest])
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
            report = run_trial(env, policy, groups)
            report["label"] = own_args.label
            report["face_back"] = FACE_BACK
            report["checkpoint"] = str(checkpoint)
            with open(own_args.out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
            print_summary(report)
            print(f"[stand] report written to {own_args.out}", flush=True)
        except Exception:
            traceback.print_exc()
            print("[stand] FAILED", flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            raise
        finally:
            close_env(env)
    return 0


def run_trial(env, policy, groups: list) -> dict:
    """Stand every robot under its group's condition and return the measurements."""
    from open_duck_lab.assets.open_duck_mini import BASE_BODY, FOOT_BODIES, KNEE_TORQUE_LIMIT, LEG_JOINTS
    from open_duck_lab.params import P

    base = env.unwrapped
    device = base.device
    num_envs = base.num_envs
    dt = base.step_dt
    robot = base.scene["robot"]
    contact_sensor = base.scene.sensors["contact_forces"]
    command_term = base.command_manager.get_term("base_velocity")
    all_envs = torch.arange(num_envs, device=device)
    leg_ids, leg_names = robot.find_joints(LEG_JOINTS)
    trunk_ids, _ = robot.find_bodies(BASE_BODY)
    foot_ids, _ = contact_sensor.find_bodies(FOOT_BODIES)
    is_knee = torch.tensor(["knee" in name for name in leg_names], device=device)
    torque_limit = torch.where(is_knee, float(KNEE_TORQUE_LIMIT), float(P.servo.torque_limit))

    group = all_envs % len(groups)
    payload = torch.tensor([v if kind == "payload" else 0.0 for kind, v in groups], device=device)[group]
    shove_speed = torch.tensor([v if kind == "shove" else 0.0 for kind, v in groups], device=device)[group]
    angle = torch.rand(num_envs, device=device) * 2.0 * torch.pi
    shove = torch.stack((shove_speed * torch.cos(angle), shove_speed * torch.sin(angle)), dim=1)

    loaded = robot.data.body_mass.torch.clone()
    loaded[:, trunk_ids] += payload.unsqueeze(-1)
    robot.set_masses_index(masses=loaded[:, trunk_ids], body_ids=trunk_ids, env_ids=all_envs)

    hold = {"target": None, "turning": torch.zeros(num_envs, dtype=torch.bool, device=device)}

    def hold_commands():
        command_term.is_standing_env[:] = True
        command_term.is_heading_env[:] = False
        command_term.vel_command_b[:] = 0.0
        if hold["target"] is None:
            return
        error = torch.atan2(
            torch.sin(hold["target"] - robot.data.heading_w.torch), torch.cos(hold["target"] - robot.data.heading_w.torch)
        )
        turning = (hold["turning"] & (error.abs() > FACE_STOP)) | (error.abs() > FACE_START)
        hold["turning"] = turning
        rate = torch.sign(error) * (FACE_GAIN * error.abs()).clamp(FACE_MIN_RATE, FACE_MAX_RATE)
        command_term.vel_command_b[:, 2] = torch.where(turning, rate, torch.zeros_like(rate))
        command_term.is_standing_env[:] = ~turning

    env.reset()
    hold_commands()
    obs = env.get_observations()
    fell = torch.zeros(num_envs, dtype=torch.bool, device=device)
    zeros = lambda *shape: torch.zeros(num_envs, *shape, device=device)  # noqa: E731
    position = robot.data.root_pos_w.torch[:, :2].clone()  # last position while still up
    start = position.clone()  # position at the start of the measured window
    robot_foot_ids, _ = robot.find_bodies(FOOT_BODIES)
    yaw_joint_ids = [leg_ids[i] for i, name in enumerate(leg_names) if "yaw" in name]
    wrap = lambda a: torch.atan2(torch.sin(a), torch.cos(a))  # noqa: E731
    heading = robot.data.heading_w.torch.clone()  # last heading while still up
    heading_start, heading_mid = heading.clone(), heading.clone()
    feet = robot.data.body_pos_w.torch[:, robot_foot_ids, :2].clone()
    feet_start = feet.clone()
    hip_yaw = robot.data.joint_pos.torch[:, yaw_joint_ids].clone()
    hip_yaw_start = hip_yaw.clone()
    half_time = SETTLE + (SECONDS - SETTLE) / 2.0
    turn_peak = torch.zeros(num_envs, device=device)  # furthest it faced away from the start [rad]
    yaw, planted, lift_offs, tilt, sway_sq, late_speed = zeros(), zeros(), zeros(), zeros(), zeros(), zeros()
    torque_sq = zeros(len(leg_ids))
    was_down = torch.ones(num_envs, len(foot_ids), dtype=torch.bool, device=device)
    samples = late_samples = 0
    steps = int(SECONDS / dt)
    for step in range(steps):
        t = step * dt
        if step == int(SHOVE_AT / dt):
            velocity = robot.data.root_vel_w.torch.clone()
            velocity[:, :2] += shove
            robot.write_root_velocity_to_sim_index(root_velocity=velocity, env_ids=all_envs)
        with torch.inference_mode():
            obs, _, dones, _ = env.step(policy(obs))
            policy.reset(dones)
        hold_commands()
        fell |= base.termination_manager.terminated.clone()
        up = ~fell
        position[up] = robot.data.root_pos_w.torch[up, :2]
        heading[up] = robot.data.heading_w.torch[up]
        feet[up] = robot.data.body_pos_w.torch[up][:, robot_foot_ids, :2]
        hip_yaw[up] = robot.data.joint_pos.torch[up][:, yaw_joint_ids]
        if t < SETTLE:
            start[up] = position[up]
            heading_start[up] = heading[up]
            feet_start[up] = feet[up]
            hip_yaw_start[up] = hip_yaw[up]
            continue
        if FACE_BACK and hold["target"] is None:
            hold["target"] = heading_start.clone()
        turn_peak = torch.maximum(turn_peak, wrap(heading - heading_start).abs())
        if t < half_time:
            heading_mid[up] = heading[up]
        down = contact_sensor.data.current_contact_time.torch[:, foot_ids] > 0.0
        lift_offs += (was_down & ~down).sum(dim=1) * up
        was_down = down
        planted += down.all(dim=1) * up
        ang_vel = robot.data.root_ang_vel_b.torch
        yaw += ang_vel[:, 2] * dt * up
        sway_sq += (ang_vel[:, :2] ** 2).sum(dim=1) * up
        gravity_z = robot.data.projected_gravity_b.torch[:, 2].clamp(-1.0, 1.0)
        tilt += torch.acos(-gravity_z) * up
        torque_sq += robot.data.applied_torque.torch[:, leg_ids] ** 2 * up.unsqueeze(-1)
        samples += 1
        if t >= SECONDS - 2.0:
            late_speed += robot.data.root_lin_vel_b.torch[:, :2].norm(dim=1) * up
            late_samples += 1
    count = max(samples, 1)
    torque_rms = (torque_sq / count).sqrt()  # [N*m] per joint
    still_again = (~fell) & (late_speed / max(late_samples, 1) < STILL_SPEED)
    drift = (position - start).norm(dim=1)
    turn = wrap(heading - heading_start)  # true change of heading [rad], signed
    turn_late = wrap(heading - heading_mid)  # the part of it that happened in the second half
    foot_slip = (feet - feet_start).norm(dim=2).mean(dim=1)  # how far the feet moved over the floor [m]
    hip_twist = (hip_yaw - hip_yaw_start).abs().mean(dim=1)  # how far the hip-yaw joints moved [rad]

    rows = []
    for i, (kind, value) in enumerate(groups):
        mask = group == i
        keep = mask & ~fell
        row = {"kind": kind, "value": value, "robots": int(mask.sum())}
        row["stayed_up"] = round(float((~fell[mask]).float().mean()), 3)
        row["settled"] = round(float(still_again[mask].float().mean()), 3)
        if keep.any():
            load = (torque_rms[keep].mean(dim=0) / torque_limit)
            joint = int(load.argmax())
            row.update(
                {
                    "drift_cm": round(100.0 * float(drift[keep].mean()), 2),
                    "turn_deg": round(math.degrees(float(turn[keep].abs().mean())), 2),
                    "turn_peak_deg": round(math.degrees(float(turn_peak[keep].mean())), 2),
                    "turn_within_3deg": round(float((turn[keep].abs() < math.radians(3.0)).float().mean()), 3),
                    "turn_signed_deg": round(math.degrees(float(turn[keep].mean())), 2),
                    "turn_late_deg": round(math.degrees(float(turn_late[keep].abs().mean())), 2),
                    "turn_gyro_deg": round(math.degrees(float(yaw[keep].abs().mean())), 2),
                    "foot_slip_cm": round(100.0 * float(foot_slip[keep].mean()), 2),
                    "hip_yaw_deg": round(math.degrees(float(hip_twist[keep].mean())), 2),
                    "feet_planted": round(float((planted[keep] / count).mean()), 3),
                    "lift_offs": round(float(lift_offs[keep].mean()), 2),
                    "tilt_deg": round(math.degrees(float((tilt[keep] / count).mean())), 2),
                    "sway_deg_s": round(math.degrees(float((sway_sq[keep] / count).mean().sqrt())), 2),
                    "servo_load": round(float(load[joint]), 3),
                    "servo_joint": leg_names[joint],
                    "torque_sum_nm": round(float(torque_rms[keep].mean(dim=0).sum()), 2),
                }
            )
        rows.append(row)

    still = rows[0]
    checks = {}
    for key, (op, mark) in PASS_MARKS.items():
        value = still.get(key)
        ok = value is not None and (value >= mark if op == ">=" else value <= mark)
        checks[key] = {"value": value, "mark": f"{op} {mark}", "pass": bool(ok)}
    return {
        "robots": num_envs,
        "seconds": SECONDS,
        "robot_mass": round(float(robot.data.body_mass.torch[0].sum() - payload[0]), 3),
        "rows": rows,
        "stage_1": {"pass": all(c["pass"] for c in checks.values()), "checks": checks},
        "shove_limit": max((r["value"] for r in rows if r["kind"] == "shove" and r["settled"] >= 0.9), default=0.0),
        "payload_limit": max((r["value"] for r in rows if r["kind"] == "payload" and r["stayed_up"] >= 0.9), default=0.0),
    }


def print_summary(report: dict) -> None:
    print("[stand] ===== summary =====", flush=True)
    print("[stand] condition       up  settled  drift[cm] turn[deg] planted lift-offs tilt[deg] sway[deg/s]  busiest servo   sum[N*m]")
    for r in report["rows"]:
        name = f"{r['kind']} {r['value']:g}" if r["kind"] != "still" else "still"
        if "drift_cm" not in r:
            print(f"[stand] {name:<12} {100 * r['stayed_up']:>5.0f}%  {100 * r['settled']:>5.0f}%", flush=True)
            continue
        print(
            f"[stand] {name:<12} {100 * r['stayed_up']:>5.0f}%  {100 * r['settled']:>5.0f}%  {r['drift_cm']:>8.1f} {r['turn_deg']:>9.1f}"
            f" {100 * r['feet_planted']:>6.0f}% {r['lift_offs']:>9.1f} {r['tilt_deg']:>9.1f} {r['sway_deg_s']:>10.1f}"
            f"   {r['servo_joint']} {100 * r['servo_load']:.0f}%   {r['torque_sum_nm']:>6.2f}",
            flush=True,
        )
    print(f"[stand] facing after a shove (heading hold {'ON' if report.get('face_back') else 'off'}):", flush=True)
    for r in report["rows"]:
        if r["kind"] == "shove" and "turn_deg" in r:
            print(
                f"[stand]   shove {r['value']:g} m/s: turned up to {r['turn_peak_deg']} deg, ends {r['turn_deg']} deg off,"
                f" {100 * r['turn_within_3deg']:.0f}% end within 3 deg, drift {r['drift_cm']} cm",
                flush=True,
            )
    s = report["rows"][0]
    if "turn_deg" in s:
        print(
            f"[stand] turning while still: {s['turn_deg']} deg in total (signed {s['turn_signed_deg']}), {s['turn_late_deg']} deg of it in"
            f" the second half; feet slid {s['foot_slip_cm']} cm; hip-yaw joints moved {s['hip_yaw_deg']} deg",
            flush=True,
        )
    stage = report["stage_1"]
    marks = ", ".join(f"{k} {c['value']} ({c['mark']}) {'ok' if c['pass'] else 'MISS'}" for k, c in stage["checks"].items())
    print(f"[stand] stage 1 (standing still): {'PASS' if stage['pass'] else 'NOT YET'} - {marks}", flush=True)
    print(f"[stand] settles after a shove of up to {report['shove_limit']} m/s; stands with up to {report['payload_limit']} kg", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
