# Spec: knowledge/policies/security.md
"""The one list of secret file names that the guards, checks and analyses never open."""
import fnmatch
import functools
import os
import posixpath
import re
import subprocess
import time
from pathlib import Path

TEMPLATES = {".env.example", ".env.sample", ".env.template", ".env.dist", "env.example.local"}
NAMES = {"auth.json", "credentials", "credentials.json", ".credentials.json", ".git-credentials", "env.local",
         ".netrc", ".npmrc", ".pypirc", ".pgpass", ".envrc", ".dev.vars", ".htpasswd", "terraform.tfstate",
         "terraform.tfstate.backup", "oauth_creds.json", "application_default_credentials.json", "credentials.db",
         "access_tokens.db"}
SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".ppk", ".jks", ".keystore", ".tfvars")
# Dotenv files (.env, .env.prod, .env-prod, prod.env) and private SSH keys, never their .pub halves.
PATTERN = re.compile(r"\.env([.-].+)?|.+\.env|id_(rsa|dsa|ecdsa|ed25519)(_sk)?")
# Code that reads the environment (process.env, import.meta.env) names no file.
CODE_ENV = re.compile(r".*(process|meta|this|self|ctx|context|deno|bun)\.env")
# Credential stores whose own name is ordinary (hosts.yml, config.json, config): the folders above it make each one
# a secret, so it is matched as the end of a path, and an Ansible inventory/hosts.yml or a project's config.json is not.
STORES = (".config/gh/hosts.yml", ".docker/config.json", ".kube/config")
# Folders of the home folder that hold secrets whatever their files are called.
HOME_FOLDERS = (".ssh", ".aws", ".kube", ".gnupg")
# Files of the home folder that decide what runs at the next login, or who may log in.
ACCOUNT_FILES = (".bashrc", ".bash_profile", ".bash_login", ".profile", ".zshrc", ".zshenv", ".zprofile", ".zlogin",
                 ".config/fish/config.fish", ".ssh/authorized_keys", ".ssh/config", ".gitconfig", ".config/git/config")
# Installed code: it holds sample certificates by the dozen, and no secret of the project.
INSTALLED = {"node_modules", "site-packages"}
# One pass: the first comma or .. decides, and only what follows it is read on to the closing brace.
BRACES = re.compile(r"\{[^{},.]*(?:\.(?!\.)[^{},.]*)*(?:,|\.\.)[^{}]*\}")
WALK_LIMIT = 10000


class Limit(ValueError):
    """More of something than the guards can follow. A refusal prints its text: a constant, without a word of the command
    or a path."""


def is_secret(name):
    # Case folded: APFS and NTFS open .env.local for ENV.LOCAL.
    name = name.lower()
    if name in TEMPLATES or CODE_ENV.fullmatch(name):
        return False
    return bool(PATTERN.fullmatch(name)) or name in NAMES or name.endswith(SUFFIXES)


def secret_store(path):
    """The credential store a path ends in, or "": normalized (.kube//config, .kube/x/../config) and case folded."""
    path = posixpath.normpath(path.replace("\\", "/")).lower()
    return next((store for store in STORES if path == store or path.endswith("/" + store)), "")


def store_tail(words, store):
    """Whether the last words match the store's last parts, a dot folder only by a pattern that starts with a dot,
    as the shell asks (~/.kube/c*, ~/.*/config, never */config)."""
    wanted = store.split("/")[-len(words):]
    return len(wanted) == len(words) and all(
        fnmatch.fnmatchcase(name, part) and (part[:1] == "." or name[:1] != ".") for name, part in zip(wanted, words))


def named_stores(pattern):
    """The stores a glob names wherever it expands (~/.kube/c*, $HOME/.config/g?/*)."""
    parts = shell_pattern(posixpath.normpath(pattern)).lower().split("/")
    return {store for store in STORES
            if len(parts) > store.count("/") and store_tail(parts[-store.count("/") - 1:], store)}


def joined_stores(words):
    """The stores two words reach together, one naming a folder of the store and the other what lies under it, as a
    cd, a variable or find joins them (cd ~/.config/gh && cat hosts.yml, D=~/.kube; cat $D/c*). Each store, with
    the words that reach it."""
    found = {}
    paths = [(w, shell_pattern(posixpath.normpath(w)).lower()) for w in words if w]
    for store in STORES:
        parts = store.split("/")
        for cut in range(1, len(parts)):
            folder, rest = "/".join(parts[:cut]), len(parts) - cut
            holders = [w for w, p in paths if p == folder or p.endswith("/" + folder)]
            under = [w for w, p in paths
                     if len(p.split("/")) >= rest and store_tail(p.split("/")[-rest:], store)]
            if holders and under:
                found.setdefault(store, set()).update(holders[:1] + under[:1])
    return found


def secret_name(path):
    """The secret a path names by its last part or as a credential store, or ""."""
    name = posixpath.basename(path.rstrip("/"))
    return name if is_secret(name) else secret_store(path)


real_folder = functools.lru_cache(maxsize=None)(os.path.realpath)


def real_path(path):
    """os.path.realpath, which looks at each folder once however many files it holds."""
    folder, name = os.path.split(path)
    path = os.path.join(real_folder(folder), name)
    return os.path.realpath(path) if name in ("", ".", "..") or os.path.islink(path) else path


@functools.lru_cache(maxsize=None)
def account_paths(home):
    return {os.path.join(base, name): name for name in ACCOUNT_FILES for base in (home, os.path.realpath(home))}


def account_file(path):
    """The file of the home folder a path names that opens the account, or "". A link in the home folder to a file of a
    dotfiles project does not make that file one."""
    names = account_paths(os.path.expanduser("~"))
    return names.get(os.path.normpath(path)) or names.get(real_path(path), "")


def secret_under(directory, follow=False, hidden=True, keep=None, skipped=frozenset(), until=None):
    """The first secret file name under directory, a link judged by its target too, "" when there is none,
    None when it is too large to check. follow walks linked folders, as grep -R does; hidden=False skips
    dot files and folders, as plain rg does; keep, when given, says which files count, by their path from directory;
    skipped names the folders that are not entered, and until is the time.monotonic() at which it gives up."""
    seen = 0
    for top, folders, files in os.walk(directory, followlinks=follow):
        folders[:] = [f for f in folders if f != ".git" and f not in skipped and (hidden or not f.startswith("."))]
        files = [f for f in files if hidden or not f.startswith(".")]
        seen += len(folders) + len(files)
        if seen > WALK_LIMIT or until and time.monotonic() > until:
            return None
        for name in files:
            path = os.path.join(top, name)
            target = os.path.realpath(path) if os.path.islink(path) else path
            found = secret_name(target) or secret_name(path)
            if found and (keep is None or keep(os.path.relpath(path, directory))):
                return found
    return ""


def inside_git(folder):
    """Whether folder lies in a git work tree, the only place rg honours .gitignore."""
    path = Path(folder).resolve()
    return any((p / ".git").exists() for p in (path, *path.parents))


def brace_variants(word):
    """The words bash brace expansion makes of word; a sequence ({a..z}) widens to a wildcard."""
    match = BRACES.search(word)
    if not match:
        return [word]
    inner = match.group(0)[1:-1]
    options = inner.split(",") if "," in inner else ["*"]
    variants = [v for option in options for v in brace_variants(word[:match.start()] + option + word[match.end():])]
    if len(variants) > 256:
        raise Limit("too many brace variants to verify")
    return variants


def rg_glob_variants(glob):
    """The globs ripgrep may read a glob as: the bash ones (brace_variants, wider for {a..z}) and globset's,
    where every {...} is an alternation, one or no alternative included, groups nest and .. is literal.
    A { inside [...] or after a backslash is literal, and so is an unbalanced one."""
    units, pairs, opened, i = {}, {}, [], 0
    # One pass pairs the braces, skipping escapes and bracket expressions ([]x] and [!]x] hold a literal ]).
    while i < len(glob):
        end = i + 1
        if glob[i] == "\\":
            end = i + 2
        elif glob[i] == "[":
            close = glob.find("]", i + 2 + (glob[i + 1:i + 2] in ("!", "^")))
            end = close + 1 if close > 0 else end
        elif glob[i] == "{":
            opened.append(i)
        elif glob[i] == "}" and opened:
            pairs[opened.pop()] = i
        units[i] = end = min(end, len(glob))
        i = end

    def alternatives(start, close):
        cuts, i = [start - 1], start
        while i < close:
            if glob[i] == ",":
                cuts.append(i)
            i = pairs[i] + 1 if i in pairs else units[i]
        return [(a + 1, b) for a, b in zip(cuts, cuts[1:] + [close])]

    def alternative(start, stop):
        # globset reads a **/ that opens an alternative as any leading path, (?:/?|.*/), and a /** that closes one
        # as / then anything, /.*, even next to a letter outside the group: tools{**/x} reads tools/a/b/x.
        variants = expand(start, stop)
        if glob.startswith("**/", start):
            variants += [lead + v[3:] for v in variants if v.startswith("**/") for lead in ("", "/", "*/**/")]
        if stop - start >= 3 and glob.endswith("/**", start, stop):
            variants += [v + "/*" for v in variants if v.endswith("/**")]
        return variants

    def expand(start, stop):
        variants, i = [""], start
        while i < stop:
            if i in pairs:
                piece = [v for a, b in alternatives(i + 1, pairs[i]) for v in alternative(a, b)]
                i = pairs[i] + 1
            else:
                piece, i = [glob[i:units[i]]], units[i]
            variants = [a + b for a in variants for b in piece]
            if len(variants) > 256:
                raise ValueError("too many brace variants to verify")
        return variants

    return list(dict.fromkeys(brace_variants(glob) + expand(0, len(glob))))


EXAMPLES = sorted(NAMES | {".env", ".env.local", ".env-prod", "prod.env", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
                           "id_ed25519_sk", "key.pem", "server.key", "cert.p12", "cert.pfx", "putty.ppk",
                           "release.jks", "app.keystore", "prod.tfvars"})
# Ordinary files that a generic glob (*, *.json, c*, *_*, .*) also matches; none shares a secret's stem.
ORDINARY = ("README.md", "main.py", "test_main.py", "package.json", "config.yml", "index.js", "app.tsx",
            "data", "docs", "go.sum", "Makefile", "notes.txt", "eslint.config.js", "setup.py",
            "kustomization.yaml", "build.gradle.kts")
DOT_ORDINARY = (".git", ".github", ".gitignore", ".editorconfig", ".vscode", ".claude")


def shell_pattern(pattern):
    """The glob as Python's fnmatch and glob read it: bash, zsh and ripgrep take [^x] for [!x], and a
    bracket with a POSIX class ([[:lower:]]) widens to one wildcard, since fnmatch reads it literally."""
    pattern = re.sub(r"\[[^\[\]]*(\[:\w+:\][^\[\]]*)+\]", "?", pattern)
    return pattern.replace("[^", "[!")


# A bracket expression as fnmatch reads it; a ] right after [ or [! is a literal member.
BRACKET = re.compile(r"\[!?\]?[^\]]*\]")


def glob_may_match(name, pattern):
    """Whether a shell_pattern glob may match a name: ripgrep's own case-sensitive match, or a case-folded one.
    Folding narrows a bracket ([!R] to [!r], [B-a] to an empty range), so there every bracket widens to ? first."""
    return fnmatch.fnmatchcase(name, pattern) or fnmatch.fnmatchcase(
        name.casefold(), BRACKET.sub("?", pattern).casefold())


def grep_globs(glob):
    """The globs a Grep glob may reach ripgrep as: whole, split on whitespace, each word split on commas."""
    words = glob.split()
    return list(dict.fromkeys(piece for piece in (glob, *words, *(part for word in words for part in word.split(","))) if piece))


def rg_patterns(glob):
    """A ripgrep glob as patterns: a backslash escape is dropped, so \\* is read as * (a wider match); only a leading
    / or ./ goes, since a leading **/ keeps its meaning, at any depth; a trailing / is read as any entry."""
    return sorted({re.sub(r"^(\.?/)+", "", shell_pattern(variant).replace("\\", "")).rstrip("/")
                   for variant in rg_glob_variants(glob)})


def parts_match(globs, parts):
    """Whether glob components match path components; ** takes zero or more."""
    if not globs:
        return not parts
    if globs[0] == "**":
        return any(parts_match(globs[1:], parts[k:]) for k in range(len(parts) + 1))
    return bool(parts) and glob_may_match(parts[0], globs[0]) and parts_match(globs[1:], parts[1:])


def pattern_reaches(pattern, parts, depth):
    """Whether a pattern may match a path: one without / the name, one with / the path from the root of the project or
    from any folder down to the searched one, which is depth folders below it."""
    if "/" not in pattern:
        return not pattern or glob_may_match(parts[-1], pattern)
    globs = [part for part in pattern.split("/") if part]
    return any(parts_match(globs, parts[k:]) for k in range(depth + 1))


def glob_secret(folder, globs, hidden=True, follow=False, until=None, everything=False):
    """The secret file ripgrep reads under folder because of its globs, "" when there is none, None when it cannot be told.

    A glob goes before .gitignore and before the rule on hidden files, so an ignored .env that one matches is read. The
    last glob that matches a path decides, and one that starts with ! leaves the path out. Outside a git work tree, or with
    everything (-u), ripgrep honours no .gitignore."""
    try:
        rules = [(glob.startswith("!"), rg_patterns(glob.removeprefix("!"))) for glob in globs]
    except ValueError:
        return None
    wanted = [pattern for out, patterns in rules if not out for pattern in patterns]

    def leaves_out(pattern, name):
        # An exclusion is trusted only as ripgrep reads it: a name at any depth, in its own case.
        pattern = pattern.removeprefix("**/")
        return "/" not in pattern and fnmatch.fnmatchcase(name, pattern)

    def read(parts, depth):
        for out, patterns in reversed(rules):
            if any(leaves_out(p, parts[-1]) if out else pattern_reaches(p, parts, depth) for p in patterns):
                return not out
        return not wanted

    def under(directory, above, depth):
        return secret_under(directory, follow, hidden or bool(wanted),
                            lambda path: read((*above, *path.split("/")), depth), INSTALLED, until)

    home = Path(folder).resolve()
    top = next((p for p in (home, *home.parents) if (p / ".git").exists()), None)
    if top is None or everything:
        return under(folder, (), 0)
    if not wanted:
        return ""
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-C", str(folder), "-c", "core.fsmonitor=false", "status",
                               "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all", "--no-renames", "--", "."],
                              capture_output=True, timeout=1)
    except (OSError, subprocess.SubprocessError):
        done = None
    if done is None or done.returncode:
        # Without git's answer, only a glob that matches no secret name is let through.
        return None if any(glob_may_match(name, p.rsplit("/", 1)[-1]) for name in EXAMPLES for p in wanted) else ""
    depth = len(home.relative_to(top).parts)
    for line in done.stdout.split(b"\0"):
        path = os.fsdecode(line[3:])
        parts = tuple(path.rstrip("/").split("/"))
        # Neither ignored nor hidden: ripgrep reads it with or without the glob.
        if not (line.startswith(b"!! ") or line.startswith(b"?? ") and any(part.startswith(".") for part in parts)):
            continue
        if not path.endswith("/"):
            if secret_name(path) and read(parts, depth):
                return secret_name(path)
        elif parts[-1] not in INSTALLED and read(parts, depth):
            found = under(top / path, parts, depth)
            if found != "":
                return found
    return ""


def named_secrets(pattern):
    """The secrets a glob's last part names wherever it expands: a dotfile glob with a literal first
    letter (.e*) by its name; any other glob when it matches a secret and no ordinary name, so *.json
    and .* stay allowed and id_*, .*rc and *env do not. Case folded, as is_secret is."""
    pattern = shell_pattern(pattern).lower()
    if pattern.startswith(".."):
        return set()
    dotted = pattern.startswith(".")
    # A leading wildcard (*env, [.]env) matches dotfiles in Grep, rg and fnmatch, though not in the shell.
    wild = pattern[:1] in ("*", "?", "[")
    secrets = {n for n in EXAMPLES if (wild or n.startswith(".") == dotted) and fnmatch.fnmatchcase(n, pattern)}
    ordinary = DOT_ORDINARY if dotted else ORDINARY + DOT_ORDINARY if wild else ORDINARY
    # A literal or a positive class after the dot names its letter (.e*, .[e]nv); a negated class (.[!.]*) does not.
    if re.match(r"\.([^*?.\[]|\[(?![!^]))", pattern) or not any(fnmatch.fnmatchcase(n.lower(), pattern) for n in ordinary):
        return secrets
    return set()
