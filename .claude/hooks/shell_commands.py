# Spec: knowledge/policies/security.md
"""The one reader of shell commands: the simple commands of a line, the program each runs, and how they are linked.

guard-bash.py and command_effects.py judge what this module reads. A seatbelt, not a shell: what it cannot read is
split roughly, never dropped."""
import functools
import os
import re
import shlex
from pathlib import PurePosixPath
from typing import NamedTuple

# A line that moves through more folders than this is refused: each word is looked up in each of them.
MAX_FOLDERS = 50


@functools.lru_cache(maxsize=None)
def base_name(word):
    return PurePosixPath(word).name or word


GROUP = re.compile(r"([@+?*!]?)\(([^()]*)\)")
# A parameter default (${X:-word}, :=, :+, :?) expands to its word when X is unset.
DEFAULT = re.compile(r"\$\{\w+:?[-=+?]([^{}]*)\}")


def group_variants(word):
    """The words a group makes of word: each alternative of (a|b) or @(a|b), innermost first; a group
    that may match anything else (?(a), *(a), !(a), a zsh qualifier *(D)) widens to a wildcard, and
    so does every group when there are too many alternatives to list (a long regex)."""
    variants = [word]
    while any(GROUP.search(v) for v in variants):
        expanded = []
        for variant in variants:
            match = GROUP.search(variant)
            if not match:
                expanded.append(variant)
                continue
            op, inner = match.groups()
            options = ["*"] if op and op in "?*!" else inner.split("|")
            expanded += [variant[:match.start()] + option + variant[match.end():] for option in options]
        if len(expanded) > 256:
            while GROUP.search(word):
                word = GROUP.sub("*", word)
            return [word]
        variants = expanded
    return variants


def with_defaults(text):
    """Each parameter default as its word, innermost first: ${X:-${Y:-a}}b is ab."""
    text = re.sub(r"\$\{(\w+)\}", r"$\1", text)
    while DEFAULT.search(text):
        text = DEFAULT.sub(r"\1", text)
    return text


SHELL_SPLIT = r"[\s=;&|<>()`]+"


def shell_words(text):
    """The words the shell globs: quotes and escapes dropped (they join a word: .e\\nv), defaults as
    their word (innermost first), and each word with a group (zsh (i|x)d_rsa, extglob @(i)d_rsa)
    kept whole besides its parenthesis-split parts."""
    text = with_defaults(re.sub(r"\\(.)", r"\1", re.sub(r"['\"]", "", text)))
    # Split on whitespace first: one pattern scan per long word would be quadratic.
    grouped = [w for w in re.split(r"[\s;&<>`]+", text) if "(" in w]
    return [t for t in re.split(SHELL_SPLIT, text) if t] + grouped


INTERPRETER = re.compile(r"\b(python3?|node|deno|bun|tsx|ts-node|npx|ruby|perl)\b")
SEPARATOR_CHARS, REDIRECT_CHARS = set(";&|()\n"), set("<>&")
WRAPPERS = {"sudo", "doas", "time", "nohup", "nice", "xargs", "command", "builtin", "exec", "watch",
            "timeout", "stdbuf", "setsid", "chroot", "busybox", "ionice", "parallel"}
DOCKER_VALUE_FLAGS = {"-u", "--user", "-e", "--env", "-w", "--workdir", "--env-file", "--detach-keys",
                      "-v", "--volume", "--network", "--entrypoint", "-p", "--publish", "--name", "-l",
                      "--label", "--mount", "--platform", "--pull", "--cpus", "-m", "--memory", "--index"}
VALUE_FLAGS = {"sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U"},
               "docker": DOCKER_VALUE_FLAGS,
               "ssh": {"-i", "-p", "-o", "-l", "-F", "-J", "-L", "-R", "-D", "-E", "-b", "-c", "-m", "-O",
                       "-Q", "-S", "-W", "-w", "-B"},
               "ps": {"-o", "-p", "-u", "-U", "-G", "-g", "-t", "-O", "-q"},
               "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
               "parallel": {"-j", "--jobs", "-n", "-N", "-L", "-a", "-I", "--colsep", "--delay", "--timeout", "--joblog", "--results"},
               "xargs": {"-n", "-I", "-i", "-L", "-l", "-P", "-s", "-d", "-E", "-a", "--max-args",
                         "--replace", "--max-lines", "--max-procs", "--delimiter", "--arg-file"},
               "timeout": {"-s", "--signal", "-k", "--kill-after"}, "nice": {"-n"}, "ionice": {"-c", "-n", "-p"}}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "{", "}", "!", "time"}
DOCKER_GLOBAL_VALUE_FLAGS = {"-f", "--file", "-p", "--project-name", "--project-directory", "--context",
                             "-c", "-H", "--host", "--env-file", "--profile", "--log-level", "--config",
                             "--ansi", "--progress", "--parallel"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
SHELL_CONSUMER = re.compile(r"\b(sh|bash|zsh|dash|ksh|ssh|exec)\b")


def without_inert_heredocs(command):
    """Drops heredoc bodies fed to anything but a shell: a script's text is not a command line."""
    out, end, keep = [], None, True
    for line in command.split("\n"):
        if end is not None:
            if keep:
                out.append(line)
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = HEREDOC.search(line)
        if m:
            before, after = line[:m.start()], line[m.end():]
            consumer = before + (after if after.lstrip().startswith("|") else "")
            end = m.group(2)
            keep = bool(SHELL_CONSUMER.search(consumer)) and not INTERPRETER.search(consumer)
    return "\n".join(out)


# In code, `entry.key)` reads a property, not a file: a name directly followed by ) ] } ; or , and not
# preceded by a path character is masked, and only in a quoted heredoc that is code or text: read by an
# interpreter (which can open any file anyway) or git (a message), or written to a file by cat or tee.
# A bare "server.key" may still be a path; a heredoc fed to a shell, xargs or a read loop names files,
# so it is never masked.
ACCESSOR = re.compile(r"(?<![\w$./-])([A-Za-z_$][\w$]*)\.(key|pem|p12|pfx)(?=[)\]};,])")
CODE_READERS = {"python3", "python", "node", "deno", "bun", "tsx", "ts-node", "ruby", "perl", "git"}


def text_heredoc(before, after):
    """Whether a heredoc's body is code or text: its own simple command is an interpreter or git, or
    cat or tee writing to a file."""
    command = re.split(r"[;&|(]", before)[-1] + re.split(r"[;&|]", after)[0]
    words = command.split()
    if not words:
        return False
    name = base_name(words[0])
    return name in CODE_READERS or name in {"cat", "tee"} and ">" in command


def without_written_text(command):
    """Drops the body of a quoted heredoc that cat or tee writes to a file: prose naming a secret file
    is text the shell never opens. The command line itself is kept, so `cat .env > f <<'EOF'` is seen."""
    out, end = [], None
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
                out.append(line)
            continue
        out.append(line)
        m = HEREDOC.search(line)
        if m and m.group(1):
            before, after = line[:m.start()], line[m.end():]
            name = base_name((re.split(r"[;&|(]", before)[-1].split() or [""])[0])
            if name in {"cat", "tee"} and text_heredoc(before, after):
                end = m.group(2)
    return "\n".join(out)


def without_code_accessors(command):
    out, end, masked = [], None, False
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            elif masked:
                line = ACCESSOR.sub(r"\1_\2", line)
            out.append(line)
            continue
        out.append(line)
        m = HEREDOC.search(line)
        if m:
            # An unquoted delimiter lets the shell run $(…) in the body, so only a quoted one is plain text.
            end, masked = m.group(2), bool(m.group(1)) and text_heredoc(line[:m.start()], line[m.end():])
    return "\n".join(out)


def tokens_of(text):
    return list(split_once(text)[0])


# The checks split the same command some thirty times; on a long one that alone passed the hook's three seconds.
@functools.lru_cache(maxsize=None)
def split_once(text):
    """The tokens, and whether they are the shell's words: a quote or an escape left open gives a rough split."""
    whole = True
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
        lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
        tokens = list(lexer)
    except ValueError:
        whole, tokens = False, re.findall(r"[;&|()<>\n]+|[^\s;&|()<>]+", text)
    # A parenthesis glued to other punctuation (";)", "))", ");") stands on its own.
    out = []
    for t in tokens:
        if len(t) > 1 and set(t) <= set(";&|()<>\n") and set(t) & set("()"):
            out += [p for p in re.split(r"([()])", t) if p]
        else:
            # >| is > with noclobber set aside, not a pipe.
            out.append(">" if t == ">|" else t)
    return tuple(out), whole


class Command(NamedTuple):
    """One simple command of a line, and what links it to the others."""
    words: list
    piped: bool = False    # a pipe feeds it
    reads: bool = False    # it redirects its input
    before: str = ""       # the separator before it: "&&", "|", "(", ")"
    files: list = ()       # each redirection, as (operator, word)
    inner: list = ()       # for each $( ) in its words, where its commands start and end in the line
    nested: bool = False   # it stands in a $( )


def opened(**links):
    return Command([], files=[], inner=[], **links)


def simple_commands(command):
    return (part.words for part in fed_commands(command))


# find's own \( \) and \; are its words, not the shell's: they pass the split as private characters.
FIND_WORD = re.compile(r"(?<=\s)\\([();])(?=\s|$)")
FIND_MARK = {chr(0xE080 + ord(char)): char for char in "();"}


@functools.lru_cache(maxsize=None)
def fed_commands(command):
    """Each simple command of a line; those of a $( ) stand before the command that uses their value."""
    text = FIND_WORD.sub(lambda found: chr(0xE080 + ord(found[1])), command.replace("\\\n", " "))
    found, now, operator, outer = [], opened(), "", []
    numbered = re.search(r"\d[<>]", text)
    for w in tokens_of(without_inert_heredocs(text)):
        if w in FIND_MARK:
            now.words.append(FIND_MARK[w])
            continue
        chars = set(w)
        # $( ... ) is a command of its own; its value stands in the outer command.
        if w == "(" and now.words and now.words[-1].endswith("$") and not operator:
            now.words[-1] += "(...)"
            outer.append((now, len(found)))
            now = opened(nested=True)
            continue
        if outer and w[:1] == ")" and chars <= SEPARATOR_CHARS | REDIRECT_CHARS:
            while w[:1] == ")" and outer:
                found.append(now)
                now, start = outer.pop()
                now.inner.append((start, len(found)))
                w = w[1:]
            if not w:
                continue
            chars = set(w)
        # <( ... ) holds commands, not a file name.
        if operator and w != "(":
            now.files.append((operator, w))
            operator = ""
        elif w and chars <= SEPARATOR_CHARS | REDIRECT_CHARS and chars & SEPARATOR_CHARS - {"&"}:
            found.append(now._replace(reads=now.reads or "<" in w))
            now, operator = opened(piped=w.rstrip("\n") in ("|", "|&"), before=w, nested=now.nested), ""
        elif w and chars <= REDIRECT_CHARS and chars & {"<", ">"}:
            now, operator = now._replace(reads=now.reads or "<" in w), w
            # The 2 of 2> is no word; the 5 of `head -n 5 < x` is one.
            if numbered and now.words and now.words[-1].isdigit():
                now.words.pop()
        elif w and chars <= {"&"}:
            found.append(now)
            now = opened(before=w, nested=now.nested)
        else:
            now.words.append(w)
    return (*found, now, *(part for part, _ in reversed(outer)))


def skip_options(words, tool):
    takes_value = VALUE_FLAGS.get(tool, set())
    while words and words[0].startswith("-"):
        flag = words.pop(0)
        if flag == "--":
            break
        if flag in takes_value and words:
            words.pop(0)
    return words


def docker_subcommand(words):
    """(subcommand, the words after it) of a docker or docker compose command line, global options skipped."""
    rest = list(words[1:])
    while rest:
        if rest[0] in ("compose", "container"):
            rest.pop(0)
        elif rest[0] in DOCKER_GLOBAL_VALUE_FLAGS and len(rest) > 1:
            rest = rest[2:]
        elif rest[0].startswith("-"):
            rest.pop(0)
        else:
            return rest[0], rest[1:]
    return None, []


def shell_script(args):
    """The -c script of a shell's arguments (-c, -lc, -xc ...), or None."""
    for i, a in enumerate(args):
        if a.startswith("-") and not a.startswith("--") and "c" in a[1:]:
            rest = [x for x in args[i + 1:] if x != "--"]
            return rest[0] if rest else ""
    return None


def program(words, containers=True):
    """The program a simple command runs, after assignments and wrappers; a nested script is checked whole. Without
    containers, a docker run or exec is the program itself, not the command it gives its container."""
    return list(unwrapped(tuple(words), containers))


@functools.lru_cache(maxsize=None)
def unwrapped(words, containers):
    words = list(words)
    while words:
        w = base_name(words[0])
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) or words[0] in SHELL_KEYWORDS:
            words.pop(0)
        elif w == "command" and len(words) > 1 and words[1] in ("-v", "-V"):
            return []
        elif w in WRAPPERS:
            words = skip_options(words[1:], w)
            if w in ("timeout", "nice") and words and re.fullmatch(r"[\d.]+[smhd]?", words[0]):
                words.pop(0)
        elif w in ("docker", "docker-compose", "podman"):
            sub, rest = docker_subcommand(words)
            if not containers or sub not in ("exec", "run"):
                break
            words = skip_options(rest, "docker")[1:]
        elif w == "env":
            # env runs the program after its options and assignments; alone it prints the environment.
            rest = words[1:]
            while rest and (rest[0].startswith("-") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0])):
                flag = rest.pop(0)
                # -S splits its string into env's own arguments (env -S 'FOO=1' still prints them all).
                if (flag == "--split-string" or re.fullmatch(r"-[a-zA-Z]*S", flag)) and rest:
                    return ["<script>", "env " + rest[0] + " " + shlex.join(rest[1:])]
                # A cluster ending in a value flag (-iu HOME; BSD -P path, -L/-U user) takes the next word.
                if (flag in ("--unset", "--chdir") or re.fullmatch(r"-[a-zA-Z]*[uCPLU]", flag)) and rest:
                    rest.pop(0)
            if not rest:
                break
            words = rest
        elif w == "kubectl" and words[1:2] == ["exec"]:
            words = words[words.index("--") + 1:] if "--" in words else []
        elif w == "ssh":
            words = skip_options(skip_options(words[1:], "ssh")[1:], "ssh")
            if words:
                return ["<script>", " ".join(words)]
        elif w == "su":
            script = shell_script(words[1:])
            return ["<script>", script] if script is not None else []
        elif w in SHELLS:
            script = shell_script(words[1:])
            return ["<script>", script] if script is not None else words
        else:
            break
    return words


def directories(command, base):
    """The directories a glob in the command may expand in: its own and each literal one a cd moves to."""
    current, found = base, {base: None}
    for words in simple_commands(command):
        words = program(words)
        if words and words[0] == "<script>":
            found.update(dict.fromkeys(directories(words[1], current)))
        elif words and base_name(words[0]) in ("cd", "pushd"):
            target = next((w for w in words[1:] if not w.startswith("-")), "~")
            current = os.path.join(current, os.path.expanduser(target))
            found[current] = None
        if len(found) > MAX_FOLDERS:
            raise ValueError("the command moves through too many folders")
    # Every word is looked up in each folder: a folder named a thousand times is looked in once.
    return list(found)


GIT_VALUE_FLAGS = {"-C", "-c", "--config-env", "--git-dir", "--work-tree", "--namespace"}
QUOTED_GLOB = str.maketrans("*?[", "\x01\x02\x03")
# A quoted span without an escape: a backslash is text between single quotes, and between double quotes unless
# $, `, ", another backslash or a newline follows it.
SPAN = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\[^$`\"\\\n])*\"")
# What the shell or this guard acts on outside quotes. Between double quotes a $ still expands before a name.
SPECIAL = re.compile(r"[#*?\[{~`\\;&|()<>\n$]")
SPECIAL_IN_DOUBLE = re.compile(r"[#*?\[{~`\\;&|()<>\n]|\$(?![\w@*#?$!\[-])")


# What a backtick may stand in or beside: an escape, a quoted span, or its own pair.
BACKTICKS = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|`[^`]*`", re.S)


def with_dollar_substitutions(command):
    """The command with each `...` the shell runs written as $(...)."""
    def swapped(span):
        if span[0][0] == '"':
            return re.sub(r"(?<!\\)`([^`]*)`", r"$(\1)", span[0])
        return f"$({span[0][1:-1]})" if span[0][0] == "`" else span[0]
    return BACKTICKS.sub(swapped, command) if "`" in command else command


def with_text_marked(command):
    """The command with each special character that quotes hold as text moved to a private code point, so that what
    is still special is what the shell acts on; unchanged when a quote may be reopened."""
    if not re.search(r"['\"]", command) or re.search(r"\$[({]|[\ue000-\ue0ff]", command) or re.search(
            r"['\"\\#]|\$\0|[<>]\(", SPAN.sub("\0", FIND_WORD.sub("", command))):
        return command
    return SPAN.sub(lambda span: (SPECIAL if span[0][0] == "'" else SPECIAL_IN_DOUBLE).sub(
        lambda char: chr(0xE000 + ord(char[0])), span[0]), command)


def unmarked(word):
    return re.sub("[\ue000-\ue07f]", lambda char: chr(ord(char[0]) - 0xE000), word)


def without_words(tokens, words, split, aligned=None):
    """The tokens, and a list aligned with them, less one occurrence of each piece that split makes of each word."""
    tokens, aligned = list(tokens), list(tokens if aligned is None else aligned)
    for piece in (p for word in words for p in split(word) if p):
        if piece in tokens:
            index = tokens.index(piece)
            del tokens[index], aligned[index]
    return tokens, aligned
