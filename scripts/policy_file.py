"""Reads the policy files in ``policies/`` and scores saved test results against their pass marks.

Plain Python, no simulator: used by ``curriculum.py`` and ``results.py``, and by the test scripts to look up
the marks they print. A policy file lists stages; each stage has a ``pass`` table such as::

    [stages.pass]
    stand_shove08_settled = ">= 0.95"

The names on the left are the measurements in ``METRICS`` below, read from the .json files the tests write
into a run folder (``read_metrics``).
"""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICIES = ROOT / "policies"
LOGS = ROOT / "logs" / "rsl_rl"

# name: (plain description, unit). Unit "share" is printed as a percentage.
METRICS = {
    "stand_stayed_up": ("Standing: robots still up", "share"),
    "stand_drift_cm": ("Standing: drift", "cm"),
    "stand_turn_deg": ("Standing: turned", "deg"),
    "stand_feet_planted": ("Standing: time with both feet down", "share"),
    "stand_servo_load": ("Standing: busiest servo, share of its torque limit", "share"),
    "stand_shove08_settled": ("Shoved at 0.8 m/s while standing: settled again", "share"),
    "stand_shove10_settled": ("Shoved at 1.0 m/s while standing: settled again", "share"),
    "transition_stayed_up": ("Starts, stops, turns: robots still up", "share"),
    "transition_tracking_miss": ("Starts, stops, turns: speed error / allowed error", ""),
    "transition_stop_s": ("Time to stop", "s"),
    "transition_still_end": ("Standing still at the end", "share"),
    "walk_shove08_stayed_up": ("Shoved at 0.8 m/s while walking: still up", "share"),
    "walk_shove_limit": ("Hardest shove survived while walking", "m/s"),
    "top_forward": ("Top forward speed", "m/s"),
    "top_sideways": ("Top sideways speed", "m/s"),
    "top_turning": ("Top turn rate", "rad/s"),
    "payload_limit": ("Heaviest load carried while walking", "kg"),
    "threshold_cm": ("Tallest threshold crossed", "cm"),
    "rough_cm": ("Roughest blocks crossed", "cm"),
    "steps_up_cm": ("Tallest step up", "cm"),
    "steps_down_cm": ("Tallest step down", "cm"),
    "ramp_up_deg": ("Steepest ramp up", "deg"),
    "ramp_down_deg": ("Steepest ramp down", "deg"),
    "getup_standing": ("Standing 8 s after being dropped", "share"),
    "getup_time_s": ("Median time to stand", "s"),
}


# Short headings for the attempts table in RESULTS.md.
SHORT = {
    "stand_shove08_settled": "Shove standing",
    "transition_stayed_up": "Start/stop: up",
    "transition_tracking_miss": "Speed error",
    "walk_shove08_stayed_up": "Shove walking",
    "top_forward": "Top speed",
    "threshold_cm": "Threshold",
    "steps_up_cm": "Step up",
    "ramp_up_deg": "Ramp up",
    "getup_standing": "Standing",
    "getup_time_s": "Time to stand",
}


def load_policy(name: str) -> dict:
    """The policy file ``policies/<name>.toml`` as a dictionary, with ``key`` set to ``name``."""
    with open(POLICIES / f"{name}.toml", "rb") as f:
        policy = tomllib.load(f)
    policy["key"] = name
    policy["log_dir"] = LOGS / policy["policy"]["log_folder"]
    return policy


def all_policies() -> list[dict]:
    return [load_policy(p.stem) for p in sorted(POLICIES.glob("*.toml"), key=lambda p: p.stem != "walker")]


def parse_mark(text: str) -> tuple[str, float]:
    """``">= 0.95"`` -> ``(">=", 0.95)``."""
    op, value = text.split()
    if op not in (">=", "<="):
        raise ValueError(f"A pass mark must start with >= or <=, not {text!r}")
    return op, float(value)


def stage_marks(policy: dict | str, stage_id: str, prefix: str = "") -> dict[str, tuple[str, float]]:
    """The pass marks of one stage. With ``prefix``, only those names, with the prefix removed."""
    if isinstance(policy, str):
        policy = load_policy(policy)
    stage = next(s for s in policy["stages"] if s["id"] == stage_id)
    marks = {k: parse_mark(v) for k, v in stage.get("pass", {}).items()}
    return {k[len(prefix) :]: v for k, v in marks.items() if k.startswith(prefix)}


def _json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _row(rows: list, **match) -> dict:
    return next((r for r in rows or [] if all(r.get(k) == v for k, v in match.items())), {})


def read_metrics(run_dir: Path) -> dict[str, float]:
    """Every measurement found in the test reports of one run folder."""
    m: dict[str, float | None] = {}
    stand = _json(run_dir / "stand.json")
    if stand:
        still = _row(stand.get("rows"), kind="still")  # the group told to stand with no shove and no load
        for key in ("stayed_up", "drift_cm", "turn_deg", "feet_planted", "servo_load"):
            m[f"stand_{key}"] = still.get(key)
        m["stand_shove08_settled"] = _row(stand.get("rows"), kind="shove", value=0.8).get("settled")
        m["stand_shove10_settled"] = _row(stand.get("rows"), kind="shove", value=1.0).get("settled")
    transition = _json(run_dir / "transition.json")
    if transition:
        for key, check in transition.get("stage_3", {}).get("checks", {}).items():
            m[f"transition_{key}"] = check.get("value")
    capability = _json(run_dir / "capability.json")
    if capability:
        top = capability.get("top_speed", {})
        m["top_forward"], m["top_sideways"], m["top_turning"] = (
            top.get("forward"),
            top.get("sideways"),
            top.get("turning"),
        )
        m["walk_shove08_stayed_up"] = _row(capability.get("push"), push=0.8).get("stayed_up")
        m["walk_shove_limit"] = capability.get("push_limit")
        m["payload_limit"] = capability.get("payload_limit")
    terrain = _json(run_dir / "terrain.json")
    if terrain:
        limits = terrain.get("limits", {})
        for name, key in (
            ("threshold_cm", "threshold_walk"),
            ("rough_cm", "rough_walk"),
            ("steps_up_cm", "stairs_up_walk"),
            ("steps_down_cm", "stairs_down_walk"),
            ("ramp_up_deg", "slope_up_walk"),
            ("ramp_down_deg", "slope_down_walk"),
        ):
            m[name] = limits.get(key)
    getup = _json(run_dir / "getup.json")
    if getup:
        m["getup_standing"] = getup.get("all", {}).get("standing")
        m["getup_time_s"] = getup.get("all", {}).get("time_s")
    return {k: v for k, v in m.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def holds(mark: tuple[str, float], value: float | None) -> bool:
    op, limit = mark
    return value is not None and (value >= limit if op == ">=" else value <= limit)


def stages_met(policy: dict, metrics: dict) -> list[str]:
    """Ids of the stages whose every pass mark holds for these measurements."""
    met = []
    for stage in policy["stages"]:
        marks = stage_marks(policy, stage["id"])
        if marks and all(holds(mark, metrics.get(name)) for name, mark in marks.items()):
            met.append(stage["id"])
    return met


def show(name: str, value: float | None) -> str:
    """A measurement as text, in the unit ``METRICS`` gives it."""
    if value is None:
        return "-"
    unit = METRICS.get(name, ("", ""))[1]
    if unit == "share":
        return f"{100 * value:.0f}%"
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{text} {unit}".strip()


def show_mark(name: str, mark: tuple[str, float]) -> str:
    op, limit = mark
    return f"{METRICS.get(name, (name, ''))[0]} {'at least' if op == '>=' else 'at most'} {show(name, limit)}"


def latest_checkpoint(run_dir: Path) -> Path | None:
    files = sorted(run_dir.glob("model_*.pt"), key=lambda p: int("".join(c for c in p.stem if c.isdigit()) or 0))
    return files[-1] if files else None


def read_attempts(policy: dict) -> list[dict]:
    """Every run folder of this policy that has a ``stage.json`` (written by curriculum.py), oldest first."""
    attempts = []
    for run_dir in sorted(p for p in policy["log_dir"].glob("*") if p.is_dir()):
        info = _json(run_dir / "stage.json")
        if not info or info.get("policy") != policy["key"]:
            continue
        info["run"], info["dir"] = run_dir.name, run_dir
        info["metrics"] = read_metrics(run_dir)
        info["met"] = stages_met(policy, info["metrics"])
        attempts.append(info)
    return attempts
