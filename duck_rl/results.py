"""Writes RESULTS.md from the policy files and the test reports saved in the run folders.

    .\\duck.ps1 results          (or: .venv\\Scripts\\python.exe duck_rl\\results.py)

Nothing is typed by hand: the requirements come from ``policies/*.toml`` and the numbers from the .json files
each test wrote. Changing a pass mark and running this again re-scores every saved run.
"""


from policy_file import (
    METRICS,
    ROOT,
    SHORT,
    all_policies,
    holds,
    latest_checkpoint,
    read_attempts,
    show,
    show_mark,
    stage_marks,
)


def misses(marks: dict, metrics: dict) -> int:
    return sum(not holds(mark, metrics.get(name)) for name, mark in marks.items())


def best_for_stage(stage_id: str, marks: dict, attempts: list[dict]) -> tuple[dict | None, bool]:
    """The run to show for a stage, and whether it passes: most stages met, else fewest marks missed; newest wins ties."""
    passing = [a for a in attempts if stage_id in a["met"]]
    if passing:
        return max(passing, key=lambda a: (len(a["met"]), a["run"])), True
    tested = [a for a in attempts if any(name in a["metrics"] for name in marks)]
    if not tested:
        return None, False
    return min(tested, key=lambda a: (misses(marks, a["metrics"]), -len(a["met"]), [-ord(c) for c in a["run"]])), False


def best_attempt(policy: dict, attempts: list[dict]) -> dict | None:
    """The run that meets the most stages; ties go to more individual requirements held, then to the newest."""
    every_mark = {n: m for s in policy["stages"] for n, m in stage_marks(policy, s["id"]).items()}
    return max(attempts, key=lambda a: (len(a["met"]), -misses(every_mark, a["metrics"]), a["run"]), default=None)


def policy_section(policy: dict) -> list[str]:
    info, attempts = policy["policy"], read_attempts(policy)
    out = [
        f"## {info['name']}",
        "",
        f"**Goal:** {info['goal']}",
        "",
        f"- Senses: {info['senses']}",
        f"- Outputs: {info['outputs']}",
        f"- Each practice attempt: {info['episode']}",
        f"- Requirements and training stages: `policies/{policy['key']}.toml`",
        "",
    ]

    out += ["### Stages", "", "| Stage | Requirement | Status | Measured | Run |", "|---|---|---|---|---|"]
    for stage in policy["stages"]:
        marks = stage_marks(policy, stage["id"])
        run, passed = best_for_stage(stage["id"], marks, attempts)
        requirement = "<br>".join(show_mark(name, mark) for name, mark in marks.items())
        if run is None:
            status, measured, name = "Not tested", "-", "-"
        else:
            status = "**Passed**" if passed else "Not passed (closest run shown)"
            measured = "<br>".join(
                f"{show(n, run['metrics'].get(n))}{'' if holds(m, run['metrics'].get(n)) else ' (miss)'}"
                for n, m in marks.items()
            )
            name = f"`{run['run']}`"
        out.append(f"| {stage['id']} {stage['title']} | {requirement} | {status} | {measured} | {name} |")
    out.append("")

    if attempts:
        best = best_attempt(policy, attempts)
        checkpoint = latest_checkpoint(best["dir"])
        out += [
            "### Best policy so far",
            "",
            f"`{best['run']}` meets the most stages: {', '.join(best['met']) or 'none'}. Ties go to the run that holds more",
            "individual requirements, then to the newest.",
            "",
        ]
        if checkpoint:
            out += [f"File: `{checkpoint.relative_to(ROOT)}`", ""]
        out += [f"- {METRICS[n][0]}: {show(n, v)}" for n, v in best["metrics"].items() if n in METRICS]
        out.append("")

        columns = info.get("columns", [])
        out += [
            "### Every attempt",
            "",
            "Accepted = met its own requirement and kept the ones accepted before it. One training run per row.",
            "Shoves are 0.8 m/s. Speed error is the error divided by the allowed error (1 or less passes); a dash means",
            "the run was tested before that measurement existed.",
            "",
            "| Run | Chain | Stage | Try | Seed | Verdict | Stages met | "
            + " | ".join(SHORT.get(c, METRICS[c][0]) for c in columns)
            + " |",
            "|---|---|---|---|---|---|---|" + "---|" * len(columns),
        ]
        for a in attempts:
            cells = " | ".join(show(c, a["metrics"].get(c)) for c in columns)
            out.append(
                f"| `{a['run']}` | {a.get('chain', '-')} | {a.get('stage', '-')} | {a.get('try', '-')} | {a.get('seed', '-')} "
                f"| {a.get('verdict', '-')} | {' '.join(a['met']) or '-'} | {cells} |"
            )
        out.append("")
        notes = [f"- `{a['run']}`: {a['note']}" for a in attempts if a.get("note")]
        if notes:
            out += ["### Notes", ""] + notes + [""]
    else:
        out += ["No trained runs recorded yet.", ""]
    return out


def write() -> None:
    lines = [
        "# Results",
        "",
        "Written by `duck_rl/results.py`. Do not edit: run `.\\duck.ps1 results` to rebuild it.",
        "",
        "Every figure is from simulation, on the stock Open Duck Mini. Real servos have gear slop, voltage sag and",
        "heat, so real limits are lower. A policy is tested on 100 to 1,000 robots at once; a share such as 96% is the",
        "share of those robots.",
        "",
    ]
    for policy in all_policies():
        lines += policy_section(policy)
    (ROOT / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {ROOT / 'RESULTS.md'}")


if __name__ == "__main__":
    write()
