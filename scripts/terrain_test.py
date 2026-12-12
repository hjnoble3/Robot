"""Terrain test: find where a trained Open Duck policy stops coping with difficult ground.

Builds one strip of test tiles, each a fixed difficulty of one kind of ground, and puts the same number of
robots on every tile:

* slope_down / slope_up   - walking down or up a ramp of a given angle [deg]
* stairs_down / stairs_up - steps of a given height [cm], 25 cm deep
* threshold               - a ridge of a given height [cm] across the path (door threshold, cable cover)
* rough                   - 15 cm blocks at random heights up to +/- the given value [cm]
* flat                    - the control

Two trials are run on every tile and written to a JSON report:

* walk  - walk forward for 10 s; reports the share that stayed up and how far they got.
* stand - walk for 4 s, then stand still for 6 s; reports the share that stayed up and how far they drifted
          while standing (a robot sliding down a ramp drifts).

``--friction`` sets the grip between the robot and the ground for the whole run (1.0 is rubber on a dry floor,
0.2 is close to a wet tile). ``--only flat`` keeps just the flat tile, for a quick slippery-floor check.

The policy has never seen anything but a flat hard floor and has no sensor for the ground ahead, so this
measures how much it copes with blind. Usage (from the project folder; ``terrain_test.ps1`` wraps this)::

    uv run --extra isaacsim python scripts/terrain_test.py --task <task> --checkpoint <model.pt> \
        --out terrain.json physics=isaacsim_physx

The settings file in use (``OPEN_DUCK_PARAMS`` or ``duck_params.toml``) must match the one the checkpoint
was trained with.
"""

import warp as wp

wp.config.enable_backward = False

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402

import torch  # noqa: E402

TILE = 10.0  # [m] side of one test tile
PLATFORM = 1.5  # [m] flat square in the middle of each tile where the robots start
ROBOTS_PER_TILE = 60
WALK_SPEED = 0.3  # [m/s] forward command; 10 s of it stays inside a tile
WALK_SECONDS = 10.0
STAND_AFTER = 4.0  # [s] of walking before the stand command in the stand trial
STAND_SECONDS = 6.0
PASS = 0.9  # share of robots that must stay up for a tile to count as "can do"
KEEP_PROGRESS = 0.6  # ...and they must cover this share of the distance covered on the flat tile
AT_LIMIT = 0.95  # a servo counts as "at its limit" above this fraction of its torque limit

# kind -> (unit, levels). Levels run from easy to hard and go well past what the robot is expected to manage.
LEVELS = {
    "flat": ("", [0.0]),
    "slope_down": ("deg", [5.0, 10.0, 15.0, 20.0, 25.0, 30.0]),
    "slope_up": ("deg", [5.0, 10.0, 15.0, 20.0, 25.0, 30.0]),
    "stairs_down": ("cm", [1.0, 2.0, 3.0, 4.0, 6.0, 8.0]),
    "stairs_up": ("cm", [1.0, 2.0, 3.0, 4.0, 6.0, 8.0]),
    "threshold": ("cm", [0.5, 1.0, 1.5, 2.0, 3.0, 4.0]),
    "rough": ("cm", [0.5, 1.0, 2.0, 3.0, 4.0]),
}


def build_tiles(only: list[str]):
    """Return (terrain generator config, list of (kind, level, unit)), one entry per tile."""
    import isaaclab.terrains as terrains

    tiles = []
    sub_terrains = {}
    for kind, (unit, levels) in LEVELS.items():
        if only and kind not in only:
            continue
        for level in levels:
            if kind == "flat":
                cfg = terrains.MeshPlaneTerrainCfg()
            elif kind in ("slope_down", "slope_up"):
                rise = math.tan(math.radians(level))  # the generator takes rise over run
                cls = terrains.HfPyramidSlopedTerrainCfg if kind == "slope_down" else terrains.HfInvertedPyramidSlopedTerrainCfg
                cfg = cls(slope_range=(rise, rise), platform_width=PLATFORM)
            elif kind in ("stairs_down", "stairs_up"):
                cls = terrains.MeshPyramidStairsTerrainCfg if kind == "stairs_down" else terrains.MeshInvertedPyramidStairsTerrainCfg
                cfg = cls(step_height_range=(level / 100.0, level / 100.0), step_width=0.25, platform_width=PLATFORM)
            elif kind == "threshold":
                cfg = terrains.MeshRailsTerrainCfg(
                    rail_height_range=(level / 100.0, level / 100.0), rail_thickness_range=(0.05, 0.05), platform_width=PLATFORM
                )
            else:  # rough
                cfg = terrains.MeshRandomGridTerrainCfg(
                    grid_width=0.15, grid_height_range=(level / 100.0, level / 100.0), platform_width=PLATFORM
                )
            cfg.proportion = 1.0
            sub_terrains[f"{kind}_{level:g}"] = cfg
            tiles.append((kind, level, unit))
    generator = terrains.TerrainGeneratorCfg(
        seed=0,
        curriculum=True,  # lays the sub-terrains out in order, one column each
        size=(TILE, TILE),
        border_width=2.0,
        num_rows=1,
        num_cols=len(tiles),
        horizontal_scale=0.1,
        vertical_scale=0.005,
        slope_threshold=None,
        sub_terrains=sub_terrains,
    )
    return generator, tiles


def main() -> int:
    own = argparse.ArgumentParser(add_help=False)
    own.add_argument("--out", required=True, help="Path of the JSON report to write.")
    own.add_argument("--only", default="", help="Comma-separated kinds of ground to keep (default: all).")
    own.add_argument("--friction", type=float, default=None, help="Grip between robot and ground for the whole run.")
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

    generator, tiles = build_tiles([k for k in own_args.only.split(",") if k])
    if not tiles:
        raise SystemExit(f"--only matched nothing; kinds are {', '.join(LEVELS)}")
    args_cli = backend._parse_args(["--num_envs", str(len(tiles) * ROBOTS_PER_TILE), *rest])
    installed_version = check_rsl_rl_version()
    env_cfg, agent_cfg = resolve_task_config(args_cli.task, args_cli.agent, play_mode=True)

    # swap the flat floor for the strip of test tiles
    env_cfg.scene.terrain.terrain_type = "generator"
    env_cfg.scene.terrain.terrain_generator = generator
    env_cfg.scene.terrain.max_init_terrain_level = None
    env_cfg.curriculum.terrain_levels = None  # robots stay on the tile they are given
    if own_args.friction is not None:
        # the ground has friction 1.0 and the two are multiplied, so this is the grip the feet get
        params = env_cfg.events.physics_material.params
        params["static_friction_range"] = (own_args.friction, own_args.friction)
        params["dynamic_friction_range"] = (0.8 * own_args.friction, 0.8 * own_args.friction)

    # Trial conditions are scripted below, so switch off the training-time randomness that would blur them.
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
            report = run_trials(env, policy, tiles)
            report["label"] = own_args.label
            report["friction"] = own_args.friction
            report["checkpoint"] = str(checkpoint)
            with open(own_args.out, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
            print_summary(report)
            print(f"[terrain] report written to {own_args.out}", flush=True)
        except Exception:
            traceback.print_exc()
            print("[terrain] FAILED", flush=True)
            sys.stdout.flush()
            sys.stderr.flush()
            raise
        finally:
            close_env(env)
    return 0


def run_trials(env, policy, tiles: list) -> dict:
    """Run the walk and stand trials on every tile and return the results."""
    from open_duck_lab.assets.open_duck_mini import KNEE_TORQUE_LIMIT, LEG_JOINTS
    from open_duck_lab.params import P

    base = env.unwrapped
    device = base.device
    num_envs = base.num_envs
    dt = base.step_dt
    robot = base.scene["robot"]
    terrain = base.scene.terrain
    command_term = base.command_manager.get_term("base_velocity")
    leg_ids, leg_names = robot.find_joints(LEG_JOINTS)
    is_knee = torch.tensor(["knee" in name for name in leg_names], device=device)
    torque_limit = torch.where(is_knee, float(KNEE_TORQUE_LIMIT), float(P.servo.torque_limit))

    tile_of = terrain.terrain_types.clone()  # which tile each robot stands on
    if int(tile_of.max()) + 1 != len(tiles) or terrain.terrain_origins.shape[1] != len(tiles):
        raise RuntimeError(f"expected {len(tiles)} tiles, the terrain has {tuple(terrain.terrain_origins.shape[:2])}")

    walk = torch.tensor([WALK_SPEED, 0.0, 0.0], device=device).repeat(num_envs, 1)
    stop = torch.zeros(num_envs, 3, device=device)

    def run(seconds: float, stand_after: float | None) -> dict:
        """Walk every robot forward; with ``stand_after`` set, switch to the stand command at that time."""
        env.reset()
        fell = torch.zeros(num_envs, dtype=torch.bool, device=device)
        torque_maxed = torch.zeros(num_envs, len(leg_ids), device=device)
        samples = 0

        def hold_commands(standing: bool):
            command_term.is_standing_env[:] = standing
            command_term.is_heading_env[:] = False
            command_term.vel_command_b[:] = stop if standing else walk

        hold_commands(False)
        obs = env.get_observations()
        start = robot.data.root_pos_w.torch[:, :2].clone()
        position = start.clone()  # last position while still up (a fallen robot is reset by the environment)
        mark = start.clone()  # position when the stand command was given
        for step in range(int(seconds / dt)):
            standing = stand_after is not None and step * dt >= stand_after
            with torch.inference_mode():
                obs, _, dones, _ = env.step(policy(obs))
                policy.reset(dones)
            hold_commands(standing)
            fell |= base.termination_manager.terminated.clone()
            up = ~fell
            position[up] = robot.data.root_pos_w.torch[up, :2]
            if not standing:
                mark[up] = position[up]
            torque = robot.data.applied_torque.torch[:, leg_ids].abs()
            torque_maxed += (torque >= AT_LIMIT * torque_limit) * up.unsqueeze(-1)
            samples += 1
        return {
            "fell": fell,
            "travelled": (position - start).norm(dim=1),
            "drift": (position - mark).norm(dim=1),
            "torque_maxed": torque_maxed / max(samples, 1),
        }

    walked = run(WALK_SECONDS, None)
    stood = run(STAND_AFTER + STAND_SECONDS, STAND_AFTER)

    rows = []
    for i, (kind, level, unit) in enumerate(tiles):
        mask = tile_of == i
        walk_up = mask & ~walked["fell"]
        stand_up = mask & ~stood["fell"]
        row = {
            "kind": kind,
            "level": level,
            "unit": unit,
            "robots": int(mask.sum()),
            "walk_stayed_up": round(float((~walked["fell"][mask]).float().mean()), 3),
            "walk_distance": round(float(walked["travelled"][walk_up].mean()), 3) if walk_up.any() else 0.0,
            "stand_stayed_up": round(float((~stood["fell"][mask]).float().mean()), 3),
            "stand_drift": round(float(stood["drift"][stand_up].mean()), 3) if stand_up.any() else 0.0,
        }
        if walk_up.any():
            maxed = walked["torque_maxed"][walk_up].mean(dim=0)
            joint = int(maxed.argmax())
            row["torque_time_at_limit"] = round(float(maxed[joint]), 3)
            row["torque_joint"] = leg_names[joint]
        rows.append(row)

    flat = [r["walk_distance"] for r in rows if r["kind"] == "flat"]
    reference = flat[0] if flat and flat[0] > 0 else WALK_SPEED * WALK_SECONDS
    for row in rows:
        row["walk_pass"] = bool(row["walk_stayed_up"] >= PASS and row["walk_distance"] >= KEEP_PROGRESS * reference)
        row["stand_pass"] = bool(row["stand_stayed_up"] >= PASS)

    limits = {}
    for kind in dict.fromkeys(r["kind"] for r in rows):
        for trial in ("walk", "stand"):
            best = 0.0  # hardest level passed without failing an easier one
            for row in (r for r in rows if r["kind"] == kind):
                if not row[f"{trial}_pass"]:
                    break
                best = row["level"]
            limits[f"{kind}_{trial}"] = best
    return {
        "robots": num_envs,
        "walk_speed": WALK_SPEED,
        "pass_share": PASS,
        "keep_progress": KEEP_PROGRESS,
        "flat_distance": reference,
        "rows": rows,
        "limits": limits,
    }


def print_summary(report: dict) -> None:
    print("[terrain] ===== summary =====", flush=True)
    print(f"[terrain] friction {report['friction']}, flat-ground distance {report['flat_distance']} m in {WALK_SECONDS:g} s")
    print("[terrain] kind         level   walk: up  dist[m]   stand: up  drift[m]   busiest servo")
    for r in report["rows"]:
        servo = f"{r.get('torque_joint', '-')} {100 * r.get('torque_time_at_limit', 0):.0f}%"
        print(
            f"[terrain] {r['kind']:<12} {r['level']:>4g}{r['unit']:<3}   {100 * r['walk_stayed_up']:>5.0f}%  {r['walk_distance']:>6.2f}"
            f"      {100 * r['stand_stayed_up']:>5.0f}%  {r['stand_drift']:>6.2f}     {servo}",
            flush=True,
        )
    print("[terrain] hardest level passed: " + ", ".join(f"{k}={v:g}" for k, v in report["limits"].items()), flush=True)


if __name__ == "__main__":
    sys.exit(main())
