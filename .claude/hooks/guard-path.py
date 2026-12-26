#!/usr/bin/env python3
# Spec: knowledge/policies/security.md
"""Refuse secret paths and unbounded large reads before native tool execution (exit 2)."""
import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from project_files import IMAGE_SUFFIXES
from secret_names import (glob_may_match, inside_git, is_secret, named_secrets, named_stores, rg_glob_variants,
                          secret_store, secret_under, shell_pattern)

ROOT = Path(__file__).resolve().parents[2]

MAX_INTAKE_BYTES, MAX_INTAKE_LINES = 65536, 400
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_SCAN_BYTES = 1024 * 1024
INTAKE_REASON = ("bounded intake: use a Read window of at most 400 lines, head -c 65536, "
                 "or a targeted search with a positive result limit (knowledge/policies/bounded-intake.md)")

def deny(reason):
    print(f"Blocked by .claude/hooks/guard-path.py: {reason} (knowledge/policies/security.md).", file=sys.stderr)
    sys.exit(2)


# The loops that read text from outside (forge, web) and publish what they write.
PUBLISHING = {"middle", "outer", "docs", "security", "watch", "review"}
# What they may still read under .aeion/: their own bodies, and the diff the CI review is given.
LOOP_INPUTS = {(".aeion", "loop-bodies"), (".aeion", "tmp", "pr.diff")}
# Local state every project of this template writes, refused by name (F39): a project whose .gitignore lacks the
# entry (a consumer that never merged it) must not let a publishing loop read it because git says "not ignored".
LOCAL_STATE_FILES = {("tools", "evals", "results.jsonl")}
# Local-state folders, refused by name; like the files above, compared case folded.
LOCAL_STATE_DIRS = {(".aeion",), ("work",)}
# ripgrep applies these over .gitignore, in the searched folder, below it and in every parent: a negation re-includes.
RG_IGNORE_FILES = (".ignore", ".rgignore")
# Past this many ignored entries or glob variants, a Grep glob is not checked but refused.
GLOB_CHECK_LIMIT = 1000


def main_checkout():
    """The main checkout of this repository: a loop in a worktree still names the project by it."""
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ROOT
    return Path(done.stdout.strip()).resolve().parent if done.returncode == 0 and done.stdout.strip() else ROOT


def local_state(target):
    """The project-relative path of a local-state or ignored file, or None; an unverifiable path counts."""
    try:
        rel = target.relative_to(ROOT)
    except ValueError:
        return None
    parts = rel.parts
    if not parts or any(parts[:len(allowed)] == allowed for allowed in LOOP_INPUTS):
        return None
    # Case folded: on a case-insensitive disk (APFS) .AEION is .aeion; the allow-list above stays exact.
    folded = tuple(part.casefold() for part in parts)
    if any(folded[:len(named)] == named for named in LOCAL_STATE_DIRS) or folded in LOCAL_STATE_FILES \
            or re.search(r"\.sqlite\d*(-wal|-shm|-journal)?$", rel.name, re.IGNORECASE):
        return str(rel)
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(rel)],
                              capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return f"{rel}: whether it is ignored could not be verified"
    if done.returncode == 1:
        return None
    return str(rel) if done.returncode == 0 else f"{rel}: whether it is ignored could not be verified"


def project_parts(path):
    """The case-folded parts of a path under ROOT, or None: a case-insensitive disk names one folder many ways."""
    root, parts = (tuple(part.casefold() for part in p.parts) for p in (ROOT, path))
    return parts[len(root):] if parts[:len(root)] == root else None


def local_state_under(folder):
    """A named local-state file under this folder that git does not ignore, or None: Grep would read it."""
    under = project_parts(folder)
    for parts in sorted(LOCAL_STATE_FILES):
        candidate = ROOT.joinpath(*parts)
        if under is None or parts[:len(under)] != under or not candidate.exists():
            continue
        try:
            done = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--", "/".join(parts)],
                                  capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return f"{'/'.join(parts)}: whether it is ignored could not be verified"
        if done.returncode != 0:
            return f"{'/'.join(parts)}, which git does not ignore here, so Grep would read it"
    return None


def git_paths(*args):
    """The paths a git ls-files run prints, relative to ROOT, or None when git fails or times out."""
    try:
        done = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", *args], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return [os.fsdecode(p) for p in done.stdout.split(b"\0") if p] if done.returncode == 0 else None


def rg_ignore_file(folder):
    """An .ignore or .rgignore ripgrep would apply to a Grep of this folder, or None; an unlisted tree counts."""
    applied = "which ripgrep applies over .gitignore, so a negation in it re-includes an ignored file"
    for parent in (folder, *folder.parents):
        for name in RG_IGNORE_FILES:
            if os.path.lexists(parent / name):
                return f"{parent / name}, {applied}"
    # Below the folder: tracked, untracked or ignored; no --exclude-standard, so git lists the ignored ones too.
    prefix = re.sub(r"([*?\[\\])", r"\\\1", folder.relative_to(ROOT).as_posix()) + "/" if folder != ROOT else ""
    found = git_paths("--cached", "--others", "--", *(f":(glob,icase){prefix}**/{name}" for name in RG_IGNORE_FILES))
    if found is None:
        return f"the {' and '.join(RG_IGNORE_FILES)} files under {folder} could not be listed"
    return f"{found[0]}, {applied}" if found else None


def ignored_entries(folder):
    """The ignored and named local-state entries strictly under the folder, as parts in their own case, or a
    reason string: git lists a folder an ignore pattern matches once (dir/), the unit ripgrep skips, and an ignored
    file in a folder that is not ignored under its own path."""
    under = project_parts(folder)
    spec = [f":(icase,literal){folder.relative_to(ROOT).as_posix()}"] if folder != ROOT else []
    # status, not ls-files --directory: that also collapses a folder that is not ignored but holds only ignored files.
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-C", str(ROOT), "status", "--porcelain=v1", "-z",
                               "--ignored=matching", "--untracked-files=all", "--no-renames", "--", *spec],
                              capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        done = None
    if done is None or done.returncode != 0 or under is None:
        return f"the ignored files under {folder} could not be listed"
    listed = [os.fsdecode(line[3:]) for line in done.stdout.split(b"\0") if line.startswith(b"!! ")]
    if len(listed) > GLOB_CHECK_LIMIT:
        return f"{folder} holds more than {GLOB_CHECK_LIMIT} ignored entries to check"
    entries = {tuple(path.rstrip("/").split("/")) for path in listed} | LOCAL_STATE_FILES | LOCAL_STATE_DIRS
    # The folder test is case folded; the names keep their case, since ripgrep matches a glob case-sensitively.
    return [parts for parts in entries if len(parts) > len(under)
            and tuple(part.casefold() for part in parts[:len(under)]) == under]


def grep_globs(glob):
    """The globs a Grep glob may reach ripgrep as: whole, split on whitespace, each word split on commas."""
    words = glob.split()
    return {glob, *words, *(piece for word in words for piece in word.split(","))} - {""}


def parts_match(globs, parts):
    """Whether glob components match path components; ** takes zero or more."""
    if not globs:
        return not parts
    if globs[0] == "**":
        return any(parts_match(globs[1:], parts[k:]) for k in range(len(parts) + 1))
    return bool(parts) and glob_may_match(parts[0], globs[0]) and parts_match(globs[1:], parts[1:])


def glob_reaches_ignored(folder, glob):
    """An ignored or local-state entry a Grep glob lets ripgrep read under the folder, or None.

    ripgrep takes --glob as an override over .gitignore and hidden: it enters an ignored folder only when the
    glob matches the folder's own path, and reads an ignored file only when the glob matches the file's path.
    Matching errs toward a match: case sensitive or folded (glob_may_match), every brace variant (rg_glob_variants), a glob without / against the name, one
    with / against the path from ROOT or from any folder down to the searched one, ** as any depth."""
    if not isinstance(glob, str):
        return "the Grep glob must be a string"
    # A piece starting with ! only leaves files out; {!a,b} does not start with one.
    pieces = [piece for piece in grep_globs(glob) if not piece.startswith("!")]
    if not pieces:
        return None
    try:
        variants = {v for piece in pieces for v in rg_glob_variants(piece)}
    except ValueError:
        variants = None
    if variants is None or len(variants) > GLOB_CHECK_LIMIT:
        return f"the Grep glob {glob!r} has too many variants to check"
    entries = ignored_entries(folder)
    if isinstance(entries, str):
        return entries
    depth = len(project_parts(folder))
    for variant in sorted(variants):
        # A backslash escape is dropped, so \* is read as * (a wider match); a trailing / is read as any entry.
        pattern = shell_pattern(variant).replace("\\", "")
        # Only a leading / or ./ goes: a leading **/ keeps its meaning, at any depth.
        while pattern.startswith(("/", "./")):
            pattern = pattern[1:] if pattern.startswith("/") else pattern[2:]
        pattern = pattern.rstrip("/")
        for parts in entries:
            if "/" in pattern:
                globs = [part for part in pattern.split("/") if part]
                reached = any(parts_match(globs, parts[k:]) for k in range(depth + 1))
            else:
                reached = not pattern or glob_may_match(parts[-1], pattern)
            if reached:
                return f"{'/'.join(parts)}, which the Grep glob {variant!r} lets ripgrep read over .gitignore"
    return None


def glob_reaches_local_state(pattern):
    """Whether a Glob pattern may list local state: absolute, through .., a wildcard dot folder, or a named one."""
    parts = PurePosixPath(pattern.lower()).parts
    return pattern.startswith(("/", "~", "\\")) or any(
        part == ".." or part.startswith(".aeion") or part == "handovers" or "sqlite" in part
        or (part.startswith(".") and any(c in part for c in "*?[{")) for part in parts)


def check_intake(path, tool, data):
    # An explicit unlimited content search is unbounded wherever it runs, including directories.
    limit = data.get("head_limit", data.get("limit"))
    if tool == "Grep" and type(limit) is int and limit == 0 and data.get("output_mode") not in {"count", "files_with_matches"}:
        deny(INTAKE_REASON)
    if tool not in {"Read", "Grep"} or not path:
        return
    target = Path(path)
    try:
        if not target.exists() or target.is_dir():
            return
        if not target.is_file():
            deny(INTAKE_REASON)
        if tool == "Grep":
            limit = data.get("head_limit", data.get("limit"))
            if data.get("output_mode") in {"count", "files_with_matches"} or (type(limit) is int and 0 < limit <= MAX_INTAKE_LINES):
                return
            limit, offset = None, 1
        elif target.suffix.lower() in IMAGE_SUFFIXES and target.stat().st_size <= MAX_IMAGE_BYTES:
            # A picture costs what it shows, not its bytes, and a changed screen is judged on its screenshot.
            return
        else:
            # Read accepts offset 0 as the start of the file, the same window as offset 1.
            limit, offset = data.get("limit"), data.get("offset", 1)
            offset = 1 if type(offset) is int and offset == 0 else offset
        bounded = type(limit) is int and 0 < limit <= MAX_INTAKE_LINES
        if type(offset) is not int or offset < 1:
            deny(INTAKE_REASON)
        if not bounded and target.stat().st_size > MAX_INTAKE_BYTES:
            deny(INTAKE_REASON)
        scanned, total, count = 0, 0, 0
        with target.open("rb") as stream:
            for index in range(offset - 1 + (limit if bounded else MAX_INTAKE_LINES + 1)):
                line = stream.readline(MAX_SCAN_BYTES - scanned + 1)
                if not line:
                    break
                scanned += len(line)
                if scanned > MAX_SCAN_BYTES:
                    deny(INTAKE_REASON)
                if index >= offset - 1:
                    total, count = total + len(line), count + 1
                    if total > MAX_INTAKE_BYTES or count > MAX_INTAKE_LINES:
                        deny(INTAKE_REASON)
    except OSError:
        deny("the intake size could not be verified; " + INTAKE_REASON)


try:
    event = json.load(sys.stdin)
except (ValueError, OSError, RecursionError):
    deny("the hook input could not be read; refusing rather than guessing")
if not isinstance(event, dict) or not isinstance(event.get("tool_input"), dict):
    deny("the hook event must contain a tool_input object")
if not isinstance(event.get("tool_name", ""), str):
    deny("the tool name must be a string")
tool_input = event["tool_input"]
# Grok names the file target_file (read_file) or target_directory (list_dir). The Claude
# settings hook sees that raw payload, so map those names before the path checks.
grok_tools = {
    "read_file": "Read",
    "search_replace": "Edit",
    "write": "Write",
    "grep": "Grep",
    "list_dir": "Glob",
    "run_terminal_command": "Bash",
}
if event.get("tool_name") in grok_tools:
    event["tool_name"] = grok_tools[event["tool_name"]]
if "file_path" not in tool_input and isinstance(tool_input.get("target_file"), str):
    tool_input["file_path"] = tool_input["target_file"]
if ("file_path" not in tool_input and "path" not in tool_input
        and isinstance(tool_input.get("target_directory"), str)):
    tool_input["file_path"] = tool_input["target_directory"]
path = tool_input.get("file_path", tool_input.get("filePath", tool_input.get("path", tool_input.get("notebook_path"))))
if path is None and event.get("tool_name") in {"Grep", "Glob"}:
    path = ""
elif not isinstance(path, str) or (not path and event.get("tool_name") not in {"Grep", "Glob"}):
    deny("the tool path must be a nonempty string")
if "\0" in path:
    deny("the tool path contains a null byte")
# A symlink with an ordinary name may point at a secret or the git config file, so its target counts too.
try:
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) else "."
    paths = [path, str((Path(cwd) / path).resolve())] if path else [path]
except (OSError, RuntimeError, ValueError):
    deny("the path could not be resolved; name the file itself")
for candidate in paths:
    name = PurePosixPath(candidate).name
    # A credential store with an ordinary name (.kube/config) is told by the folders above it.
    held = name if is_secret(name) else secret_store(candidate)
    if held:
        print(f"Blocked by .claude/hooks/guard-path.py: {held} holds secrets and is never opened "
              f"(knowledge/policies/security.md).", file=sys.stderr)
        sys.exit(2)
    # Writing the git config file sets aeion.mode or core.hooksPath without guard-bash's git config checks.
    # The path is normalized and case folded: .git//config and .GIT/Config are the same file on APFS.
    if event.get("tool_name") not in {"Read", "Grep", "Glob"} and re.search(
            r"(^|/)\.git/(config|config\.worktree|worktrees/[^/]+/config\.worktree)$", posixpath.normpath(candidate).lower()):
        deny("the git config file is changed with git config, never edited directly")
    # The doc gate and the framework address are the owner's, like aeion.mode: an agent never sets them.
    if event.get("tool_name") not in {"Read", "Grep", "Glob"} and re.search(
            r"(^|/)\.aeion/settings\.json$", posixpath.normpath(candidate).lower()):
        deny("the doc gate and the framework address are the owner's settings; the owner runs tools/aeion-settings")
target = Path(paths[-1]) if path else Path(cwd).resolve()
# A loop reads and writes its own project only; the retro also reads this project's session transcripts.
loop = os.environ.get("AEION_LOOP")
reads = event.get("tool_name") in {"Read", "Grep", "Glob"}
if loop:
    allowed = [ROOT]
    if loop == "retro" and reads:
        projects = Path.home().resolve() / ".claude/projects"
        for checkout in dict.fromkeys((main_checkout(), ROOT)):
            allowed.append(projects / re.sub(r"[^A-Za-z0-9-]", "-", str(checkout)))
    if not any(target == a or a in target.parents for a in allowed):
        deny(f"the {loop} loop works inside {ROOT} only")
    # The retro turns comments into proposals a human reviews; a skill or rule it wrote would run in later sessions.
    proposals = ROOT / ".aeion/retro-proposals"
    if loop == "retro" and not reads and not (target == proposals or proposals in target.parents):
        deny("the retro loop writes only under .aeion/retro-proposals/; the owner moves the proposals it keeps")
    # A job that reads outside text and publishes could post what it reads: no local state, no ignored file.
    if loop in PUBLISHING and reads:
        found = local_state(target)
        # Not only a folder that exists: a case variant of one (Tools/Evals) is the same folder on APFS.
        if not found and event.get("tool_name") == "Grep" and not target.is_file():
            found = local_state_under(target) or rg_ignore_file(target)
            if not found and tool_input.get("glob") is not None:
                found = glob_reaches_ignored(target, tool_input["glob"])
        if found:
            deny(f"the {loop} loop reads outside text and publishes, so it reads no ignored or local-state file ({found})")
        # A Glob pattern names what it lists: none under local state, none through .. or from /.
        pattern = tool_input.get("pattern") if event.get("tool_name") == "Glob" else ""
        if not isinstance(pattern, str) or glob_reaches_local_state(pattern):
            deny(f"the {loop} loop reads outside text and publishes, so it lists no ignored or local-state file "
                 f"(Glob {pattern!r}); name a tracked folder")
# Grep's glob filter picks the files it reads, so a glob that names a secret is a read of it.
names = None
if event.get("tool_name") == "Grep" and tool_input.get("glob") is not None:
    if not isinstance(tool_input["glob"], str):
        deny("the Grep glob must be a string")
    try:
        # ripgrep, not bash, reads each piece the Grep tool passes as a --glob: {x} and {} are alternations too.
        variants = list(dict.fromkeys(v for piece in sorted(grep_globs(tool_input["glob"]))
                                      for v in rg_glob_variants(piece)))
    except ValueError:
        variants = None
    if variants is None or len(variants) > GLOB_CHECK_LIMIT:
        deny("the Grep glob could not be verified; name the files explicitly")
    names = [PurePosixPath(p).name for p in variants]
    # A negated glob (!.env) leaves a file out, so it names nothing that is read.
    if any(is_secret(n) or named_secrets(n) for n in names if not n.startswith("!")) or any(
            named_stores(v) for v in variants if not v.startswith("!")):
        deny("the Grep glob names a secret file, which is never opened")
# Outside a git work tree Grep honours no .gitignore and reads every file under its folder.
if event.get("tool_name") == "Grep" and os.path.isdir(target) and not inside_git(target):
    globs = None if not names or any(n.startswith("!") for n in names) else [shell_pattern(n) for n in names]
    # Not lowercased: that narrows a negated class, and .[!E]nv still reads .env.
    found = secret_under(target, keep=globs and (lambda n: any(glob_may_match(n, g) for g in globs)))
    if found is None:
        deny(f"Grep would search {target}, too many files to check for secret files; search a smaller folder")
    if found:
        deny(f"Grep would read the secret file {found} under {target}")
check_intake(path, event.get("tool_name", "Read"), tool_input)
sys.exit(0)
