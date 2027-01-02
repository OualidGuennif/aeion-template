# Spec: knowledge/policies/security.md
"""The one reader of what bash runs inside a text: its substitutions, its comments and the bodies of its heredocs.

read(text) gives a Script: the text with each outermost substitution held by one private character, and those substitutions
in the same order, each a Script of its own; a $ that stands in quotes has a mark before it. shell_commands.py splits the
result into commands. Where an end is not found, the rest of the text counts as run."""
import functools
import re
from typing import NamedTuple

# What stands in a text for a substitution, and for the body of a heredoc that a shell reads; then the first of the marks that
# shell_commands.py puts in the words of a command. A command that holds one of these is read with another character there.
HELD, BODY, FIRST_MARK = "\U000e0001", "\U000e0002", "\U000f0000"
# What stands before a $ between double quotes, whose value stays one word, and before a $ that is text.
WHOLE, INERT = "\U000e0003", "\U000e0004"
PRIVATE = re.compile(f"[{HELD}{BODY}{WHOLE}{INERT}{FIRST_MARK}-\U0010ffff]")
INTERPRETER = re.compile(r"\b(python3?|node|deno|bun|tsx|ts-node|npx|ruby|perl)\b")
SHELL_CONSUMER = re.compile(r"\b(sh|bash|zsh|dash|ksh|fish|ssh|exec)\b")

WORD = re.compile(r"""[^ \t\n;&|()<>\\'"$`]+""")
WORD_END = re.compile(r"[ \t\n;&|()<>]|\Z")
BLANK = re.compile(r"[ \t]+")
REDIRECT = re.compile(r"<<<|<<-?|&>>?|[<>]&|>>|>\||<>|[<>]")
PROCESS = re.compile(r"[<>]\(")
NO_ARGUMENTS = re.compile(r"\([ \t]*\)")
DELIMITER = re.compile(r"""[ \t]*((?:[^ \t\n;&|()<>\\'"]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")+)""", re.S)
IN_DOUBLE = re.compile(r'[^\\"$`]+')
IN_BRACES = re.compile(r"""[^\\'"$`}<>]+""")
IN_ARITHMETIC = re.compile(r"""[^()\\'"$`]+""")
IN_BACKTICKS = re.compile(r"[^\\`]*(?:\\.[^\\`]*)*", re.S)
# A $( ) or a pair of backticks with nothing in it that has a meaning for the shell.
SIMPLE = re.compile(r"""\$\([^()\\'"$`#<>{}\n;&|]*\)|`[^()\\'"$`#<>{}\n;&|]*`""")
ANSI = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
# A parameter whose operator takes a pattern: there, single quotes quote even between double ones.
PATTERN = re.compile(r"!?(?:\w+|[@*#?$!-])(?:\[[^\]]*\])?[#%/^,]")
# A substitution once bash took the quotes and the backslashes out of a ${ }, which it does before it expands the text.
HIDDEN = re.compile(r"""\$["\\]+[({]""")
# After these a command starts, or a reserved word may follow.
OPENERS = {"do", "then", "else", "elif", "if", "while", "until", "!", "time", "-p", "--", "coproc", "function", "fi", "done"}
RESERVED = OPENERS | {"{", "}", "for", "select", "case", "esac", "[["}
# The open groups in which a word is never a reserved one.
WORDS_ONLY = {"list", "[[", "[[ (", "case", "case in", "pattern", "pattern, begun"}


class Script(NamedTuple):
    """A text as bash reads it."""
    text: str
    held: list = ()      # a Substitution for each HELD of the text
    bodies: list = ()    # a Body for each BODY of the text
    inert: list = ()     # where the heredocs that no shell reads stand in the source
    unsure: bool = False  # it holds a body that only a shell around it would run


class Substitution(NamedTuple):
    """A $( ), a pair of backticks, a ${ ;}, or a <( ) or >( ), whose value is the name of a pipe."""
    script: Script
    source: str          # as it is written, less the inert heredocs
    text: str            # the same as a text of its own: `C` is $(C), without the escapes that backticks need
    key: str             # the same for two substitutions that hold the same text
    quoted: bool         # between double quotes, or in a heredoc
    plain: bool          # a $( )


class Body(NamedTuple):
    script: Script
    sure: bool           # a shell stands in its own command; else only around the quotes it stands in


class Heredoc(NamedTuple):
    name: str
    dash: bool
    quoted: bool
    slot: int            # where its substitutions go: in the text, and among the others
    place: int
    shell: bool
    sure: bool


class Draft:
    """A Script in the making; `copied` is where the source is not yet copied from."""

    def __init__(self, start):
        self.out, self.held, self.bodies, self.inert, self.copied = [], [], [], [], start

    def put(self, source, at, text, after):
        """The source up to `at`, then this text in place of what stands before `after`."""
        self.out += source[self.copied:at], text
        self.copied = after

    def script(self, source, end):
        self.out.append(source[self.copied:end])
        unsure = any(not body.sure or body.script.unsure for body in self.bodies) or any(sub.script.unsure for sub in self.held)
        return Script("".join(self.out), self.held, self.bodies, self.inert, unsure)


@functools.lru_cache(maxsize=None)
def read(text):
    return Reader(PRIVATE.sub("\ufffd", text)).whole()


@functools.lru_cache(maxsize=None)
def simple(source, quoted):
    """The same as the whole reading gives for what SIMPLE matches: a line may hold thousands of them."""
    dollar = source[0] == "$"
    script = Script(source[2 if dollar else 1:-1])
    return Substitution(script, source, f"$({script.text})", source, quoted, dollar and not quoted)


def scripts_of(command):
    """A command and each text that bash runs inside it."""
    scripts = [read(command)]
    for script in scripts:
        scripts += [inside.script for inside in (*script.held, *script.bodies)]
    return scripts


def without(source, start, end, spans):
    """The source between two places, less these spans of it."""
    out = []
    for first, last in spans:
        if start <= first and last <= end:
            out.append(source[start:first])
            start = last
    return "".join([*out, source[start:end]])


def without_inert_heredocs(command):
    """Drops heredoc bodies fed to anything but a shell: a script's text is not a command line."""
    return without(command, 0, len(command), read(command).inert) if "<<" in command else command


class Reader:
    """Each method reads one construct from a place of the text, and returns the place after it."""

    def __init__(self, text, line="", quotes=-1):
        # `line` is what stands before this text on its line, `quotes` where the innermost quoted substitution starts.
        self.text, self.end, self.line, self.quotes = text, len(text), line, quotes
        # Each substitution read, by its place; the heredocs of a substitution that ended before their bodies came.
        self.known, self.open = {}, []

    def whole(self):
        draft = Draft(0)
        self.commands(0, "", draft)
        return draft.script(self.text, self.end)

    def expanded(self):
        """The text as the body of a heredoc: only its substitutions count."""
        draft = Draft(0)
        self.double(0, "", draft)
        return draft

    def commands(self, at, close, draft):
        """Commands up to the character that closes them, at its place; the end of the text when it is not found."""
        text, end = self.text, self.end
        groups, heredocs = [], []
        # Whether a word may start here, and whether a reserved word counts here.
        fresh = first = True
        # The start of a $(( ) ): bash finds its end as that of an arithmetic text, where a `#` glued to a `)` is no comment.
        twice = text.startswith("$((", at - 2)
        # How many words are left before the `do` of a for; whether the name of a function or of a coproc comes next.
        loop, name = 0, False
        while at < end:
            char, group = text[at], groups[-1] if groups else ""
            if char in " \t":
                at, fresh = BLANK.match(text, at).end(), True
                continue
            if char == "\n":
                for heredoc in self.open:
                    draft.put(text, at, "", at)
                    heredocs.append(heredoc._replace(slot=len(draft.out) - 1, place=len(draft.held)))
                self.open = []
                at, fresh, first, loop, name = at + 1, True, group not in WORDS_ONLY, 0, False
                if heredocs:
                    at, heredocs = self.heredoc_bodies(at, close, heredocs, draft), []
                continue
            if char == "#" and fresh and not (group.startswith("[[") and text[at - 1] not in " \t\n" or text[at - 1] == ")" and twice):
                stop = text.find("\n", at)
                stop = end if stop < 0 else stop
                draft.put(text, at, "", stop)
                at = stop
                continue
            if char == "\\" and text[at + 1:at + 2] == "\n":
                draft.put(text, at, " ", at + 2)
                at += 2
                continue
            if char in "<>" and PROCESS.match(text, at):
                at, fresh, first = self.substitution(at, at + 2, ")", draft, False), False, False
                continue
            if char in "<>" or char == "&" and text[at + 1:at + 2] == ">":
                operator = REDIRECT.match(text, at)
                start, at, fresh, first = at, operator.end(), True, False
                if operator[0] in ("<<", "<<-") and group not in ("list", "[[", "[[ ("):
                    at = self.heredoc(start, at, heredocs, draft)
                continue
            if char in ";&|":
                at, fresh, first, loop, name = at + 1, True, group not in WORDS_ONLY, 0, False
                if group == "body" and char == ";" and text[at:at + 1] in (";", "&"):
                    groups[-1], first = "pattern", False
                    at += 2 if text[at:at + 2] == ";&" else 1
                continue
            if char == "(":
                fresh = True
                if group == "pattern":
                    groups[-1] = "pattern, begun"
                elif (first or loop == 2) and text[at + 1:at + 2] == "(" and (stop := self.test(at + 2, draft)):
                    at, first, loop = stop, True, 0
                    continue
                elif first:
                    groups.append("(")
                elif group not in WORDS_ONLY and text[at - 1] != "=" and (empty := NO_ARGUMENTS.match(text, at)):
                    at, first = empty.end(), True
                    continue
                else:
                    groups.append("[[ (" if group.startswith("[[") else "list")
                at += 1
                continue
            if char == ")":
                fresh = group != "list"
                if group in ("(", "list", "[[ ("):
                    groups.pop()
                    first = group == "("
                elif group.startswith("pattern"):
                    groups[-1], first = "body", True
                elif close == ")" and not groups:
                    self.open += heredocs
                    return at
                at += 1
                continue
            if fresh:
                if char == "}" and close == "}" and first and not groups:
                    self.open += heredocs
                    return at
                word = WORD.match(text, at)
                word = word[0] if word and WORD_END.match(text, word.end()) else None
                starts, first, fresh = first, False, False
                if group == "[[":
                    if word == "]]":
                        groups.pop()
                        first = True
                elif group == "case":
                    groups[-1] = "case in"
                elif group == "case in":
                    groups.pop()
                    if word == "in":
                        groups.append("pattern")
                elif group == "pattern" and word == "esac":
                    groups.pop()
                    first = True
                elif group == "pattern":
                    groups[-1] = "pattern, begun"
                elif group not in WORDS_ONLY:
                    if loop:
                        loop -= 1
                        first = not loop and word in ("do", "{")
                        if first and word == "{":
                            groups.append("{")
                    elif name and not (starts and word in RESERVED):
                        # The word after this name may open a compound command.
                        first, name = True, False
                    elif starts and word:
                        first, name = self.reserved(word, groups), word in ("function", "coproc")
                        loop = 2 if word in ("for", "select") else 0
                if word:
                    at += len(word)
                    continue
            if char == "'":
                stop = text.find("'", at + 1)
                if stop >= 0 and "$" in text[at:stop]:
                    draft.put(text, at, text[at:stop].replace("$", INERT + "$"), stop)
                at = stop + 1 if stop >= 0 else self.double(at + 1, "", draft)
            elif char == '"':
                at = self.double(at + 1, '"', draft)
            elif char == "\\":
                if text[at + 1:at + 2] == "$":
                    draft.put(text, at, INERT, at)
                at += 2
            elif char == "$":
                at = self.dollar(at, draft, False)
            elif char == "`":
                at = self.backticks(at, draft, False)
            else:
                at = WORD.match(text, at).end()
        return end

    @staticmethod
    def reserved(word, groups):
        """Follows a word at the start of a command; whether another reserved word may come next."""
        group = groups[-1] if groups else ""
        if word in ("{", "[[", "case"):
            groups.append(word)
            return word == "{"
        if word == "}" and group == "{" or word == "esac" and group == "body":
            groups.pop()
            return True
        return word in OPENERS

    def double(self, at, close, draft, inside=False):
        """A text between double quotes; `inside` a ${ } that has such quotes around it, its own are left out, as both readings
        of the line have to end at the same place."""
        text, end = self.text, self.end
        while at < end:
            char = text[at]
            if char == '"':
                if inside:
                    draft.put(text, at, "", at + 1)
                at += 1
                if close:
                    return at
            elif char == "\\":
                at = self.escape(at, draft)
            elif char == "$":
                at = self.dollar(at, draft, True)
            elif char == "`":
                at = self.backticks(at, draft, True)
            else:
                at = IN_DOUBLE.match(text, at).end()
        return end

    def escape(self, at, draft):
        """A backslash between double quotes."""
        after = self.text[at + 1:at + 2]
        if after and after in "$`\n":
            draft.put(self.text, at, {"\n": " ", "$": INERT + "$"}.get(after, after), at + 2)
        return at + 2

    def dollar(self, at, draft, quoted):
        text, after = self.text, self.text[at + 1:at + 2]
        if self.is_simple(at, quoted):
            return self.hold(at, draft)
        if after == "(":
            return self.substitution(at, at + 2, ")", draft, quoted)
        if after == "{":
            kind = text[at + 2:at + 3]
            if kind and kind in " \t\n|":
                return self.substitution(at, at + 2 + (kind == "|"), "}", draft, quoted)
            if quoted:
                draft.put(text, at, WHOLE, at)
            return self.parameter(at + 2, draft, quoted)
        if quoted or after and after in "'\"":
            # $'a' and $"a" are quotes of their own: no variable stands there.
            draft.put(text, at, INERT if after and after in "'\"" else WHOLE, at)
        if after == "$":
            return at + 2
        if after == "'" and not quoted and (ansi := ANSI.match(text, at)):
            if "\\'" in ansi[1]:
                # The lexer knows no escape between single quotes.
                plain = re.sub(r"\\(.)", lambda found: "'\"'\"'" if found[1] == "'" else found[0], ansi[1], flags=re.S)
                draft.put(text, at, f"$'{plain}'", ansi.end())
            return ansi.end()
        return at + 1

    def is_simple(self, at, quoted):
        """Whether the quick reading is enough for the substitution that starts here."""
        found = SIMPLE.match(self.text, at)
        if found and "case" in found[0]:
            return False
        if found:
            self.known[at] = simple(found[0], quoted), found.end()
        return found is not None

    def hold(self, at, draft):
        """Puts a substitution in the draft; the place after it."""
        substitution, after = self.known[at]
        draft.put(self.text, at, WHOLE + HELD if substitution.quoted else HELD, after)
        draft.held.append(substitution)
        # What stands in backticks is a text of its own, with other places.
        draft.inert += substitution.script.inert if self.text[at] != "`" else ()
        return after

    def substitution(self, at, start, close, draft, quoted):
        """A $( ), a $(( )), a ${ ;}, a ${| ;}, a <( ) or a >( ), from its first character. Read once, whatever reads
        around it a second time."""
        if at not in self.known:
            text, quotes = self.text, self.quotes
            self.quotes = at if quoted else quotes
            inner, stop = Draft(start + 1), None
            if text.startswith("$((", at):
                stop = self.arithmetic(start + 1, inner, quoted)
            after = stop and stop + 2
            if stop is None:
                inner = Draft(start)
                stop = self.commands(start, close, inner)
                after = min(stop + 1, self.end)
            script = inner.script(text, stop)
            source = without(text, at, after, script.inert)
            plain = text[at] == "$" and close == ")" and not quoted
            self.known[at] = Substitution(script, source, source, text[at:after], quoted, plain), after
            self.quotes = quotes
        return self.hold(at, draft)

    def backticks(self, at, draft, quoted):
        if not self.is_simple(at, quoted) and at not in self.known:
            text = self.text
            stop = IN_BACKTICKS.match(text, at + 1).end()
            raw = text[at + 1:stop]
            body = re.sub(r'\\([\\`$"])' if quoted else r"\\([\\`$])", r"\1", raw)
            line = self.line + text[text.rfind("\n", 0, at) + 1:at]
            script = Reader(body, line, 0 if quoted else -1).whole() if "<<" in body else read(body)
            self.known[at] = Substitution(script, text[at:stop + 1], f"$({body})", raw, quoted, False), min(stop + 1, self.end)
        return self.hold(at, draft)

    def again(self, start, at, draft, paired):
        """Looks a second time at the text of an expansion, as bash expands it after it found its end: `paired` when single
        quotes were passed over, which quote nothing then, and without the quotes and backslashes that hide a $( )."""
        text = self.text[start:at]
        for seen in ([text] if paired else []) + ([re.sub(r'["\\]', "", text)] if HIDDEN.search(text) else []):
            held = Reader(seen).expanded().held
            draft.put(self.text, at, HELD * len(held), at)
            draft.held += held

    def parameter(self, at, draft, quoted):
        """A ${ } from its name on. Between double quotes a single quote is text, but for a pattern; bash pairs it all the same."""
        text, end, start, paired = self.text, self.end, at, False
        while at < end:
            char = text[at]
            if char == "}":
                if quoted:
                    self.again(start, at, draft, paired and not PATTERN.match(text, start))
                return at + 1
            if char == "'" and (stop := text.find("'", at + 1)) >= 0:
                if quoted and re.search(r'["\\]', text[at:stop]):
                    draft.put(text, at, re.sub(r'["\\]', "", text[at:stop]), stop)
                at, paired = stop + 1, True
            elif char == '"' and quoted:
                draft.put(text, at, "", at + 1)
                at = self.double(at + 1, '"', draft, True)
            elif char == '"':
                at = self.double(at + 1, '"', draft)
            elif char == "\\":
                at = self.escape(at, draft) if quoted else at + 2
            elif char == "$":
                at = self.dollar(at, draft, quoted)
            elif char == "`":
                at = self.backticks(at, draft, quoted)
            elif not quoted and PROCESS.match(text, at):
                at = self.substitution(at, at + 2, ")", draft, False)
            else:
                plain = IN_BRACES.match(text, at)
                at = plain.end() if plain else at + 1
        return end

    def arithmetic(self, at, draft, quoted):
        """An arithmetic text up to its `))`, at the place of the first one; None when it is not one."""
        text, end, start, depth, paired = self.text, self.end, at, 0, False
        while at < end:
            char = text[at]
            if char == "(":
                depth, at = depth + 1, at + 1
            elif char == ")":
                if not depth:
                    if text.startswith("))", at):
                        self.again(start, at, draft, paired)
                        return at
                    return None
                depth, at = depth - 1, at + 1
            elif char == "'":
                at, paired = text.find("'", at + 1) + 1 or end, True
            elif char == '"':
                at = self.double(at + 1, '"', draft)
            elif char == "\\":
                at += 2
            elif char == "$":
                at = self.dollar(at, draft, quoted)
            elif char == "`":
                at = self.backticks(at, draft, quoted)
            else:
                at = IN_ARITHMETIC.match(text, at).end()
        return None

    def test(self, at, draft):
        """A (( )) command, from its text on: the place after it, or None when two subshells open there."""
        inner = Draft(draft.copied)
        stop = self.arithmetic(at, inner, False)
        if stop is None:
            return None
        draft.out += inner.out
        draft.held += inner.held
        draft.inert += inner.inert
        draft.copied = inner.copied
        return stop + 2

    def heredoc(self, start, at, heredocs, draft):
        """The delimiter of a heredoc; its body comes after the line."""
        text = self.text
        word = DELIMITER.match(text, at)
        if not word:
            return at
        draft.put(text, word.end(), "", word.end())
        # A shell on the line reads the body as commands, unless it is an interpreter's.
        stop = text.find("\n", word.end())
        after = text[word.end():stop if stop >= 0 else self.end]
        after = after if after.lstrip().startswith("|") else ""
        line = text.rfind("\n", 0, start) + 1
        before = ("" if line else self.line) + text[line:start]

        def shell(before):
            return bool(SHELL_CONSUMER.search(before + after)) and not INTERPRETER.search(before + after)
        plain = word[1].replace("\\\n", "")
        name = re.sub(r"\\(.)|['\"]", lambda found: found[1] or "", plain, flags=re.S)
        quoted = name != plain
        # Its substitutions stand with the delimiter, in the command that takes their value.
        heredocs.append(Heredoc(name, text[at - 1] == "-", quoted, len(draft.out) - 1, len(draft.held), shell(before),
                                shell(before if self.quotes < 0 or self.quotes < line else text[self.quotes:start])))
        return word.end()

    def heredoc_bodies(self, at, close, heredocs, draft):
        text, found = self.text, []
        for heredoc in heredocs:
            start, (stop, after) = at, self.body_end(at, close, heredoc)
            body = text[start:stop]
            found.append([] if heredoc.quoted else Reader(body).expanded().held)
            if after is None:
                continue
            at = after
            if heredoc.shell:
                # What the shell around leaves of it is what the one that reads it runs.
                body = body if heredoc.quoted else re.sub(r"\\([\\$`])", r"\1", body)
                draft.put(text, start, BODY + "\n", at)
                draft.bodies.append(Body(Reader(body).whole(), heredoc.sure))
            else:
                draft.put(text, start, "", at)
                draft.inert.append((start, at))
        # From the last one: each moves the places after it.
        for heredoc, held in zip(reversed(heredocs), reversed(found)):
            draft.out[heredoc.slot] = HELD * len(held)
            draft.held[heredoc.place:heredoc.place] = held
        return at

    def body_end(self, at, close, heredoc):
        """Where the body of a heredoc ends, and where the line of its delimiter does: None when it is not found, and the rest
        counts as commands too. In a substitution, the character that closes it may stand on that line."""
        text, joined = self.text, ""
        while at < self.end:
            stop = text.find("\n", at)
            stop = self.end if stop < 0 else stop
            line = joined + (text[at:stop].lstrip("\t") if heredoc.dash else text[at:stop])
            if line == heredoc.name:
                return at, min(stop + 1, self.end)
            if close and line.startswith(heredoc.name) and close in line[len(heredoc.name):]:
                return at, stop - len(line) + len(heredoc.name)
            joined = line[:-1] if not heredoc.quoted and re.search(r"(?<!\\)(?:\\\\)*\\\Z", line) else ""
            at = stop + 1
        return self.end, None
