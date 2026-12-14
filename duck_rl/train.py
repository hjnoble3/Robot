"""Creates or updates a policy from its file in policies/: trains what is missing, tests it, rebuilds RESULTS.md.

    .\\duck.ps1 walker            create or update the walker (hours; safe to stop and start again)
    .\\duck.ps1 walker plan       print the stages, their requirements, and what an update would train
    .\\duck.ps1 walker play       watch the best walker so far
    .\\duck.ps1 walker test       run the tests again on the best walker

How an update works
    A "chain" is one pass through the stages with one random seed. The first stage is trained from scratch;
    every later stage fine-tunes the policy accepted before it. After each training run the policy's tests are
    run. A stage is accepted when its own requirement holds and the requirements accepted earlier still hold.
    A miss is trained once more with the stage's retry_settings. If that misses too, the chain carries on from
    the last accepted policy.

    Nothing is trained twice. Each run folder has a stage.json saying which chain, stage and try it is, what
    it was trained from, and the stage settings it used. An update reuses a run only when all of that still
    matches the policy file, so:

      - add a stage, or change a stage's settings      -> that stage (and what is built on it) is trained
      - change only a requirement (the pass lines)     -> saved runs are scored again; training only if needed
      - nothing changed                                 -> nothing to do

Plain Python (no simulator). It starts the simulator as separate processes through uv.
"""

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import results
from policy_file import ROOT, latest_checkpoint, load_policy, read_attempts, read_metrics, show_mark, stage_marks, stages_met

UV = r"C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe"
PHYSICS = "physics=isaacsim_physx"
CONSOLE = ROOT / "logs" / "console"  # text output of training runs and the settings file each one used
LOG = ROOT / "logs" / "train.log"
TEST_MINUTES = 45
SHARED = "all-seeds"  # a run every chain may use (the hand-trained stage-1 walker)
QUIET = False


def say(text: str) -> None:
    line = f"{datetime.now():%m-%d %H:%M:%S}  {text}"
    print(text if QUIET else line, flush=True)
    if not QUIET:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def gpu_note() -> str:
    try:
        query = ["nvidia-smi", "--query-gpu=enforced.power.limit,power.max_limit", "--format=csv,noheader,nounits"]
        q = subprocess.run(query, capture_output=True, text=True, timeout=20).stdout.split("\n")[0].split(",")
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
        return "\n".join([*lines, "", f"[{section}]", new]) + "\n"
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


def stage_definition(stage: dict) -> str:
    """A short fingerprint of how a stage is trained. It changes when the stage's settings or length change."""
    parts = {k: stage.get(k) for k in ("settings", "retry_settings", "iterations", "retry_iterations", "retry_continues")}
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:10]


def run_params(run_dir: Path | None) -> Path:
    """The settings a run was trained with; runs trained by hand before this was recorded used duck_params.toml."""
    saved = run_dir / "duck_params.toml" if run_dir else None
    return saved if saved and saved.exists() else ROOT / "duck_params.toml"


def run_step(what: str, arguments: list[str], output: Path, minutes: int, params: Path) -> bool:
    """Runs uv with these arguments, output to a file. A step that outlasts its time limit is stopped."""
    env = dict(os.environ, OPEN_DUCK_PARAMS=str(params), OMNI_KIT_ACCEPT_EULA="YES")  # NVIDIA Omniverse License Agreement
    with open(output, "w") as out, open(f"{output}.err", "w") as err:
        process = subprocess.Popen([UV, *arguments], stdout=out, stderr=err, cwd=ROOT, env=env)
        try:
            process.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            say(f"  {what} took longer than {minutes} min and was stopped")
            return False
    return True


def test_policy(policy: dict, run_dir: Path, label: str, again: bool = False) -> dict:
    """Runs the policy's tests on the newest checkpoint of a run. A test that already has a report is skipped."""
    checkpoint, info = latest_checkpoint(run_dir), policy["policy"]
    for test in info["tests"]:
        out = run_dir / f"{test}.json"
        if out.exists() and not again:
            continue
        arguments = ["run", "--extra", "isaacsim", "python", f"duck_rl\\tests\\{test}_test.py", "--task", info["task"]]
        arguments += ["--checkpoint", str(checkpoint), "--label", label, "--out", str(out)]
        arguments += [*policy.get("test_args", {}).get(test, []), PHYSICS]
        run_step(f"{label} {test} test", arguments, run_dir / f"{test}.log", TEST_MINUTES, run_params(run_dir))
    return read_metrics(run_dir)


def train(policy: dict, name: str, params: Path, start: Path | None, iterations: int, seed: int) -> tuple[Path | None, bool]:
    """Returns the new run folder (or None) and whether training ran to the end."""
    info, log_dir = policy["policy"], policy["log_dir"]
    before = {p.name for p in log_dir.glob("*")} if log_dir.exists() else set()
    arguments = ["run", "--extra", "isaacsim", "isaaclab", "train", "--rl_library", "rsl_rl", "--task", info["task"]]
    arguments += ["--run_name", name, "--num_envs", str(info["robots"]), "--max_iterations", str(iterations), "--seed", str(seed)]
    if start:
        arguments += ["--checkpoint", str(start)]
    minutes = iterations * 20 // 60 + 20
    complete = run_step(f"{name} training", [*arguments, PHYSICS], CONSOLE / f"train_{name}.log", minutes, params)
    new = sorted(p for p in log_dir.glob("*") if p.is_dir() and p.name not in before and latest_checkpoint(p))
    if not new:
        return None, False
    (new[-1] / "duck_params.toml").write_text(params.read_text())
    return new[-1], complete


def run_chain(policy: dict, seed: int, only: list[str], dry: bool = False) -> None:
    """One seed through every stage. With ``dry``, say what would be trained and stop there."""
    key, chain = policy["key"], f"seed{seed}"
    attempts = [a for a in read_attempts(policy) if a.get("chain") in (chain, SHARED)]
    accepted, kept = None, []  # the run folder later stages build on; the stage ids every later run must keep
    for stage in policy["stages"]:
        sid, definition = stage["id"], stage_definition(stage)
        base = run_params(accepted)
        tries, passed = {}, False
        for attempt in (1, 2):
            source = tries[1]["dir"] if attempt == 2 and stage.get("retry_continues") and 1 in tries else accepted
            source_name = source.name if source else "scratch"
            a = next((x for x in attempts if x.get("stage") == sid and x.get("try") == attempt and (
                x.get("definition") == "any" or (x.get("definition") == definition and x.get("started_from") == source_name)
            )), None)  # fmt: skip
            if a is None:
                if only and sid not in only:
                    break
                iterations = stage["iterations"] if attempt == 1 else stage.get("retry_iterations", stage["iterations"])
                if dry:
                    say(f"  {chain}: {sid} {stage['title']} - would train try {attempt}: {iterations} iterations from {source_name}")
                    return
                name = f"{chain}_{sid}_try{attempt}"
                settings = apply_settings(base.read_text(), stage.get("settings", {}))
                if attempt == 2:
                    settings = apply_settings(settings, stage.get("retry_settings", {}))
                params = CONSOLE / f"{name}.toml"
                params.write_text(settings)
                say(f"{chain}: {sid} {stage['title']}, try {attempt} - training {iterations} iterations from {source_name} ({gpu_note()})")
                run_dir, complete = train(policy, name, params, latest_checkpoint(source) if source else None, iterations, seed)
                if run_dir is None:
                    say(f"{chain}: {sid} try {attempt} - training produced no checkpoint (see logs\\console\\train_{name}.log)")
                    continue
                say(f"{chain}: {sid} try {attempt} - trained ({run_dir.name}); testing")
                met = stages_met(policy, test_policy(policy, run_dir, name))
                a = {"dir": run_dir, "run": run_dir.name, "met": met, "complete": complete, "try": attempt}
            lost = [k for k in kept if k not in a["met"]]
            ok = sid in a["met"] and not lost and a.get("complete", True)
            verdict = "accepted" if ok else "miss" if sid not in a["met"] else f"miss (lost {' '.join(lost)})" if lost else "miss (stopped early)"
            if "stage" not in a:  # a new run: record it
                record = dict(policy=key, chain=chain, stage=sid, seed=seed, iterations=iterations, started_from=source_name,
                              definition=definition, complete=a["complete"], verdict=verdict)  # fmt: skip
                record["try"] = attempt
                (a["dir"] / "stage.json").write_text(json.dumps(record, indent=2))
                results.write()
            say(f"{'  ' if dry else ''}{chain}: {sid} {stage['title']}, try {attempt} - {verdict} ({a['run']}; stages met: {' '.join(a['met']) or 'none'})")
            tries[attempt] = a
            if ok:
                accepted, passed = a["dir"], True
                kept.append(sid)
                break
        if not passed and tries:
            carried = next((tries[t] for t in (2, 1) if t in tries and all(k in tries[t]["met"] for k in kept)), None)
            if stage.get("carry") and carried:
                accepted = carried["dir"]
                say(f"{'  ' if dry else ''}{chain}: {sid} missed twice; later stages build on try {carried['try']} anyway. The stage is not passed.")
            elif len(tries) == 2:
                say(f"{'  ' if dry else ''}{chain}: {sid} missed twice. To try again, change the stage's settings in policies\\{key}.toml or add a seed.")
    say(f"{'  ' if dry else ''}{chain}: up to date. Builds on: {accepted.name if accepted else 'nothing yet'}. Stages kept: {' '.join(kept) or 'none'}.")


def print_plan(policy: dict, seeds: list[int], only: list[str]) -> None:
    global QUIET
    QUIET = True
    info = policy["policy"]
    print(f"\n{info['name']}: {info['goal']}\n  file: policies\\{policy['key']}.toml   task: {info['task']}")
    print(f"  {info['robots']} robots, seeds {seeds}, tests: {', '.join(info['tests'])}")
    for stage in policy["stages"]:
        length = f"{stage['iterations']} iterations (retry {stage.get('retry_iterations', stage['iterations'])})"
        print(f"\n  {stage['id']}  {stage['title']} - {length}\n      {stage['goal']}")
        for label in ("settings", "retry_settings"):
            for section, values in stage.get(label, {}).items():
                print(f"      {label.replace('_', ' ')}: [{section}] " + ", ".join(f"{k} = {v}" for k, v in values.items()))
        for name, mark in stage_marks(policy, stage["id"]).items():
            print(f"      must: {show_mark(name, mark)}")
    print("\nWhat an update would do now:")
    for seed in seeds:
        run_chain(policy, seed, only, dry=True)
    print()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("policy", help="Name of a file in policies/, without .toml (walker, getup).")
    parser.add_argument("action", nargs="?", default="update", choices=["update", "plan", "best", "test"])
    parser.add_argument("--seed", type=int, action="append", help="Seed(s) to use; default: the seeds in the policy file.")
    parser.add_argument("--stage", default="", help="Only train these stage ids, comma-separated.")
    parser.add_argument("--run", default="", help="test: a run folder name instead of the best run.")
    args = parser.parse_args()
    policy = load_policy(args.policy)
    seeds, only = args.seed or policy["policy"]["seeds"], [s for s in args.stage.split(",") if s]

    if args.action == "plan":
        print_plan(policy, seeds, only)
        return 0
    if args.action in ("best", "test"):
        attempts = read_attempts(policy)
        run = next((a for a in attempts if a["run"] == args.run), None) if args.run else results.best_attempt(policy, attempts)
        if run is None:
            print(f"No trained {policy['key']} policy found. Create one with:  .\\duck.ps1 {policy['key']}", file=sys.stderr)
            return 1
        if args.action == "best":  # read by duck.ps1: the checkpoint, then the settings it was trained with
            print(latest_checkpoint(run["dir"]))
            print(run_params(run["dir"]))
            return 0
        say(f"testing {run['run']} again")
        test_policy(policy, run["dir"], run["run"], again=True)
        results.write()
        return 0

    CONSOLE.mkdir(parents=True, exist_ok=True)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # keep the computer awake while this runs
    say(f"===== {policy['key']} update: seeds {seeds} ({gpu_note()}) =====")
    for seed in seeds:
        try:
            run_chain(policy, seed, only)
        except Exception as error:  # one chain failing should not stop the next
            say(f"seed{seed} stopped with an error: {error!r}")
    results.write()
    say(f"===== {policy['key']} update finished =====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
