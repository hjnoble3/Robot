"""Creates or updates a policy described in duck.toml: trains what is missing, tests it, rebuilds logs/RESULTS.md.

    .\\duck.ps1 walker            create or update the walker (hours; safe to stop and start again)
    .\\duck.ps1 walker plan       print the stages, their requirements, and what an update would train
    .\\duck.ps1 walker play       watch the best walker so far
    .\\duck.ps1 walker test       run the tests again on the best walker

Everything about a policy is in ``duck.toml``: the settings, the tests, the stages.
This script takes only the policy's name.

How an update works
    A "chain" is one pass through the stages with one random seed. The first stage is trained from scratch
    with the settings in duck.toml; every later stage fine-tunes the policy accepted before it, with that
    policy's settings plus the stage's own changes. After each training run the policy's tests are run. A stage
    is accepted when its own requirement holds and the requirements accepted earlier still hold. A miss is
    trained once more with the stage's retry_settings. If that misses too, the chain carries on from the last
    accepted policy.

    Nothing is trained twice. Each run folder has a stage.json saying which chain, stage and try it is, what
    it was trained from, and a fingerprint of the settings it used (the full list is beside it in
    settings.toml). An update reuses a run only when all of that still matches duck.toml, so:

      - add a stage, or change a setting               -> the stages that setting reaches are trained
      - change only a requirement (the pass lines)     -> saved runs are scored again; training only if needed
      - change only a test's settings                  -> nothing is trained; run "test" to measure again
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
from policy_file import (
    ROOT,
    base_settings,
    best_attempt,
    dump_settings,
    latest_checkpoint,
    load_policy,
    merge,
    read_attempts,
    read_metrics,
    run_settings_file,
    show_mark,
    stage_marks,
    stages_met,
)

UV = r"C:\isaacsim-projects\tools\uv-venv\Scripts\uv.exe"
PHYSICS = "physics=isaacsim_physx"
CONSOLE = ROOT / "logs" / "console"  # text output of training runs and the settings file each one used
LOG = ROOT / "logs" / "train.log"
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


def fingerprint(settings: dict, iterations: int) -> str:
    """A short code for how a run is trained. It changes when any setting or the length changes."""
    return hashlib.sha1(json.dumps([settings, iterations], sort_keys=True).encode()).hexdigest()[:10]


def reusable(attempt: dict, definition: str, source_name: str) -> bool:
    """Whether a saved run is what the policy file asks for now ("any" marks a run kept whatever the file says)."""
    if attempt.get("definition") == "any":
        return True
    return attempt.get("definition") == definition and attempt.get("started_from") == source_name


def run_step(what: str, key: str, arguments: list[str], output: Path, minutes: int, settings: Path | None = None) -> bool:
    """Runs uv with these arguments, output to a file. A step that outlasts its time limit is stopped."""
    env = dict(os.environ, DUCK_POLICY=key, OMNI_KIT_ACCEPT_EULA="YES")  # NVIDIA Omniverse License Agreement
    env.pop("OPEN_DUCK_PARAMS", None)
    if settings:
        env["OPEN_DUCK_PARAMS"] = str(settings)
    with open(output, "w") as out, open(f"{output}.err", "w") as err:
        process = subprocess.Popen([UV, *arguments], stdout=out, stderr=err, cwd=ROOT, env=env)
        try:
            process.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            say(f"  {what} took longer than {minutes} min and was stopped")
            return False
    return True


def test_policy(policy: dict, run_dir: Path, again: bool = False) -> dict:
    """Runs the policy's tests on the newest checkpoint of a run. A test that already has a report is skipped."""
    minutes = policy["policy"]["test_minutes"]
    for test in policy["tests"]:
        if (run_dir / f"{test}.json").exists() and not again:
            continue
        # A test takes the policy's name and the run folder; it looks everything else up in the policy file.
        arguments = ["run", "--extra", "isaacsim", "python", f"duck_rl\\tests\\{test}_test.py", policy["key"], run_dir.name]
        run_step(f"{run_dir.name} {test} test", policy["key"], arguments, run_dir / f"{test}.log", minutes)
    return read_metrics(run_dir)


def train(policy: dict, name: str, settings: Path, start: Path | None, iterations: int, seed: int) -> tuple[Path | None, bool]:
    """Returns the new run folder (or None) and whether training ran to the end."""
    task, log_dir, robots = policy["policy"]["task"], policy["log_dir"], policy["training"]["num_robots"]
    before = {p.name for p in log_dir.glob("*")} if log_dir.exists() else set()
    arguments = ["run", "--extra", "isaacsim", "isaaclab", "train", "--rl_library", "rsl_rl", "--task", task]
    arguments += ["--run_name", name, "--num_envs", str(robots), "--max_iterations", str(iterations), "--seed", str(seed)]
    if start:
        arguments += ["--checkpoint", str(start)]
    minutes = iterations * 20 // 60 + 20
    output = CONSOLE / f"train_{name}.log"
    complete = run_step(f"{name} training", policy["key"], [*arguments, PHYSICS], output, minutes, settings)
    new = sorted(p for p in log_dir.glob("*") if p.is_dir() and p.name not in before and latest_checkpoint(p))
    if not new:
        return None, False
    (new[-1] / "settings.toml").write_text(settings.read_text())
    return new[-1], complete


def run_chain(policy: dict, seed: int, only: list[str], dry: bool = False) -> None:
    """One seed through every stage. With ``dry``, say what would be trained and stop there."""
    key, chain = policy["key"], f"seed{seed}"
    attempts = [a for a in read_attempts(policy) if a.get("chain") in (chain, SHARED)]
    accepted, kept = None, []  # the run folder later stages build on; the stage ids every later run must keep
    current = base_settings(policy)  # the settings of that run; before any run, the policy file's own
    for stage in policy["stages"]:
        sid = stage["id"]
        tries, passed = {}, False
        for attempt in (1, 2):
            source = tries[1]["dir"] if attempt == 2 and stage.get("retry_continues") and 1 in tries else accepted
            source_name = source.name if source else "scratch"
            iterations = stage["iterations"] if attempt == 1 else stage.get("retry_iterations", stage["iterations"])
            settings = merge(current, stage.get("settings", {}))
            if attempt == 2:
                settings = merge(settings, stage.get("retry_settings", {}))
            definition = fingerprint(settings, iterations)
            a = next((x for x in attempts if x.get("stage") == sid and x.get("try") == attempt and reusable(x, definition, source_name)), None)
            if a is None:
                if only and sid not in only:
                    break
                if dry:
                    say(f"  {chain}: {sid} {stage['title']} - would train try {attempt}: {iterations} iterations from {source_name}")
                    return
                name = f"{chain}_{sid}_try{attempt}"
                settings_file = CONSOLE / f"{name}.toml"
                settings_file.write_text(dump_settings(settings))
                say(f"{chain}: {sid} {stage['title']}, try {attempt} - training {iterations} iterations from {source_name} ({gpu_note()})")
                run_dir, complete = train(policy, name, settings_file, latest_checkpoint(source) if source else None, iterations, seed)
                if run_dir is None:
                    say(f"{chain}: {sid} try {attempt} - training produced no checkpoint (see logs\\console\\train_{name}.log)")
                    continue
                say(f"{chain}: {sid} try {attempt} - trained ({run_dir.name}); testing")
                met = stages_met(policy, test_policy(policy, run_dir))
                a = {"dir": run_dir, "run": run_dir.name, "met": met, "complete": complete, "try": attempt}
            a["settings"] = settings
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
                accepted, current, passed = a["dir"], settings, True
                kept.append(sid)
                break
        if not passed and tries:
            carried = next((tries[t] for t in (2, 1) if t in tries and all(k in tries[t]["met"] for k in kept)), None)
            if stage.get("carry") and carried:
                accepted, current = carried["dir"], carried["settings"]
                say(f"{'  ' if dry else ''}{chain}: {sid} missed twice; later stages build on try {carried['try']} anyway. The stage is not passed.")
            elif len(tries) == 2:
                say(f"{'  ' if dry else ''}{chain}: {sid} missed twice. To try again, change the stage's settings under [{key}] in duck.toml or add a seed.")
    say(f"{'  ' if dry else ''}{chain}: up to date. Builds on: {accepted.name if accepted else 'nothing yet'}. Stages kept: {' '.join(kept) or 'none'}.")


def print_plan(policy: dict, seeds: list[int], only: list[str]) -> None:
    global QUIET
    QUIET = True
    info = policy["policy"]
    print(f"\n{info['name']}: {info['goal']}\n  described under [{policy['key']}] in duck.toml   task: {info['task']}")
    print(f"  {policy['training']['num_robots']} robots, seeds {seeds}, tests: {', '.join(policy['tests'])}")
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
    parser.add_argument("policy", help="Name of a policy in duck.toml (walker, getup).")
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
        run = next((a for a in attempts if a["run"] == args.run), None) if args.run else best_attempt(policy, attempts)
        if run is None:
            print(f"No trained {policy['key']} policy found. Create one with:  .\\duck.ps1 {policy['key']}", file=sys.stderr)
            return 1
        if args.action == "best":  # read by duck.ps1: the checkpoint, then the settings it was trained with (may be blank)
            print(latest_checkpoint(run["dir"]))
            print(run_settings_file(run["dir"]) or "")
            return 0
        say(f"testing {run['run']} again")
        test_policy(policy, run["dir"], again=True)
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
