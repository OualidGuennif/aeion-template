#!/usr/bin/env python3
# Spec: knowledge/operations/build-and-test.md
"""Stop hook: before an agent stops, the docs its change touches are current (the sign-off).

Input: the Stop event on stdin. Only the files this session edited count (after-edit.py records
them). In the default human profile, it runs only in the team flow (git config aeion.mode team) and
checks covering docs (tools/knowledge/doc-links L3), work/current.md, CHANGELOG.md, new top-level
folders in AGENTS.md, interface-file browser evidence and stale handovers. In the factory profile
(AEION_PROFILE=factory or .aeion/settings.json profile="factory"), it runs headlessly on any git
branch without human-only work/current.md or CHANGELOG.md prompts, writes this session's own
machine-readable JSON receipt to .aeion/sign-off/<session>.json and blocks once only on verifiable
findings. The receipt is removed before the checks run and names the HEAD and working-tree state it
checked, so a failed check or write never leaves an older pass behind (tools/aeion-settings sign-off).
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".claude/hooks"))
from project_files import INTERFACE_SUFFIXES, git_active  # noqa: E402 - shared with the checks, beside this hook.
import handovers  # noqa: E402
try:
    import aeion_settings  # noqa: E402
except ImportError:
    aeion_settings = None

DOC_PREFIXES = ("knowledge/", "work/", ".claude/", "tech-watch/")


def remove_factory_report(report):
    """Remove this session's receipt; whether none is left. A missing receipt is never a pass."""
    try:
        (ROOT / report).unlink(missing_ok=True)
        return True
    except OSError:
        return False


def write_factory_report(report, payload):
    """Write this session's headless sign-off receipt atomically inside ignored .aeion/ state."""
    # An id that cannot name a file gets no receipt: a reader then finds none, which is never a pass.
    if report is None:
        return
    path = ROOT / report
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A leftover temporary file never ends in .json, so it is never read as a receipt.
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except OSError as error:
        if temporary:
            Path(temporary).unlink(missing_ok=True)
        # The receipt is bound to the state it checked, so one that stays behind reads as stale, never current.
        left = "no receipt is left" if remove_factory_report(report) else "an older receipt may remain"
        print(f"sign-off: could not write {report} ({type(error).__name__}); {left}", file=sys.stderr)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


# A reminder, not a guard: unreadable input or an unusable session id has nothing recorded to check.
try:
    event = json.load(sys.stdin)
except (ValueError, OSError):
    sys.exit(0)
if not isinstance(event, dict) or event.get("stop_hook_active"):
    sys.exit(0)
# A plain folder, even one nested in another repository, has no branch to compare; a broken one is
# reported by session-start, and this reminder must not send the agent after a check that cannot run.
try:
    if not git_active(ROOT):
        sys.exit(0)
except (OSError, subprocess.SubprocessError):
    sys.exit(0)
profile = aeion_settings.profile(ROOT)[0] if aeion_settings else "human"
is_factory = profile == "factory"
# Human local mode, the default, has no task-closure ritual; team flow and headless factory mode check.
if not is_factory and git("config", "--local", "--get", "aeion.mode").stdout.strip() != "team":
    sys.exit(0)
session = event.get("session_id", "none")
if not isinstance(session, str) or not session or any(char in session for char in "/\\\0"):
    sys.exit(0)
# Each session writes only its own receipt: a reader picks it by session id and checks the session field.
# The id as sent, not the "none" stand-in, so sessions without one never share a receipt.
report = aeion_settings.sign_off_report(event.get("session_id")) if is_factory else None
checked = {}
if report:
    # Before any check: a check or write that fails from here on leaves no older receipt standing in for this one.
    if not remove_factory_report(report):
        print(f"sign-off: could not remove the previous {report}", file=sys.stderr)
    # What the checks below see, so a reader can tell when the tree has moved on since.
    checked = {"head": aeion_settings.git_head(ROOT), "state": aeion_settings.work_state(ROOT),
               "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
findings = []
# A recovery pointer that describes an older state misleads the next session without a word; say so here.
moved = handovers.behind(ROOT, handovers.folder(ROOT) / f"{session}.md")
if moved:
    findings.append(f"work/handovers/{session}.md is behind ({' and '.join(moved)} moved after it was saved): update "
                    "its Completed and Remaining so a recovery starts from now.")
edited_log = Path(tempfile.gettempdir()) / f"claude-edited-{session}"
edited = set(edited_log.read_text().splitlines()) if edited_log.exists() else set()

# The base is where this branch left develop (or main without one); on it, only unpushed work counts.
base = next((git("merge-base", "HEAD", ref).stdout.strip() for ref in ("origin/develop", "develop", "origin/main", "main")
             if git("rev-parse", "--verify", "--quiet", ref).returncode == 0), "") if edited else ""
changed = set()
if base:
    changed = set(git("diff", "--name-only", "-z", f"{base}...HEAD").stdout.split("\0")) - {""}
    changed |= set(git("diff", "--name-only", "-z", "HEAD").stdout.split("\0")) - {""}
    changed |= set(git("ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0")) - {""}
code = sorted(p for p in changed & edited if not p.startswith(DOC_PREFIXES) and not p.endswith(".md"))
screens = [p for p in code if p.endswith(INTERFACE_SUFFIXES)]
if not code and not findings:
    if is_factory:
        write_factory_report(report, {"profile": "factory", "session": session, "base": base, "edited_code": [],
                                      "ui_files_changed": [], "findings": [], "status": "pass", **checked})
    sys.exit(0)

if code:
    links = subprocess.run([sys.executable, str(ROOT / "tools/knowledge/doc-links"), "--diff", base, "--worktree"],
                           cwd=ROOT, capture_output=True, text=True, check=False)
    # L1 names path:line, L2 the doc, L3 the changed file: keep the ones about this session's files.
    findings += [line for line in links.stdout.splitlines() if any(
        line.startswith((f"RULE L1 {path}:", f"RULE L2 {path}:", f"RULE L3 {path} changed,"))
        for path in set(code) | edited)]
    if links.returncode and not any(line.startswith("RULE L") for line in links.stdout.splitlines()):
        findings.append("doc-links could not verify this change: run it directly and resolve the check error.")
    if not is_factory:
        if "work/current.md" not in changed:
            findings.append("work/current.md did not change: update the task's entry, or delete it if the task is done.")
        # The release notes are written as the work lands, not reconstructed at release time.
        if (ROOT / "CHANGELOG.md").exists() and "CHANGELOG.md" not in changed:
            findings.append("CHANGELOG.md did not change: add a line under '## [Unreleased]' for what users will notice.")
    base_top = {p.split("/")[0] for p in git("ls-tree", "--name-only", "-z", base).stdout.split("\0") if p}
    new_top = sorted({p.split("/")[0] for p in code if "/" in p} - base_top)
    if new_top and "AGENTS.md" not in changed:
        findings.append(f"new top-level {', '.join(new_top)} but AGENTS.md (repository map) did not change.")
    # A screen is judged on the rendered page, which no hook can see: name the evidence in human mode,
    # and record the changed interface paths in the headless factory receipt.
    if screens and not is_factory:
        findings.append(f"{len(screens)} interface file(s) changed: open each changed screen in a real browser at 375 px "
                        "and 1440 px and walk its navigation (skill sign-off), or report it NOT OBSERVED.")
if is_factory:
    write_factory_report(report, {"profile": "factory", "session": session, "base": base, "edited_code": code,
                                  "ui_files_changed": screens, "findings": findings,
                                  "status": "needs_fix" if findings else "pass", **checked})
if not findings:
    sys.exit(0)

# Each finding is shown once per session, so a long task is reminded, never looped.
seen_log = Path(tempfile.gettempdir()) / f"claude-sign-off-{session}"
seen = set(seen_log.read_text().split()) if seen_log.exists() else set()
digest = lambda line: hashlib.sha256(line.encode()).hexdigest()[:16]
fresh = [l for l in findings if digest(l) not in seen]
if not fresh:
    sys.exit(0)
with seen_log.open("a") as f:
    f.write("".join(digest(l) + "\n" for l in fresh))
if is_factory:
    reason = ("Headless factory sign-off (" + (report or "no receipt: this session's id is unusable") + "): "
              + (str(len(code)) + " code file(s) edited since base." if code else "handover is behind.") + "\n"
              + "\n".join(fresh[:10])
              + "\nFix these findings before closing, or justify unchanged docs in the PR/ship-report.")
else:
    reason = ("Sign-off before stopping: " + (str(len(code)) + " code file(s) you edited changed since the base branch."
                                             if code else "the handover of this session is behind.") + "\n"
              + "\n".join(fresh[:10])
              + ("\nUpdate them (skill okf-update), or say in your answer why no documented fact changed." if code else ""))
print(json.dumps({"decision": "block", "reason": reason}))
sys.exit(0)
