"""PPO settings for the Open Duck Mini walking task (based on Isaac Lab's G1 flat-terrain settings).

Every number comes from the policy file: ``[training]``, ``[network]`` and ``[ppo]`` in ``duck.toml``.
"""

from isaaclab.utils import configclass

from isaaclab_rl.rsl_rl import RslRlMLPModelCfg, RslRlOnPolicyRunnerCfg, RslRlPpoAlgorithmCfg

from .params import P


@configclass
class PPORunnerCfg(RslRlOnPolicyRunnerCfg):
    num_steps_per_env = P.training.steps_per_iteration
    max_iterations = 1  # each stage in the policy file sets its own length on the command line
    save_interval = P.training.save_every
    experiment_name = "open_duck_mini_flat"
    obs_groups = {"actor": ["policy"], "critic": ["critic" if P.sensors.privileged_critic else "policy"]}
    actor = RslRlMLPModelCfg(
        hidden_dims=list(P.network.hidden_layers),
        activation="elu",
        obs_normalization=False,
        distribution_cfg=RslRlMLPModelCfg.GaussianDistributionCfg(init_std=P.ppo.start_noise),
    )
    critic = RslRlMLPModelCfg(
        hidden_dims=list(P.network.hidden_layers),
        activation="elu",
        obs_normalization=False,
    )
    algorithm = RslRlPpoAlgorithmCfg(
        value_loss_coef=P.ppo.value_loss,
        use_clipped_value_loss=True,
        clip_param=P.ppo.clip,
        entropy_coef=P.training.entropy,
        num_learning_epochs=P.ppo.epochs,
        num_mini_batches=P.ppo.mini_batches,
        learning_rate=P.training.learning_rate,
        schedule="adaptive",
        gamma=P.ppo.discount,
        lam=P.ppo.lam,
        desired_kl=P.ppo.target_change,
        max_grad_norm=P.ppo.max_grad_norm,
    )


@configclass
class GetupPPORunnerCfg(PPORunnerCfg):
    """Same learner for the get-up task, logged to its own folder. Critic always gets its own inputs."""

    experiment_name = "open_duck_mini_getup"
    obs_groups = {"actor": ["policy"], "critic": ["critic"]}
