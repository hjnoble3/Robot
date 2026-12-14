"""Trains a policy through the stages in its policy file, tests every result, and rebuilds RESULTS.md.

    .\\duck.ps1 plan  [-Skill getup]               print the stages and requirements, then stop
    .\\duck.ps1 auto  [-Skill getup] [-Seed 123]   train, unattended (hours). Safe to stop and start again.

How it works
    A "chain" is one pass through the stages with one random seed. It starts from the policy named under
    [start] in the policy file (or from scratch if there is none) and fine-tunes one stage at a time. After
    each training run the policy's tests are run. A stage is accepted when its own requirement holds and the
    requirements accepted earlier still hold. A miss is trained once more with the stage's retry_settings.
    If that misses too, the chain carries on from the last accepted policy.

    Each trained run folder gets a stage.json saying which chain, stage and try it is. That file is the only
    record: a restart skips what it finds, and results.py reads the same files.

Plain Python (no simulator). It starts the simulator as separate processes through uv.
"""

import argparse
import ctypes
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import results
from policy_file import (
    ROOT,
    latest_checkpoint,
    load_policy,
    read_attempts,
    read_metrics,
    show_mark,
    stage_marks,
    stages_met,
)

UV = r"C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe"
PHYSICS = "physics=isaacsim_physx"
CONSOLE = ROOT / "logs" / "console"  # text output of training runs and the settings file each one used
LOG = ROOT / "logs" / "curriculum.log"
TEST_MINUTES = 45


def say(text: str) -> None:
    line = f"{datetime.now():%m-%d %H:%M:%S}  {text}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def gpu_note() -> str:
    try:
        q = (
            subprocess.run(
                ["nvidia-smi", "--query-gpu=enforced.power.limit,power.max_limit", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=20,
            )
            .stdout.split("\n")[0]
            .split(",")
        )
        return f"GPU power cap {float(q[0]):.0f} of {float(q[1]):.0f} W"
    except Exception:
        return "GPU state unknown"


def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    return repr(value)


def set_toml(text: str, section: str, key: str, value) -> str:
    """Replace ``key = ...`` inside ``[section]`` or add it; the section is created at the end if missing."""
    lines, new = text.splitlines(), f"{key} = {toml_value(value)}"
    head = next((i for i, line in enumerate(lines) if line.startswith(f"[{section}]")), None)
    if head is None:
        return "\n".join(lines + ["", f"[{section}]", new]) + "\n"
    end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    for i in range(head + 1, end):
        if lines[i].split("=")[0].strip() == key:
            lines[i] = new
            break
    else:
        lines.insert(head + 1, new)
    return "\n".join(lines) + "\n"


def apply_settings(text: str, settings: dict) -> str:
    for section, values in settings.items():
        for key, value in values.items():
            text = set_toml(text, section, key, value)
    return text


def run_step(what: str, arguments: list[str], output: Path, minutes: int, params: Path) -> bool:
    """Runs uv with these arguments, output to a file. A step that outlasts its time limit is stopped."""
    env = dict(
        os.environ, OPEN_DUCK_PARAMS=str(params), OMNI_KIT_ACCEPT_EULA="YES"
    )  # NVIDIA Omniverse License Agreement
    with open(output, "w") as out, open(f"{output}.err", "w") as err:
        process = subprocess.Popen([UV, *arguments], stdout=out, stderr=err, cwd=ROOT, env=env)
        try:
            process.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            say(f"  {what} took longer than {minutes} min and was stopped")
            return False
    return True


def test_policy(policy: dict, run_dir: Path, label: str) -> dict:
    """Runs the policy's tests on the newest checkpoint in a run folder. A test that already has a report is skipped."""
    checkpoint, info = latest_checkpoint(run_dir), policy["policy"]
    for test in info["tests"]:
        out = run_dir / f"{test}.json"
        if out.exists():
            continue
        arguments = [
            "run",
            "--extra",
            "isaacsim",
            "python",
            f"scripts\\{test}_test.py",
            "--task",
            info["task"],
            "--checkpoint",
            str(checkpoint),
            "--label",
            label,
            "--out",
            str(out),
            *policy.get("test_args", {}).get(test, []),
            PHYSICS,
        ]
        run_step(f"{label} {test} test", arguments, run_dir / f"{test}.log", TEST_MINUTES, run_dir / "duck_params.toml")
    return read_metrics(run_dir)


def train(
    policy: dict, name: str, params: Path, start: Path | None, iterations: int, seed: int
) -> tuple[Path | None, bool]:
    """Returns the new run folder (or None) and whether training ran to the end."""
    info, log_dir = policy["policy"], policy["log_dir"]
    before = {p.name for p in log_dir.glob("*")} if log_dir.exists() else set()
    arguments = [
        "run",
        "--extra",
        "isaacsim",
        "isaaclab",
        "train",
        "--rl_library",
        "rsl_rl",
        "--task",
        info["task"],
        "--run_name",
        name,
        "--num_envs",
        str(info["robots"]),
        "--max_iterations",
        str(iterations),
        "--seed",
        str(seed),
    ]
    if start:
        arguments += ["--checkpoint", str(start)]
    complete = run_step(
        f"{name} training", [*arguments, PHYSICS], CONSOLE / f"train_{name}.log", iterations * 20 // 60 + 20, params
    )
    new = sorted(p for p in log_dir.glob("*") if p.is_dir() and p.name not in before and latest_checkpoint(p))
    if not new:
        return None, False
    (new[-1] / "duck_params.toml").write_text(params.read_text())
    return new[-1], complete


def record(run_dir: Path, **info) -> None:
    (run_dir / "stage.json").write_text(json.dumps(info, indent=2))
    results.write()


def run_chain(policy: dict, chain: str, seed: int, only: list[str]) -> None:
    key, start = policy["key"], policy.get("start")
    done = {(a["stage"], a["try"]): a for a in read_attempts(policy) if a.get("chain") == chain}
    accepted_dir, kept = None, []
    if start:
        accepted_dir = policy["log_dir"] / start["run"]
        if not (accepted_dir / "duck_params.toml").exists():
            raise SystemExit(f"The start run {accepted_dir} has no duck_params.toml.")
        say(f"{chain}: measuring the start policy ({start['run']})")
        kept = stages_met(policy, test_policy(policy, accepted_dir, start["run"]))
    base_params = accepted_dir / "duck_params.toml" if accepted_dir else ROOT / "duck_params.toml"

    for stage in policy["stages"]:
        sid = stage["id"]
        if not stage.get("iterations") or (only and sid not in only):
            continue
        passed, first_try_dir = False, None
        for attempt in (1, 2):
            a = done.get((sid, attempt))
            if a is None:
                name = f"{chain}_{sid}_try{attempt}"
                settings = apply_settings(base_params.read_text(), stage.get("settings", {}))
                if attempt == 2:
                    settings = apply_settings(settings, stage.get("retry_settings", {}))
                params = CONSOLE / f"{name}.toml"
                params.write_text(settings)
                iterations = stage["iterations"] if attempt == 1 else stage.get("retry_iterations", stage["iterations"])
                source = first_try_dir if attempt == 2 and stage.get("retry_continues") else accepted_dir
                say(f"{chain}: {sid} {stage['title']}, try {attempt} - training {iterations} iterations ({gpu_note()})")
                run_dir, complete = train(
                    policy, name, params, latest_checkpoint(source) if source else None, iterations, seed
                )
                if run_dir is None:
                    say(
                        f"{chain}: {sid} try {attempt} - training produced no checkpoint (see logs\\console\\train_{name}.log)"
                    )
                    continue
                say(f"{chain}: {sid} try {attempt} - trained ({run_dir.name}); testing")
                met = stages_met(policy, test_policy(policy, run_dir, name))
                lost = [k for k in kept if k not in met]
                if sid in met and not lost and complete:
                    verdict = "accepted"
                elif sid not in met:
                    verdict = "miss"
                elif lost:
                    verdict = f"miss (lost {' '.join(lost)})"
                else:
                    verdict = "miss (stopped early)"
                record(
                    run_dir,
                    policy=key,
                    chain=chain,
                    stage=sid,
                    **{"try": attempt},
                    seed=seed,
                    iterations=iterations,
                    started_from=source.name if source else "scratch",
                    verdict=verdict,
                )
                say(f"{chain}: {sid} try {attempt} - {verdict} (stages met: {' '.join(met) or 'none'})")
                a = {"verdict": verdict, "dir": run_dir, "met": met}
            if attempt == 1:
                first_try_dir = a["dir"]
            if a["verdict"] == "accepted":
                accepted_dir, base_params, passed = a["dir"], a["dir"] / "duck_params.toml", True
                kept.append(sid)
                break
        if not passed:
            done = {(x["stage"], x["try"]): x for x in read_attempts(policy) if x.get("chain") == chain}
            carried = next(
                (done[(sid, t)] for t in (2, 1) if (sid, t) in done and all(k in done[(sid, t)]["met"] for k in kept)),
                None,
            )
            if stage.get("carry") and carried:
                accepted_dir, base_params = carried["dir"], carried["dir"] / "duck_params.toml"
                say(
                    f"{chain}: {sid} missed twice; later stages build on try {carried['try']} anyway. The stage is not passed."
                )
            else:
                say(f"{chain}: {sid} missed twice; later stages continue from the last accepted policy.")
    say(
        f"{chain}: finished. Last accepted run: {accepted_dir.name if accepted_dir else 'none'}. Stages kept: {' '.join(kept) or 'none'}."
    )


def print_plan(policy: dict) -> None:
    info = policy["policy"]
    print(f"\n{info['name']}: {info['goal']}\n  task {info['task']}, {info['robots']} robots, seeds {info['seeds']}")
    print(
        f"  start: {policy['start']['run'] if policy.get('start') else 'from scratch'}\n  tests: {', '.join(info['tests'])}"
    )
    for stage in policy["stages"]:
        trained = (
            f"{stage['iterations']} iterations (retry {stage.get('retry_iterations', stage['iterations'])})"
            if stage.get("iterations")
            else "the start policy"
        )
        print(f"\n  {stage['id']}  {stage['title']} - {trained}\n      {stage['goal']}")
        for label in ("settings", "retry_settings"):
            for section, values in stage.get(label, {}).items():
                print(
                    f"      {label.replace('_', ' ')}: [{section}] "
                    + ", ".join(f"{k} = {v}" for k, v in values.items())
                )
        for name, mark in stage_marks(policy, stage["id"]).items():
            print(f"      must: {show_mark(name, mark)}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("policy", help="Name of a file in policies/, without .toml (walker, getup).")
    parser.add_argument("--plan", action="store_true", help="Print the stages and requirements, then stop.")
    parser.add_argument(
        "--seed", type=int, action="append", help="Seed(s) to train; default: the seeds in the policy file."
    )
    parser.add_argument("--stages", default="", help="Only these stage ids, comma-separated.")
    args = parser.parse_args()
    policy = load_policy(args.policy)
    if args.plan:
        print_plan(policy)
        return
    CONSOLE.mkdir(parents=True, exist_ok=True)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # keep the computer awake while this runs
    seeds = args.seed or policy["policy"]["seeds"]
    say(f"===== {policy['key']} started: seeds {seeds} ({gpu_note()}) =====")
    for seed in seeds:
        try:
            run_chain(policy, f"seed{seed}", seed, [s for s in args.stages.split(",") if s])
        except Exception as error:  # one chain failing should not stop the next
            say(f"seed{seed} stopped with an error: {error!r}")
    results.write()
    say(f"===== {policy['key']} finished =====")


if __name__ == "__main__":
    sys.exit(main())
