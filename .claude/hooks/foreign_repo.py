# Spec: knowledge/policies/untrusted-repositories.md
"""Which commands run code somebody else wrote, and which repository was checked first.

guard-bash.py asks a person before such a command. A repository is foreign when its `origin` belongs to another
account than this project's. tools/security/repo-check records the commit it cleared; a new commit asks again.
"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath

RUNNERS = {"python", "python3", "node", "npm", "npx", "pnpm", "yarn", "bun", "bunx", "deno", "tsx", "ts-node", "pip",
           "pip3", "pipx", "uv", "uvx", "poetry", "pdm", "hatch", "pytest", "tox", "nox", "make", "just", "cmake", "cargo",
           "go", "gradle", "gradlew", "mvn", "mvnw", "ruby", "bundle", "rake", "php", "composer", "perl", "java", "swift",
           "dotnet", "direnv", "source", ".", "sh", "bash", "zsh"}
MANAGERS = {"npm", "npx", "pnpm", "pnpx", "yarn", "bun", "bunx", "pip", "pip3", "pipx", "uv", "uvx", "poetry", "pdm", "cargo"}
# These run their first file argument; the words after it are that script's own.
INTERPRETERS = {"python", "python3", "node", "deno", "bun", "tsx", "ts-node", "ruby", "perl", "php", "sh", "bash", "zsh", "source", "."}
REMOTE = re.compile(r"(?:git\+(?:https?|ssh)://|(?:github|gitlab|bitbucket):)\S+")
ADDRESS = re.compile(r"^(?:[a-z+]+://)?(?:[^@/\s]+@)?([^/:\s]+)[/:]+(?:\d+/)?([^/\s]+)/", re.I)
SHELL = r"(?:(?:ba|z|da|k)?sh|python3?|node|perl|ruby)"
PIPED = re.compile(r"\b(?:curl|wget)\b[^\n;&]*\|\s*(?:sudo\s+(?:-\S+\s+)*)?" + SHELL + r"\s*(?:-s\b[^|;&\n]*|-\s*)?(?=$|[|;&\n)])"
                   r"|\b(?:ba|z|da|k)?sh\s+(?:-c\s+)?[\"']?[<$]\(\s*(?:curl|wget)\b"
                   r"|\b(?:source|eval)\s+[\"']?[<$]\(\s*(?:curl|wget)\b")


def git(folder, *args):
    result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=5)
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


def receipt(root, top):
    return Path(root) / ".aeion/repo-check" / (hashlib.sha256(str(top).encode()).hexdigest() + ".json")


def record(root, top):
    file = receipt(root, top)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"commit": git(top, "rev-parse", "HEAD")}))


def cleared(root, top):
    try:
        commit = json.loads(receipt(root, top).read_text())["commit"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool(commit) and commit == git(top, "rev-parse", "HEAD")


def runs_code(words):
    name = PurePosixPath(words[0]).name
    if name in ("docker", "podman", "docker-compose"):
        return bool({"build", "up", "buildx"} & set(words[1:4]))
    return name in RUNNERS or words[0].startswith(("./", "../")) or ("/" in words[0] and not words[0].startswith(("/usr/", "/bin/", "/opt/")))


def refusal(command, commands, bases, root):
    """Why a person must agree first, or None. `commands` are the simple commands, `bases` the folders they run in."""
    if PIPED.search(command):
        return "it downloads a script and runs it unread; save it to a file and read it first"
    own, cloned = origin(root), False
    for words in commands:
        name = PurePosixPath(words[0]).name
        if name in MANAGERS and any(REMOTE.match(word) and account(word) != own for word in words[1:]):
            return "it installs or runs a repository straight from its address; clone it and run tools/security/repo-check on it first"
        if (name == "git" and "clone" in words[1:]) or (name == "gh" and words[1:3] == ["repo", "clone"]):
            cloned = cloned or not any(account(word + "/") == own for word in words[1:] if own and "/" in word)
        elif runs_code(words):
            if cloned:
                return "it clones a repository and runs it in one go; clone, run tools/security/repo-check on it, then run it"
            for top in repositories(words, bases):
                if top != Path(root).resolve() and origin(top) not in ("", own) and not cleared(root, top):
                    return (f"it runs code from a repository of {ascii(origin(top))[1:-1][:80]} that was not checked at this "
                            "commit; run tools/security/repo-check on its folder first")
    return None


def repositories(words, bases):
    """The work trees a command runs in or names, at most a few dozen words."""
    if PurePosixPath(words[0]).name in INTERPRETERS:
        script = next((i for i, word in enumerate(words[1:], 1) if not word.startswith("-")), len(words))
        words = words[:script + 1]
    found = []
    for base in bases:
        for word in ("", *(w.partition("=")[2] or w for w in words[:40])):
            path = Path(os.path.normpath(os.path.join(base, os.path.expanduser(word))))
            if word and ("\n" in word or len(word) > 1024 or not path.exists()):
                continue
            top = toplevel(path)
            if top and top not in found:
                found.append(top)
    return found
