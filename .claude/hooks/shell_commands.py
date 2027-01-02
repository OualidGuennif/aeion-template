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
from secret_names import Limit
from substitutions import BODY, FIRST_MARK, HELD, INERT, WHOLE, Script, read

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


SEPARATOR_CHARS, REDIRECT_CHARS = set(";&|()\n"), set("<>&")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# These run the command that stands after their options.
WRAPPERS = {"sudo", "doas", "time", "nohup", "nice", "xargs", "command", "builtin", "exec", "watch", "timeout", "stdbuf",
            "setsid", "chroot", "busybox", "ionice", "parallel", "flock", "script"}
# Every program unwrapped() looks behind. test_hooks.py writes each one before what the guards refuse, so a name added
# here needs its line there.
LAUNCHERS = WRAPPERS | SHELLS | {"env", "eval", "docker", "docker-compose", "podman", "kubectl", "ssh", "su"}
# One word stands between the options of these and the command: a duration, a new root, a lock, a transcript.
AHEAD = {"timeout", "chroot", "flock", "script"}
# These join their words into one text for a shell, unless this option keeps the words as they are.
JOINING = {"watch": re.compile(r"-[a-zA-Z]*x|--exec"), "parallel": re.compile(r"-[a-zA-Z]*q|--quote")}
# The options that take the next word as their value, on Linux and on macOS; one whose value is optional takes none.
VALUE_FLAGS = {tool: set(flags.split()) for tool, flags in {
    "sudo": "-u --user -g --group -h --host -p --prompt -C --close-from -D --chdir -R --chroot -T --command-timeout "
            "-U --other-user -r --role -t --type",
    "doas": "-a -C -u",
    "time": "-f --format -o --output",
    "nice": "-n --adjustment",
    "xargs": "-a --arg-file -d --delimiter -E -I -J -L -n --max-args -P --max-procs -R -S -s --max-chars --process-slot-var",
    "exec": "-a",
    "watch": "-n --interval -q --equexit -s --shotsdir",
    "timeout": "-s --signal -k --kill-after",
    "stdbuf": "-i --input -o --output -e --error",
    "chroot": "--groups --userspec -G -g -u",
    "ionice": "-c --class -n --classdata -p --pid -P --pgid -u --uid",
    "parallel": "-a --arg-file --arg-file-sep --arg-sep --basefile --bf --block --block-size --block-timeout --bt -C --colsep "
                "--compress-program --decompress-program --delay -d --delimiter -E --env --filter --group-by --halt --halt-on-error "
                "--header -I --id -J --profile -j --jobs -P --max-procs --joblog --jl -L --limit --load -N --max-replace-args "
                "-n --max-args -s --max-chars --memfree --memsuspend --nice --process-slot-var --recend --recstart --results --res "
                "--retries --return --rpl -S --sshlogin --semaphore-name --semaphore-timeout --st --slf --sshloginfile --ssh "
                "--ssh-delay --tagstring --timeout --tmpdir --transferfile --tf --trc --trim --wd --workdir",
    "flock": "-w --wait --timeout -E --conflict-exit-code -c --command",
    "script": "-I --log-in -O --log-out -B --log-io -T --log-timing -m --logging-format -E --echo -o --output-limit -t "
              "-c --command",
    "env": "-u --unset -C --chdir -S --split-string -P -L -U -a --argv0 -f --file",
    "ssh": "-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -P -p -Q -R -S -W -w",
    "docker": "--add-host --annotation -a --attach --blkio-weight --blkio-weight-device --cap-add --cap-drop --cgroup-parent "
              "--cgroupns --cidfile --cpu-count --cpu-percent --cpu-period --cpu-quota --cpu-rt-period --cpu-rt-runtime -c "
              "--cpu-shares --cpus --cpuset-cpus --cpuset-mems --detach-keys --device --device-cgroup-rule --device-read-bps "
              "--device-read-iops --device-write-bps --device-write-iops --dns --dns-option --dns-search --domainname "
              "--entrypoint -e --env --env-file --env-from-file --expose --gpus --group-add --health-cmd --health-interval "
              "--health-retries --health-start-interval --health-start-period --health-timeout -h --hostname --index "
              "--io-maxbandwidth --io-maxiops --ip --ip6 --ipc --isolation -l --label --label-file --link --link-local-ip "
              "--log-driver --log-opt --mac-address -m --memory --memory-reservation --memory-swap --memory-swappiness --mount "
              "--name --network --network-alias --oom-score-adj --pid --pids-limit --platform -p --publish --pull --restart "
              "--runtime --security-opt --shm-size --stop-signal --stop-timeout --storage-opt --sysctl --tmpfs --ulimit "
              "--umask -u --user --userns --uts -v --volume --volume-driver --volumes-from -w --workdir",
    "git config": "-f --file --blob -t --type --default --comment --value --url",
    **dict.fromkeys(SHELLS, "-o -O --rcfile --init-file"),
}.items()}
# What a shell acts on in a text: with none of it, joining the words changes nothing.
SHELL_TEXT = re.compile(r"[\s;&|<>()`$]")
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "{", "}", "!", "fi", "done", "esac"}
# The words that open a compound command: only before one of them may a coproc have a name.
COMPOUND_OPENERS = {"{", "if", "while", "until", "for", "select", "case", "[["}
DOCKER_GLOBAL_VALUE_FLAGS = {"-f", "--file", "-p", "--project-name", "--project-directory", "--context",
                             "-c", "-H", "--host", "--env-file", "--profile", "--log-level", "--config",
                             "--ansi", "--progress", "--parallel"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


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


def may_vanish(word):
    """Whether the program may never get this word: a variable or a command may give nothing, and the {fd} of {fd}> is a word
    to dash and none to bash. Quotes are gone here, so a quoted one counts too."""
    return word[:1] in ("$", "`") or re.fullmatch(r"\{\w+(\[\w*\])?\}", word) is not None


class Inner(NamedTuple):
    """A substitution in the words of a command: where its commands start and end in the line, and what it is there."""
    start: int
    end: int
    source: str            # as it is written
    text: str              # the same as a text of its own
    quoted: bool
    plain: bool            # a $( ) outside quotes


class Command(NamedTuple):
    """One simple command of a line, and what links it to the others."""
    words: list            # a substitution stands in them as $( ), with its mark between: its place in `inner`
    piped: bool = False    # a pipe feeds it
    reads: bool = False    # it redirects its input
    before: str = ""       # the separator before it: "&&", "|", "(", ")"
    files: list = ()       # each redirection, as (operator, word)
    inner: list = ()       # an Inner for each substitution in its words, its redirections and its heredocs
    nested: bool = False   # it stands in a substitution
    typed: list = ()       # its words, with the marks of substitutions.py before a $ that stands in quotes
    targets: list = ()     # the same for the word of each redirection


MARK = re.compile(rf"\$\(([{FIRST_MARK}-\U0010ffff])\)")
MARKED = re.compile(rf"(\$\([{FIRST_MARK}-\U0010ffff]\))")
# In the text of a substitution, what may split or join its words besides a blank.
OWN_SPLIT = re.compile(r"""['"\\;&|<>\n]""")
# A word that goes on after a substitution.
GLUED = re.compile(rf"\$\([{FIRST_MARK}-\U0010ffff]\)(?=.)", re.S)


def place_of(mark):
    """The place in `inner` that a mark found by MARK stands for."""
    return ord(mark[1]) - ord(FIRST_MARK)


def names_pipe(word, inner):
    """Whether a word is one <( ) or >( ), whose value is the name of a pipe."""
    mark = MARK.fullmatch(word) if "$(" in word else None
    return bool(mark) and inner[place_of(mark)].source[0] in "<>"


def without_marks(word):
    return MARK.sub("$(...)", word) if "$(" in word else word


def with_sources(word, inner):
    """A word with each substitution as it is written, but for a $( ) outside quotes."""
    def source(mark):
        one = inner[place_of(mark)]
        return "$(...)" if one.plain else one.source
    return MARK.sub(source, word)


def as_written(part):
    """A command with the text of its substitutions in its words, split as any text: what a word says counts too, whatever its
    value. Nothing when they are all a $( ) outside quotes that ends its word."""
    if all(one.plain for one in part.inner) and not any(map(GLUED.search, part.words)):
        return []
    quoted = all(one.quoted for one in part.inner)
    alike = quoted or not any(one.quoted or one.plain for one in part.inner) and not re.search(r"\s", "".join(part.words))
    if alike and not part.files and not any(OWN_SPLIT.search(one.source) for one in part.inner):
        # Only blanks split these, and only outside quotes: a long line of them stays cheap.
        words = [with_sources(word, part.inner) for word in part.words]
        return [part._replace(words=words if quoted else " ".join(words).split())]

    @functools.lru_cache(maxsize=None)
    def text(word):
        """A word as one may write it: its substitutions as they are, all the rest in quotes."""
        out = []
        for piece in MARKED.split(word):
            mark = MARK.match(piece)
            one = mark and part.inner[place_of(mark)]
            if one:
                out.append("'$(...)' " if one.plain else f'"{one.source}"' if one.quoted else one.source)
            elif piece:
                out.append(shlex.quote(piece))
        return "".join(out) or "''"
    found = []
    words = [*map(text, part.words), *(f"{operator} {text(word)}" for operator, word in part.files if operator != "<<")]
    gather(Script(" ".join(words)), found)
    return [other._replace(words=list(map(without_marks, other.words)), piped=part.piped) for other in found if other.words]


def opened(**links):
    return Command([], files=[], inner=[], typed=[], targets=[], **links)


@functools.lru_cache(maxsize=None)
def simple_commands(command):
    """The words of each simple command of a line, and of each text the line itself hands to a shell: echo '...' | sh,
    sh <<< '...', trap '...' EXIT."""
    # `before` holds the program ahead of a pipe, in each reading of its command.
    found, before, handed, said = [], [[]], set(), set()
    for part in fed_commands(command):
        programs = []
        for reading in (part._replace(words=list(map(without_marks, part.words))), *as_written(part)):
            if programs:
                # Another reading of the same words: once is enough.
                if reading.words == found[-1] or (key := (*reading.words, reading.piped, *reading.files)) in said:
                    continue
                said.add(key)
            found.append(reading.words)
            words = program(reading.words)
            programs.append(words)
            # The same text again holds no other command: a line may repeat it thousands of times.
            for text in (text for ahead in before for text in texts_for_shell(words, reading, ahead)):
                if text not in handed:
                    handed.add(text)
                    found += simple_commands(text)
        # A closing brace or parenthesis runs nothing: what the group before it printed goes on to the pipe.
        before = list(filter(None, programs)) or before
    return tuple(found)


def texts_for_shell(words, part, before):
    """The texts a command runs that are no argument of -c; `before` is the program ahead of its pipe."""
    name = base_name(words[0]) if words else ""
    if name == "trap":
        return skip_options(words[1:], name)[:1]
    if name not in SHELLS:
        return []
    # A shell given a script file reads that file, unless -s says its standard input.
    operands = skip_options(words[1:], name)
    if operands and operands[0] != "/dev/stdin" and not any(re.fullmatch(r"-[a-zA-Z]*s[a-zA-Z]*", word) for word in words[1:]):
        return []
    texts = [word for operator, word in part.files if operator == "<<<"]
    if part.piped and before and base_name(before[0]) in ("echo", "printf"):
        texts.append(printed(before))
    return texts


def printed(words):
    """What an echo or a printf prints."""
    args = words[1:]
    while args and re.fullmatch(r"-[neE]+|--", args[0]):
        args = args[1:]
    if base_name(words[0]) == "printf" and args:
        values = iter(args[1:])
        text = re.sub(r"%[-+ #0]*[\d.*]*[a-zA-Z]", lambda _: next(values, ""), args[0])
        # printf starts its format again for the values that are left.
        args = ["\n".join([text, *values])]
    return " ".join(args).replace("\\n", "\n").replace("\\t", "\t")


# find's own \( \) and \; are its words, not the shell's: they pass the split as private characters.
FIND_WORD = re.compile(r"(?<=\s)\\([();])(?=\s|$)")
FIND_MARK = {chr(0xE080 + ord(char)): char for char in "();"}


# The 2 of 2> is no word; the 5 of `head -n 5 < x` is one, and so is all that stands in quotes.
REDIRECT_FROM = re.compile(r"""('[^']*'|"(?:\\.|[^"\\])*"|\\.[0-9]*)|(?<![^\s;&|()<>])[0-9]+(?=[<>])""", re.S)


@functools.lru_cache(maxsize=None)
def fed_commands(command):
    """Each simple command of a line; those of a substitution stand before the command that uses their value."""
    found = []
    gather(read(command), found)
    return tuple(found)


@functools.lru_cache(maxsize=None)
def words_of(text):
    """The words of a text whose substitutions are held."""
    text = FIND_WORD.sub(lambda found: chr(0xE080 + ord(found[1])), text)
    return tuple(tokens_of(REDIRECT_FROM.sub(lambda found: found[1] or "", text)))


def gather(script, found, nested=False, in_shell=False, before=""):
    """Adds the commands of a script to `found`. `in_shell` when a shell runs what the script prints."""
    held, bodies = iter(script.held), iter(script.bodies)
    now, operator = opened(before=before, nested=nested), ""
    quotes = WHOLE in script.text or INERT in script.text
    # The substitutions of the current command, by their text: one that stands there twice holds no other command.
    known, holder = {}, None

    def marked(word):
        """The word with a mark for each substitution it holds, whose commands are added first."""
        nonlocal known, holder, now
        if holder is not now.words:
            known, holder = {}, now.words
        pieces = word.split(HELD)
        for at, one in zip(range(1, len(pieces)), held):
            place = known.get((one.key, one.quoted))
            if place is None:
                start, place = len(found), len(now.inner)
                runs = in_shell or one.script.unsure and program([*now.words, "x"])[0] == "<script>"
                gather(one.script, found, True, runs)
                now.inner.append(Inner(start, len(found), one.source, one.text, one.quoted, one.plain))
                if one.source.startswith("<("):
                    now = now._replace(reads=True)
                known[one.key, one.quoted] = place
            pieces[at] = f"$({chr(ord(FIRST_MARK) + place)}){pieces[at]}"
        return "".join(pieces)

    # Whether a [[ is open, the words where its ]] stands, and those that have a program already: looked at once, so that a
    # long line stays cheap.
    testing, tested, plain = False, None, None
    for w in words_of(script.text):
        if w in FIND_MARK:
            now.words.append(FIND_MARK[w])
            now.typed.append(FIND_MARK[w])
            continue
        if w == BODY:
            body = next(bodies)
            if body.sure or in_shell:
                gather(body.script, found, nested, in_shell, "\n")
            continue
        if HELD in w:
            w = marked(w)
        typed = w
        if quotes:
            w = w.replace(WHOLE, "").replace(INERT, "")
        if not operator and names_pipe(w, now.inner) and program([*now.words, w]) == [w]:
            # Nothing runs the name of a pipe: the words after it are judged as a command of their own.
            found.append(now)
            now = opened(before=";", nested=nested)
            continue
        chars = set(w)
        if operator and w != "(":
            now.files.append((operator, w))
            now.targets.append(typed)
            operator = ""
        elif w and chars <= SEPARATOR_CHARS | REDIRECT_CHARS and chars & SEPARATOR_CHARS - {"&"}:
            found.append(now._replace(reads=now.reads or "<" in w))
            now, operator = opened(piped=w.rstrip("\n") in ("|", "|&"), before=w, nested=nested), ""
        elif w and chars <= REDIRECT_CHARS and chars & {"<", ">"}:
            now, operator = now._replace(reads=now.reads or "<" in w), w
        elif w and chars <= {"&"}:
            found.append(now)
            now = opened(before=w, nested=nested)
        else:
            ends = tested is now.words
            if w == "[[" and not testing and plain is not now.words:
                # Only as the program does it open a test.
                testing = program((*now.words, w)) == [w]
                plain = None if testing else now.words
            elif w == "]]" and testing:
                testing, tested = False, now.words
            elif now.words[-2:-1] == ["coproc"] and w in SHELL_KEYWORDS - COMPOUND_OPENERS and plain is not now.words:
                ends = len(program(now.words)) < 2
                plain = None if ends else now.words
            if ends and w in SHELL_KEYWORDS:
                # After a test or the one word of a coproc, a reserved word needs no separator: it starts the next command.
                found.append(now)
                now = opened(before=";", nested=nested)
            now.words.append(w)
            now.typed.append(typed)
    found.append(now)


def skip_options(words, tool):
    while words and words[0].startswith("-"):
        flag = words.pop(0)
        if flag == "--":
            break
        if words and takes_next(flag, tool):
            words.pop(0)
    return words


def takes_next(flag, tool):
    """Whether an option takes the next word as its value. In a cluster (-nu root) the first letter with a value takes the
    rest of the cluster, or that word when nothing is left."""
    takes_value = VALUE_FLAGS.get(tool, set())
    if flag in takes_value or flag.startswith("--"):
        return flag in takes_value
    return next((at for at, letter in enumerate(flag) if at and f"-{letter}" in takes_value), None) == len(flag) - 1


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


# -c, alone or in a cluster (-lc, -xc), with what is glued to it.
TEXT_FLAG = re.compile(r"--(?:session-)?command(?:=(.*))?|-[abd-zA-Z]*c(.*)", re.S)


def shell_script(args, tool):
    """The text of the -c of a shell, or of a program that hands it to one, or None. A shell reads -ce as two options; the
    others read what is glued to -c as the text."""
    for i, word in enumerate(args):
        found = TEXT_FLAG.fullmatch(word) if word.startswith("-") else None
        if found:
            glued = found[1] or tool not in SHELLS and found[2]
            return glued or next(iter(skip_options(args[i + 1:], tool)), "")
    return None


def program(words, containers=True):
    """The program a simple command runs, after assignments and wrappers; a nested script is checked whole. Without
    containers, a docker run or exec is the program itself, not the command it gives its container."""
    return list(unwrapped(tuple(words), containers))


ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
# env splits this text into its own arguments; it may be glued to the option.
ENV_SPLIT = re.compile(r"-[iv0]*S(.*)|--split-string(?:=(.*))?", re.S)


@functools.lru_cache(maxsize=None)
def unwrapped(words, containers):
    words = list(words)
    while words:
        w = base_name(words[0])
        # All at once: each deletion moves the rest of the line.
        ahead = next((at for at, word in enumerate(words) if word not in SHELL_KEYWORDS and not ASSIGNMENT.fullmatch(word)), len(words))
        if ahead:
            del words[:ahead]
        elif words[0] == "function" or words[0] in ("for", "select") and words[2:3] == ["do"]:
            del words[:2]
        elif words[0] == "case" and words[3:4] == ["esac"]:
            del words[:4]
        elif words[0] == "coproc":
            # Its name is optional, and stands only before a compound command.
            named = len(words) > 2 and words[1] not in COMPOUND_OPENERS and words[2] in COMPOUND_OPENERS
            del words[:2 if named else 1]
        elif w not in LAUNCHERS:
            break
        elif w == "command" and len(words) > 1 and words[1] in ("-v", "-V"):
            return []
        elif w == "eval":
            return ["<script>", " ".join(words[1:])]
        elif w in WRAPPERS:
            options, words = split_options(words[1:], w)
            if w in AHEAD:
                words = words[1:]
            if w in ("flock", "script"):
                # The text to run stands among the options, before the file or after it.
                more, words = split_options(words, w)
                script = shell_script(options + more, w)
                if script is not None:
                    return ["<script>", script]
            if w in JOINING and words and not any(map(JOINING[w].fullmatch, options)) and (
                    words[0].startswith(":::") or any(map(SHELL_TEXT.search, words))):
                return ["<script>", joined(words, w)]
        elif w in ("docker", "docker-compose", "podman"):
            sub, rest = docker_subcommand(words)
            if not containers or sub not in ("exec", "run"):
                break
            words = skip_options(rest, "docker")[1:]
        elif w == "env":
            # env runs the program after its options and assignments; alone it prints the environment.
            rest = words[1:]
            while rest and (rest[0].startswith("-") or ASSIGNMENT.fullmatch(rest[0])):
                flag = rest.pop(0)
                # -S splits its string into env's own arguments (env -S 'FOO=1' still prints them all).
                split = ENV_SPLIT.fullmatch(flag)
                if split and (split[1] or split[2] or rest):
                    text = split[1] or split[2] or rest.pop(0)
                    return ["<script>", f"env {text} {shlex.join(rest)}"]
                # A cluster ending in a value flag (-iu HOME; BSD -P path, -L/-U user) takes the next word.
                if rest and (flag in ("--unset", "--chdir", "--argv0", "--file") or re.fullmatch(r"-[a-zA-Z0]*[uCPLUaf]", flag)):
                    rest.pop(0)
            if not rest:
                break
            words = rest
        elif w == "kubectl":
            at = words.index("--") if "--" in words else len(words)
            if "exec" not in words[1:at]:
                break
            words = words[at + 1:]
        elif w == "ssh":
            words = skip_options(skip_options(words[1:], "ssh")[1:], "ssh")
            if words:
                return ["<script>", " ".join(words)]
        elif w == "su":
            script = shell_script(words[1:], w)
            return ["<script>", script] if script is not None else []
        else:
            script = shell_script(words[1:], w)
            return ["<script>", script] if script is not None else words
    return words


def split_options(words, tool):
    """(the options a launcher's words start with, the words after them)."""
    rest = skip_options(list(words), tool)
    return words[:len(words) - len(rest)], rest


def joined(words, tool):
    """The text watch or parallel hands to a shell. parallel without a command runs each word it is given; else it puts
    what it is fed at the end, unless {} or ::: says where."""
    if words[0].startswith(":::"):
        return "\n".join(words[1:])
    text = " ".join(words)
    return text if tool == "watch" or re.search(r"\{|:::", text) else text + " {}"


# These read, print, send or move the words they are given; none runs them as a command.
TEXT_PROGRAMS = {"cat", "head", "tail", "less", "more", "grep", "rg", "wc", "ls", "stat", "file", "diff", "echo", "printf", "gh",
                 "sed", "awk", "cp", "mv", "ln", "rm", "touch", "chmod", "ruff", "shellcheck", "mypy", "flake8"}


def calls(words, names):
    """The words from each place where names() knows a program: a launcher ends with the command it runs, so one this module
    does not know, or an option it does not, hides nothing. None behind a program that takes its words as text."""
    if not words or base_name(words[0]) in TEXT_PROGRAMS:
        return []
    return [words[at:] for at, word in enumerate(words) if names(word)]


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
            raise Limit("the command moves through too many folders")
    # Every word is looked up in each folder: a folder named a thousand times is looked in once.
    return list(found)


GIT_VALUE_FLAGS = {"-C", "-c", "--config-env", "--git-dir", "--work-tree", "--namespace", "--attr-source"}
QUOTED_GLOB = str.maketrans("*?[", "\x01\x02\x03")
# A quoted span without an escape: a backslash is text between single quotes, and between double quotes unless
# $, `, ", another backslash or a newline follows it.
SPAN = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\[^$`\"\\\n])*\"")
# What the shell or this guard acts on outside quotes. Between double quotes a $ still expands before a name.
SPECIAL = re.compile(r"[#*?\[{~`\\;&|()<>\n$]")
SPECIAL_IN_DOUBLE = re.compile(r"[#*?\[{~`\\;&|()<>\n]|\$(?![\w@*#?$!\[-])")


def with_text_marked(command):
    """The command with each special character that quotes hold as text moved to a private code point, so that what
    is still special is what the shell acts on; unchanged when a quote may be reopened."""
    if not re.search(r"['\"]", command) or re.search(r"\$[({]|`|[\ue000-\ue0ff]", command) or re.search(
            r"['\"\\#]|\$\0|[<>]\(", SPAN.sub("\0", FIND_WORD.sub("", command))):
        return command
    return SPAN.sub(lambda span: (SPECIAL if span[0][0] == "'" else SPECIAL_IN_DOUBLE).sub(
        lambda char: chr(0xE000 + ord(char[0])), span[0]), command)


def unmarked(word):
    return re.sub("[\ue000-\ue07f]", lambda char: chr(ord(char[0]) - 0xE000), without_marks(word))


def without_words(tokens, words, split, aligned=None):
    """The tokens, and a list aligned with them, less one occurrence of each piece that split makes of each word."""
    tokens, aligned = list(tokens), list(tokens if aligned is None else aligned)
    for piece in (p for word in words for p in split(word) if p):
        if piece in tokens:
            index = tokens.index(piece)
            del tokens[index], aligned[index]
    return tokens, aligned
