"""Loads ``duck_params.toml`` from the project root (or the file named by ``OPEN_DUCK_PARAMS``)."""

import os
import tomllib
from pathlib import Path
from types import SimpleNamespace

PARAMS_FILE = Path(os.environ.get("OPEN_DUCK_PARAMS", Path(__file__).resolve().parents[2] / "duck_params.toml"))


def _load() -> SimpleNamespace:
    with open(PARAMS_FILE, "rb") as f:
        data = tomllib.load(f)
    return SimpleNamespace(**{section: SimpleNamespace(**values) for section, values in data.items()})


P = _load()
"""Parameters as ``P.<section>.<name>``, e.g. ``P.rewards.fall``."""
