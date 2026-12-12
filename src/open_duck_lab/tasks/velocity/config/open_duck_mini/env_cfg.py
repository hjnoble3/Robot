"""Open Duck Mini v2 velocity-tracking walking task on flat ground.

Built on Isaac Lab's velocity locomotion base task (the same one used for G1/H1/Cassie), re-tuned for a
2 kg, 0.3 m tall robot with hobby servos. The policy drives the ten leg joints at 50 Hz; the head is held
at its default pose by the servos.

Tunable values live in ``duck_params.toml`` at the project root.
"""

import math
import os
from types import SimpleNamespace

import isaaclab.sim as sim_utils
import isaaclab.terrains as terrains
from isaaclab.managers import ObservationGroupCfg as ObsGroup
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import RewardTermCfg as RewTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.managers import TerminationTermCfg as DoneTerm
from isaaclab.utils import configclass, replace
from isaaclab.utils.noise import UniformNoiseCfg as Unoise

from isaaclab_tasks.core.velocity import mdp
from isaaclab_tasks.core.velocity.velocity_env_cfg import LocomotionVelocityRoughEnvCfg, RewardsCfg

from open_duck_lab.assets.open_duck_mini import BASE_BODY, FOOT_BODIES, LEG_JOINTS, OPEN_DUCK_MINI_CFG
from open_duck_lab.params import P

from ... import mdp as duck_mdp

R = P.rewards
G = P.gait
S = P.sensors

FOOT_SENSOR = SceneEntityCfg("contact_forces", body_names=FOOT_BODIES)
# Settings added after the first runs: a run folder's older duck_params.toml lacks them, and then they are off.
CLOCK_COMMAND = "base_velocity" if getattr(G, "stop_clock_when_standing", False) else None
T = getattr(P, "terrain", SimpleNamespace())
# The flat-floor tests (stand, capability, transition) set OPEN_DUCK_FLAT=1 so that a policy trained on
# household ground is still measured on the same flat floor as every other policy.
TERRAIN_KIND = "flat" if os.environ.get("OPEN_DUCK_FLAT") else getattr(T, "kind", "flat")


def household_terrain() -> terrains.TerrainGeneratorCfg:
    """Ground a small robot meets at home: thresholds, rug-like bumps, gentle ramps and low steps.

    Each kind gets harder from row to row (0 = nearly flat, last row = the maximum in [terrain]); robots that
    walk off their tile move to a harder row, robots that get nowhere move back.
    """
    bump = getattr(T, "max_bump_cm", 2.5) / 100.0  # [m] tallest threshold / block / step
    slope = math.tan(math.radians(getattr(T, "max_slope_deg", 12.0)))  # rise over run
    size = 6.0
    platform = 1.2
    return terrains.TerrainGeneratorCfg(
        size=(size, size),
        border_width=6.0,
        num_rows=8,
        num_cols=16,
        horizontal_scale=0.1,
        vertical_scale=0.005,
        slope_threshold=None,
        curriculum=True,
        sub_terrains={
            "flat": terrains.MeshPlaneTerrainCfg(proportion=0.15),
            "threshold": terrains.MeshRailsTerrainCfg(
                proportion=0.25, rail_height_range=(0.003, bump), rail_thickness_range=(0.03, 0.08), platform_width=platform
            ),
            "rough": terrains.MeshRandomGridTerrainCfg(
                proportion=0.2, grid_width=0.16, grid_height_range=(0.002, bump * 0.8), platform_width=platform
            ),
            "ramp_down": terrains.HfPyramidSlopedTerrainCfg(
                proportion=0.1, slope_range=(0.0, slope), platform_width=platform, border_width=0.25
            ),
            "ramp_up": terrains.HfInvertedPyramidSlopedTerrainCfg(
                proportion=0.1, slope_range=(0.0, slope), platform_width=platform, border_width=0.25
            ),
            "steps_down": terrains.MeshPyramidStairsTerrainCfg(
                proportion=0.1, step_height_range=(0.003, bump), step_width=0.3, platform_width=platform, border_width=0.5
            ),
            "steps_up": terrains.MeshInvertedPyramidStairsTerrainCfg(
                proportion=0.1, step_height_range=(0.003, bump), step_width=0.3, platform_width=platform, border_width=0.5
            ),
        },
    )


@configclass
class DuckRewards(RewardsCfg):
    """Reward terms. Each weight is multiplied by the 0.02 s control step."""

    termination_penalty = RewTerm(func=mdp.is_terminated, weight=R.fall)
    # -- task: commands are small (0.2 m/s), so the tracking kernel is narrow
    track_lin_vel_xy_exp = RewTerm(
        func=mdp.track_lin_vel_xy_yaw_frame_exp,
        weight=R.track_forward_side_speed,
        params={"command_name": "base_velocity", "std": R.track_forward_side_tolerance},
    )
    track_ang_vel_z_exp = RewTerm(
        func=mdp.track_ang_vel_z_world_exp,
        weight=R.track_turn_rate,
        params={"command_name": "base_velocity", "std": R.track_turn_tolerance},
    )
    # -- gait: a clock schedules each foot's turn; the base task's free-form air-time reward is off
    feet_air_time = None
    gait_contact = RewTerm(
        func=duck_mdp.gait_contact,
        weight=R.gait_contact,
        params={
            "command_name": "base_velocity",
            "period": G.period,
            "swing_fraction": G.swing_fraction,
            "sensor_cfg": SceneEntityCfg("contact_forces", body_names=FOOT_BODIES),
        },
    )
    foot_lift = RewTerm(
        func=duck_mdp.gait_foot_lift,
        weight=R.foot_lift,
        params={
            "command_name": "base_velocity",
            "period": G.period,
            "swing_fraction": G.swing_fraction,
            "target_height": R.foot_lift_target,
            "asset_cfg": SceneEntityCfg("robot", body_names=FOOT_BODIES),
        },
    )
    feet_slide = RewTerm(
        func=mdp.feet_slide,
        weight=R.feet_slide,
        params={
            "sensor_cfg": SceneEntityCfg("contact_forces", body_names=FOOT_BODIES),
            "asset_cfg": SceneEntityCfg("robot", body_names=FOOT_BODIES),
        },
    )
    # -- posture
    dof_pos_limits = RewTerm(
        func=mdp.joint_pos_limits,
        weight=R.joint_limits,
        params={"asset_cfg": SceneEntityCfg("robot", joint_names=LEG_JOINTS)},
    )
    joint_deviation_hip = RewTerm(
        func=mdp.joint_deviation_l1,
        weight=R.hip_splay,
        params={"asset_cfg": SceneEntityCfg("robot", joint_names=[".*_hip_yaw", ".*_hip_roll"])},
    )
    stand_still = RewTerm(
        func=duck_mdp.stand_still_joint_deviation,
        weight=R.stand_still_pose,
        params={"command_name": "base_velocity", "asset_cfg": SceneEntityCfg("robot", joint_names=LEG_JOINTS)},
    )
    stand_feet_down = RewTerm(
        func=duck_mdp.stand_feet_off_ground,
        weight=getattr(R, "stand_feet_down", 0.0),
        params={"command_name": "base_velocity", "sensor_cfg": SceneEntityCfg("contact_forces", body_names=FOOT_BODIES)},
    )
    stand_joint_speed = RewTerm(
        func=duck_mdp.stand_joint_speed,
        weight=getattr(R, "stand_joint_speed", 0.0),
        params={"command_name": "base_velocity", "asset_cfg": SceneEntityCfg("robot", joint_names=LEG_JOINTS)},
    )
    stand_torque = RewTerm(
        func=duck_mdp.stand_torque,
        weight=getattr(R, "stand_torque", 0.0),
        params={"command_name": "base_velocity", "asset_cfg": SceneEntityCfg("robot", joint_names=LEG_JOINTS)},
    )


@configclass
class DuckCriticObs(ObsGroup):
    """Training-only inputs for the critic (the network that scores states): exact values, no sensor noise.

    The critic is discarded after training, so nothing here has to be measurable on a real robot.
    """

    base_lin_vel = ObsTerm(func=mdp.base_lin_vel)
    base_ang_vel = ObsTerm(func=mdp.base_ang_vel)
    projected_gravity = ObsTerm(func=mdp.projected_gravity)
    velocity_commands = ObsTerm(func=mdp.generated_commands, params={"command_name": "base_velocity"})
    joint_pos = ObsTerm(func=mdp.joint_pos_rel)
    joint_vel = ObsTerm(func=mdp.joint_vel_rel)
    actions = ObsTerm(func=mdp.last_action)
    gait_phase = ObsTerm(func=duck_mdp.gait_phase, params={"period": G.period, "command_name": CLOCK_COMMAND})
    foot_contact = ObsTerm(func=duck_mdp.foot_contact, params={"sensor_cfg": FOOT_SENSOR})
    foot_load = ObsTerm(func=duck_mdp.foot_load, params={"sensor_cfg": FOOT_SENSOR})

    def __post_init__(self):
        self.enable_corruption = False
        self.concatenate_terms = True


@configclass
class OpenDuckMiniFlatEnvCfg(LocomotionVelocityRoughEnvCfg):
    """Open Duck Mini v2 walking on flat ground."""

    rewards: DuckRewards = DuckRewards()

    def __post_init__(self):
        super().__post_init__()

        # -- timing: 50 Hz control like the real robot's runtime; 0.002 s physics substeps
        self.sim.dt = 0.004
        self.decimation = 5
        self.episode_length_s = P.control.episode_seconds
        self.sim.render_interval = self.decimation
        self.scene.contact_forces.update_period = self.sim.dt

        # -- physics: Newton with the MuJoCo-Warp solver (runs without an Isaac Sim process)
        newton_mjwarp = self.sim.physics.newton_mjwarp
        newton_mjwarp.solver_cfg.njmax = 200
        newton_mjwarp.solver_cfg.nconmax = 50
        self.sim.physics.default = newton_mjwarp

        # -- scene: flat plane, no height scanner, plain light (no cloud assets)
        self.scene.robot = replace(OPEN_DUCK_MINI_CFG, prim_path="{ENV_REGEX_NS}/Robot")
        self.scene.num_envs = P.training.num_robots
        self.scene.env_spacing = 1.5
        if TERRAIN_KIND == "household":
            self.scene.terrain.terrain_type = "generator"
            self.scene.terrain.terrain_generator = household_terrain()
            self.scene.terrain.max_init_terrain_level = getattr(T, "start_level", 1)
        elif TERRAIN_KIND == "flat":
            self.scene.terrain.terrain_type = "plane"
            self.scene.terrain.terrain_generator = None
            self.curriculum.terrain_levels = None
        else:
            raise ValueError(f'duck_params.toml: [terrain] kind must be "flat" or "household", not "{TERRAIN_KIND}"')
        self.scene.terrain.visual_material = None
        self.scene.height_scanner = None
        self.scene.contact_forces.prim_path = "{ENV_REGEX_NS}/Robot/.*"
        self.scene.sky_light.spawn = sim_utils.DomeLightCfg(intensity=750.0, color=(0.9, 0.9, 0.9))
        self.observations.policy.height_scan = None
        # gait clock, so the policy knows which foot's turn it is to step
        policy = self.observations.policy
        policy.gait_phase = ObsTerm(func=duck_mdp.gait_phase, params={"period": G.period, "command_name": CLOCK_COMMAND})
        # sensors: see [sensors] in duck_params.toml
        if not S.true_body_velocity:
            policy.base_lin_vel = None
        if S.foot_contact:
            policy.foot_contact = ObsTerm(func=duck_mdp.foot_contact, params={"sensor_cfg": FOOT_SENSOR})
        if S.foot_load:
            policy.foot_load = ObsTerm(
                func=duck_mdp.foot_load, params={"sensor_cfg": FOOT_SENSOR}, noise=Unoise(n_min=-0.05, n_max=0.05)
            )
        if S.privileged_critic:
            self.observations.critic = DuckCriticObs()

        # -- actions: leg joints only, small offsets around the home pose
        self.actions.joint_pos.joint_names = LEG_JOINTS
        self.actions.joint_pos.scale = P.control.action_scale

        # -- commands: duck-sized speeds
        self.commands.base_velocity.ranges.lin_vel_x = tuple(P.commands.forward_speed)
        self.commands.base_velocity.ranges.lin_vel_y = tuple(P.commands.side_speed)
        self.commands.base_velocity.ranges.ang_vel_z = tuple(P.commands.turn_rate)
        self.commands.base_velocity.rel_standing_envs = P.commands.standing_fraction
        # how often each robot is given a new command; short times practise starts, stops and turns
        if getattr(P.commands, "resample_seconds", None):
            self.commands.base_velocity.resampling_time_range = tuple(P.commands.resample_seconds)
        self.commands.base_velocity.marker_pos_offset = (0.0, 0.0, 0.3)

        # -- rewards inherited from the base task
        self.rewards.undesired_contacts = None
        self.rewards.flat_orientation_l2.weight = R.tilt
        self.rewards.lin_vel_z_l2.weight = R.bounce
        self.rewards.ang_vel_xy_l2.weight = R.wobble
        self.rewards.action_rate_l2.weight = R.action_jitter
        self.rewards.dof_acc_l2.weight = R.joint_acceleration
        self.rewards.dof_acc_l2.params["asset_cfg"] = SceneEntityCfg("robot", joint_names=LEG_JOINTS)
        self.rewards.dof_torques_l2.weight = R.torque
        self.rewards.dof_torques_l2.params["asset_cfg"] = SceneEntityCfg("robot", joint_names=LEG_JOINTS)

        # -- terminations: trunk touching the ground, or tipped too far
        self.terminations.base_contact.params["sensor_cfg"].body_names = BASE_BODY
        self.terminations.bad_orientation = DoneTerm(
            func=mdp.bad_orientation, params={"limit_angle": P.termination.tip_angle}
        )

        # -- events: gentler resets and pushes for a 2 kg robot
        friction = tuple(P.disturbances.friction_range)
        self.events.physics_material.params["static_friction_range"] = friction
        self.events.physics_material.params["dynamic_friction_range"] = (friction[0] - 0.1, friction[1] - 0.1)
        self.events.add_base_mass.params["asset_cfg"].body_names = BASE_BODY
        self.events.base_com = None
        self.events.base_external_force_torque.params["asset_cfg"].body_names = BASE_BODY
        self.events.reset_base.params["velocity_range"] = {
            "x": (-0.1, 0.1),
            "y": (-0.1, 0.1),
            "z": (0.0, 0.0),
            "roll": (-0.1, 0.1),
            "pitch": (-0.1, 0.1),
            "yaw": (-0.1, 0.1),
        }
        self.events.reset_robot_joints.params["position_range"] = (1.0, 1.0)
        push = P.disturbances.push_speed
        self.events.push_robot.interval_range_s = tuple(P.disturbances.push_every_seconds)
        self.events.push_robot.params["velocity_range"] = {"x": (-push, push), "y": (-push, push)}
