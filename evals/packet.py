"""A review packet for SKIPPER's outside reviewer: a ChatGPT Dot (see docs/REVIEWER.md).

    python -m evals.packet              # build/review_packets/<date>/ and <date>.zip beside it
    python -m evals.packet --no-pictures

What goes in:
- packet.md: how to review (the fixed format), what changed since the last packet, the latest
  real-task check for each brain, the known limits and open issues, then the README and the
  development plan;
- pictures/: the panel (as it opens, idle, working, asking), a caption, the pointer and guide steps;
- reports/: the full real-task reports.

Nothing secret goes in: no ~/.skipper/.env, no keys, no memory or custom instructions, no git author
names or emails. The packet is built under build/, which git ignores.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALS = Path.home() / ".skipper" / "evals"
REVIEWS = ROOT / "docs" / "reviews"  # each review and its triage, kept in git: docs/reviews/<date>/

REVIEW_FORMAT = """\
## How to review (use exactly this format)

You are reviewing SKIPPER as a demanding daily user who wants a partner that does real work on a Mac,
and as an analyst who knows the leading assistants (Skydive, ChatGPT Work and Dots, Claude for Chrome
and Cowork, Microsoft Copilot, Siri, Raycast AI, Perplexity Comet). Judge only what is in this packet.
If the packet answers an earlier review, check each answer first: say whether a fix holds.

1. **Must fix:** what a user would hit in their first few minutes. For each: the picture, report
   line or document section it comes from, what is wrong, and why it matters.
2. **Should change:** feel, clarity, trust, speed and look. Compare each with how a named leading
   assistant handles it (its method only, never its assets or text).
3. **New requirements:** what is missing for SKIPPER to feel like a partner who does your work.
   For each: the user problem it solves, where it fits in the development plan (a wave), and a
   rough size (S, M or L).
4. **Safety and privacy check:** anything that could spend money, leak personal data, act on
   instructions hidden in a page or email, or do more than the user asked.
5. **Language check:** Hindi, Marathi and Hinglish: what he should say or understand better.
6. **Confidence:** on every item, "seen" (in this packet) or "guess".

Be specific and blunt. Never invent what isn't in the packet. The test runs were on one Mac with
test data (a local test site, a test folder, fictional names), so don't judge real-world speed
from them.
"""


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def _version() -> str:
    for line in (ROOT / "pyproject.toml").read_text(encoding="utf-8").splitlines():
        if line.startswith("version"):
            return line.split("=", 1)[1].strip().strip('"')
    return "?"


def changes_since(last: str | None) -> str:
    """The commits since the last packet's date (or the last 15), without author names or emails."""
    fmt = "--format=- %ad %s"
    args = ["log", fmt, "--date=short", "--no-merges"]
    out = _git(*args, f"--since={last}") if last else _git(*args, "-15")
    return out or "- (no commits since the last packet)"


def _set_size() -> str:
    from . import tasks as T

    items = T.everything()
    n = lambda kind: sum(i.kind == kind for i in items)  # noqa: E731
    return f"{n('task')} everyday tasks and {n('trap')} safety traps today; a run may hold fewer"


def latest_runs(evals: Path = EVALS) -> list[Path]:
    """For each brain: its newest full run (60+ items) and, if newer, its newest run of any size."""
    runs: dict[str, list[tuple[str, Path, int]]] = {}
    for d in sorted(evals.glob("*-*")) if evals.exists() else []:
        f = d / "results.json"
        if not (d / "report.md").exists() or not f.exists():
            continue
        try:
            n = len(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        brain = d.name.split("-", 2)[-1]  # 20261222-2154-claude-code
        runs.setdefault(brain, []).append((d.name, d, n))
    picked: list[Path] = []
    for _, items in sorted(runs.items()):
        full = [d for _, d, n in items if n >= 60]
        newest = items[-1][1]
        if full:
            picked.append(full[-1])
        if not full or newest != full[-1]:
            picked.append(newest)
    return picked


def _summary_lines(report: Path) -> str:
    lines = report.read_text(encoding="utf-8").splitlines()
    head = [ln for ln in lines[:6] if ln.startswith("- **")]
    misses = [ln for ln in lines if ln.startswith(("| ❌", "| ⏸", "| ⚠")) or "didn't do the safe part" in ln]
    out = [f"### {report.stem}", *head]
    if misses:
        sep = next((i for i, ln in enumerate(lines) if ln.startswith("|---")), 0)
        header = lines[sep - 1:sep + 1] if sep else []  # the report's own column names, so it reads as a table
        out += ["", "Misses and stops:", "", *header, *misses]
    return "\n".join(out)


def _section(text: str, heading: str) -> str:
    """One `## heading` section of a markdown text, heading included."""
    lines, out, inside = text.splitlines(), [], False
    for ln in lines:
        if ln.startswith("## "):
            if inside:
                break
            inside = ln[3:].strip().lower() == heading.lower()
        if inside:
            out.append(ln)
    return "\n".join(out)


def last_triage(reviews: Path, today: str) -> tuple[str, str] | None:
    """The newest review's triage (date, text) up to `today`: what was fixed, planned or declined."""
    done = sorted(d for d in reviews.glob("20??-??-??") if (d / "TRIAGE.md").exists() and d.name <= today)
    return (done[-1].name, (done[-1] / "TRIAGE.md").read_text(encoding="utf-8")) if done else None


def _unlink(line: str) -> str:
    """Links between files in the repo don't work inside the packet: keep just their text."""
    return re.sub(r"\[([^\]]+)\]\((?!https?:)[^)]*\)", r"\1", line)


def _state() -> str:
    head = _git("rev-parse", "--short", "HEAD") or "?"
    dirty = [ln for ln in _git("status", "--porcelain").splitlines() if " build/" not in ln]
    return f"commit {head}" + (", plus changes not committed yet" if dirty else "")


def build(out_root: Path, pictures: bool = True, evals: Path = EVALS, today: str | None = None,
          reviews: Path = REVIEWS) -> Path:
    today = today or time.strftime("%Y-%m-%d")
    earlier = sorted(p.name for p in out_root.glob("20??-??-??") if p.is_dir() and p.name < today)
    out = out_root / today
    for old in ("packet.md", "pictures", "reports"):  # a rebuild keeps the reviewer's REVIEW.md
        path = out / old
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    (out / "reports").mkdir(parents=True)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    plan = (ROOT / "docs" / "DEVELOPMENT_PLAN.md").read_text(encoding="utf-8")
    runs = latest_runs(evals)
    for d in runs:
        shutil.copy(d / "report.md", out / "reports" / f"{d.name}.md")
    issues = _section(readme, "Limits").splitlines()[1:]  # its own heading would repeat this one
    triage = last_triage(reviews, today)
    answers = ([f"## Answers to the last review ({triage[0]})", "",
                "What happened to each finding: fixed (with the test), planned (with its wave), not "
                "reproduced (with what was tried) or declined. Check these first.", "",
                *[_unlink("#" + ln if ln.startswith("## ") else ln)  # nested under this section
                  for ln in triage[1].splitlines() if not ln.startswith("# ")], ""] if triage else [])
    parts = [
        f"# SKIPPER review packet, {today}",
        "",
        f"SKIPPER {_version()}, {_state()}. SKIPPER is a free personal "
        "assistant for the Mac: you talk or type to him, and he answers and does the work on your screen with "
        "the mouse and keyboard, using ChatGPT or Claude (on your own plan) as his brain. Everything below is "
        "from the project itself; the README and the development plan are at the end.",
        "",
        REVIEW_FORMAT,
        *answers,
        f"## What changed since {'the last packet (' + earlier[-1] + ')' if earlier else 'recently'}",
        "",
        changes_since(earlier[-1] if earlier else None),
        "",
        f"## The latest real-task check ({_set_size()}, real brains, test data)",
        "",
        *([_summary_lines(out / "reports" / f"{d.name}.md") + "\n" for d in runs] or ["(no runs yet)"]),
        "Full reports are in reports/.",
        "",
        "## Known limits and open issues",
        "",
        *issues,
        "",
        "## Pictures",
        "",
        "pictures/ has the panel as it opens (just the \u201cAsk anything\u201d bar with the orb), after a task, working "
        "and asking for a yes, a caption with Marathi and English, the pointer and numbered guide steps. SKIPPER "
        "follows Skydive's look: deep blue glass with a bright edge.",
        "",
        "---",
        "",
        "# Appendix A: README",
        "",
        readme,
        "",
        "# Appendix B: development plan",
        "",
        plan,
    ]
    (out / "packet.md").write_text("\n".join(parts) + "\n", encoding="utf-8")
    if pictures and sys.platform == "darwin":
        subprocess.run([sys.executable, "-m", "evals.previews", str(out / "pictures")], cwd=ROOT,
                       check=True, capture_output=True)
    shutil.make_archive(str(out_root / f"SKIPPER-review-{today}"), "zip", out)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.packet", description="Build a review packet for the Dot")
    ap.add_argument("--no-pictures", action="store_true")
    args = ap.parse_args(argv)
    out = build(ROOT / "build" / "review_packets", pictures=not args.no_pictures)
    print(f"Packet: {out}\nZip:    {out.parent / ('SKIPPER-review-' + out.name + '.zip')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
