"""Reads ``duck.toml`` and scores saved test results against the pass marks in it.

``duck.toml`` (project root) holds everything:

    [rewards], [servo] ...     shared settings: every number the task, the robot and the learning algorithm use
    [walker], [getup]          one table per policy: its name, goal, task, seeds
    [<policy>.settings.*]      settings only that policy has, or its own values for shared ones
    [<policy>.tests.<name>]    how each skill is measured
    [[<policy>.stages]]        the training stages: what each changes in the settings, and what it must achieve

Plain Python, no simulator: used by ``train.py`` and ``results.py``, and by the tests (``test_setup``).
"""

import json
import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "duck.toml"
LOGS = ROOT / "logs" / "rsl_rl"
NOT_SETTINGS = ("policy", "tests", "stages")  # the other sections of a policy file are settings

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


def _file() -> dict:
    with open(CONFIG, "rb") as f:
        return tomllib.load(f)


def _is_policy(table) -> bool:
    return isinstance(table, dict) and "task" in table  # a policy names the task it trains; a settings section does not


def policy_names() -> list[str]:
    return [name for name, table in _file().items() if _is_policy(table)]


def load_policy(name: str) -> dict:
    """One policy from ``duck.toml``: the shared settings with the policy's own laid over them, plus
    ``policy`` (its name, goal, task ...), ``tests`` and ``stages``."""
    data = _file()
    if not _is_policy(data.get(name)):
        raise SystemExit(f"duck.toml has no policy named {name!r}. Policies: {', '.join(policy_names())}")
    table = data[name]
    shared = {k: v for k, v in data.items() if isinstance(v, dict) and not _is_policy(v)}
    policy = merge(shared, table.get("settings", {}))
    policy["policy"] = {k: v for k, v in table.items() if k not in ("settings", "tests", "stages")}
    policy["tests"], policy["stages"] = table.get("tests", {}), table.get("stages", [])
    policy["key"] = name
    policy["log_dir"] = LOGS / policy["policy"]["log_folder"]
    return policy


def all_policies() -> list[dict]:
    return [load_policy(name) for name in policy_names()]


# --- settings ------------------------------------------------------------------------------------------------


def base_settings(policy: dict) -> dict:
    """The settings of a policy, before any stage changes them."""
    return {k: dict(v) for k, v in policy.items() if isinstance(v, dict) and k not in NOT_SETTINGS}


def merge(settings: dict, changes: dict) -> dict:
    """``settings`` with ``changes`` ({section: {key: value}}) laid over it; neither argument is altered."""
    out = {section: dict(values) for section, values in settings.items()}
    for section, values in changes.items():
        out.setdefault(section, {}).update(values)
    return out


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return repr(value)


def dump_settings(settings: dict) -> str:
    """Settings as TOML text: one ``[section]`` per entry."""
    lines = []
    for section, values in settings.items():
        lines += [f"[{section}]", *(f"{key} = {_toml_value(value)}" for key, value in values.items()), ""]
    return "\n".join(lines)


def run_settings_file(run_dir: Path) -> Path | None:
    """The settings a run was trained with, if it saved them (``duck_params.toml`` is the older name)."""
    return next((p for p in (run_dir / "settings.toml", run_dir / "duck_params.toml") if p.exists()), None)


# --- pass marks ----------------------------------------------------------------------------------------------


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
        m["top_forward"], m["top_sideways"], m["top_turning"] = top.get("forward"), top.get("sideways"), top.get("turning")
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


def misses(marks: dict, metrics: dict) -> int:
    return sum(not holds(mark, metrics.get(name)) for name, mark in marks.items())


def stages_met(policy: dict, metrics: dict) -> list[str]:
    """Ids of the stages whose every pass mark holds for these measurements."""
    met = []
    for stage in policy["stages"]:
        marks = stage_marks(policy, stage["id"])
        if marks and not misses(marks, metrics):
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


# --- runs ----------------------------------------------------------------------------------------------------


def latest_checkpoint(run_dir: Path) -> Path | None:
    files = sorted(run_dir.glob("model_*.pt"), key=lambda p: int("".join(c for c in p.stem if c.isdigit()) or 0))
    return files[-1] if files else None


def read_attempts(policy: dict) -> list[dict]:
    """Every run folder of this policy that has a ``stage.json`` (written by train.py), oldest first."""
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


def best_attempt(policy: dict, attempts: list[dict]) -> dict | None:
    """The run that meets the most stages; ties go to more individual requirements held, then to the newest."""
    every_mark = {n: m for s in policy["stages"] for n, m in stage_marks(policy, s["id"]).items()}
    return max(attempts, key=lambda a: (len(a["met"]), -misses(every_mark, a["metrics"]), a["run"]), default=None)


def find_run(policy: dict, run: str = "") -> Path | None:
    """The folder of the named run, or of the best run when no name is given."""
    if run:
        folder = policy["log_dir"] / run
        return folder if folder.is_dir() else None
    best = best_attempt(policy, read_attempts(policy))
    return best["dir"] if best else None


def test_setup(test: str) -> dict:
    """Called first by every test: ``python duck_rl/tests/<test>_test.py <policy> [run folder]``.

    Everything else is looked up: the task and the test's settings from the policy file, the checkpoint and the
    settings it was trained with from the run folder (the best run if none is named). The command line is then
    rewritten into the options Isaac Lab expects, and the report goes to ``<run folder>/<test>.json``.
    """
    names = [a for a in sys.argv[1:] if not a.startswith("-") and "=" not in a]
    if not names:
        raise SystemExit(f"usage: python duck_rl/tests/{test}_test.py <policy> [run folder]")
    policy = load_policy(names[0])
    run_dir = find_run(policy, names[1] if len(names) > 1 else "")
    if run_dir is None or latest_checkpoint(run_dir) is None:
        raise SystemExit(f"No trained {policy['key']} run to test. Create one with:  .\\duck.ps1 {policy['key']}")
    os.environ["DUCK_POLICY"] = policy["key"]
    saved = run_settings_file(run_dir)
    if saved:
        os.environ["OPEN_DUCK_PARAMS"] = str(saved)
    else:
        os.environ.pop("OPEN_DUCK_PARAMS", None)
    settings = policy["tests"][test]
    robots = ["--num_envs", str(settings["robots"])] if "robots" in settings else []
    sys.argv = [sys.argv[0], "--task", policy["policy"]["task"], "--checkpoint", str(latest_checkpoint(run_dir)),
                "--out", str(run_dir / f"{test}.json"), "--label", run_dir.name, *robots, "physics=isaacsim_physx"]  # fmt: skip
    return settings
