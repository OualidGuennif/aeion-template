# Spec: knowledge/policies/release-notes.md
"""Release notes in one short format, made from one section of CHANGELOG.md.

`notes` writes them, whatever the lines of the section look like; `problems` says what does not follow the format.
No model is asked, and nothing is read or written. `page` is the repository's address on GitHub, or "" when it has
none: the notes then carry no link and no comparison. `tell` hears of each line that was cut or left out."""
import re

LONGEST, MOST = 140, 10
SECTIONS = {"New": "## New", "Improved": "## Improvements", "Fixed": "## Bug fixes"}
KINDS = {"new": "New", "added": "New", "feat": "New", "feature": "New", "features": "New",
         "fixed": "Fixed", "fix": "Fixed", "fixes": "Fixed", "bug fix": "Fixed", "bug fixes": "Fixed"}
# Nobody outside the repository notices these.
INNER = {"chore", "chores", "ci", "test", "tests", "docs", "documentation", "style", "build", "refactor"}
# Under these headings the line names what went away: without the word it would say the opposite.
GONE = {"removed", "deprecated"}
PREFIX = re.compile(r"(?:(New|Added|Improved|Changed|Fixed|Fix|Security|Docs|Package|Feat|Feature|Chore|CI|Tests?|Perf|"
                    r"Refactor|Build|Style)(?:\([^)]*\))?!?:(?:\s+|$)|(Added|Improved|Fixed)\s+)", re.I)
LINE = re.compile(r"- (New|Improved|Fixed): (.+?)(?: \((https://\S+/pull/\d+)\))?")

CODE = r"(?<!`)(?P<tick>`+)(?!`).+?(?<!`)(?P=tick)(?!`)"
# Capitals, a dash and digits are a ticket, unless they are the name of a standard, a licence or an algorithm.
TICKET = (r"\b(?!(?:ADR|AES|AGPL|CVE|ES|GHSA|GPL|GPT|HTTP|ISO|LGPL|MD|PEP|PROJECT|REQ|RFC|RSA|SHA|TLS|UTF|WCAG)-)"
          r"[A-Z]{2,5}-\d+\b")
# A ticket that only labels the line that follows it.
LABEL = re.compile(rf"^(?:\[{TICKET}\]:?|{TICKET}:)\s+")
# Brackets that hold references and nothing else; the first number is the pull request.
REFERENCE = re.compile(rf"\((?:(?:{TICKET})[,;]? +)*#(\d+)(?:[,;]? +(?:#\d+|{TICKET}))*\)[.!?;]?\s*$")
DATE = r"\b20\d\d-\d\d(?:-\d\d)?\b"
COMMIT = r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"
PERSON = r"(?<![\w./])@[A-Za-z\d][\w-]*"
EMOJI = "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]"
# A model, not the agent that runs it: an agent's name says where the change is seen.
MODEL = r"(?i:\b(?:gpt-?\d[\w.]*|(?:claude|gemini|opus|sonnet|haiku)[ -]\d+(?:\.\d+)?)\b)"
BANNED = {"a ticket": TICKET, "a date": DATE, "a commit": COMMIT, "a person": PERSON, "an emoji": EMOJI,
          "bold text": r"\*\*|__", "a model": MODEL, "an address": r"https?://"}
# The end of a sentence. A lower case letter may start the next one, except after an abbreviation or a semicolon.
END = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bcf)[.!?](?=\s|$)|;(?=\s+[A-Z`]|\s*$)")
# Where a sentence that is too long is cut, the best place first.
PAUSES = ("; ", ": ", r" \(", ", (?:so|but|which|because|while|when|where|not|never|instead|including|even|since|unless) ",
          ", ")
# A first word that is a name keeps its small letter: iOS, setup.py, max_age.
NAME = re.compile(r"[a-z]\S*(?:[A-Z_=]|\.\w)")


def github_page(origin):
    """The https address of a GitHub repository from any form of its origin, or "". A password in it is left behind."""
    found = re.fullmatch(r"(?:\w+://(?:[^@/]*@)?|[^@/:]+@)(?:ssh\.|www\.)?github\.com(?::\d+)?[:/]"
                         r"([\w.-]+)/([\w.-]+?)(?:\.git)?/?", origin.strip())
    return f"https://github.com/{found[1]}/{found[2]}" if found else ""


def _entries(section):
    """[(the heading above, the whole text)] of each first-level line. Nested lines, code and comments are left out."""
    found, heading, block = [], "", ""
    reading = blank = False
    for line in re.sub(r"(?ms)^<!--.*?-->", "", section).splitlines():
        fence = re.match(r"\s*(?:[-*+] +)?(`{3,}(?=[^`]*$)|~{3,})", line)
        if block or fence:
            # Only a fence of the same kind, as long or longer, closes the block.
            closes = block and fence and fence[1].startswith(block)
            block = "" if closes else block or fence[1]
        elif re.match(r"#{1,6} ", line):
            heading, reading = re.sub(r"[^\w ]", "", line).strip().lower(), False
        elif re.match(r"[-*+] ", line):
            found.append([heading, line[2:].strip()])
            reading = True
        elif not line.strip():
            blank = True
            continue
        elif re.match(r"\s+(?:[-*+]|\d+[.)]) ", line) or blank and not line[0].isspace():
            # A nested line, or a paragraph of its own, is not part of the line above.
            reading = False
        elif reading:
            found[-1][1] += " " + line.strip()
        blank = False
    return [tuple(entry) for entry in found]


def _replaced(pattern, by, text):
    """Replace a pattern everywhere but in code, where every letter counts."""
    return re.sub(rf"(?P<code>{CODE})|{pattern}", lambda match: match["code"] or match.expand(by), text)


def _masked(text):
    """The same text, each letter in its place, with code and the inside of brackets hidden: no pause is seen there."""
    text = re.sub(CODE, lambda match: "`" + "x" * (len(match[0]) - 1), text)
    seen, depth = [], 0
    for letter in text:
        depth -= letter == ")" and depth > 0
        seen.append("x" if depth else letter)
        depth += letter == "("
    return "".join(seen)


def _plain(text, page):
    """One line of text without bold, emoji and links; a pull request of this repository becomes its number."""
    text = re.sub(r"\s+", " ", _replaced(rf"\*\*|__|{EMOJI}", "", text)).strip()
    text = _replaced(r"!?\[(?P<label>[^\[\]]*)\]\([^()]*\)", r"\g<label>", text)
    if page:
        text = _replaced(rf"{re.escape(page)}/pull/(?P<number>\d+)", r"#\g<number>", text)
    return LABEL.sub("", text)


def _number(text, cut):
    """The pull request in brackets that ends the first sentence, else the whole line; "" when that is not certain."""
    stop = END.search(_masked(text))
    for part in (text[:stop.end()] if stop else text, text):
        found = REFERENCE.search(part)
        if found and not (cut and len(set(re.findall(r"#(\d+)", text))) > 1):
            return found[1]
    return ""


def _sentence(text):
    """The first sentence with its capital and full stop, and whether it was cut to fit in the longest line."""
    text = _replaced(rf"\s*\([^()]*(?:{TICKET}|{DATE}|{COMMIT}|{PERSON}|#\d+)[^()]*\)", "", LABEL.sub("", text)).strip()
    if stop := END.search(_masked(text)):
        text = text[:stop.start()]
    cut = len(text) >= LONGEST
    if cut:
        # The best pause that leaves enough to be understood; without one, the last whole word.
        seen = _masked(text)[:LONGEST - 1]
        places = [max((match.start() for match in re.finditer(pause, seen)), default=0) for pause in PAUSES]
        text = text[:next((place for least in (40, 20) for place in places if place >= least), seen.rfind(" "))]
    text = text.rstrip(" ,;:.")
    if text and not NAME.match(text):
        text = text[0].upper() + text[1:]
    return text + "." if text else "", cut


def _last(page, tag, before):
    """The line that ends every note: the comparison with the version before, or the history of the first one."""
    return f"**Full Changelog**: {page}/" + (f"compare/{before}...{tag}" if before else f"commits/{tag}") if page else ""


def notes(page, tag, before, section, tell=lambda said: None):
    """The release notes of `tag` from its changelog section; `before` is the tag before it, None for the first one."""
    kept, inner = {kind: [] for kind in SECTIONS}, False
    entries = _entries(section)
    if section.strip() and not entries:
        tell("no line of the section starts with '- '")
    for heading, text in entries:
        # What kind of change it is: its own first word, else the heading above it.
        text = _plain(text, page)
        word = PREFIX.match(text)
        said = (word[1] or word[2]).lower() if word else heading
        if said in INNER:
            inner = True
            continue
        rest = text[word.end():] if word else text
        if said in GONE and not rest.lower().startswith(said):
            rest = f"{said}: {rest}"
        # One sentence, and the pull request when it is certain.
        words, cut = _sentence(rest)
        number = _number(rest, cut) if page else ""
        kind = KINDS.get(said, "Improved")
        line = f"- {kind}: {words}" + (f" ({page}/pull/{number})" if number else "")
        # A line that does not fit is left out, never without a word.
        if line in kept[kind]:
            continue
        if wrong := _wrong(line, page):
            tell(f"left out, {wrong}")
        elif sum(map(len, kept.values())) == MOST:
            tell(f"left out, more than {MOST} lines: {line}")
        else:
            kept[kind].append(line)
            if cut:
                tell(f"cut to {LONGEST} characters: {line}")
    if inner and not any(kept.values()):
        kept["Improved"].append("- Improved: Tests, documents and dependencies.")
    parts = [f"{SECTIONS[kind]}\n\n" + "\n".join(lines) for kind, lines in kept.items() if lines]
    text = "\n\n".join(filter(None, [*parts, _last(page, tag, before)]))
    return text + "\n" if text else ""


def _wrong(line, page):
    """What keeps one line out of the format, or ""."""
    found = LINE.fullmatch(line)
    if not found:
        return f"not a line of the format: {line}"
    _, words, link = found.groups()
    seen = _masked(words)
    if len(words) > LONGEST:
        return f"{len(words)} characters, {LONGEST} at most: {line}"
    if not words.endswith(".") or len(END.findall(seen)) != 1:
        return f"not one sentence with its full stop: {line}"
    if words[0].islower() and not NAME.match(words):
        return f"no capital: {line}"
    if link and not (page and link.startswith(f"{page}/pull/")):
        return f"a link to somewhere else: {line}"
    bare = re.sub(CODE, "`x`", words)
    return next((f"{name} ('{hit[0]}'): {line}" for name, pattern in BANNED.items() if (hit := re.search(pattern, bare))), "")


def problems(text, page, tag, before):
    """What does not follow the format in a whole note; an empty list when all of it does."""
    lines = [line for line in text.strip().split("\n") if line.strip()]
    last, wrong = _last(page, tag, before), []
    if last and (not lines or lines.pop() != last):
        wrong.append(f"the last line must be: {last}")
    titles, under, section = list(SECTIONS.values()), {}, None
    for line in lines:
        if line in titles:
            if section and titles.index(line) <= titles.index(section):
                wrong.append(f"{line} is twice or out of order")
            section = line
            under.setdefault(line, 0)
        elif said := _wrong(line, page):
            wrong.append(said)
        elif section != SECTIONS[LINE.fullmatch(line)[1]]:
            wrong.append(f"under {section}: {line}")
        else:
            under[section] += 1
    wrong += [f"{title} is empty" for title, count in under.items() if not count]
    count = sum(line.startswith("- ") for line in lines)
    return wrong + ([f"{count} lines, {MOST} at most"] if count > MOST else [])
