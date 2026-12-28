# Spec: knowledge/policies/untrusted-repositories.md
"""Which commands run code somebody else wrote, and which repository was checked first.

guard-bash.py asks a person before such a command. A repository is foreign when its `origin` belongs to another
account than this project's. tools/security/repo-check records the commit and the files it cleared; a new commit or
a changed file asks again.
"""
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path, PurePosixPath
from project_files import SKIPPED

MAX_FILES = 50_000
# Under the guard's own three seconds: a guard that is cut off lets the command run.
GIT_SECONDS = 2
# Names without their version: called() drops it.
RUNNERS = {"python", "ipython", "node", "npm", "npx", "pnpm", "pnpx", "yarn", "bun", "bunx", "deno", "tsx", "ts-node",
           "pip", "pipx", "uv", "uvx", "poetry", "pdm", "hatch", "pytest", "tox", "nox", "make", "just", "cmake", "cargo",
           "go", "gradle", "gradlew", "mvn", "mvnw", "ruby", "bundle", "rake", "php", "composer", "perl", "java", "swift",
           "dotnet", "direnv", "vite", "flask", "uvicorn", "gunicorn", "streamlit", "jupyter", "pre-commit",
           "source", ".", "sh", "bash", "zsh", "dash", "ksh", "fish"}
MANAGERS = {"npm", "npx", "pnpm", "pnpx", "yarn", "bun", "bunx", "pip", "pipx", "uv", "uvx", "poetry", "pdm", "cargo"}
# These run their first file argument; the words after it are that script's own.
INTERPRETERS = {"python", "node", "deno", "bun", "tsx", "ts-node", "ruby", "perl", "php", "sh", "bash", "zsh", "dash", "ksh",
                "fish", "source", "."}
# The option after which the code is on the command line: the words that follow are data.
INLINE = {"python": "-c", "node": "-e", "ruby": "-e", "perl": "-e", "php": "-r"}
REMOTE = re.compile(r"(?:git\+(?:https?|ssh)://|(?:github|gitlab|bitbucket):)\S+")
ADDRESS = re.compile(r"^(?:[a-z+]+://)?(?:[^@/\s]+@)?([^/:\s]+)[/:]+(?:\d+/)?([^/\s]+)/", re.I)
SHELL = r"(?:(?:ba|z|da|k|fi)?sh|python[\d.]*|node|perl|ruby)"
PIPED = re.compile(r"\b(?:curl|wget)\b[^\n;&]*\|\s*(?:sudo\s+(?:-\S+\s+)*)?" + SHELL + r"\s*(?:-s\b[^|;&\n]*|-\s*)?(?=$|[|;&\n)])"
                   r"|\b(?:ba|z|da|k)?sh\s+(?:-c\s+)?[\"']?[<$]\(\s*(?:curl|wget)\b"
                   r"|(?:\b(?:source|eval)|(?:^|[\s;&|(])\.)\s+[\"']?[<$]\(\s*(?:curl|wget)\b")


def git(folder, *args):
    result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=GIT_SECONDS)
    return result.stdout.strip() if result.returncode == 0 else ""


def toplevel(path):
    """The work tree a path is in, found without running anything of it."""
    path = Path(path)
    for folder in (path, *path.parents):
        if (folder / ".git").exists():
            return folder.resolve()
    return None


def account(address):
    """`github.com/name` of a repository address, or an empty string."""
    short = re.match(r"^(?:git\+)?(github|gitlab|bitbucket):([^/\s]+)/", address)
    if short:
        return f"{short[1]}.{'org' if short[1] == 'bitbucket' else 'com'}/{short[2]}".lower()
    found = ADDRESS.match(address.removeprefix("git+"))
    return f"{found[1]}/{found[2]}".lower() if found else ""


def origin(folder):
    return account(git(folder, "config", "--local", "--get", "remote.origin.url") + "/")


def shown(name):
    """An account as the reason prints it: escaped and cut, since the other side chose the text."""
    return ascii(name)[1:-1][:80]


def own_side(root, own):
    """What this project is compared as, in words: its account, or why it has none."""
    if own:
        return f"this project's own account is {shown(own)}"
    if not toplevel(root):
        return "this project is a plain folder without git, so it has no account"
    return ("this project's origin names no account" if git(root, "config", "--local", "--get", "remote.origin.url")
            else "this project has no origin")


def receipt(root, top):
    return Path(root) / ".aeion/repo-check" / (hashlib.sha256(str(top).encode()).hexdigest() + ".json")


def fail(error):
    raise error


def state(top):
    """The commit of a work tree and a fingerprint of its files; an error when one of them cannot be seen.

    The fingerprint holds each file's size, times and inode, not its bytes: the guard has three seconds, and a program
    cannot set a file's change time. Folders an install or a run fills (SKIPPED) count only for what the commit carries.
    """
    tracked = subprocess.run(["git", "-C", str(top), "-c", "core.fsmonitor=false", "ls-files", "-z"], capture_output=True,
                             timeout=GIT_SECONDS, check=True).stdout
    paths = {os.fsdecode(path) for path in tracked.split(b"\0") if path}
    for folder, folders, names in os.walk(top, onerror=fail):
        inside = "" if folder == str(top) else os.path.relpath(folder, top) + "/"
        links = [name for name in folders if os.path.islink(os.path.join(folder, name))]
        folders[:] = [name for name in folders if name not in SKIPPED]
        paths.update(inside + name for name in [*names, *links])
        if len(paths) > MAX_FILES:
            raise OSError("too many files")
    seal = hashlib.sha256()
    for path in sorted(paths):
        try:
            seen = os.lstat(os.path.join(top, path))
        except FileNotFoundError:
            entry = "deleted"
        else:
            # A folder here is a submodule: its own files are listed, and its times change with each one a run adds.
            entry = "folder" if stat.S_ISDIR(seen.st_mode) else (seen.st_mode, seen.st_size, seen.st_mtime_ns,
                                                                 seen.st_ctime_ns, seen.st_ino)
        seal.update(ascii((path, entry)).encode())
    return {"commit": git(top, "rev-parse", "HEAD"), "files": seal.hexdigest()}


def forget(root, top):
    receipt(root, top).unlink(missing_ok=True)


def record(root, top, read):
    file = receipt(root, top)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(read))


def cleared(root, top):
    try:
        kept = json.loads(receipt(root, top).read_text())
        return bool(kept["commit"]) and kept == state(top)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def called(words):
    """The program's name without its folder or version (`python3.14` is python); `.` is the shell's own source."""
    return re.sub(r"(?<=[a-z])[\d.]+$", "", PurePosixPath(words[0]).name or words[0])


def runs_code(words):
    name = called(words)
    if name in ("docker", "podman", "docker-compose", "podman-compose"):
        # At any place: options with a value (-f compose.yml, --profile dev) stand before the subcommand.
        starts = {"build", "buildx", "bake", "up"}
        if name.endswith("-compose") or "compose" in words:
            starts |= {"run", "create", "watch"}
        return bool(starts & set(words[1:]))
    return name in RUNNERS or words[0].startswith(("./", "../")) or ("/" in words[0] and not words[0].startswith(("/usr/", "/bin/", "/opt/")))


def refusal(command, commands, bases, root):
    """Why a person must agree first, or None. `commands` are the simple commands, `bases` the folders they run in."""
    if PIPED.search(command):
        return "it downloads a script and runs it unread; save it to a file and read it first"
    try:
        own = origin(root)
    except FileNotFoundError:
        # No git on this machine: the project has no account to compare, and another repository still asks below.
        own = ""
    cloned = False
    for words in commands:
        name = called(words)
        if name in MANAGERS and any(REMOTE.match(word) and account(word) != own for word in words[1:]):
            return "it installs or runs a repository straight from its address; clone it and run tools/security/repo-check on it first"
        if (name == "git" and "clone" in words[1:]) or (name == "gh" and words[1:3] == ["repo", "clone"]):
            cloned = cloned or not any(account(word + "/") == own for word in words[1:] if own and "/" in word)
        elif runs_code(words):
            if cloned:
                return "it clones a repository and runs it in one go; clone, run tools/security/repo-check on it, then run it"
            for top in repositories(words, bases):
                if top != Path(root).resolve() and origin(top) not in ("", own) and not cleared(root, top):
                    return (f"it runs code from a repository of {shown(origin(top))} that was not checked, or changed since, "
                            f"and {own_side(root, own)}; run tools/security/repo-check on its folder first. After a STOP, a "
                            "person reads the files it names and runs the command themselves, in their own terminal")
    return None


def repositories(words, bases):
    """The work trees a command runs in or names, at most a few dozen words."""
    name, found = called(words), []
    for base in bases:
        for i, word in enumerate(["", *words[:40]]):
            if i > 1 and word == INLINE.get(name):
                break
            option, word = word.startswith("-"), word.partition("=")[2] or word
            path = Path(os.path.normpath(os.path.join(base, os.path.expanduser(word))))
            if word and ("\n" in word or len(word) > 1024 or not path.exists()):
                continue
            top = toplevel(path)
            if top and top not in found:
                found.append(top)
            # The script itself, not a word of the interpreter's options: `-W ignore`, `run`, `--config FILE`.
            if name in INTERPRETERS and i > 1 and not option and not words[i - 2].startswith("--"):
                break
    return found
