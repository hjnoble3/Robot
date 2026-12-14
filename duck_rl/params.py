"""The settings the task files read, as ``P.<section>.<name>`` (for example ``P.rewards.fall``).

They come from ``duck.toml`` in the project root: the shared settings, with the settings of the policy named by
the environment variable ``DUCK_POLICY`` (``walker`` if it is not set) laid over them. When ``OPEN_DUCK_PARAMS``
names a settings file saved with a training run, its values are laid over those, so a saved policy is always
played and tested with the numbers it was trained with. ``duck.ps1`` and ``train.py`` set both variables.
"""

import os
import tomllib
from types import SimpleNamespace

from .policy_file import base_settings, load_policy, merge


def _load() -> SimpleNamespace:
    settings = base_settings(load_policy(os.environ.get("DUCK_POLICY", "walker")))
    run_file = os.environ.get("OPEN_DUCK_PARAMS")
    if run_file:
        with open(run_file, "rb") as f:
            settings = merge(settings, {k: v for k, v in tomllib.load(f).items() if isinstance(v, dict)})
    return SimpleNamespace(**{section: SimpleNamespace(**values) for section, values in settings.items()})


P = _load()
