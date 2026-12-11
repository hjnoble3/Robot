"""Observation terms specific to the Open Duck: simulated foot sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

from isaaclab.managers import SceneEntityCfg

if TYPE_CHECKING:
    from isaaclab.envs import ManagerBasedEnv
    from isaaclab.sensors import ContactSensor


def foot_contact(env: ManagerBasedEnv, sensor_cfg: SceneEntityCfg, threshold: float = 1.0) -> torch.Tensor:
    """Foot switch: 1 where the foot presses on the ground with more than ``threshold`` [N], else 0."""
    contact_sensor: ContactSensor = env.scene.sensors[sensor_cfg.name]
    force = torch.linalg.norm(contact_sensor.data.net_forces_w.torch[:, sensor_cfg.body_ids], dim=-1)
    return (force > threshold).float()


def foot_load(
    env: ManagerBasedEnv, sensor_cfg: SceneEntityCfg, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")
) -> torch.Tensor:
    """Load cell: vertical force on each foot as a fraction of the robot's nominal weight, clipped to 0..3.

    This is the total load per foot (one load cell, or summed pressure pads). It does not say where on the
    sole the load sits.
    """
    contact_sensor: ContactSensor = env.scene.sensors[sensor_cfg.name]
    asset = env.scene[asset_cfg.name]
    weight = asset.data.default_mass.torch.reshape(env.num_envs, -1).sum(dim=1, keepdim=True) * 9.81
    force_z = contact_sensor.data.net_forces_w.torch[:, sensor_cfg.body_ids, 2]
    return torch.clamp(force_z / weight, min=0.0, max=3.0)
