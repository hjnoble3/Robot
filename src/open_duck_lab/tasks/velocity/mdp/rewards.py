"""Reward terms specific to the Open Duck walking task."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

from isaaclab.managers import SceneEntityCfg

if TYPE_CHECKING:
    from isaaclab.envs import ManagerBasedRLEnv
    from isaaclab.sensors import ContactSensor


def _is_moving_command(env: ManagerBasedRLEnv, command_name: str, lin_threshold: float, ang_threshold: float):
    """True where the commanded linear speed [m/s] or yaw rate [rad/s] asks the robot to step."""
    command = env.command_manager.get_command(command_name)
    return (torch.linalg.norm(command[:, :2], dim=1) > lin_threshold) | (torch.abs(command[:, 2]) > ang_threshold)


def feet_air_time_biped_any_command(
    env: ManagerBasedRLEnv,
    command_name: str,
    threshold: float,
    sensor_cfg: SceneEntityCfg,
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Reward single-support stepping, up to ``threshold`` seconds per step.

    Same as Isaac Lab's ``feet_air_time_positive_biped`` but gated on a command threshold that suits a small,
    slow robot (its 0.1 m/s gate would switch the reward off for most duck commands) and that also counts
    turn-in-place commands.
    """
    contact_sensor: ContactSensor = env.scene.sensors[sensor_cfg.name]
    air_time = contact_sensor.data.current_air_time.torch[:, sensor_cfg.body_ids]
    contact_time = contact_sensor.data.current_contact_time.torch[:, sensor_cfg.body_ids]
    in_contact = contact_time > 0.0
    in_mode_time = torch.where(in_contact, contact_time, air_time)
    single_stance = torch.sum(in_contact.int(), dim=1) == 1
    reward = torch.min(torch.where(single_stance.unsqueeze(-1), in_mode_time, 0.0), dim=1)[0]
    reward = torch.clamp(reward, max=threshold)
    return reward * _is_moving_command(env, command_name, lin_threshold, ang_threshold)


def _swing_mask(env: ManagerBasedRLEnv, period: float, swing_fraction: float) -> torch.Tensor:
    """Gait clock: (num_envs, 2) bool, True where that foot is scheduled to be in the air.

    The two feet run half a cycle apart. Each foot swings for ``swing_fraction`` of the ``period`` [s]
    and is scheduled on the ground for the rest, so with a fraction below 0.5 there is a short
    double-support phase between steps.
    """
    phase = (env.episode_length_buf * env.step_dt / period) % 1.0
    phases = torch.stack((phase, (phase + 0.5) % 1.0), dim=1)
    return phases < swing_fraction


def gait_phase(env: ManagerBasedRLEnv, period: float, command_name: str | None = None) -> torch.Tensor:
    """Observation: gait clock as (sin, cos) so the policy knows which foot's turn it is.

    With ``command_name`` given, the clock reads (0, 0) while the command asks the robot to stand, so there is
    no rhythm to step to.
    """
    angle = 2.0 * torch.pi * (env.episode_length_buf * env.step_dt / period)
    clock = torch.stack((torch.sin(angle), torch.cos(angle)), dim=1)
    if command_name is None:
        return clock
    return clock * _is_moving_command(env, command_name, 0.03, 0.2).unsqueeze(-1)


def gait_contact(
    env: ManagerBasedRLEnv,
    command_name: str,
    period: float,
    swing_fraction: float,
    sensor_cfg: SceneEntityCfg,
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Reward feet that follow the gait clock: in the air during their swing, on the ground otherwise.

    Returns the fraction of feet (0, 0.5 or 1) matching the schedule. When the command asks the robot to
    stand, the schedule is both feet on the ground. Holding one foot up scores at most half over a cycle.
    """
    contact_sensor: ContactSensor = env.scene.sensors[sensor_cfg.name]
    in_contact = contact_sensor.data.current_contact_time.torch[:, sensor_cfg.body_ids] > 0.0
    moving = _is_moving_command(env, command_name, lin_threshold, ang_threshold)
    want_contact = ~(_swing_mask(env, period, swing_fraction) & moving.unsqueeze(-1))
    return (in_contact == want_contact).float().mean(dim=1)


def gait_foot_lift(
    env: ManagerBasedRLEnv,
    command_name: str,
    period: float,
    swing_fraction: float,
    target_height: float,
    asset_cfg: SceneEntityCfg = SceneEntityCfg("robot"),
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Reward raising the foot whose turn it is to swing above the other foot, up to ``target_height`` [m].

    Only the scheduled swing foot can earn this, and the scheduled foot alternates, so the reward cannot be
    collected by keeping one foot raised.
    """
    asset = env.scene[asset_cfg.name]
    foot_z = asset.data.body_pos_w.torch[:, asset_cfg.body_ids, 2]
    above_other = foot_z - foot_z.flip(dims=(1,))
    lift = torch.clamp(above_other, min=0.0, max=target_height) / target_height
    swing = _swing_mask(env, period, swing_fraction)
    reward = torch.sum(lift * swing, dim=1)
    return reward * _is_moving_command(env, command_name, lin_threshold, ang_threshold)

def stand_still_joint_deviation(
    env: ManagerBasedRLEnv,
    command_name: str,
    asset_cfg: SceneEntityCfg = SceneEntityCfg("robot"),
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Penalize leaving the default joint pose while the command asks the robot to stand still."""
    asset = env.scene[asset_cfg.name]
    deviation = (
        asset.data.joint_pos.torch[:, asset_cfg.joint_ids] - asset.data.default_joint_pos.torch[:, asset_cfg.joint_ids]
    )
    standing = ~_is_moving_command(env, command_name, lin_threshold, ang_threshold)
    return torch.sum(torch.abs(deviation), dim=1) * standing



def stand_feet_off_ground(
    env: ManagerBasedRLEnv,
    command_name: str,
    sensor_cfg: SceneEntityCfg,
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Number of feet (0, 1 or 2) off the ground while the command asks the robot to stand still."""
    contact_sensor: ContactSensor = env.scene.sensors[sensor_cfg.name]
    in_air = contact_sensor.data.current_contact_time.torch[:, sensor_cfg.body_ids] <= 0.0
    standing = ~_is_moving_command(env, command_name, lin_threshold, ang_threshold)
    return in_air.float().sum(dim=1) * standing


def stand_joint_speed(
    env: ManagerBasedRLEnv,
    command_name: str,
    asset_cfg: SceneEntityCfg = SceneEntityCfg("robot"),
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Sum of squared joint speeds [rad^2/s^2] while the command asks the robot to stand still."""
    asset = env.scene[asset_cfg.name]
    speed = asset.data.joint_vel.torch[:, asset_cfg.joint_ids]
    standing = ~_is_moving_command(env, command_name, lin_threshold, ang_threshold)
    return torch.sum(torch.square(speed), dim=1) * standing


def stand_torque(
    env: ManagerBasedRLEnv,
    command_name: str,
    asset_cfg: SceneEntityCfg = SceneEntityCfg("robot"),
    lin_threshold: float = 0.03,
    ang_threshold: float = 0.2,
) -> torch.Tensor:
    """Sum of squared servo torques [N^2*m^2] while the command asks the robot to stand still."""
    asset = env.scene[asset_cfg.name]
    torque = asset.data.applied_torque.torch[:, asset_cfg.joint_ids]
    standing = ~_is_moving_command(env, command_name, lin_threshold, ang_threshold)
    return torch.sum(torch.square(torque), dim=1) * standing


# ---------------------------------------------------------------------------------------------------------
# Get-up task
# ---------------------------------------------------------------------------------------------------------


def _upright(env: ManagerBasedRLEnv, asset_cfg: SceneEntityCfg) -> torch.Tensor:
    """0 when the body is upside down, 0.5 lying on a side, front or back, 1 when level."""
    gravity_z = env.scene[asset_cfg.name].data.projected_gravity_b.torch[:, 2]
    return 0.5 * (1.0 - gravity_z.clamp(-1.0, 1.0))


def _height_fraction(env: ManagerBasedRLEnv, asset_cfg: SceneEntityCfg, lying: float, standing: float) -> torch.Tensor:
    """Body height as 0 (lying on the floor, ``lying`` [m]) to 1 (standing, ``standing`` [m])."""
    height = env.scene[asset_cfg.name].data.root_pos_w.torch[:, 2] - env.scene.env_origins[:, 2]
    return ((height - lying) / (standing - lying)).clamp(0.0, 1.0)


def getup_upright(env: ManagerBasedRLEnv, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")) -> torch.Tensor:
    """Reward turning the body the right way up, with half of it kept for being truly level.

    The first half grows steadily from upside down to upright, which guides the roll-over. On its own it
    barely tells a 25 degree lean from level (0.95 against 1.0), so the second half is a narrow bump that is
    only earned within a few degrees of level.
    """
    gravity = env.scene[asset_cfg.name].data.projected_gravity_b.torch
    level = torch.exp(-(gravity[:, 0] ** 2 + gravity[:, 1] ** 2) / 0.15**2)
    return 0.5 * _upright(env, asset_cfg) + 0.5 * level


def getup_height(
    env: ManagerBasedRLEnv, lying: float, standing: float, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")
) -> torch.Tensor:
    """Reward raising the body to standing height (and no higher), counted only as far as it is the right way up.

    The reward peaks at ``standing`` and drops again above it, so stretching up on straight legs does not pay.
    """
    height = env.scene[asset_cfg.name].data.root_pos_w.torch[:, 2] - env.scene.env_origins[:, 2]
    closeness = (1.0 - (height - standing).abs() / (standing - lying)).clamp(0.0, 1.0)
    return closeness * _upright(env, asset_cfg)


def is_standing(
    env: ManagerBasedRLEnv, lying: float, standing: float, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")
) -> torch.Tensor:
    """True where the body is nearly level and nearly at standing height."""
    return (_upright(env, asset_cfg) > 0.97) & (_height_fraction(env, asset_cfg, lying, standing) > 0.85)


def getup_stand_pose(
    env: ManagerBasedRLEnv,
    lying: float,
    standing: float,
    tolerance: float,
    asset_cfg: SceneEntityCfg = SceneEntityCfg("robot"),
) -> torch.Tensor:
    """Reward the normal standing pose, more the higher and more upright the body is (``tolerance`` [rad] per joint)."""
    asset = env.scene[asset_cfg.name]
    deviation = asset.data.joint_pos.torch[:, asset_cfg.joint_ids] - asset.data.default_joint_pos.torch[:, asset_cfg.joint_ids]
    # mean (not sum) over joints and a soft gate: the reward is already felt while still rising and far from the
    # pose, so there is always a direction that pays. A hard "only once standing" gate gave no signal at all.
    closeness = torch.exp(-torch.mean(torch.square(deviation), dim=1) / tolerance**2)
    return closeness * _height_fraction(env, asset_cfg, lying, standing) * _upright(env, asset_cfg)


def getup_stand_motion(
    env: ManagerBasedRLEnv, lying: float, standing: float, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")
) -> torch.Tensor:
    """Once standing: sum of squared joint speeds [rad^2/s^2], so it settles instead of fidgeting."""
    asset = env.scene[asset_cfg.name]
    speed = asset.data.joint_vel.torch[:, asset_cfg.joint_ids]
    risen = (_upright(env, asset_cfg) > 0.9) & (_height_fraction(env, asset_cfg, lying, standing) > 0.85)
    return torch.sum(torch.square(speed), dim=1) * risen
