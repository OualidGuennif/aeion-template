# Spec: knowledge/components/framework-mode.md
"""The owner's per-clone settings, read the same way by every hook and tool.

.aeion/settings.json (ignored local state, with or without git) holds:
  doc_gate            "enforce" (the default), "warn" or "off": what the doc gate does before an edit
  framework           the aeion-framework API address; its presence is what turns framework mode on
  framework_snapshot  "current" (the default) or a 64-hex release digest for organization-mode services
  profile             "human" (the default) or "factory": selects the skill set and headless sign-off
  accounts            the owner's own accounts, such as github.com/name: foreign_repo.py asks nothing for their code
AEION_FRAMEWORK_URL, AEION_FRAMEWORK_SNAPSHOT and AEION_PROFILE override the file for one process
tree (CI, a container, a sandbox, Orca); AEION_FRAMEWORK_TOKEN, never stored, is sent to a gateway.
A file that cannot be read fails closed: the gate enforces, framework mode is off, profile is human."""
import hashlib
import http.client
import ipaddress
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from project_files import INTERFACE_SUFFIXES, git_active, project_files

SETTINGS = ".aeion/settings.json"
HEALTH_CACHE = ".aeion/framework-health.json"
# One factory sign-off receipt per session, so one session's result never stands for another's.
SIGN_OFF_REPORTS = ".aeion/sign-off"
# A branch is signed off against where it left develop, or main without one: the first of these that exists. Whole names:
# git reads a short origin/main as a tag or a local branch of that name first.
SIGN_OFF_BASES = ("refs/remotes/origin/develop", "refs/heads/develop", "refs/remotes/origin/main", "refs/heads/main")
# Those an agent cannot move with a local commit.
PUSHED_BASES = tuple(ref for ref in SIGN_OFF_BASES if ref.startswith("refs/remotes/"))
# A session id safe to name a file with; any other id gets no per-session file.
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
# The key tools/agents/hook.py falls back to for a Devin, Droid or Antigravity session with neither a native id nor
# a session nonce: one per clone, shared by every such session, so it can name no receipt of its own.
UNBOUND_SESSION = re.compile(r"(devin|droid|antigravity)-local-[0-9a-f]{16}")
GATES = ("enforce", "warn", "off")
PROFILES = ("human", "factory")
HUMAN_ONLY_SKILLS = ("adopt", "pr-taste", "retro", "tech-watch", "template-update")
FACTORY_ONLY_SKILLS = ("factory-run", "goldfish-spec")
# The aeion-framework releases this template is written against: from 1.1 up to, not including, 2.0.
# The tech-watch moves both values once a newer release is read and tested.
SUPPORTED = ((1, 1), (2, 0))
TESTED = "1.1.11"
HEALTH_SECONDS = 600
# aeion-framework's code annotation: a comment holding "@req", then the IDs of the requirements the code
# implements on the same line, separated by spaces or commas; "@req:" and "@req(" open it too.
ID = re.compile(r"^[A-Z][A-Z0-9_]*-[0-9]{3,6}\Z")
SNAPSHOT = re.compile(r"^([0-9a-f]{64}|current)\Z")
REQ_MARK = re.compile(r"@req\b[:(]?")
REQ_NEXT = re.compile(r"[ \t]*,?[ \t]*([A-Z][A-Z0-9_]*-[0-9]{3,6})\b")
REQ_GIT = r"@req[:(]?[[:space:]]*[A-Z][A-Z0-9_]*-[0-9]{3,6}"
REQUEST_SECONDS = 3
# The file that names a repository's own specification and its fingerprint, and the folders it may be in besides the root.
SPEC_LOCK = "axiom.lock.json"
SPEC_FOLDERS = ("spec/", "knowledge/spec/")
# What an @req may name besides a node, and what aeion-framework's lookup calls it.
SPEC_OBJECTS = {"environments": "Environment", "flags": "Flag", "imports": "Import", "bindings": "Binding", "actors": "Actor",
                "sources": "Source", "context_assets": "ContextAsset"}
# One file of a specification, as aeion-framework bounds it.
SPEC_BYTES = 1_048_576


def req_ids(text):
    """The requirement IDs the @req annotations of a text name, first seen first."""
    ids = []
    for mark in REQ_MARK.finditer(text):
        end = text.find("\n", mark.end())
        end, position = (len(text) if end < 0 else end), mark.end()
        while found := REQ_NEXT.match(text, position, end):
            ids.append(found.group(1))
            position = found.end()
    return list(dict.fromkeys(ids))


def unbound_session(session):
    """Whether session is the per-clone key shared by sessions without a native id or nonce (tools/agents/hook.py)."""
    return isinstance(session, str) and UNBOUND_SESSION.fullmatch(session) is not None


def usable_session(session):
    """Whether a session id can be part of the name of a file in the temporary folder: no separator, and short
    enough that the longest name built on it still fits the 255 bytes a file system allows."""
    if not isinstance(session, str) or any(char in session for char in "/\\\0"):
        return False
    try:
        return 0 < len(session.encode("utf-8")) <= 200
    except UnicodeEncodeError:
        return False


def sign_off_report(session):
    """The factory sign-off receipt of this session, relative to the root, or None for an unusable session id or
    an unbound one, which another session of the clone shares."""
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session) or unbound_session(session):
        return None
    return f"{SIGN_OFF_REPORTS}/{session}.json"


def git_head(root):
    """The commit HEAD names, or None when git cannot say (no repository, no commit yet)."""
    try:
        done = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=root, capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode:
        return None
    return done.stdout.strip() or None


def work_state(root):
    """A digest of the working tree relative to HEAD, or None when git cannot say: tracked working-tree
    and staged changes (git diff [HEAD / --cached HEAD] --binary, with file mode enforced on POSIX)
    and every untracked, non-ignored entry by lstat kind (symlink target, regular/executable file bytes,
    or nested dir), sorted.
    The ignored .aeion/ state is left out, so writing a receipt never changes the state it records.
    Read-only: git diff refreshes the index it reads, so it reads a copy outside .git."""
    root = Path(root)
    scope = ["--", ".", ":(exclude).aeion"]
    diff_base = ["git", *(["-c", "core.fileMode=true"] if os.name == "posix" else []), "diff"]
    diff_flags = ["--binary", "--no-color", "--no-ext-diff", "--no-textconv"]
    try:
        where = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-path", "index"], cwd=root,
                               capture_output=True, text=True, timeout=30)
        if where.returncode:
            return None
        with tempfile.TemporaryDirectory(prefix="aeion-state-") as scratch:
            index = Path(scratch) / "index"
            try:
                # copy2 keeps the index mtime, which git's racy-entry check compares with each file's.
                shutil.copy2(where.stdout.strip(), index)
            except FileNotFoundError:
                # No index yet: git reads an empty one, as it would in place.
                pass
            env = {**os.environ, "GIT_INDEX_FILE": str(index)}
            diff = subprocess.run([*diff_base, "HEAD", *diff_flags, *scope], cwd=root, env=env,
                                  capture_output=True, timeout=60)
            staged = subprocess.run([*diff_base, "--cached", "HEAD", *diff_flags, *scope], cwd=root, env=env,
                                    capture_output=True, timeout=60)
            others = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "-z", *scope], cwd=root,
                                    env=env, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if diff.returncode or staged.returncode or others.returncode:
        return None
    digest = hashlib.sha256(b"tracked\0" + diff.stdout + b"\0staged\0" + staged.stdout)
    for name in sorted(set(others.stdout.split(b"\0")) - {b""}):
        path = root / os.fsdecode(name)
        content = hashlib.sha256()
        try:
            st = os.lstat(path)
            # A link is its target, a nested repository (listed as "dir/") its kind, a regular file its
            # executable bit and bytes; symlinks are never followed, and special files fail closed.
            if stat.S_ISLNK(st.st_mode):
                kind = b"symlink"
                content.update(os.fsencode(os.readlink(path)))
            elif name.endswith(b"/") or stat.S_ISDIR(st.st_mode):
                kind = b"dir"
            elif stat.S_ISREG(st.st_mode):
                kind = b"exec" if (st.st_mode & 0o111) else b"file"
                with open(path, "rb") as stream:
                    while chunk := stream.read(1_048_576):
                        content.update(chunk)
            else:
                return None
        except OSError:
            # A file that cannot be read cannot be vouched for.
            return None
        digest.update(b"untracked\0" + kind + b"\0" + name + b"\0" + content.digest())
    return digest.hexdigest()


# What holds for any code, whatever file is edited, small enough to read whole.
KEY_DOCS = ("knowledge/policies/engineering.md", "knowledge/policies/owner-preferences.md")
# An account of a forge, as foreign_repo.account() writes it.
ACCOUNT = re.compile(r"[a-z0-9.-]+\.[a-z]+/[a-z0-9_.-]+")
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
# A harness shows at most 10,000 characters of a hook; what is longer is asked for instead.
SHOWN_CHARS = 9_800
SECURITY_DOC = "knowledge/policies/security.md"
UI_DOC = "knowledge/policies/ui-ux.md"
# Names that suggest a boundary. A wrong guess costs one question, since key docs are asked for once.
SENSITIVE = re.compile(r"auth(?!or(?!i[sz]))|login|passw|secret|token|crypt|permission|payment|webhook|upload|jwt|csrf", re.I)


def doc_log(session, kind):
    """This session's doc-gate memory, one path per line: the docs read, warned about or asked for, a reset context."""
    return Path(tempfile.gettempdir()) / f"claude-doc-{kind}-{session}"


def doc_lines(session, kind):
    try:
        return set(doc_log(session, kind).read_text(encoding="utf-8").splitlines())
    except OSError:
        return set()


def preferences(root):
    """Whether the owner wrote a preference: anything under a heading but the note that there is none yet. A file that
    cannot be read may hold one."""
    try:
        text = FRONT_MATTER.sub("", (root / KEY_DOCS[1]).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return True
    _, heading, entries = text.partition("\n## ")
    # The first line after the cut is that heading's own name.
    lines = entries.splitlines()[1:] if heading else text.splitlines()
    return any(line.strip() and not line.startswith("#") and line.strip() != "- (none yet)" for line in lines)


def handed_over(root, event):
    """The text of engineering.md that a session start puts in the context, a compaction's included: how code is written is
    never out of it, and costs no read. Empty for a resume, which still holds it, and for a text too long to be shown whole
    in what the harness shows of a start (`start_room`, from its adapter): the gate then asks for the read."""
    if event.get("source") == "resume" or doc_gate(root)[0] == "off":
        return ""
    try:
        text = FRONT_MATTER.sub("", (root / KEY_DOCS[0]).read_text(encoding="utf-8")).strip()
    except (OSError, UnicodeDecodeError):
        return ""
    given = f"{KEY_DOCS[0]}, which holds for any code (no need to open it):\n\n{text}"
    return given if text and len(given) <= event.get("start_room", SHOWN_CHARS) else ""


def key_docs_owed(root, session, paths):
    """The key docs this context has not read, for work on paths; none with the gate off. Every harness loads AGENTS.md
    when a session starts, so it is owed only once a compaction or a clear dropped it. The owner's preferences are owed as
    soon as there is one; security.md is for a sensitive name and ui-ux.md for an interface file."""
    if doc_gate(root)[0] == "off":
        return []
    wanted = (["AGENTS.md"] if doc_lines(session, "reset") else []) + [KEY_DOCS[0]] + ([KEY_DOCS[1]] if preferences(root) else [])
    if any(SENSITIVE.search(path) for path in paths):
        wanted.append(SECURITY_DOC)
    if any(path.lower().endswith(INTERFACE_SUFFIXES) for path in paths):
        wanted.append(UI_DOC)
    read = doc_lines(session, "read")
    return [doc for doc in wanted if doc not in read and (root / doc).is_file()]


def edited_log(session):
    """Where the edit hooks (after-edit.py, tools/agents/hook.py) record this session's edited files, one per line."""
    return Path(tempfile.gettempdir()) / f"claude-edited-{session}"


def sign_off_run(session):
    """This session's run marker: the id of its latest factory sign-off run, beside the edited-files log and
    outside .aeion/sign-off/, so a failure that keeps an older receipt in place cannot also keep the marker.
    Its own prefix, so no session's seen log (claude-sign-off-<session>) shares its path."""
    return Path(tempfile.gettempdir()) / f"claude-signoff-run-{session}"


def edited_files(session):
    """The paths this session edited: an empty set without a log, None when the log cannot be read."""
    path = edited_log(session)
    try:
        return set(path.read_text().splitlines()) if path.exists() else set()
    except (OSError, ValueError):
        return None


def sign_off_base(root, edited):
    """The commit the human sign-off compares this session's edits against (resolve_base). "" only when nothing
    was edited. None when the edits cannot be read, or when files were edited and git cannot name the base."""
    if edited is None:
        return None
    if not edited:
        return ""
    return resolve_base(root)


def full_name(root, name):
    """A branch by its whole name, the pushed one first; anything else as it is given."""
    for ref in (f"refs/remotes/{name}", f"refs/heads/{name}"):
        if not subprocess.run(["git", "show-ref", "--verify", "--quiet", ref], cwd=root, timeout=30).returncode:
            return ref
    return name


def resolve_base(root, refs=SIGN_OFF_BASES):
    """Where HEAD left the first of these refs that exists, or None when git cannot name it: no such ref,
    or git merge-base fails or prints nothing (an orphan branch, a shallow clone without the common commit).
    The factory sign-off always needs it. No base is "cannot say", never "nothing changed"."""
    try:
        for ref in refs:
            found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref], cwd=root, capture_output=True,
                                   text=True, timeout=30)
            if found.returncode == 0:
                done = subprocess.run(["git", "merge-base", "HEAD", ref], cwd=root, capture_output=True, text=True,
                                      timeout=30)
                return (done.stdout.strip() or None) if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def handover_state(root, session):
    """Digest of this session's handover file, its checkpoint receipt, and whether it is behind,
    so writing or staleness of the git-ignored handover or checkpoint invalidates a factory receipt."""
    try:
        import handovers
    except ImportError:
        return None
    root = Path(root)
    path = handovers.folder(root) / f"{session}.md"
    checkpoint = handovers.receipt_path(root, session)
    payload = {
        "behind": handovers.behind(root, path),
        "handover": handovers.digest(path),
        "checkpoint": handovers.digest(checkpoint),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def sign_off_inputs(root, session):
    """({head, state, edited, base, handover}, this session's edited files or None): everything a factory
    sign-off verdict depends on, recorded by the Stop hook and recomputed by the reader. edited is a digest
    of the sorted edited-files log. base is always resolved, edits or none: the factory sign-off examines every
    file changed since it, by any tool, and that set is a function of base, head and state, so a receipt goes
    stale whenever it moves. A value that cannot be computed is None, which never matches."""
    edited = edited_files(session)
    digest = None if edited is None else hashlib.sha256("\n".join(sorted(edited)).encode()).hexdigest()
    inputs = {
        "head": git_head(root),
        "state": work_state(root),
        "edited": digest,
        "base": resolve_base(root),
        "handover": handover_state(root, session),
    }
    return inputs, edited


def _read_run_marker(session):
    """Read this session's run marker without following symlinks; empty string when missing or unreadable."""
    try:
        fd = os.open(sign_off_run(session), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            return stream.read().strip()
    except (OSError, ValueError):
        return ""


def sign_off_check(root, session):
    """(0, receipt) when this session's factory receipt was written by its latest run and passed for every input
    as it is now, else (1, reason): missing, other session, needs_fix, stale: not the latest check (the run
    marker is missing, unreadable or names another run), stale: HEAD moved, stale: edited files changed,
    stale: base moved, stale: tree changed or stale: handover changed; unbound session for the per-clone key
    of a session without a native id or nonce, whatever file it names. session is a valid id."""
    if unbound_session(session):
        return 1, "unbound session"
    path = Path(root) / sign_off_report(session)
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 1, "missing"
    if not isinstance(receipt, dict):
        return 1, "missing"
    if receipt.get("session") != session:
        return 1, "other session"
    if receipt.get("status") != "pass":
        return 1, "needs_fix"
    # A later run that could not replace this receipt still moved the marker: its verdict, not this one, counts.
    run = _read_run_marker(session)
    if not run or receipt.get("run") != run:
        return 1, "stale: not the latest check"
    # An input that cannot be computed, now or then, never matches.
    current, _ = sign_off_inputs(root, session)
    for key, reason in (("head", "stale: HEAD moved"), ("edited", "stale: edited files changed"),
                        ("base", "stale: base moved"), ("state", "stale: tree changed"),
                        ("handover", "stale: handover changed")):
        if current[key] is None or receipt.get(key) != current[key]:
            return 1, reason
    # Re-check the run marker and receipt presence after computing inputs so a concurrent run cannot slip past.
    if _read_run_marker(session) != run or not path.is_file():
        return 1, "stale: not the latest check"
    return 0, receipt


def load(root):
    """(settings, problem or None); a missing file is an empty, valid one."""
    path = Path(root) / SETTINGS
    if not path.exists():
        return {}, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return {}, f"{SETTINGS} is unreadable ({type(error).__name__}): the doc gate enforces and framework mode is off"
    if not isinstance(data, dict):
        return {}, f"{SETTINGS} is not a JSON object: the doc gate enforces and framework mode is off"
    return data, None


def save(root, data):
    """Write the settings whole: beside the old file, then swapped, so no reader sees half a file. Refused without a
    terminal, whoever opened it: that stops a mistake, not an agent that looks for a way around (knowledge/policies/security.md)."""
    # An agent's ordinary command has no terminal; the owner has one.
    if not (sys.stdin and sys.stdin.isatty()):
        raise SystemExit("aeion-settings: a setting is changed by the owner, from their own terminal (over ssh: ssh -t); nothing saved")
    path = Path(root) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".json")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")
    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def doc_gate(root):
    """(mode, problem or None): enforce unless the owner chose warn or off in a readable file."""
    data, problem = load(root)
    if problem:
        return "enforce", problem
    mode = data.get("doc_gate", "enforce")
    if mode not in GATES:
        return "enforce", f"{SETTINGS} doc_gate {mode!r} is not one of {', '.join(GATES)}: the gate enforces"
    return mode, None


def own_accounts(root):
    """The forge accounts the owner named as theirs, beside the one of this project's `origin`; none when one is malformed."""
    named = load(root)[0].get("accounts", [])
    return set(named) if isinstance(named, list) and all(isinstance(one, str) and ACCOUNT.fullmatch(one) for one in named) else set()


def profile(root):
    """(mode, source "env" | "file" | None, problem or None): human unless set to factory."""
    env = os.environ.get("AEION_PROFILE")
    if env is not None and env.strip():
        value = env.strip()
        if value not in PROFILES:
            return "human", "env", f"AEION_PROFILE {value!r} is not one of {', '.join(PROFILES)}: profile is human"
        return value, "env", None
    data, problem = load(root)
    if problem:
        return "human", "file", problem
    mode = data.get("profile")
    if mode is None:
        return "human", None, None
    if mode not in PROFILES:
        return "human", "file", f"{SETTINGS} profile {mode!r} is not one of {', '.join(PROFILES)}: profile is human"
    return mode, "file", None


def ask_person(root, guard, reason):
    """End a guard on a question to a person. In the factory profile nobody is there to answer, so the question is a refusal."""
    if profile(root)[0] == "factory":
        print(f"Blocked by .claude/hooks/{guard}: {reason} Nobody can agree to it in this session (factory profile): take "
              "another way, or report it as a blocker.", file=sys.stderr)
        sys.exit(2)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def skill_set(root, profile_name=None):
    """Deterministic active and muted native skills for profile_name (human vs factory)."""
    mode = profile_name if profile_name in PROFILES else profile(root)[0]
    skills_dir = Path(root) / ".agents/skills"
    discovered = sorted(
        path.name for path in skills_dir.iterdir() if (path / "SKILL.md").is_file()
    ) if skills_dir.is_dir() else []
    pack = None
    try:
        import aeion_packs
    except ImportError:
        aeion_packs = None  # a clone from before packs keeps the built-in sets
    if aeion_packs is not None:
        # Fail closed on a corrupted pack, whatever the loader raises: fall back to the human profile's muted set.
        try:
            pack, problem = aeion_packs.resolve_profile_pack(root, mode)
        except Exception as exc:  # noqa: BLE001 - any failure of the loader means the human profile
            pack, problem = None, str(exc) or type(exc).__name__
        if problem:
            mode, pack = "human", None
    if pack is not None:
        muted_names = set(pack["skills"]["exclude"])
    else:
        muted_names = set(HUMAN_ONLY_SKILLS if mode == "factory" else FACTORY_ONLY_SKILLS)
    active = [name for name in discovered if name not in muted_names]
    muted = [name for name in discovered if name in muted_names]
    result = {"profile": mode, "active": active, "muted": muted}
    if pack is not None:
        result["pack"] = pack["id"]
        result["pack_sha256"] = pack["pack_sha256"]
    return result


def address_problem(url):
    """Why url cannot be a framework address, or None."""
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        return "the address must be a nonempty string"
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return "the address is not a valid http:// or https:// URL"
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "the address must be an http:// or https:// URL with a host"
    if parts.username or parts.password:
        return "the address must not carry credentials; a gateway token goes in AEION_FRAMEWORK_TOKEN"
    if parts.query or parts.fragment:
        return "the address must not carry a query or a fragment"
    try:
        parts.port
    except ValueError:
        return "the address has a port that is not a number from 0 to 65535"
    return None


def framework(root):
    """(address or None, source "env" | "file" | None, problem or None). No address: mode off."""
    env = os.environ.get("AEION_FRAMEWORK_URL")
    if env:
        problem = address_problem(env)
        return (None, "env", f"AEION_FRAMEWORK_URL: {problem}") if problem else (env.strip().rstrip("/"), "env", None)
    data, problem = load(root)
    if problem:
        return None, "file", problem
    url = data.get("framework")
    if url is None:
        return None, None, None
    problem = address_problem(url)
    if problem:
        return None, "file", f"{SETTINGS} framework: {problem}; framework mode is off"
    return url.strip().rstrip("/"), "file", None


def snapshot_problem(value):
    """Why value cannot name an aeion-framework snapshot, or None."""
    if not isinstance(value, str) or not SNAPSHOT.fullmatch(value.strip()):
        return "must be 'current' or a release digest of 64 lowercase hex digits"
    return None


def framework_snapshot(root):
    """(snapshot or None, source "env" | "file" | None, problem or None). Default: 'current'."""
    env = os.environ.get("AEION_FRAMEWORK_SNAPSHOT")
    if env is not None and env.strip():
        problem = snapshot_problem(env)
        if problem:
            return None, "env", f"AEION_FRAMEWORK_SNAPSHOT: {problem}"
        return env.strip(), "env", None
    data, problem = load(root)
    if problem:
        return None, "file", problem
    value = data.get("framework_snapshot")
    if value is None:
        return "current", None, None
    problem = snapshot_problem(value)
    if problem:
        return None, "file", f"{SETTINGS} framework_snapshot: {problem}"
    return value.strip(), "file", None


def supported(version):
    """Whether an aeion-framework version is inside the supported range."""
    try:
        major, minor = (int(part) for part in str(version).split("-")[0].split(".")[:2])
    except ValueError:
        return False
    return SUPPORTED[0] <= (major, minor) < SUPPORTED[1]


class InsecureToken(ValueError):
    """The gateway token would leave this machine in clear text."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # urllib copies the Authorization header to a redirect's target, whatever its host or scheme.
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)
# This machine is reached directly: a proxy from the environment would get the token in clear text and
# could answer as if it were the service.
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def loopback(url):
    """Whether url names this machine."""
    host = urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def token_allowed(url):
    """Whether a gateway token may go to url: over https, or to this machine."""
    return urlsplit(url).scheme == "https" or loopback(url)


def request(url, timeout=REQUEST_SECONDS):
    """GET url as JSON: (status, body or None, Retry-After seconds or None). The gateway token, when
    set, travels in a header, only over https or to this machine, which is never reached through a
    proxy; a redirect is answered, not followed. An answer that is not HTTP raises OSError."""
    headers = {"Accept": "application/json, application/problem+json"}
    token = os.environ.get("AEION_FRAMEWORK_TOKEN")
    if token:
        if not token_allowed(url):
            raise InsecureToken("AEION_FRAMEWORK_TOKEN is sent only over https or to this machine; "
                                "give the gateway an https:// address")
        headers["Authorization"] = f"Bearer {token}"
    opener = DIRECT if loopback(url) else OPENER
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as answer:
            status, raw, retry = answer.status, answer.read(1_048_576), None
    except urllib.error.HTTPError as error:
        status, raw, retry = error.code, b"", error.headers.get("Retry-After")
        try:
            raw = error.read(65_536)
        except (OSError, http.client.HTTPException):
            # The status stands; a body that breaks is no body.
            pass
        finally:
            error.close()
    except http.client.HTTPException as error:
        # Every caller treats OSError as unreachable; this one would end a hook instead.
        raise OSError(f"not an HTTP answer ({type(error).__name__})") from None
    retry = int(retry) if isinstance(retry, str) and retry.strip().isdigit() else None
    try:
        return status, json.loads(raw.decode("utf-8")) if raw else None, retry
    except (UnicodeDecodeError, ValueError):
        return status, None, retry


def health(url, timeout=REQUEST_SECONDS):
    """(version or None, problem or None) from the service's readiness probe; unknown is never ready."""
    try:
        status, body, _ = request(f"{url}/health/ready", timeout)
    except InsecureToken as error:
        return None, str(error)
    except (OSError, ValueError) as error:
        return None, f"{url} is unreachable ({type(error).__name__})"
    if status != 200 or not isinstance(body, dict):
        return None, f"{url}/health/ready answered {status}, not a ready service"
    version = body.get("version")
    if not isinstance(version, str) or not supported(version):
        low, high = SUPPORTED
        return None, (f"{url} runs aeion-framework {version!r}; this template supports "
                      f"{low[0]}.{low[1]} up to {high[0]}.{high[1]} (tested {TESTED})")
    return version, None


def cached_health(root, url, now=None):
    """health(), remembered for ten minutes so a session start never waits on the network twice."""
    now = time.time() if now is None else now
    path = Path(root) / HEALTH_CACHE
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        if cached.get("url") == url and 0 <= now - cached.get("at", -HEALTH_SECONDS) < HEALTH_SECONDS:
            return cached.get("version"), cached.get("problem")
    except (OSError, ValueError, AttributeError):
        pass
    version, problem = health(url)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"url": url, "at": now, "version": version, "problem": problem}), encoding="utf-8")
    except OSError:
        pass
    return version, problem


def annotated(root, limit=5000):
    """Whether the project's code names aeion-framework requirements (@req ID). Markdown is prose,
    never an annotation. An unreadable tree answers no: this only drives a hint."""
    root = Path(root)
    try:
        if git_active(root):
            done = subprocess.run(["git", "grep", "-qIE", REQ_GIT, "--", ".", ":!*.md"],
                                  cwd=root, capture_output=True, timeout=5)
            return done.returncode == 0
        for count, relative in enumerate(project_files(root)):
            if count >= limit:
                return False
            if relative.endswith(".md"):
                continue
            try:
                with open(root / relative, "rb") as stream:
                    if req_ids(stream.read(65_536).decode("utf-8", "ignore")):
                        return True
            except OSError:
                continue
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def canonical(value):
    """The exact bytes aeion-framework fingerprints and signs."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def fingerprint(spec):
    return hashlib.sha256(canonical(spec)).hexdigest()


def requirement_statement(node):
    """The sentence a requirement's fields render to, as aeion-framework writes it (AX-M-006)."""
    data = node["data"]
    held, when = " and ".join(data["conditions"]), data["trigger"]
    opening = {"ubiquitous": "", "event": f"When {when}, ", "state": f"While {held}, ", "unwanted": f"If {when}, then ",
               "optional": f"Where {data['feature']}, ", "composite": f"While {held}, when {when}, "}[data["pattern"]]
    sentence = f"{opening}the {data['subject']} shall {data['response']}."
    return sentence[0].upper() + sentence[1:]


def spec_locks(root, commit=None):
    """Every specification lock of the working tree, or of a commit, wherever it is. Raises when git cannot list them:
    "cannot say" is never "no specification"."""
    listing = ["ls-tree", "-r", "--name-only", "-z", commit] if commit else ["ls-files", "-co", "--exclude-standard", "-z"]
    done = subprocess.run(["git", *listing], cwd=root, capture_output=True, text=True, timeout=30, check=True)
    names = {name for name in done.stdout.split("\0") if posixpath.basename(name) == SPEC_LOCK}
    return sorted(names if commit else (name for name in names if (Path(root) / name).is_file()))


def lock_in_place(name):
    """Whether a lock is where every tool looks for one."""
    return name == SPEC_LOCK or name.startswith(SPEC_FOLDERS)


def local_spec(root):
    """(specification, fingerprint, project-relative path, problem) from the files of this checkout, with or without git.
    All None when the project holds no lock; a problem, and no specification, when its lock does not vouch for one. The
    owner's settings stand: a broken address, or another pinned release, is a problem and never a reason to read the file."""
    root, held = Path(root).resolve(), []
    try:
        for name in (SPEC_LOCK, *(f"{folder}{SPEC_LOCK}" for folder in SPEC_FOLDERS)):
            if os.path.lexists(root / name):
                held.append(name)
        if not held:
            return None, None, None, None
        if len(held) > 1:
            return None, None, None, f"several specification locks: {', '.join(held)}"
        lock = json.loads(_own_file(root, held[0]), object_pairs_hook=_one_value_each)
        path = posixpath.normpath(posixpath.join(posixpath.dirname(held[0]), lock["spec_path"]))
        spec = json.loads(_own_file(root, path), object_pairs_hook=_one_value_each)
        found = fingerprint(spec)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        return None, None, None, f"{held[0] if held else SPEC_LOCK} or its specification cannot be read ({type(error).__name__})"
    if found != lock.get("spec_sha256"):
        return None, None, path, f"{held[0]} does not hold the fingerprint of {path} (it is {found})"
    if not isinstance(spec, dict) or not isinstance(spec.get("nodes"), list) or not isinstance(spec.get("edges"), list):
        return None, None, path, f"{path} is not one whole specification; one stored in parts needs the service"
    for key, section, field in (("project_id", "project", "id"), ("version", "release", "version")):
        named = spec[section].get(field) if isinstance(spec.get(section), dict) else None
        if not named or lock.get(key) != named:
            return None, None, path, f"{held[0]} names the {key} {lock.get(key)}, and {path} names {named}"
    pinned, _, problem = framework_snapshot(root)
    problem = framework(root)[2] or problem
    if not problem and pinned not in ("current", found):
        problem = f"another release is pinned ({pinned[:16]})"
    return (None, None, path, problem) if problem else (spec, found, path, None)


def _one_value_each(pairs):
    """A JSON object whose fields are each given once: two readers never take two different values from one file."""
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a field is given twice")
    return dict(pairs)


def _own_file(root, name):
    """The bytes of a regular file of the project, by a relative path, through no link, never past the size bound."""
    path = root / name
    if posixpath.isabs(name) or path.resolve() != path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"{name} is not a file of the project")
    if path.stat().st_size > SPEC_BYTES:
        raise ValueError(f"{name} is over {SPEC_BYTES} bytes")
    return path.read_bytes()


def spec_view(spec, sha256, rid, full=False):
    """What the service's lookup answers for rid, from the file: the parts one file can give. None for an unknown ID."""
    held = ((kind or item["kind"], item) for section, kind in (("nodes", None), *SPEC_OBJECTS.items())
            for item in spec.get(section) or [] if item.get("id") == rid)
    keys = (("ApprovalKey", key) for key in (spec.get("approval") or {}).get("keys") or [] if key.get("id") == rid)
    kind, node = next(held, None) or next(keys, (None, None))
    if node is None:
        return None
    links = [{"relation": edge.get("relation"), "direction": "out" if edge["from"] == rid else "in",
              "id": edge["to"] if edge["from"] == rid else edge["from"]}
             for edge in spec["edges"] if rid in (edge["from"], edge["to"])]
    links.sort(key=lambda link: (str(link["relation"]), link["direction"], link["id"]))
    view = {"snapshot_id": sha256, "id": rid, "kind": kind, "status": node.get("status"),
            "title": node.get("title") or node.get("name"),
            "statement": requirement_statement(node) if kind == "Requirement" else None,
            "links": links, "links_total": len(links)}
    return {**view, "content": node} if full else view


def pushed_spec(root):
    """(specification, fingerprint) of the one specification the pushed branch held where HEAD left it, when its
    lock names that very fingerprint; else None. Neither the working tree nor a local commit answers for the service."""
    def show(path):
        done = subprocess.run(["git", "show", f"{base}:{path}"], cwd=root, capture_output=True, timeout=REQUEST_SECONDS, check=True)
        return json.loads(done.stdout)
    base = resolve_base(root, PUSHED_BASES)
    if base is None:
        return None
    try:
        lock_path, = filter(lock_in_place, spec_locks(root, base))
        lock = show(lock_path)
        spec = show(posixpath.normpath(posixpath.join(posixpath.dirname(lock_path), lock["spec_path"])))
        return (spec, lock["spec_sha256"]) if fingerprint(spec) == lock["spec_sha256"] else None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None
