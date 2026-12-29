# Spec: knowledge/policies/untrusted-repositories.md
"""Which commands run code somebody else wrote, and which repository was checked first.

guard-bash.py asks a person before such a command. A repository is foreign when its `origin` belongs to another
account than this project's; an `origin` that is a folder is followed to the repository it names. tools/security/repo-check
records the commit and the files it cleared; a new commit or a changed file asks again.
"""
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path, PurePosixPath
from project_files import SKIPPED
from shell_commands import GIT_VALUE_FLAGS

MAX_FILES = 50_000
# Under the guard's own two seconds, so that it can still answer.
GIT_SECONDS = 1
# A clone of a clone of a clone: past this many, a local origin is not followed.
MAX_HOPS = 5
# A line that may leave the shell in more folders than this: a relative path in it is not looked up.
MAX_PLACES = 8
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
# The options that stand before the source of a clone: those that take the next word, then those that stand alone.
GIT_ALONE = {"-p", "-P", "--paginate"}
CLONE_VALUES = {"-j", "--jobs", "--template", "--reference", "--reference-if-able", "-o", "--origin", "-b", "--branch", "--revision",
                "-u", "--upload-pack", "--depth", "--shallow-since", "--shallow-exclude", "--separate-git-dir", "--ref-format",
                "-c", "--config", "--server-option", "--filter", "--bundle-uri"}
CLONE_ALONE = {"-v", "--verbose", "-q", "--quiet", "--progress", "--reject-shallow", "-n", "--checkout", "--bare", "--mirror", "-l",
               "--local", "--hardlinks", "-s", "--shared", "--recurse-submodules", "--recursive", "--dissociate", "--single-branch",
               "--tags", "--shallow-submodules", "-4", "--ipv4", "-6", "--ipv6", "--also-filter-submodules", "--remote-submodules",
               "--sparse"}
GH_VALUES = {"-u", "--upstream-remote-name"}
# What the shell may still expand in a word.
EXPANDS = re.compile(r"[$`*?\[{(]")
# Programs that run a command in another folder, as another user or on another machine: a folder is not surely the one seen here.
ELSEWHERE = re.compile(r"(?:^|[\s;&|(`'\"\\/])(?:ssh|docker(?:-compose)?|podman(?:-compose)?|kubectl|chroot|su|sudo|doas|env|xargs|parallel"
                       r"|nsenter|unshare|systemd-run)(?=[\s'\"])")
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


def address(folder, *which):
    """The `origin` of the repository a folder is in, or of the one `which` names."""
    return git(folder, *which, "config", "--local", "--get", "remote.origin.url")


def local_path(source):
    """The path an address names when git reads it from this machine, or an empty text."""
    if source.startswith("file://"):
        # Imported here: it would slow every command, and few hold such an address.
        from urllib.parse import unquote
        return unquote(source.removeprefix("file://"))
    # As git tells them apart: `host:path` is on another machine, `./a:b` is here.
    return "" if "://" in source or ":" in source.split("/")[0] else source


def repository(path):
    """The git folder, or the file that names it, that git reads at a path, tried in git's own order; None without one."""
    path = path.rstrip("/")
    for end in ("/.git", "", ".git/.git", ".git"):
        found = f"{path}{end}"
        if os.path.isdir(found):
            if os.path.lexists(f"{found}/HEAD") and os.path.isdir(f"{found}/objects") and os.path.isdir(f"{found}/refs"):
                return found
        elif os.path.isfile(found):
            with open(found, "rb") as stream:
                if stream.read(8) == b"gitdir: ":
                    return found
    return None


def work_tree(found):
    """The folder of a repository() answer; a bare one is its own."""
    return os.path.dirname(found) if os.path.basename(found) == ".git" else found


def is_project(folder, root):
    return os.path.realpath(folder) == os.path.realpath(root)


def mine(name, root, own):
    """Whether an account is this project's own, or one that the owner named with tools/aeion-settings accounts."""
    if not name or name == own:
        return bool(name)
    # Imported here: it would slow every command, and few name another account.
    from aeion_settings import own_accounts
    return name in own_accounts(root)


def origin(url, base, root, own):
    """The account an `origin` belongs to. One that is a folder is followed, from `base`, until this project or an address; one
    that leads nowhere is read as it is written."""
    first = url
    for _ in range(MAX_HOPS):
        path = local_path(url)
        found = repository(os.path.join(base, path)) if path else None
        if not found:
            break
        base = work_tree(found)
        if is_project(base, root):
            return own
        url = address(".", f"--git-dir={found}")
    return ("" if local_path(url) else account(url + "/")) or account(first + "/")


def shown(name):
    """An account as the reason prints it: escaped and cut, since the other side chose the text."""
    return ascii(name)[1:-1][:80]


def own_side(root, own):
    """What this project is compared as, in words: its account, or why it has none."""
    if own:
        return f"this project's own account is {shown(own)}"
    if not toplevel(root):
        return "this project is a plain folder without git, so it has no account"
    return "this project's origin names no account" if address(root) else "this project has no origin"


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


def operands(words, takes, alone):
    """The options before the first operand that take a word, as (name, value), and the words from that operand on; None when
    an option is in neither list, since the word after it may be its value."""
    found, at = [], 0
    while at < len(words) and words[at].startswith("-") and words[at] != "-":
        word, at = words[at], at + 1
        if word == "--":
            break
        name = word
        if word.startswith("--"):
            if "=" in word or word.startswith("--no-") or word in alone:
                continue
        else:
            # A cluster: `-qb main` takes the next word, `-bmain` holds its value.
            letters = [f"-{letter}" for letter in word[1:]]
            taking = next((i for i, letter in enumerate(letters) if letter not in alone), None)
            if taking is None or letters[taking] in takes and taking + 1 < len(letters):
                continue
            name = letters[taking]
        if name not in takes or at == len(words):
            return None
        found.append((name, words[at]))
        at += 1
    return found, words[at:]


def places(commands, base):
    """The folders the shell may be in after these commands, since a cd may fail or run in a subshell; none when that is not sure."""
    folders = [base]
    for words in commands:
        name = called(words)
        if name in ("popd", "eval", "source", "."):
            return []
        if name not in ("cd", "pushd"):
            continue
        given = [word for word in words[1:] if word not in ("-P", "-L", "-e", "--")] or ["~" if name == "cd" else "-"]
        target = os.path.expanduser(given[0])
        # `cd link/..` leads the shell to the folder of the link, and a program to the parent of its target.
        joined = [path for folder in folders for path in (os.path.join(folder, target), os.path.normpath(os.path.join(folder, target)))]
        reached = [path for path in dict.fromkeys(joined) if os.path.isdir(path)]
        if len(given) > 1 or target.startswith(("-", "+")) or EXPANDS.search(target) or not reached:
            return []
        folders = list(dict.fromkeys(folders + reached))
        if len(folders) > MAX_PLACES:
            return []
    return folders


def own_clone(command, commands, at, base, root, own):
    """Whether the clone at this place of the line copies this project's own code. Its source alone tells, never the folder it
    goes to nor a value of an option; what cannot be told is not its own."""
    words, moves = commands[at], []
    if called(words) == "gh":
        read = operands(words[3:], GH_VALUES, ())
    else:
        before = operands(words[1:], GIT_VALUE_FLAGS, GIT_ALONE)
        if not before or before[1][:1] != ["clone"]:
            return False
        moves = [value for name, value in before[0] if name == "-C"]
        read = operands(before[1][1:], CLONE_VALUES, CLONE_ALONE)
    if not read or not read[1]:
        return False
    source = read[1][0]
    # gh takes no folder: its `owner/name` is on the forge.
    path = "" if called(words) == "gh" else os.path.expanduser(local_path(source))
    if not path:
        return mine(account(source + "/"), root, own)
    if ELSEWHERE.search(command) or any(EXPANDS.search(word) for word in (path, *moves)):
        return False
    folders = [base] if os.path.isabs(path) else places(commands[:at], base)
    found = [repository(os.path.join(folder, *map(os.path.expanduser, moves), path)) for folder in folders]
    found = [one for one in found if one]
    return bool(found) and all(
        is_project(work_tree(one), root)
        or mine(origin(address(".", f"--git-dir={one}"), work_tree(one), root, own), root, own) for one in found)


def refusal(command, commands, bases, root):
    """Why a person must agree first, or None. `commands` are the simple commands, `bases` the folders they run in."""
    if PIPED.search(command):
        return "it downloads a script and runs it unread; save it to a file and read it first"
    try:
        own = account(address(root) + "/")
    except FileNotFoundError:
        # No git on this machine: the project has no account to compare, and another repository still asks below.
        own = ""
    clones = []
    for at, words in enumerate(commands):
        name = called(words)
        if name in MANAGERS and any(REMOTE.match(word) and account(word) != own and not mine(account(word), root, own)
                                    for word in words[1:]):
            return "it installs or runs a repository straight from its address; clone it and run tools/security/repo-check on it first"
        if (name == "git" and "clone" in words[1:]) or (name == "gh" and words[1:3] == ["repo", "clone"]):
            clones.append(at)
        elif runs_code(words):
            if not all(own_clone(command, commands, clone, bases[0], root, own) for clone in clones):
                return "it clones a repository and runs it in one go; clone, run tools/security/repo-check on it, then run it"
            clones = []
            for top in repositories(words, bases):
                theirs = own if top == Path(root).resolve() else origin(address(top), top, root, own)
                if theirs not in ("", own) and not mine(theirs, root, own) and not cleared(root, top):
                    return (f"it runs code from a repository of {shown(theirs)} that was not checked, or changed since, "
                            f"and {own_side(root, own)}; run tools/security/repo-check on its folder first. After a STOP, a "
                            "person reads the files it names and runs the command themselves, in their own terminal. If that account "
                            "is yours, run this once in your own terminal and the question stops: "
                            "tools/aeion-settings accounts github.com/NAME")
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
