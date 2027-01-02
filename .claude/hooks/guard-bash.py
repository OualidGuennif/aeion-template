#!/usr/bin/env python3
# Spec: knowledge/policies/security.md
"""PreToolUse hook on Bash: blocks commands that would expose a secret or bypass a guard.

Input: the hook event as JSON on stdin; tool_input.command is the command. Output: exit 2 with the
reason on stderr blocks it; a JSON "ask" decision asks a human, or blocks it in the factory profile; exit 0 lets it
run. A seatbelt, not a guarantee: the rules are in knowledge/policies/security.md.
"""
import atexit
import fnmatch
import functools
import json
import os
import posixpath
import re
import signal
import subprocess
import sys
from pathlib import Path, PurePosixPath
from command_effects import TOKEN_SPLIT, verdict
from foreign_repo import refusal as foreign_refusal
from loop_rules import loop_refusal, read_only_refusal
from secret_names import Limit, brace_variants, shell_pattern
from shell_commands import (GIT_VALUE_FLAGS, HEREDOC, QUOTED_GLOB, REDIRECT_CHARS, SEPARATOR_CHARS, TEXT_PROGRAMS,
                            VALUE_FLAGS, base_name, calls, directories, docker_subcommand, fed_commands, group_variants,
                            names_pipe, program, shell_words, simple_commands, skip_options, takes_next, with_defaults,
                            with_sources, without_marks, without_written_text, may_vanish, words_of)
from substitutions import INTERPRETER, scripts_of, without_inert_heredocs

MAX_INTAKE_BYTES, MAX_INTAKE_LINES = 65536, 400
MAX_COMMAND = 150_000
LOOP_BODIES = ".aeion/loop-bodies/"
INTAKE_REASON = ("bounded intake: replace the dump with head -n 80, head -c 65536, "
                 "a targeted rg search or a summary; keep a limiter last in its own pipeline "
                 "(knowledge/policies/bounded-intake.md).")


def deny(reason):
    print(f"Blocked by .claude/hooks/guard-bash.py: {reason}", file=sys.stderr)
    sys.exit(2)


def ask(reason):
    # Imported here: only a question needs the profile, and the ordinary command stays as fast.
    from aeion_settings import ask_person
    ask_person(Path(__file__).resolve().parents[2], "guard-bash.py", reason)


# Environment dumps hold keys. The command is split into simple commands (newlines, ; & | && || and
# parentheses outside quotes; redirections dropped; heredoc bodies only when a shell reads them);
# wrappers are unwrapped (sudo, time, xargs, nohup, env with a program, docker [compose] exec/run, kubectl exec, ssh,
# sh -c/-lc, su -c, shell keywords,
# recursively); then refused: printenv; env with no program to run;
# declare, typeset, export and set that print variables; ps with BSD e or -E (process environments). And
# anywhere in the command: the words environ, environb and ENVIRON; an interpreter together with
# process.env, Deno.env or ENV; jq with env or $ENV. A seatbelt: search for these words from a
# pattern file (grep -f), and put prose that names them in a file.
ENV_WORD = re.compile(r"\b(environ|environb|ENVIRON)\b")
ENV_IN_CODE = re.compile(r"process\.env\b|Deno\.env\b|%ENV\b|\bENV\b")
# jq, and gh's --jq or -q (gojq), with env or $ENV; .env is a key of the input.
JQ_ENV = re.compile(r"(\bjq\b|\bgh\b.*\s-[a-zA-Z]*q).*((?<!\.)\benv\b|\$ENV\b)", re.S)
# The env= keyword argument of a call (subprocess) with os.environ copied, optionally with overrides: env=dict(os.environ,
# K=V), env={**os.environ, K: V}, env=os.environ.copy() or env=os.environ. Overrides hold no parentheses.
ENV_COPY = re.compile(r"([(,]\s*)env\s*=\s*(dict\(\s*os\.environ\b[^()]*\)|\{\s*\*\*os\.environ\b[^{}()]*\}"
                      r"|os\.environ\.copy\(\)|os\.environ\b(?!\s*[.\[(]))")


CONFIG_LISTS = {"-q", "--quiet", "--services", "--volumes", "--images", "--profiles", "--networks"}


def compose_config(command):
    """docker compose config prints the configuration with the secrets filled in (-q only validates)."""
    for words in simple_commands(command):
        words = program(words)
        if words and base_name(words[0]) in ("docker", "docker-compose", "podman"):
            sub, rest = docker_subcommand(words)
            if sub == "config" and not (CONFIG_LISTS & set(rest)):
                return True
        elif words and words[0] == "<script>" and compose_config(words[1]):
            return True
    return False


def loop_commands(command, docker=False):
    """Every simple command the shell would run, a nested script (sh -c, ssh) included, as program sees it; with
    docker, a docker run or exec too, before the command it gives its container."""
    found = []
    for words in simple_commands(command):
        outer, words = program(words, containers=False), program(words)
        if docker and outer != words:
            found.append(outer)
        if words and words[0] == "<script>":
            found += loop_commands(words[1], docker)
        elif words:
            found.append(words)
    return found


def prints_environment(words):
    if not words:
        return False
    name, args = base_name(words[0]), words[1:]
    if name == "<script>":
        return env_dump(args[0])
    if name == "printenv":
        return True
    if name == "env":
        rest = skip_options(list(args), "env")
        while rest and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0]) or rest[0] in ("-", "--")):
            rest.pop(0)
        rest = skip_options(rest, "env")
        return not rest
    if name in ("declare", "typeset"):
        return not args or any(a.startswith("-") and set(a[1:]) & set("xpF") for a in args)
    if name == "export":
        return not args or args == ["-p"]
    if name == "set":
        return not args
    if name == "make":
        # make -p prints its whole database, the environment included.
        return sets_letter(args, "p", "CfIjloW") or "--print-data-base" in args
    if name == "ps":
        # BSD "e" is a letter cluster in the first argument (ps eww, ps auxe); -E is macOS's flag.
        if args and re.fullmatch(r"[a-zA-Z]+", args[0]) and "e" in args[0]:
            return True
        return any(re.fullmatch(r"-[a-zA-Z]*E[a-zA-Z]*", a) for a in args)
    return False


def env_dump(command):
    # A copy handed to a child process (env=dict(os.environ, K=V)) is not printed; printing it still is.
    command = ENV_COPY.sub(r"\1env=child_env", command)
    # The shell joins quoted pieces (en"v", e''nv) into the word jq reads.
    if ENV_WORD.search(command) or JQ_ENV.search(command) or JQ_ENV.search(" ".join(shell_words(command))):
        return True
    if INTERPRETER.search(command) and ENV_IN_CODE.search(command):
        return True
    return any(prints_environment(program(words)) for words in simple_commands(command))


INSPECT_DUMP_FORMAT = re.compile(r"\.Env\b|\{\{-?\s*(json\s+)?\.(Config)?\s*(\|\s*json\s*)?-?\}\}|^\s*(json)?\s*$")


def docker_inspect_dump(command):
    """docker inspect shows a container's environment unless a narrow --format leaves it out."""
    for words in simple_commands(command):
        words = program(words)
        if words and words[0] == "<script>":
            if docker_inspect_dump(words[1]):
                return True
            continue
        if not words or base_name(words[0]) not in ("docker", "podman"):
            continue
        sub, rest = docker_subcommand(words)
        if sub != "inspect":
            continue
        fmt = None
        for i, a in enumerate(rest):
            if a in ("-f", "--format") and i + 1 < len(rest):
                fmt = rest[i + 1]
            elif a.startswith("--format="):
                fmt = a.split("=", 1)[1]
        if fmt is None or INSPECT_DUMP_FORMAT.search(fmt):
            return True
    return False


# Credential helpers print the secret they keep, so they are refused like an environment dump, through the same
# unwrapping (sudo, xargs, env, sh -c, ssh, docker exec): gh auth token, gh auth status -t, gh auth git-credential get,
# git credential fill, git credential-<helper> get, docker-credential-<helper> get, secret-tool lookup and search,
# security find-generic-password and find-internet-password with -w or -g, security dump-keychain -d, gcloud's
# print-access-token, print-identity-token and config-helper, kubectl config view --raw or --flatten.
SECURITY_FIND = {"find-generic-password": "acCDGjls", "find-internet-password": "acCdDjlpPrst"}
GCLOUD_PRINTS = {"print-access-token", "print-identity-token", "config-helper"}


def sets_letter(args, letters, values=""):
    """Whether a short option cluster sets one of letters, read letter by letter as gh's and getopt's parsers read it.
    A letter that takes a value takes the rest of its cluster: -thgithub.com sets t, while -ht and -hgithub.com do
    not. A boolean letter followed by = takes the rest as its value: -t=true sets t, -t=false and -t=0 do not."""
    for arg in args:
        if arg == "--":
            break
        if len(arg) < 2 or arg[0] != "-" or arg[1] == "-":
            continue
        cluster = arg[1:]
        for index, letter in enumerate(cluster):
            if letter in values:
                break
            if cluster[index + 1:index + 2] == "=":
                if letter in letters and cluster[index + 2:].lower() not in ("false", "0", "f"):
                    return True
                break
            if letter in letters:
                return True
    return False


def turned_on(args, *flags):
    """Whether a long flag is given, alone or with a true value (--raw, --raw=true, never --raw=false)."""
    return any(a in flags or (a.partition("=")[0] in flags and a.partition("=")[2].lower() not in ("false", "0", "f"))
               for a in args)


def credential_print(command):
    """The credential helper a command runs to print the secret it keeps, or None."""
    for words in simple_commands(command):
        words = program(words)
        if words and words[0] == "<script>":
            found = credential_print(words[1])
            if found:
                return found
            continue
        if not words:
            continue
        name, args = base_name(words[0]), words[1:]
        operands = [a for a in args if not a.startswith("-")]
        if name == "gh" and operands[:1] == ["auth"] and (
                operands[1:2] == ["token"] or (operands[1:2] == ["git-credential"] and "get" in operands)
                or (operands[1:2] == ["status"] and (turned_on(args, "--show-token") or sets_letter(args, "t", "h")))):
            return "gh auth " + operands[1]
        if name == "git":
            rest = list(args)
            while rest and rest[0].startswith("-"):
                if rest.pop(0) in GIT_VALUE_FLAGS and rest:
                    rest.pop(0)
            if rest[:1] == ["credential"] and "fill" in rest:
                return "git credential fill"
            name, operands = "git-" + rest[0] if rest else name, rest[1:]
        if name.startswith(("git-credential-", "docker-credential-")) and "get" in operands:
            return name + " get"
        if name == "secret-tool" and operands[:1] in (["lookup"], ["search"]):
            return "secret-tool " + operands[0]
        if name == "security" and operands and (
                (operands[0] in SECURITY_FIND and sets_letter(args, "gw", SECURITY_FIND[operands[0]]))
                or (operands[0] == "dump-keychain" and sets_letter(args, "d"))):
            return "security " + operands[0]
        if name == "gcloud" and GCLOUD_PRINTS & set(operands):
            return "gcloud " + sorted(GCLOUD_PRINTS & set(operands))[0]
        # kubectl's global options (--context c) come before its command, their values among the operands.
        if name == "kubectl" and any(operands[i:i + 2] == ["config", "view"] for i in range(len(operands))) \
                and turned_on(args, "--raw", "--flatten"):
            return "kubectl config view"
    return None


HOOKS_PATH = "tools/git-hooks"
# Config keys whose value git runs as a program or command line; once set, later git commands run it out of
# this guard's sight. Keys are matched case folded, as git reads them.
PROGRAM_KEYS = {"core": r"fsmonitor|sshcommand|pager|editor|askpass|gitproxy|alternaterefscommand", "alias": r".+", "credential": r"(.+\.)?helper",
                "diff": r"external|.+\.(textconv|command|cmd)", "difftool": r".+\.(textconv|command|cmd)", "mergetool": r".+\.(textconv|command|cmd)",
                "filter": r".+\.(clean|smudge|process)", "merge": r".+\.driver", "gpg": r"(.+\.)?program", "sequence": r"editor", "pager": r".+",
                "include": r"path", "includeif": r".+\.path", "remote": r".+\.(uploadpack|receivepack)", "uploadpack": r"packobjectshook",
                "protocol": r"(.+\.)?allow"}
PROGRAM_KEY = re.compile("|".join(rf"{section}\.({key})" for section, key in PROGRAM_KEYS.items()))
# Values that run nothing of note: a pager or editor that only prints or exits.
SAFE_PROGRAM = {"", "cat", "true", "false", ":", "less"}
PROGRAM_REASON = "{} names a program git runs later, out of this guard's sight; the user sets it."
# Short options that take a value: in a cluster, the rest is that value, not more flags.
SHORT_VALUE = {"commit": set("mFcCt"), "push": {"o"}}
CONFIG_VERBS = {"list", "get", "set", "unset", "rename-section", "remove-section", "edit"}
HOOKS_REASON = "overriding core.hooksPath skips the pre-commit checks."
MODE_REASON = "aeion.mode is the user's switch between team and local flow; the user sets it."
KEY_REASON = "a git config key the shell still has to expand cannot be checked; write the key as it is (git config --get reads any key)."
# The variables that name a key, set as they are, added to (+=), or named alone by read, for or export.
INJECTED_KEY = re.compile(r"(GIT_CONFIG_KEY_[\w${}`]*|GIT_CONFIG_PARAMETERS)(?:(\+?=)(.*))?", re.S)
# Sections named after a branch or an address, so often held in a variable. This guard refuses no key of theirs.
OPEN_SECTION = re.compile(r"(branch|http|url)\.", re.I)
# What gives a terminal to the text it is handed.
TERMINALS = {"tmux", "screen", "expect"}


def text_run(words):
    """The text a command, as program() gives it, runs as a command line of its own, or None."""
    if words and words[0] == "<script>":
        return words[1]
    return " ".join(words[1:]) if words and base_name(words[0]) in TERMINALS else None


def fed_words(given):
    """Whether xargs or parallel runs a command, with words this guard does not see."""
    return not {"xargs", "parallel"}.isdisjoint(map(base_name, given))


def hides_key(key):
    """Whether the shell may still make a refused key of this word."""
    return bool(EXPANDED.search(key)) and not OPEN_SECTION.match(key)


# A line may hand the same text to a shell thousands of times: each check reads it once.
@functools.lru_cache(maxsize=None)
def git_bypass(command):
    """The reason a git command skips the hooks or force-pushes, or None.

    Covers short clusters, +refspecs, --mirror, git's unique-prefix long options, an editor on the config and a
    core.hooksPath override (-c, --config-env, GIT_CONFIG_* variables, or git config setting
    anything but the repository's hooks), and setting aeion.mode. Reading either stays allowed."""
    for given in simple_commands(command):
        words = program(given)
        text = text_run(words)
        reason = injected_config(given, words) or (git_bypass(text) if text is not None else None)
        # Without an option, a + or `config` no git command is refused: a long line of them costs nothing.
        if not reason and text is None and any(word[:1] in ("-", "+") or word == "config" for word in words):
            # What xargs or parallel feeds stands at the end, and may be anything.
            words = words + ["{}"] if fed_words(given) else words
            reason = next(filter(None, map(git_refusal, calls(words, lambda word: base_name(word) == "git"))), None)
        if reason:
            return reason
    return None


def injected_config(given, words):
    """The reason a GIT_CONFIG_* variable of a command, which every later git run reads, is refused, or None. `words` are those
    of the program it runs."""
    for word in given:
        if not word.startswith("GIT_CONFIG_") or not re.match(r"GIT_CONFIG_\w*=", word):
            continue
        if "core.hookspath" in word.lower():
            return HOOKS_REASON
        keys = [k for k in re.split(r"[\s'\"=]+", word.lower()) if PROGRAM_KEY.fullmatch(k)]
        if keys:
            return PROGRAM_REASON.format(keys[0])
    # To these the name is text, or a variable to remove; what stands before them still counts.
    if words and base_name(words[0]) in TEXT_PROGRAMS | {"git", "unset"} and words[:2] != ["printf", "-v"]:
        given = given[:len(given) - len(words)]
    for before, word in zip(["", *given], given):
        found = INJECTED_KEY.fullmatch(word) if word.startswith("GIT_CONFIG_") else None
        # env -u removes the variable it names.
        if not found or found[2] is None and before in ("-u", "--unset"):
            continue
        if found[2] != "=" or EXPANDED.search(found[1]) or hides_key(found[3]):
            return KEY_REASON
    return None


def git_refusal(words):
    """The reason one git call, from its `git` on, is refused, or None. A word that vanishes moves the next ones: both readings count."""
    kept = [word for word in words if not may_vanish(word)]
    return refused_as_read(words) or (refused_as_read(kept) if len(kept) < len(words) else None)


def refused_as_read(words):
    rest = list(words[1:])
    while rest and rest[0].startswith("-"):
        flag = rest.pop(0)
        value = rest.pop(0) if flag in GIT_VALUE_FLAGS and rest else flag.partition("=")[2]
        if flag.split("=", 1)[0] not in ("-c", "--config-env"):
            continue
        if "core.hookspath" in value.lower():
            return HOOKS_REASON
        key, _, setting = value.partition("=")
        if hides_key(key):
            return KEY_REASON
        # --config-env takes its value from a variable this guard cannot see.
        if PROGRAM_KEY.fullmatch(key.lower()) and (flag.startswith("--config-env") or setting not in SAFE_PROGRAM):
            return PROGRAM_REASON.format(key)
    sub, args = (rest[0], rest[1:]) if rest else (None, [])
    if sub == "config" and (reason := config_refusal(args)):
        return reason
    value_next = False
    for arg in args:
        if value_next:
            value_next = False
            continue
        if arg == "--":
            break
        name = arg.split("=", 1)[0]
        # git accepts any unambiguous prefix of a long option.
        if len(name) >= len("--no-veri") and "--no-verify".startswith(name):
            return "--no-verify skips the pre-commit checks."
        if sub == "push" and (len(name) >= len("--force") and "--force-with-lease".startswith(name)
                              or len(name) >= len("--mi") and "--mirror".startswith(name)):
            return "force-pushing rewrites shared history."
        if sub == "push" and arg.startswith("+") and len(arg) > 1:
            return "force-pushing rewrites shared history."
        if sub not in SHORT_VALUE or not re.fullmatch(r"-[a-zA-Z]+", arg):
            continue
        for index, flag in enumerate(arg[1:], start=1):
            if flag in SHORT_VALUE[sub]:
                # A value flag ending the cluster takes the next word as its value.
                value_next = index == len(arg) - 1
                break
            if sub == "commit" and flag == "n":
                return "-n (--no-verify) skips the pre-commit checks."
            if sub == "push" and flag == "f":
                return "force-pushing rewrites shared history."
    return None


def config_words(args):
    """(verb or None, options, operands) of a `git config`, in git's own order: options stand before the first other word, and
    once more after a verb. All the rest are operands, even with a dash. The value of an option is in none of the three."""
    # A first -- is dropped, and the options after it still count.
    verb, options, left = None, [], list(args[1:] if args[:1] == ["--"] else args)
    while left:
        word = left.pop(0)
        if word == "--":
            if verb or CONFIG_VERBS.isdisjoint(left[:1]):
                break
        elif not verb and word in CONFIG_VERBS:
            verb = word
        elif word == "-" or not word.startswith("-"):
            left.insert(0, word)
            break
        else:
            options.append(word)
            # git accepts any unambiguous prefix of a long option; it fails on an ambiguous one. More may follow a last {} of xargs.
            if left and left != ["{}"] and (takes_next(word, "git config") or any(flag.startswith(word) for flag in VALUE_FLAGS["git config"])):
                left.pop(0)
    return verb, options, left


def config_refusal(args):
    """The reason a `git config` with these arguments is refused, or None."""
    verb, options, named = config_words(args)
    # An option whose name the shell still has to make may be any: one that writes, or one that takes the next word.
    hidden = any(EXPANDED.search(a.partition("=")[0]) for a in options)
    asks = verb in ("get", "list") or sets_letter(options, "l", "ft") or any(a.startswith(("--get", "--list")) for a in options)
    if verb == "edit" or sets_letter(options, "e", "ft") or any(len(a) > 2 and "--edit".startswith(a) for a in options) \
            or hidden and not named and not asks:
        return "git config --edit opens every key at once, out of this guard's sight; set one key by its name."
    reads = asks and not hidden
    unsets = verb == "unset" or any(a.startswith("--unset") for a in options)
    # git accepts any unambiguous prefix of --rename-section and --remove-section.
    moves = hidden or verb in ("rename-section", "remove-section") or any(
        len(a) > len("--re") and ("--rename-section".startswith(a) or "--remove-section".startswith(a)) for a in options)
    if not reads and any(hides_key(f"{a}.") for a in (named if moves else named[:1])):
        return KEY_REASON
    # Renaming another section to aeion (or removing it) switches the mode without naming the key.
    if moves and any(a.lower() == "aeion" for a in named):
        return MODE_REASON
    if moves and any(a.lower() == "core" for a in named):
        return HOOKS_REASON
    # A section that takes the name of one of these brings its own values there. Two of the same kind (branch.a, remote.a) keep theirs.
    if moves and len(named) > 1:
        old, new = (a.lower().partition(".") for a in named[-2:])
        if new[0] in PROGRAM_KEYS and not (old[0] == new[0] and old[2] and new[2]):
            return PROGRAM_REASON.format(named[-1])
    # The shell may drop a variable after an option: the option then takes the next word, and what looks like a read or an unset may write.
    unsure = any(a[:1] == "-" and may_vanish(b) for a, b in zip(args, args[1:]))
    if reads and not unsure:
        return None
    keys = [i for i, a in enumerate(named) if a.lower() == "core.hookspath"]
    if keys:
        values = named[keys[0] + 1:]
        if hidden or unsets or values and values[0] != HOOKS_PATH:
            return HOOKS_REASON
    # The mode turns the sign-off, the closure checkpoint and the push gate on or off, so only the user switches it.
    modes = [i for i, a in enumerate(named) if a.lower() == "aeion.mode"]
    if modes and (hidden or unsets or named[modes[0] + 1:]):
        return MODE_REASON
    programs = [i for i, a in enumerate(named) if PROGRAM_KEY.fullmatch(a.lower())]
    if programs and (hidden or unsure or not unsets):
        values = named[programs[0] + 1:]
        if values and values[0] not in SAFE_PROGRAM:
            return PROGRAM_REASON.format(named[programs[0]])
    return None


GIT_CONFIG_FILE = re.compile(r"(^|[^\w.-])\.git/(config|config\.worktree|worktrees/[^/\s]+/config\.worktree)(?![\w.-])")
CONFIG_READERS = {"cat", "head", "tail", "grep", "rg", "less", "wc", "git", "ls", "stat", "diff", "echo", "printf"}
# These write into the directory they end with (cp f .git/); cd and pushd move the shell into it.
INTO_DIRECTORY = {"cp", "mv", "install", "ln", "rsync"}
TARGET_OPTIONS = {**{n: ("-t", "--target-directory") for n in ("cp", "mv", "install", "ln")},
                  "tar": ("-C", "--directory"), "unzip": ("-d",)}


@functools.lru_cache(maxsize=None)
def as_shell_sees(word, quoted=False):
    """The word as the shell expands it: glob characters inert where quotes held them, quotes and
    escapes dropped, parameter defaults as their word."""
    word = word.translate(QUOTED_GLOB) if quoted else word
    word = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group(0).translate(QUOTED_GLOB), word)
    return with_defaults(re.sub(r"\\(.)", r"\1", re.sub(r"['\"]", "", word)))


def path_forms(word):
    """Each path a shell word may name: braces and groups expanded, normalized and case folded
    (APFS and NTFS ignore case). The word itself too: in open('.git/config') the parentheses are code."""
    for variant in [word] + [b for g in group_variants(word) for b in brace_variants(g)]:
        yield from {variant.lower(), posixpath.normpath(variant).lower()}


def globs_to(name, part):
    # The shell's glob part never crosses a / and meets a leading dot only with a literal one.
    return any(char in part for char in "*?[") and part[:1] == name[:1] == "." and fnmatch.fnmatchcase(name, shell_pattern(part))


def names_git_config(word):
    for form in path_forms(word):
        parts = PurePosixPath(form).parts
        if GIT_CONFIG_FILE.search(form) or len(parts) >= 2 and (globs_to(".git", parts[-2]) or parts[-2] == ".git") and (
                parts[-1] == "config" or any(char in parts[-1] for char in "*?[") and fnmatch.fnmatchcase("config", shell_pattern(parts[-1]))):
            return True
    return False


def names_git_directory(word, anywhere=False):
    """Whether the path ends in .git, or with anywhere passes through it (cd .git/hooks)."""
    for form in path_forms(word):
        parts = PurePosixPath(form).parts if anywhere else [PurePosixPath(form).name]
        if any(part == ".git" or globs_to(".git", part) for part in parts):
            return True
    return False


GIT_CONFIG_REASON = "writing .git/config directly skips the git config checks; use git config."
SETTINGS_REASON = ("the doc gate, profile, accounts and framework address are the owner's settings in .aeion/settings.json; "
                   "the owner runs tools/aeion-settings.")
# The settings tool's subcommands and flags that write; showing settings or skills stays allowed.
SETTINGS_WRITES = {"doc-gate", "framework", "profile", "--profile", "accounts"}
SETTINGS_READS = {"skills", "sign-off"}


@functools.lru_cache(maxsize=None)
def names_settings_tool(word):
    """Whether a word names the settings tool, or may once the shell expanded its globs and braces; a bare * names nothing."""
    if not EXPANDED.search(word):
        return base_name(word).lower() == "aeion-settings"
    names = (PurePosixPath(form).name for form in path_forms(with_defaults(word)))
    return any(name.strip("*?") and fnmatch.fnmatchcase("aeion-settings", shell_pattern(name)) for name in names)


def names_option(word, option):
    """Whether a word is this long option of the settings tool, whole or shortened, with or without =value."""
    name = word.split("=", 1)[0]
    return len(name) > 2 and option.startswith(name)


def changes_settings(args, fed):
    """Whether the settings tool, given these words, may change a setting. Its first word says so: one the shell still has to
    expand may be any word, and so may what xargs or parallel feeds it. A shortened --root is skipped like the whole one."""
    args = list(args)
    while args and (args[0] == "--" or names_option(args[0], "--root")):
        taken = 1 if args[0] == "--" or "=" in args[0] else 2
        # What the shell makes of this value may be no word, or several: then the next words are not the ones read here.
        if EXPANDED.search(" ".join(args[:taken])):
            return True
        args = args[taken:]
    if not args or args[0] in SETTINGS_READS:
        return fed and not args
    if fed and not args[0].startswith("-") or may_vanish(args[0]) or re.search(r"[$`]|\{\}", args[0]):
        return True
    names = [form.split("=", 1)[0] for form in path_forms(args[0])]
    return any(names_option(name, "--profile") or fnmatch.fnmatchcase(write, shell_pattern(name))
               for name in names for write in SETTINGS_WRITES)


SETTINGS_FILE = re.compile(r"(^|[^\w.-])\.aeion/settings\.json(?![\w.-])")


def names_settings(word):
    """Whether a word names the settings file: as a path, inside code (open('.aeion/settings.json')) or as a glob."""
    for form in path_forms(word):
        parts = PurePosixPath(form).parts
        if SETTINGS_FILE.search(form) or len(parts) >= 2 and (parts[-2] == ".aeion" or globs_to(".aeion", parts[-2])) and (
                parts[-1] == "settings.json" or any(char in parts[-1] for char in "*?[")
                and fnmatch.fnmatchcase("settings.json", shell_pattern(parts[-1]))):
            return True
    return False


def names_settings_directory(word, anywhere=False):
    """Moving into .aeion/ or copying a file named settings.json there is not singled out: nothing
    but the settings file there is the owner's, and a copy into .aeion/ under another name is inert."""
    return False


def config_write(command):
    """The reason a command writes the repository's git config file directly, or None: an editor
    or redirection there sets aeion.mode or core.hooksPath without git config's checks."""
    return protected_write(command, names_git_config, names_git_directory, GIT_CONFIG_REASON)


def settings_write(command):
    """The reason a command writes the owner's settings, or None: the doc gate the agent must pass
    and the framework address it reads are the owner's to change, like aeion.mode."""
    if runs_settings_change(command):
        return SETTINGS_REASON
    return protected_write(command, names_settings, names_settings_directory, SETTINGS_REASON)


@functools.lru_cache(maxsize=None)
def runs_settings_change(command, fed=False):
    """Whether a command runs the settings tool to change one; `fed` when xargs or parallel runs the command."""
    for given in simple_commands(command):
        words = program(given)
        text = text_run(words)
        if text is not None:
            if runs_settings_change(text, fed or fed_words(given)):
                return True
        # To git the name of the tool is a file.
        elif words and base_name(words[0]) != "git" and any(
                changes_settings(call[1:], fed or fed_words(given)) for call in calls(words, names_settings_tool)):
            return True
    return False


@functools.lru_cache(maxsize=None)
def protected_write(command, names, directory, reason):
    """The reason a command writes a file the names test matches, or None."""
    # >, >>, >|, zsh >! and >& all write their target. A quoted span with spaces is prose (a commit
    # message) and a heredoc fed to a program is text; sh -c scripts are judged below on their own.
    shell_text = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: " " if re.search(r"\s", m.group(0)) else m.group(0),
                        without_inert_heredocs(command))
    # The text shows a redirection with what stands around it, the commands those that stand in quotes.
    targets = re.findall(r">[|!]?&?\s*([^\s;&|<>]+)", shell_text) + [
        word for part in fed_commands(command) for operator, word in part.files if ">" in operator]
    if any(names(as_shell_sees(t)) for t in targets):
        return reason
    quoted = {a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", command)}
    for words in simple_commands(command):
        words = program(words)
        if words and words[0] == "<script>":
            if protected_write(words[1], names, directory, reason):
                return reason
            continue
        if not words:
            continue
        name = base_name(words[0])
        # These write no file; git may, with --output.
        if name in CONFIG_READERS - {"git"}:
            continue
        # A word with spaces is prose (a title, a message) unless an interpreter runs it as code.
        code = re.match(r"(python|perl|ruby|node|php)", name)
        args = [as_shell_sees(w, w in quoted) for w in words[1:] if code or not re.search(r"\s", w)]
        if name not in CONFIG_READERS and any(names(w) for w in args):
            return reason
        # git log --output writes any text it formats.
        outputs = [i for i, w in enumerate(words) if w.startswith("--output")]
        if name == "git" and any(names(as_shell_sees(text, text in quoted)) for text in (" ".join(words[i:i + 2]) for i in outputs)):
            return reason
        if name in {"cd", "pushd"} and any(directory(w, anywhere=True) for w in args):
            return reason
        targets = args[-1:] if name in INTO_DIRECTORY else []
        # A directory option names the destination too: cp -t .git, tar -C.git, unzip -d .git.
        options = TARGET_OPTIONS.get(name, ())
        targets += [args[i + 1] for i, w in enumerate(args[:-1]) if w in options]
        targets += [w.split("=", 1)[1] for w in args if w.split("=", 1)[0] in options and "=" in w]
        targets += [w[2:] for w in args if len(w) > 2 and w[:2] in options]
        if any(directory(w) for w in targets):
            return reason
    return None


def refuses(check, command):
    """Runs one check; a command nested so deep or so large that the check cannot finish is refused."""
    try:
        return check(command)
    except (RecursionError, ValueError):
        return True


# What the shell may expand in a word; without any of it, the target of a cd is the word itself.
EXPANDED = re.compile(r"[$`*?\[{]")
LIMIT = re.compile(r"-(?:([nc]) ?)?([0-9]{1,6})")


def limits(words):
    """Whether a command prints at most one intake of what feeds it: a head or a tail within the limits, or a wc."""
    if words and words[0] == "wc" and (len(words) == 1 or len(words) == 2 and words[1] in {"-l", "-c", "-w", "-m"}):
        return True
    if not words or words[0] not in {"head", "tail"}:
        return False
    if len(words) == 1:
        return True
    limit = LIMIT.fullmatch(" ".join(words[1:]))
    return bool(limit) and 0 < int(limit[2]) <= (MAX_INTAKE_BYTES if limit[1] == "c" else MAX_INTAKE_LINES)


def bounded(commands):
    """For each command, whether a limiter ends its pipeline and nothing it prints goes around it (`1>&2`)."""
    # None for a command that feeds no other.
    within = [None] * len(commands)
    for index in reversed(range(len(commands))):
        part = commands[index]
        if within[index] is None:
            limited = limits(part.words)
        else:
            # The split drops the 2 of `2>`, so `>` and `2>` are judged the same.
            limited = within[index] = within[index] and all(operator == "<" or word in ("/dev/null", "1")
                                                            for operator, word in part.files)
        if part.piped:
            # The commands of its own $( ) stand between it and the command that feeds it.
            within[min([index, *(one.start for one in part.inner)]) - 1] = limited
    return within


# Each relative path is sized in each folder, so a command that moves through many is refused, not cut off.
MAX_FOLDERS = 8


def wanders(command):
    """Whether a relative cd may start where it led before (a loop or a function runs it again), or lead elsewhere (CDPATH)."""
    words = [word for script in scripts_of(command) for word in words_of(script.text)]
    # `name ( )` is a function, `name= ( )` an empty array.
    function = any((opening, closing) == ("(", ")") and not name.endswith("=")
                   for name, opening, closing in zip(words, words[1:], words[2:]))
    return function or not {"do", "for", "select", "function"}.isdisjoint(words) or "CDPATH" in command or "CDPATH" in os.environ


def moved_to(words, folders):
    """The folders a cd or a pushd surely moves to from these: the one literal, readable folder it names, as the shell reads
    its path (`link/..` is dropped first) and as the system does; none when that is not sure."""
    target = words[1] if len(words) == 2 else ""
    if not target or target[0] in "-+~" or EXPANDED.search(target):
        return []
    moved = []
    for path in dict.fromkeys(os.path.join(folder, target) for folder in folders):
        if os.path.isdir(path) and os.access(path, os.R_OK | os.X_OK):
            plain = os.path.normpath(path)
            moved.append(Path(plain))
            # Kept only when it is another folder: each one counts towards MAX_FOLDERS.
            if os.path.realpath(plain) != os.path.realpath(path):
                moved.append(Path(path))
    return moved


def intake_dump(command, folders, known=True):
    """Why the command dumps a file it cannot size, or "" when it does not; the reason names the cause,
    so a refusal for a variable path or a cd does not read like a missing limiter. `folders` are those the shell
    may be in, as a cd may fail or run in a subshell; `known` is false once a cd may lead somewhere else."""
    commands, folders = list(fed_commands(command)), list(folders)
    within, lost = bounded(commands), wanders(command)
    # The redirection of a group stands after it (`{ x | cat; } < f`), so it counts for every command before it.
    last_input = max((i for i, part in enumerate(commands) if part.reads), default=-1)
    for index, part in enumerate(commands):
        given, piped = part.words, part.piped
        words = program(given)
        if not words:
            continue
        name = base_name(words[0])
        if name in ("cd", "pushd") and known:
            moved = [] if lost and not words[-1].startswith("/") else moved_to(words, folders)
            folders += [folder for folder in dict.fromkeys(moved) if folder not in folders]
            known = moved != [] and len(folders) <= MAX_FOLDERS
        pipes = [names_pipe(w, part.inner) for w in words[1:] if not w.startswith("-")]
        # A limiter after it does not say how much a <( ) gives.
        if within[index] and not any((*pipes, *(names_pipe(w, part.inner) for _, w in part.files))):
            continue
        if name == "<script>":
            reason = intake_dump(without_marks(words[1]), folders, known)
            if reason:
                return reason
            continue
        if name == "find" and {"-exec", "-execdir"} & set(words) and {"cat", "less", "more"} & {base_name(w) for w in words}:
            return "find -exec cat dumps every file it finds"
        if name not in {"cat", "less", "more"}:
            continue
        paths = [with_sources(w, part.inner) for w in words[1:] if not w.startswith("-")]
        paths = [path for path, pipe in zip(paths, pipes) if not pipe]
        # An absolute path names the same file whatever the directory, so only a relative one needs the cwd; a cat
        # of its standard input (a heredoc written to a file) names no path, so a cd changes nothing for it.
        relative = any(not PurePosixPath(p).is_absolute() for p in paths)
        if relative and not known:
            return f"cannot size {name} after a cd (the path depends on the new directory); use head -n 80 <path>"
        if not paths or pipes[0]:
            # It prints what the command before the pipe prints, judged by itself. Not behind a wrapper: xargs reads names.
            if piped and index > last_input and words == given:
                continue
            # Small literal heredocs construct prompt/body text; unknown stdin is not sized.
            literal = HEREDOC.search(command) or any(operator == "<<" for one in commands for operator, _ in one.files)
            if literal and len(command.encode()) <= MAX_INTAKE_BYTES and len(command.splitlines()) <= MAX_INTAKE_LINES:
                continue
            return f"cannot size {name}'s standard input"
        for folder in folders if relative else folders[:1]:
            reason = oversized(paths, folder, len(folders) > 1)
            if reason:
                return reason
    return ""


def oversized(paths, folder, moved):
    """Why files read from this folder are too much to print, or ""; once the shell moved, the reason names the whole path."""
    total, lines = 0, 0
    for raw in paths:
        path = Path(raw)
        path = path if path.is_absolute() else folder / path
        shown = path if moved else raw
        if not path.exists():
            if any(char in raw for char in "$`*?["):
                return f'cannot size "{raw}" (a variable or glob path); use head -n 80 or a literal path'
            continue
        if not path.is_file():
            return f'"{shown}" is not a regular file'
        if total + path.stat().st_size > MAX_INTAKE_BYTES:
            return f'"{shown}" is over {MAX_INTAKE_BYTES} bytes'
        with path.open("rb") as stream:
            data = stream.read(MAX_INTAKE_BYTES - total + 1)
        total += len(data)
        if total > MAX_INTAKE_BYTES:
            return f'"{shown}" is over {MAX_INTAKE_BYTES} bytes'
        lines += data.count(b"\n") + bool(data and not data.endswith(b"\n"))
        if lines > MAX_INTAKE_LINES:
            return f'"{shown}" is over {MAX_INTAKE_LINES} lines'
    return ""


# Answers before the three seconds of .claude/settings.json are over, so that a refusal says why.
signal.signal(signal.SIGALRM, lambda *_: deny("the command could not be checked in time; split it, or put its text in a file."))
signal.setitimer(signal.ITIMER_REAL, 2)
# Off before Python shuts down: there the alarm would kill the guard, and its exit code with it.
atexit.register(signal.setitimer, signal.ITIMER_REAL, 0)
try:
    event = json.load(sys.stdin)
    command = event["tool_input"].get("command", "")
    if not isinstance(command, str):
        raise TypeError("command is not a string")
except Exception:
    deny("the hook input could not be read; refusing rather than guessing.")
if len(command) > MAX_COMMAND:
    deny(f"a command over {MAX_COMMAND:,} characters cannot be checked in time; put its text in a file with the Write tool.")
NESTED = "the command is nested too deeply to verify."
tokens = [t for t in re.split(TOKEN_SPLIT, command) if t]
workdir = event["tool_input"].get("workdir", event["tool_input"].get("cwd", event.get("cwd", ".")))
workdir = workdir if isinstance(workdir, str) else "."
try:
    refused, asked, handed = verdict(command, workdir)
    bases = directories(command, workdir)
# Whatever went wrong, the command was not checked. The reason gives the kind of failure, never the text of an error that is
# not the guard's own: it may quote the command.
except Limit as limit:
    deny(f"{limit}; split it into shorter commands.")
except RecursionError:
    deny(NESTED)
except OSError as error:
    deny(f"a file or a folder it names could not be read ({type(error).__name__}).")
except Exception as error:
    deny(f"the guard failed on it ({type(error).__name__}): a fault of the guard, not of the command. The same line gets the same "
         "answer, so write it another way, and report the fault.")

# Loops read text they did not write; loop_rules.py bounds what that text could make them run.
loop_dir = Path(workdir)
if os.environ.get("AEION_LOOP_READ_ONLY") == "1":
    reason = read_only_refusal(command, loop_dir, os.environ.get("AEION_PROD_READ_COMMAND"))
    if reason:
        deny(reason)
if os.environ.get("AEION_LOOP"):
    reason = refuses(lambda text: loop_refusal(loop_commands(text), os.environ["AEION_LOOP"], loop_dir), command)
    if reason:
        deny(reason if isinstance(reason, str) else "the loop command is nested too deeply to verify.")

# Secret files: what the command does to one decides (command_effects.py). A question waits for every refusal below.
if refused:
    deny(refused)

# Environment dumps hold keys; history and checks are not bypassed; the settings are the owner's. Each check, with the
# reason when it gives none of its own.
ENVIRONMENT = ("it prints an environment, which holds keys (to search for such a word, put it in a pattern file "
               "for grep -f; for code or prose that mentions it, write the file with the Write or Edit tool, not a "
               "shell heredoc).")
CREDENTIAL = ("{} prints a stored credential, and secrets are never read or printed; gh, git, docker, gcloud and kubectl "
              "use their stored login themselves.")
CHECKS = ((env_dump, ENVIRONMENT),
          (lambda text: (found := credential_print(text)) and CREDENTIAL.format(found), CREDENTIAL.format("the command")),
          (docker_inspect_dump, "docker inspect without a narrow --format shows the container's environment."),
          (compose_config, "docker compose config prints the configuration with the secrets filled in."),
          (git_bypass, NESTED), (config_write, NESTED), (settings_write, NESTED))
if "printenv" in tokens:
    deny(ENVIRONMENT)
# The flag counts inside the push's own command: a later rm -f is not a force push.
for part in re.split(r"(?<!>)[;&|]|(?<!\\)\n", command):
    push = re.search(r"\bgit\s+push\b", part)
    if push and re.search(r"\s(-f|--force|--force-with-lease)(\s|=|$)", part[push.end():]):
        deny("force-pushing rewrites shared history.")
if re.search(r"\bgit\b", command) and "--no-verify" in tokens:
    deny("--no-verify skips the pre-commit checks.")
# The line as it is written, then each of its commands that a value it gives changes.
for text in (command, *handed):
    for check, otherwise in CHECKS:
        found = refuses(check, text)
        if found:
            deny(found if isinstance(found, str) else otherwise)
try:
    reason = intake_dump(command, [Path(workdir)])
    if reason:
        # A limiter elsewhere in the line does not bound this file, so say which file failed and why.
        deny(f"bounded intake: {reason}. A limiter counts only for its own pipeline, when no output goes around it (1>&2); "
             + INTAKE_REASON.removeprefix("bounded intake: "))
except (OSError, TypeError, RecursionError):
    deny("the dump size could not be verified; " + INTAKE_REASON)

if asked:
    ask(asked if asked.startswith("The command") else f"The command: {asked} (knowledge/policies/security.md).")
# Code somebody else wrote: a person agrees first, unless repo-check read these files.
try:
    foreign = foreign_refusal(without_written_text(command), loop_commands(command, docker=True), bases,
                              Path(__file__).resolve().parents[2])
except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
    foreign = "it could not be checked whether it runs another project's code"
if foreign:
    ask(f"Untrusted code: {foreign} (knowledge/policies/untrusted-repositories.md).")
sys.exit(0)
