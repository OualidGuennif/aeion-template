#!/usr/bin/env python3
# Spec: knowledge/operations/build-and-test.md
"""SessionStart hook: at most 25 lines of facts — the flow mode, uncommitted changes, recent commits,
open tasks and the health scorecard — so a new or resumed session starts from evidence."""
import json
import os
import re
import select
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".claude/hooks"))
from project_files import git_active  # noqa: E402
import aeion_settings  # noqa: E402
import handovers  # noqa: E402

MINIMUM_PYTHON = (3, 14)
STALE_DAYS = 30
WAITING = ("— WAITING-OWNER", "— BACKLOG")


def out(*command):
    return [l for l in subprocess.run(command, cwd=ROOT, capture_output=True, text=True).stdout.split("\n") if l.strip()]


def task_entries(text, today):
    """[(title, latest date its lines name, or None)] for each entry; a date still to come is a plan, not a change."""
    entries = []
    for entry in re.split(r"(?m)^(?=## )", text)[1:]:
        dates = [found for found in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", entry) if found <= today]
        entries.append((entry.split("\n", 1)[0][3:], max(dates, default=None)))
    return entries


# The hook event names the session. Run by hand, or under a parent whose stdin stays open, waiting for EOF would
# hang the start: read chunks as they arrive, until EOF or 0.2 s of silence.
try:
    data = b""
    while not sys.stdin.isatty() and len(data) < 1024 * 1024 and select.select([sys.stdin], [], [], 0.2)[0]:
        chunk = os.read(sys.stdin.fileno(), 65536)
        if not chunk:
            break
        data += chunk
    event = json.loads(data or b"{}")
except (ValueError, OSError, RecursionError):
    event = {}


def capped(items):
    """At most six lines: every item, or the first five and how many were left out."""
    shown = items if len(items) <= 6 else items[:5] + [f"… and {len(items) - 5} more"]
    return ["  " + item[:110] for item in shown]


lines = []
lines += ["Bounded intake: full reads/dumps above 64 KiB or 400 lines are refused.",
          "Use targeted Read ranges, limited searches and summaries; see knowledge/policies/bounded-intake.md."]
# Said, never enforced: the guards still work on an older Python, and a refusal here would turn them off.
if sys.version_info < MINIMUM_PYTHON:
    lines.append(f"Python: the hooks run on {sys.version_info[0]}.{sys.version_info[1]}; the minimum is "
                 f"{MINIMUM_PYTHON[0]}.{MINIMUM_PYTHON[1]}, as the first python3 in PATH: "
                 "knowledge/operations/getting-started.md#prepare-your-agent")
try:
    repository = git_active(ROOT)
except subprocess.SubprocessError:
    repository = None
if repository is None:
    lines.append("git: this folder has a .git that git cannot read; repair it before any commit.")
elif not repository:
    # A plain folder: no branch, pull request, review, CI or tag; done means the tests pass.
    lines.append("git: inactive (plain folder); the branch, review, CI and release flow is skipped.")
else:
    # The flow mode decides whether work ends in a reviewed push or a local commit; local unless set to team.
    if out("git", "config", "--local", "--get", "aeion.mode") != ["team"]:
        lines.append("Æion Template mode: local (git lifecycle off: no develop, review, PR or release gate; "
                     "safety guards stay on). Team flow: knowledge/operations/setups.md#team-git-flow")
    else:
        branch = " ".join(out("git", "branch", "--show-current")) or "a detached HEAD"
        lines.append(f"Æion Template mode: team on {branch} "
                     "(develop: review before each push; main: release PR). Local: git config --unset aeion.mode")
        # Team work happens on develop; main moves only through the release pull request.
        if branch == "main":
            lines.append("branch: main; team work happens on develop (git switch develop)")
        # The pre-commit checks and the pre-push review gate run only when git uses the repository's hooks.
        # A runner may override the setting for each command (scope "command") and call the repository's hooks itself, so
        # the configured value is judged. A git older than 2.26 names no scope: there, the value in force.
        scoped = [line.partition("\t") for line in out("git", "config", "--show-scope", "--path", "--get-all", "core.hooksPath")]
        hooks = ([value for scope, _, value in scoped if scope != "command"][-1:] if scoped
                 else out("git", "config", "--path", "--get", "core.hooksPath"))
        if not hooks or (ROOT / hooks[0]).resolve() != (ROOT / "tools/git-hooks").resolve():
            lines.append("git hooks: off; enable with git config core.hooksPath tools/git-hooks")
    # Uncommitted changes: one you cannot explain is not yours.
    status = out("git", "status", "--short")
    lines.append(f"git status: {len(status)} changed path(s)" if status else "git status: clean")
    lines += capped(status)
    # The last commits.
    lines.append("last commits:")
    lines += ["  " + s for s in out("git", "log", "-5", "--oneline")]
# This session's own files, its handover and its factory sign-off receipt, are named by its id.
session = event.get("session_id") if isinstance(event, dict) else None
session = session if isinstance(session, str) and aeion_settings.SESSION_ID.fullmatch(session) else None
# The owner's settings: doc gate, execution profile (human vs factory), and aeion-framework address.
gate, gate_problem = aeion_settings.doc_gate(ROOT)
prof, _, prof_problem = aeion_settings.profile(ROOT)
url, _, framework_problem = aeion_settings.framework(ROOT)
held = (None, None, None, None) if url else aeion_settings.local_spec(ROOT)
if framework_problem and not held[3]:
    framework = f"off ({framework_problem})"
elif url:
    version, unready = aeion_settings.cached_health(ROOT, url)
    framework = (f"on → {url} (aeion-framework {version}, ready)" if version
                 else f"on → {url}, but {unready}; spec reads fail until it answers") + "; skill framework"
elif held[0]:
    framework = f"from {held[2]} in this repository ({held[1][:16]}), no service needed; skill framework"
elif held[3]:
    framework = f"off, and @req files stay closed: {held[3]}"
else:
    framework = "off"
    # Committed @req annotations say this project is specified with aeion-framework; this clone is not connected.
    if aeion_settings.annotated(ROOT):
        framework += "; this code carries @req IDs: the owner connects it with tools/aeion-settings framework"
settings_line = f"doc gate: {gate}" + (f" ({gate_problem})" if gate_problem else "") + f"; framework: {framework}"
if prof == "factory" or prof_problem:
    settings_line += f"; profile: {prof}" + (f" ({prof_problem})" if prof_problem else "")
lines.append(settings_line)
# After a compaction the rules are a summary at best. AGENTS.md first: it holds for answers and plans, not only edits.
if isinstance(event, dict) and event.get("source") in ("compact", "clear") and gate != "off":
    given = [aeion_settings.KEY_DOCS[0]] if session and aeion_settings.handed_over(ROOT, event) else []
    key = [doc for doc in aeion_settings.KEY_DOCS if (ROOT / doc).is_file() and doc not in given]
    lines.append(f"context reset ({event['source']}): read AGENTS.md again now"
                 + (f", and {', '.join(key)} before the next code edit or plan" if key else ""))
if prof == "factory":
    skills = aeion_settings.skill_set(ROOT, "factory")
    muted = ", ".join(skills["muted"]) or "none"
    # The agent reads only its own receipt; without a usable id there is none, so it is never signed off.
    report = aeion_settings.sign_off_report(session)
    receipt = (f"{report}, this session's receipt only; check: tools/aeion-settings sign-off {session}" if report
               else "no receipt: this session's id is missing or unusable")
    run = f"; before closing run the checks now: tools/aeion-settings sign-off {session} --run" if report else ""
    lines.append(f"factory profile: headless sign-off ({receipt}){run}; "
                 f"use factory-run/goldfish-spec; skip human skills ({muted})")
# Handovers: skeletons nobody filled are pruned after a week; this session's own one says when it is behind.
# Before the task list, so the 25-line cap trims tasks, never a stale recovery pointer.
pruned = handovers.prune(ROOT)
if pruned:
    lines.append(f"handovers: removed {pruned} unfilled skeleton(s) older than {handovers.PRUNE_DAYS} days")
if session:
    moved = handovers.behind(ROOT, handovers.folder(ROOT) / f"{session}.md")
    if moved:
        lines.append(f"handover: work/handovers/{session}.md is behind ({' and '.join(moved)} moved after it was "
                     "saved); check git log and work/current.md before trusting it, and update it.")
# Open tasks, in a file git ignores: a fresh clone or worktree gets an empty one here, in every harness.
work = ROOT / "work/current.md"
try:
    created = handovers.ensure_task_list(ROOT)
    tasks = task_entries(work.read_text(encoding="utf-8"), time.strftime("%Y-%m-%d"))
    summary = "work/current.md: " + ("created, empty; git ignores it" if created else f"{len(tasks)} open task(s)")
except (OSError, UnicodeDecodeError) as error:
    tasks, summary = [], f"work/current.md: missing or unreadable ({type(error).__name__}); create it before the first task"
# The ones moving are listed; the ones waiting on the owner are counted, with the oldest one's date, so they stop
# repeating at every start and still remind the owner.
stale = time.strftime("%Y-%m-%d", time.localtime(time.time() - STALE_DAYS * 86400))
moving = [title + (f" (last dated {dated})" if dated and dated < stale else "")
          for title, dated in tasks if not title.endswith(WAITING)]
waiting = [dated for title, dated in tasks if title.endswith(WAITING)]
if waiting:
    oldest = min(filter(None, waiting), default=None)
    summary += f"; {len(waiting)} waiting on the owner or in backlog" + (f", oldest last dated {oldest}" if oldest else "")
lines.append(summary)
lines += capped(moving)
# The scorecard always shows; the lists above give way to it within the 25 lines.
score = out("tools/repo-health/repo-health")[:25]
print("\n".join(lines[:25 - len(score)] + score))
