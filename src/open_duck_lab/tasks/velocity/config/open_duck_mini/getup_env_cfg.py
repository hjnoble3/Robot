"""Open Duck Mini v2 get-up task: from lying in any position to standing still.

Each episode drops the robot onto a flat floor in a random orientation with its legs in a random pose. The
policy is rewarded for turning the body the right way up, raising it to standing height, and then holding the
normal standing pose without fidgeting. There is no velocity command and no step clock.

The policy drives the ten leg joints and the two pitch joints of the neck and head (the head is heavy, so
swinging it helps), through the same servos as the walking task. It sees only what a real robot can measure:
gyro, the direction of gravity, joint angles and speeds, and its own last action.

Known simplification: the robot's parts cannot collide with each other (as in the walking task), so a leg can
pass through the body. Joint limits prevent most of that, but a get-up learned here may use motions the real
parts would block.

Tunable values live in the ``[getup]`` section of ``duck_params.toml``; every one has a default here.
"""

from types import SimpleNamespace

from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import ObservationGroupCfg as ObsGroup
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import RewardTermCfg as RewTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.utils import configclass
from isaaclab.utils.noise import UniformNoiseCfg as Unoise

from isaaclab_tasks.core.velocity import mdp

from open_duck_lab.assets.open_duck_mini import BASE_BODY, LEG_JOINTS
from open_duck_lab.params import P

from ... import mdp as duck_mdp
from .env_cfg import OpenDuckMiniFlatEnvCfg

U = getattr(P, "getup", SimpleNamespace())


def setting(name: str, default):
    return getattr(U, name, default)


GETUP_JOINTS = [*LEG_JOINTS, "neck_pitch", "head_pitch"]
LYING_HEIGHT = setting("lying_height", 0.05)  # [m] trunk height when lying on the floor
STANDING_HEIGHT = setting("standing_height", 0.145)  # [m] trunk height when standing in the home pose
HEIGHTS = {"lying": LYING_HEIGHT, "standing": STANDING_HEIGHT}
ROBOT_JOINTS = SceneEntityCfg("robot", joint_names=GETUP_JOINTS)


@configclass
class GetupRewards:
    """Reward terms. Each weight is multiplied by the 0.02 s control step."""

    upright = RewTerm(func=duck_mdp.getup_upright, weight=setting("upright", 1.0))
    height = RewTerm(func=duck_mdp.getup_height, weight=setting("height", 2.0), params=HEIGHTS)
    stand_pose = RewTerm(
        func=duck_mdp.getup_stand_pose,
        weight=setting("stand_pose", 3.0),
        params={**HEIGHTS, "tolerance": setting("stand_pose_tolerance", 0.35), "asset_cfg": ROBOT_JOINTS},
    )
    stand_motion = RewTerm(
        func=duck_mdp.getup_stand_motion, weight=setting("stand_motion", -0.02), params={**HEIGHTS, "asset_cfg": ROBOT_JOINTS}
    )
    action_rate = RewTerm(func=mdp.action_rate_l2, weight=setting("action_jitter", -0.01))
    torque = RewTerm(func=mdp.joint_torques_l2, weight=setting("torque", -2.0e-4), params={"asset_cfg": ROBOT_JOINTS})
    joint_acceleration = RewTerm(
        func=mdp.joint_acc_l2, weight=setting("joint_acceleration", -1.0e-7), params={"asset_cfg": ROBOT_JOINTS}
    )
    joint_limits = RewTerm(func=mdp.joint_pos_limits, weight=setting("joint_limits", -1.0), params={"asset_cfg": ROBOT_JOINTS})


@configclass
class GetupPolicyObs(ObsGroup):
    """What the robot can measure, with sensor noise."""

    base_ang_vel = ObsTerm(func=mdp.base_ang_vel, noise=Unoise(n_min=-0.2, n_max=0.2))
    projected_gravity = ObsTerm(func=mdp.projected_gravity, noise=Unoise(n_min=-0.05, n_max=0.05))
    joint_pos = ObsTerm(func=mdp.joint_pos_rel, params={"asset_cfg": ROBOT_JOINTS}, noise=Unoise(n_min=-0.01, n_max=0.01))
    joint_vel = ObsTerm(func=mdp.joint_vel_rel, params={"asset_cfg": ROBOT_JOINTS}, noise=Unoise(n_min=-1.5, n_max=1.5))
    actions = ObsTerm(func=mdp.last_action)

    def __post_init__(self):
        self.enable_corruption = True
        self.concatenate_terms = True


@configclass
class GetupCriticObs(ObsGroup):
    """Training-only inputs for the critic: exact values plus the body's height and speed."""

    base_lin_vel = ObsTerm(func=mdp.base_lin_vel)
    base_height = ObsTerm(func=mdp.base_pos_z)
    base_ang_vel = ObsTerm(func=mdp.base_ang_vel)
    projected_gravity = ObsTerm(func=mdp.projected_gravity)
    joint_pos = ObsTerm(func=mdp.joint_pos_rel, params={"asset_cfg": ROBOT_JOINTS})
    joint_vel = ObsTerm(func=mdp.joint_vel_rel, params={"asset_cfg": ROBOT_JOINTS})
    actions = ObsTerm(func=mdp.last_action)

    def __post_init__(self):
        self.enable_corruption = False
        self.concatenate_terms = True


@configclass
class OpenDuckMiniGetupEnvCfg(OpenDuckMiniFlatEnvCfg):
    """Open Duck Mini v2 getting up from the floor."""

    def __post_init__(self):
        super().__post_init__()
        self.episode_length_s = setting("episode_seconds", 8.0)

        # -- always a flat floor, no terrain levels
        self.scene.terrain.terrain_type = "plane"
        self.scene.terrain.terrain_generator = None
        self.curriculum.terrain_levels = None

        # -- actions: legs plus neck and head pitch, with a wide range (walking uses 0.25 rad)
        self.actions.joint_pos.joint_names = GETUP_JOINTS
        self.actions.joint_pos.scale = setting("action_scale", 1.0)

        # -- observations and rewards of this task replace the walking ones
        self.observations.policy = GetupPolicyObs()
        self.observations.critic = GetupCriticObs()
        self.rewards = GetupRewards()

        # -- the velocity command is unused: everyone is "standing", and it is never redrawn
        self.commands.base_velocity.rel_standing_envs = 1.0
        self.commands.base_velocity.resampling_time_range = (1.0e6, 1.0e6)
        self.commands.base_velocity.debug_vis = False

        # -- an episode only ends when its time is up: lying on the floor is the starting point, not a failure
        self.terminations.base_contact = None
        self.terminations.bad_orientation = None

        # -- start: dropped from a small height in any orientation, legs anywhere within +/- 0.6 rad of home
        drop = setting("drop_height", [0.10, 0.25])
        self.events.reset_base = EventTerm(
            func=mdp.reset_root_state_with_random_orientation,
            mode="reset",
            params={
                "pose_range": {"x": (-0.2, 0.2), "y": (-0.2, 0.2), "z": tuple(drop)},
                "velocity_range": {k: (-0.3, 0.3) for k in ("x", "y", "z", "roll", "pitch", "yaw")},
            },
        )
        spread = setting("start_joint_spread", 0.6)
        self.events.reset_robot_joints = EventTerm(
            func=mdp.reset_joints_by_offset,
            mode="reset",
            params={"position_range": (-spread, spread), "velocity_range": (0.0, 0.0), "asset_cfg": ROBOT_JOINTS},
        )
        self.events.push_robot = None
        self.events.add_base_mass.params["asset_cfg"].body_names = BASE_BODY
