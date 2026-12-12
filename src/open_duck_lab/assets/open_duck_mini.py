"""Open Duck Mini v2 robot configuration.

Model: https://github.com/apirrone/Open_Duck_Mini (Apache-2.0), converted from its URDF with the Isaac Sim URDF importer.
Servo parameters and the home pose come from the author's training model in Open_Duck_Playground
(``xmls/open_duck_mini_v2.xml`` class ``sts3215`` and the ``home`` keyframe).
"""

import json
from types import SimpleNamespace

from isaaclab_newton.sim.schemas import NewtonArticulationCfg
from isaaclab_physx.sim.schemas import PhysxArticulationCfg, PhysxRigidBodyCfg

import isaaclab.sim as sim_utils
from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets.articulation import ArticulationCfg

from open_duck_lab.params import P

from . import OPEN_DUCK_LAB_ASSETS_DIR

LEG_JOINTS = [".*_hip_yaw", ".*_hip_roll", ".*_hip_pitch", ".*_knee", ".*_ankle"]
"""The ten leg joints driven by the walking policy."""

KNEE_JOINTS = ".*_knee"

HEAD_JOINTS = ["neck_pitch", "head_pitch", "head_yaw", "head_roll", ".*_antenna"]
"""Head joints: held at their default pose by the servos, not driven by the policy."""

FOOT_BODIES = "foot_assembly.*"
"""Matches foot_assembly (left) and foot_assembly_2 (right)."""

BASE_BODY = "trunk_assembly"

# Feetech STS3215 servo; values come from the [servo] section of duck_params.toml.
_STS3215 = dict(
    stiffness=P.servo.stiffness,  # [N*m/rad]
    damping=P.servo.damping,  # [N*m*s/rad]
    armature=P.servo.armature,  # [kg*m^2]
    friction=P.servo.friction,  # [N*m]
    effort_limit_sim=P.servo.torque_limit,  # [N*m]
    velocity_limit_sim=P.servo.speed_limit,  # [rad/s]
)

# Knee servo: same as the others unless duck_params.toml has a [servo_knee] section; values given there
# replace the [servo] ones for the two knee joints only.
_SERVO_KEYS = {
    "stiffness": "stiffness",
    "damping": "damping",
    "armature": "armature",
    "friction": "friction",
    "torque_limit": "effort_limit_sim",
    "speed_limit": "velocity_limit_sim",
}
_KNEE_SERVO = dict(_STS3215)
_KNEE_SERVO.update({_SERVO_KEYS[k]: v for k, v in vars(getattr(P, "servo_knee", SimpleNamespace())).items()})

KNEE_TORQUE_LIMIT = _KNEE_SERVO["effort_limit_sim"]  # [N*m]
KNEE_SPEED_LIMIT = _KNEE_SERVO["velocity_limit_sim"]  # [rad/s]

# Robot model: the stock duck unless duck_params.toml has  [body] model = "<folder under assets/data>".
# Variants are built by make_robot.ps1, which also records the height to spawn them at.
MODEL = getattr(getattr(P, "body", SimpleNamespace()), "model", "open_duck_mini_v2")
_MODEL_DIR = OPEN_DUCK_LAB_ASSETS_DIR / MODEL
_INFO_FILE = _MODEL_DIR / "model_info.json"
SPAWN_HEIGHT = json.loads(_INFO_FILE.read_text())["spawn_height"] if _INFO_FILE.exists() else 0.16  # [m]

OPEN_DUCK_MINI_CFG = ArticulationCfg(
    spawn=sim_utils.UsdFileCfg(
        usd_path=str(_MODEL_DIR / "open_duck_mini_v2.usda"),
        activate_contact_sensors=True,
        rigid_props=PhysxRigidBodyCfg(
            disable_gravity=False,
            retain_accelerations=False,
            linear_damping=0.0,
            angular_damping=0.0,
            max_linear_velocity=1000.0,
            max_angular_velocity=1000.0,
            max_depenetration_velocity=1.0,
        ),
        articulation_props=[
            PhysxArticulationCfg(
                enabled_self_collisions=False, solver_position_iteration_count=8, solver_velocity_iteration_count=4
            ),
            NewtonArticulationCfg(self_collision_enabled=False),
        ],
        joint_drive_props=sim_utils.UsdPhysicsDriveCfg(),
        ensure_drives_exist=True,
    ),
    init_state=ArticulationCfg.InitialStateCfg(
        pos=(0.0, 0.0, SPAWN_HEIGHT),  # [m] stock: home keyframe is 0.15; small margin so the feet start above the ground
        joint_pos={
            "left_hip_yaw": 0.002,
            "left_hip_roll": 0.053,
            "left_hip_pitch": -0.63,
            "left_knee": 1.368,
            "left_ankle": -0.784,
            "right_hip_yaw": -0.003,
            "right_hip_roll": -0.065,
            "right_hip_pitch": 0.635,
            "right_knee": 1.379,
            "right_ankle": -0.796,
            "neck_pitch": 0.0,
            "head_pitch": 0.0,
            "head_yaw": 0.0,
            "head_roll": 0.0,
            ".*_antenna": 0.0,
        },
        joint_vel={".*": 0.0},
    ),
    soft_joint_pos_limit_factor=0.95,
    actuators={
        "legs": ImplicitActuatorCfg(joint_names_expr=[j for j in LEG_JOINTS if j != KNEE_JOINTS], **_STS3215),
        "knee": ImplicitActuatorCfg(joint_names_expr=[KNEE_JOINTS], **_KNEE_SERVO),
        "head": ImplicitActuatorCfg(joint_names_expr=HEAD_JOINTS, **_STS3215),
    },
)
