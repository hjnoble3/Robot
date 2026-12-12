"""PPO settings for the Open Duck Mini walking task (based on Isaac Lab's G1 flat-terrain settings).

Tunable values live in ``duck_params.toml`` at the project root.
"""

from isaaclab.utils import configclass

from isaaclab_rl.rsl_rl import RslRlMLPModelCfg, RslRlOnPolicyRunnerCfg, RslRlPpoAlgorithmCfg

from open_duck_lab.params import P


@configclass
class PPORunnerCfg(RslRlOnPolicyRunnerCfg):
    num_steps_per_env = P.training.steps_per_iteration
    max_iterations = P.training.iterations
    save_interval = P.training.save_every
    experiment_name = "open_duck_mini_flat"
    obs_groups = {"actor": ["policy"], "critic": ["critic" if P.sensors.privileged_critic else "policy"]}
    actor = RslRlMLPModelCfg(
        hidden_dims=list(P.network.hidden_layers),
        activation="elu",
        obs_normalization=False,
        distribution_cfg=RslRlMLPModelCfg.GaussianDistributionCfg(init_std=1.0),
    )
    critic = RslRlMLPModelCfg(
        hidden_dims=list(P.network.hidden_layers),
        activation="elu",
        obs_normalization=False,
    )
    algorithm = RslRlPpoAlgorithmCfg(
        value_loss_coef=1.0,
        use_clipped_value_loss=True,
        clip_param=0.2,
        entropy_coef=P.training.entropy,
        num_learning_epochs=5,
        num_mini_batches=4,
        learning_rate=P.training.learning_rate,
        schedule="adaptive",
        gamma=0.99,
        lam=0.95,
        desired_kl=0.01,
        max_grad_norm=1.0,
    )


@configclass
class GetupPPORunnerCfg(PPORunnerCfg):
    """Same learner for the get-up task, logged to its own folder. Critic always gets its own inputs."""

    experiment_name = "open_duck_mini_getup"
    obs_groups = {"actor": ["policy"], "critic": ["critic"]}
