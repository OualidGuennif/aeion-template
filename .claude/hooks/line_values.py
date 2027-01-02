# Spec: knowledge/policies/security.md
"""The texts that the variables of a command line hold, and each command as its program gets it.

command_effects.py follows a line once, from left to right; at each command it asks this module what the values the line itself
gives make of the words. A value that is not known stays as it is written. One that depends on a branch counts beside the one
before it, and a loop or a function gets what the line assigns after it too."""
import itertools
import re
import shlex
from typing import NamedTuple
from secret_names import Limit
from shell_commands import MARK, base_name, printed, program, unmarked
from substitutions import INERT, WHOLE

ASSIGNED = re.compile(r"([A-Za-z_]\w*)\+?=(.*)", re.S)
DECLARES = {"export", "local", "declare", "typeset", "readonly"}
# A mark or a variable, with the word of its operator: the mark of the quotes, the substitution, the name, the name in
# braces, the operator, the word.
LIVE = re.compile(rf"([{WHOLE}{INERT}]?)(?:{MARK.pattern}|\$(?:([A-Za-z_]\w*|[\d@*])|"
                  r"\{(\w+|[@*])(?:(:?[-=+?]|%/)((?:[^{}]|\{[^{}]*\})*))?\}))")
# An expansion that gives a word of its own.
DEFAULT = re.compile(r"\$\{(?:\w+|[@*]):?[-=+]")
# One expansion and nothing else, also one that is not followed.
ALONE = re.compile(rf"[{WHOLE}{INERT}]?(?:{MARK.pattern}|\$\w+|\$[@*]|\$\{{[^{{}}]*\}})")
NAMED = re.compile(r"\$\{?(\w+|[@*])")
# What stands between two words inside one text, as in "$@".
GAP = "\U000e0005"
BLANKS = re.compile(r"[ \t\n]+")
# More readings of one command than this, and each variable is tried alone; a longer text is not followed, and a variable
# whose texts are longer than MAX_TEXTS together cannot be checked.
MAX_READINGS, MAX_TEXT, MAX_TEXTS = 256, 16384, 1 << 20
BRANCHES, LOOPS = ("if", "case"), ("while", "until", "for", "select")
RESERVED = {*BRANCHES, *LOOPS, "function", "{", "}", "else", "elif", "then", "do", "!", "fi", "done", "esac"}
CLOSES = {"fi": ("if",), "esac": ("case",), "done": LOOPS, "}": ("{",)}
# A word written with these alone is the same without quotes; a glob stays one.
BARE = re.compile(r"[\w@%+=:,./*?\[\]{}~^$-]+")


class Block(NamedTuple):
    """An open compound command, or the rest of a && or || list."""
    kind: str
    function: bool
    depth: int      # how many blocks were open before it
    texts: dict     # the variables where it starts
    assigned: int   # how many assignments and commands came before it
    used: int


class Use(NamedTuple):
    """A command that holds a variable, and what was known at its place."""
    part: tuple
    given: dict     # the text of each of its substitutions, by its mark
    texts: dict
    assigned: int
    names: frozenset


def unique(texts):
    return list(dict.fromkeys(texts))


def filled(word, chosen, whole=False):
    """The word with the chosen values in it. Outside quotes their blanks become a GAP, unless the `whole` word stays one."""
    def value(found):
        quote, mark, name, braced, operator, default = found.groups()
        if quote == INERT:
            return found[0][1:]
        text = chosen.get(mark or name or braced)
        if operator == "%/":
            text = text and text.removesuffix("/")
        elif operator and operator[-1] != "?" and (text is None or bool(text or operator[0] != ":") == (operator[-1] == "+")):
            # The line gives this word, also for a variable it knows nothing of.
            text = filled(default, chosen, whole or bool(quote))
        elif operator and operator[-1] == "+":
            text = ""
        if text is None:
            return found[0].replace(WHOLE, "").replace(INERT, "")
        return text if whole or quote else BLANKS.sub(GAP, text)
    return LIVE.sub(value, word)


def keys_of(word):
    """The names and the marks a word expands."""
    for found in LIVE.finditer(word):
        if found[1] != INERT:
            yield found[2] or found[3] or found[4]
            yield from keys_of(found[6] or "")


def readings(words, known):
    """Each choice of one value for every variable of these words that has any: a variable that stands there twice holds the same."""
    used = {key: known[key] for word in words if "$" in word for key in keys_of(word) if known.get(key)}
    if not used:
        if any("${" in word and DEFAULT.search(word) for word in words):
            yield {}
        return
    count = 1
    for texts in used.values():
        count *= len(texts)
    if count <= MAX_READINGS:
        yield from (dict(zip(used, values)) for values in itertools.product(*used.values()))
        return
    first = {key: texts[0] for key, texts in used.items()}
    yield from ({**first, key: text} for key, texts in used.items() for text in texts)


def split_words(word, chosen):
    """The words that the shell makes of one, with these values."""
    if "$" not in word:
        return [word]
    text = filled(word, chosen)
    if GAP in text:
        return [piece for piece in text.split(GAP) if piece]
    return [text] if text or WHOLE in word else []


def as_got(part, known):
    """Each (words, redirections) that the program of a command may get, by the values that are known."""
    found = {}
    for chosen in readings([*part.typed, *part.targets], known):
        words = tuple(unmarked(piece) for word in part.typed for piece in split_words(word, chosen))
        files = tuple((operator, unmarked(filled(word, chosen, True))) for (operator, _), word in zip(part.files, part.targets))
        found[words, files] = None
    return list(found)


def as_line(words, files=()):
    """A command as one would write it. Its heredocs are left out: what a shell reads in one is followed by itself."""
    words = [word if BARE.fullmatch(word) else shlex.quote(word) for word in words]
    return " ".join([*words, *(f"{operator} {word if BARE.fullmatch(word) else shlex.quote(word)}"
                               for operator, word in files if not operator.startswith("<<") or operator == "<<<")])


def said(commands):
    """The texts that an echo or a printf prints, none for another program."""
    found = []
    for words in map(program, commands):
        if not words or base_name(words[0]) not in ("echo", "printf"):
            return []
        found.append(printed(words).rstrip("\n"))
    return unique(found)


def for_script(commands):
    """What the script of a command finds in its variables: those set before it, and its arguments."""
    found = {}
    for words in commands:
        inside = program(words)
        if inside[:1] != ["<script>"]:
            continue
        at = words.index(inside[1]) if inside[1] in words else len(words)
        for word in itertools.takewhile(lambda word: word != inside[1], words):
            if assigned := ASSIGNED.fullmatch(word):
                found.setdefault(assigned[1], []).append(assigned[2])
        rest = words[at + 1:]
        if rest:
            for name, text in (*((str(place), word) for place, word in enumerate(rest)), ("@", GAP.join(rest[1:])), ("*", " ".join(rest[1:]))):
                found.setdefault(name, []).append(text)
    return found


class Values:
    """The variables of one script, followed through its branches, loops and functions."""

    def __init__(self, texts):
        self.texts = texts
        # Every assignment, as (name, its texts, how deep it stands), and every command that holds a variable.
        self.assigned, self.uses = [], []
        self.blocks, self.lists, self.bodies = [], [], []
        # Whether a word that may name a function stands before this parenthesis, and whether the body of one comes next.
        self.titled = self.named = False

    def enter(self, part, ahead, since):
        """Follows the separator and the reserved words before a command. Returns where its own words start, and the uses that
        the loops it closes run again. `ahead` is the command before it, `since` the count of uses before its substitutions."""
        if part.before in ("", ";", "\n") and not self.lists and not self.named and (not part.words or part.words[0] not in RESERVED):
            return 0, ()
        again, separator = [], part.before.strip("\n")
        if separator == "(":
            self.titled = bool(ahead and ahead.words) and not ahead.words[-1].endswith("=")
            self.open("(", since)
        elif separator == ")":
            self.close(("(",))
            self.named = self.titled and ahead.before == "(" and not ahead.words
        elif separator.startswith((";;", ";&")) and self.blocks and self.blocks[-1].kind == "case":
            self.join(self.blocks[-1])
        if separator in ("&&", "||"):
            if not self.lists or self.lists[-1].depth < len(self.blocks):
                self.lists.append(Block("list", False, len(self.blocks), self.texts, len(self.assigned), 0))
        elif part.before and separator not in ("|", "|&"):
            while self.lists and self.lists[-1].depth >= len(self.blocks):
                self.join(self.lists.pop())
        at, words = 0, part.words
        while at < len(words):
            word = words[at]
            if word == "function":
                self.named, at = True, at + 1
            elif word in BRANCHES or word in LOOPS or word == "{":
                self.open(word, since)
                if word in ("for", "select") and words[at + 2:at + 3] in (["do"], ["{"]):
                    at += 2
                elif word in ("for", "select", "case"):
                    return at, again
            elif word in ("else", "elif") and self.blocks:
                self.join(self.blocks[-1])
            elif word in CLOSES:
                again += self.close(CLOSES[word])
            elif word not in ("then", "do", "!"):
                self.named = False
                break
            at += 1
        return at, again

    def open(self, kind, since):
        self.blocks.append(Block(kind, self.named, len(self.blocks), self.texts, len(self.assigned), since))
        self.named = False

    def close(self, kinds):
        """Ends the innermost block of one of these kinds, and returns the uses that run again with what comes after them."""
        place = next((place for place in reversed(range(len(self.blocks))) if self.blocks[place].kind in kinds), None)
        if place is None:
            return []
        block = self.blocks[place]
        del self.blocks[place:]
        while self.lists and self.lists[-1].depth > place:
            self.lists.pop()
        if block.kind == "(":
            self.texts = block.texts
        elif block.kind != "{" or block.function:
            self.join(block)
        if block.function:
            self.bodies.append((block, len(self.uses)))
        return self.later(block, len(self.uses)) if block.kind in LOOPS else []

    def join(self, block):
        """A branch may run or not: the values from before it count beside those it gives."""
        found = {}
        for name, texts, _ in self.assigned[block.assigned:]:
            found.setdefault(name, list(block.texts.get(name, []))).extend(texts)
        if found:
            self.texts = {**self.texts, **{name: unique(texts) for name, texts in found.items()}}

    def later(self, block, end):
        """The uses of a block that a later assignment reaches, unless the block surely gives the variable a value before them."""
        by_name, found = {}, []
        for place, (name, texts, depth) in enumerate(self.assigned[block.assigned:], block.assigned):
            by_name.setdefault(name, []).append((place, texts, depth))
        for use in self.uses[block.used:end] if by_name else ():
            more = {}
            for name in by_name.keys() & use.names:
                if not any(place < use.assigned and depth <= block.depth + 1 for place, _, depth in by_name[name]):
                    more[name] = unique([*use.texts.get(name, []), *(text for place, texts, _ in by_name[name] if place >= use.assigned
                                                                    for text in texts)])
            if any(texts != use.texts.get(name, []) for name, texts in more.items()):
                found.append(use._replace(texts={**use.texts, **more}))
        return found

    def finish(self):
        """At the end of the script: the uses in its functions, which a call may reach from any place after them, and in a loop
        whose end was not found."""
        open_loops = [(block, len(self.uses)) for block in self.blocks if block.kind in LOOPS or block.function]
        return [use for block, end in (*self.bodies, *open_loops) for use in self.later(block, end)]

    def assign(self, name, texts):
        texts = [unmarked(text) for text in unique(texts) if len(text) <= MAX_TEXT]
        if sum(map(len, texts)) > MAX_TEXTS:
            raise Limit("the variables of the command take too many values")
        self.assigned.append((name, texts, len(self.blocks) + len(self.lists)))
        self.texts = {**self.texts, name: texts}

    def use(self, part, given):
        """Keeps a command that holds a variable, also one in a text that only its shell expands."""
        names = set(NAMED.findall(unmarked("\n".join((*part.words, *(word for _, word in part.files))))))
        # A value may be a script, with variables of its own.
        names |= {name for known in names for text in self.texts.get(known, ()) if "$" in text for name in NAMED.findall(text)}
        if names:
            self.uses.append(Use(part, given, self.texts, len(self.assigned), frozenset(names)))

    def follow(self, part, start, given):
        """Keeps what a command, from its own first word on, gives to variables."""
        typed = part.typed[start:]
        # A ${X:=word} gives X its word when X holds none.
        for found in (found for word in (*typed, *part.targets) if "${" in word for found in LIVE.finditer(word)):
            if found[1] != INERT and found[5] in ("=", ":="):
                self.assign(found[4], [*self.texts.get(found[4], ()), *self.value(found[6], {**self.texts, **given})])
        if typed[:1] and typed[0] in ("for", "select"):
            if typed[2:3] == ["in"]:
                known = {**self.texts, **given}
                self.assign(typed[1], [text for word in typed[3:] for text in self.value(word, known, False)])
            return
        if typed[:1] and typed[0] in DECLARES:
            typed = [word for word in typed[1:] if ASSIGNED.fullmatch(word)]
        elif not all(map(ASSIGNED.fullmatch, typed)):
            return
        for word in typed:
            name, value = ASSIGNED.fullmatch(word).groups()
            known = {**self.texts, **given}
            if word[len(name)] == "+":
                known[name] = self.texts.get(name) or [""]
                value = f"${{{name}}}{value}"
            self.assign(name, self.value(value, known))

    @staticmethod
    def value(word, known, whole=True):
        """The texts a word may give, none when nothing of it is known. A `whole` one is not split."""
        if "$" not in word:
            return [word]
        choices = list(readings([word], known)) or ([] if ALONE.fullmatch(word) else [{}])
        if whole:
            return [filled(word, chosen, True).replace(GAP, " ") for chosen in choices]
        return [text for chosen in choices for text in split_words(word, chosen)]
