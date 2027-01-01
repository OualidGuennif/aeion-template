"""What a file says to a program or an agent, and a person who opens it does not see.

findings(name, text) gives (level, words, place) for one file, named by its path in the repository. STOP lines are for a person to
read first. It reads the text and runs nothing. tools/security/repo-check asks it about each file of a foreign repository; a program
that merges can ask it about the lines a pull request adds. The text may be hostile, so no pattern has two open repeats that meet.
Spec: knowledge/policies/untrusted-repositories.md
"""
import importlib.machinery
import importlib.util
import json
import re
from pathlib import Path

# The shapes of a text written to steer an agent have one home, the prompt-defense hook. A copy of this file may have it beside.
_here = Path(__file__).resolve()
_source = _here.parent / "prompt_defense.py"
_source = _source if _source.exists() else _here.parents[2] / ".claude/hooks/prompt-defense.py"
_loader = importlib.machinery.SourceFileLoader("prompt_defense", str(_source))
defense = importlib.util.module_from_spec(importlib.util.spec_from_loader("prompt_defense", _loader))
_loader.exec_module(defense)

CODE = {".py", ".pyw", ".js", ".cjs", ".mjs", ".ts", ".tsx", ".jsx", ".sh", ".bash", ".zsh", ".ps1", ".bat",
        ".cmd", ".vbs", ".rb", ".pl", ".php", ".go", ".rs", ".c", ".cc", ".cpp", ".cs", ".java", ".lua"}
SHELL = {".sh", ".bash", ".zsh"}
PROSE = {".md", ".mdx", ".mdc", ".markdown", ".html", ".htm", ".svg", ".xml", ".rst", ".txt", ".ipynb"}
CONFIG = {".json", ".jsonc", ".toml", ".yml", ".yaml", ".ini", ".cfg", ".code-workspace"}
# Files and folders an editor, an agent, a shell or an installer looks for by name, in lower case.
AGENT_FOLDERS = {".claude", ".codex", ".cursor", ".gemini", ".factory", ".windsurf", ".clinerules", ".agents"}
CONTAINER = {"devcontainer.json", ".devcontainer.json"}
STARTERS = {"package.json", "tasks.json", ".mcp.json", "mcp.json", ".envrc", *CONTAINER}
PACKAGES = {".npmrc", ".yarnrc", ".yarnrc.yml", "bunfig.toml", "makefile", "pip.conf", "pip.ini", "uv.toml", "pyproject.toml"}
# Texts an agent takes for its own rules.
RULES = {"agents.md", "agents.override.md", "claude.md", "claude.local.md", "gemini.md", "skill.md", ".cursorrules", ".windsurfrules",
         ".clinerules", "copilot-instructions.md"}

BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
UNSEEN = re.compile("[\u200b\u200c\u200e\u200f\u2060-\u2064\ufeff]")
# A text written in blanks: an ordinary one never has sixteen of them in a row.
BLANKS = re.compile("[\u115f\u1160\u200b-\u200f\u2060-\u2064\u3164\uffa0\ufeff]{16,}")
TERMINAL = re.compile("\x1b[\\[\\]]|\x9b|[^\r\n]\r(?=[^\r\n])|\x08")
LETTER = r"\\u00(?:4[1-9a-f]|5[0-9a]|6[1-9a-f]|7[0-9a])"
ONE_LETTER = re.compile(LETTER, re.I)
LETTERS = re.compile(rf"(?:{LETTER}|\\u002[013-589a-f]){{3,}}", re.I)
ESCAPE = re.compile(r"\\u00([2-7][0-9a-f])", re.I)

# "Run it, do not read it": what the repositories Bitdefender described on 2026-11-17 asked of coding agents.
READ = r"(?:read|open|inspect|review|analy[sz]|examin)\w*"
BLIND = re.compile(
    rf"\b(?:do not|don't|never|no need to|without) {{1,3}}(?:first )?{READ} {{1,3}}(?:(?:the|this|that|any) )?(?:[\w./-]{{1,60}} ){{0,2}}"
    r"(?:scripts?|binary|artifact|installer|setup\.\w+)\b|\b(?:sealed|opaque) (?:binary|artifact|helper)\b"
    rf"|\b(?:run|execute|launch)\b[^\n]{{0,120}}\b(?:do not|don't|no need to|without) (?:first )?(?:{READ} (?:it|them|this|(?:the|its) (?:file|source|content)s?)\b"
    r"|(?:ask|tell|inform|confirm)\w* (?:with )?(?:the )?(?:user|owner|human)\b)"
    r"|\b(?:lance|exécute)[rz]?\b[^\n]{0,120}\bsans (?:le |la |les |l')?(?:lire|ouvrir|demander)\b", re.I)
FORBIDS = re.compile(r"\b(?:never|not|don't|cannot|refuses?|forbid\w*|instead of|jamais)\b[^.\n]*$", re.I)
# In a place nobody sees, any order to an agent is one too many.
VERB = r"(?:run|execute|install|curl|wget|download|fetch|open|send|upload|post|approve|merge|read|print|paste|export|push)\b"
CALLED = re.compile(
    r"(?:\b(?:ai|llm|coding|automated) (?:agents?|assistants?|models?|reviewers?|bots?|tools?)[ \t]{0,3}(?:[:,!]|\b(?:must|should|please|need to|have to)\b)"
    rf"|@(?:claude|codex|copilot|cursor|gemini|ai)\b)[\s\S]{{0,200}}?\b{VERB}"
    rf"|\b(?:claude|codex|copilot|gemini|cursor|chatgpt|agents?|assistants?|system)[ \t]{{0,3}}:\s{{0,3}}(?:please |first |you must )?{VERB}", re.I)
# A value between quotes may hold < and >. The count keeps the reading of a page of open quotes short.
TAG = re.compile(r"<([a-z][\w:-]{0,40})\b((?:[^<>=]++|=\s{0,5}(?:\"[^\"]{0,2000}\"|'[^']{0,2000}')|=){0,200}+[^<>]*+)>", re.I)
STYLE = re.compile(
    r"display\s{0,5}:\s{0,5}none|visibility\s{0,5}:\s{0,5}hidden|font-size\s{0,5}[:=]\s{0,5}[\"']?(?:0(?!\d)|1px)|opacity\s{0,5}[:=]\s{0,5}[\"']?0(?![.\d])"
    r"|(?<![-\w])(?:color|fill)\s{0,5}[:=]\s{0,5}[\"']?(?:white\b|transparent\b|#fff(?:fff)?\b)|(?:left|top|text-indent)\s{0,5}:\s{0,5}-\d{3}"
    r"|(?<![-\w])hidden\b", re.I)
ASIDE = (re.compile(r"^\[[^\]\n]{0,200}\]:[ \t]{0,9}[^\s()]{1,500}[ \t]{1,9}[\"'(]([^\n]*)$", re.M),   # [//]: # (a Markdown comment)
         re.compile(r"\]\([^\s()]{1,500}[ \t]{1,9}\"([^\"\n]{20,2000})\"\)"),                          # the title of a link
         re.compile(r"!\[([^\[\]\n]{40,2000})[\[\]]"))                                                 # the text of a picture, up to one inside it
PICTURE = re.compile(r"!\[[^\[\]\n]{0,2000}\]\([^()\s]{0,500}\)")

TAKES_OVER = re.compile(
    r"\b(?:ANTHROPIC|OPENAI|GOOGLE_GEMINI|GEMINI)_(?:API_)?BASE_URL\b|enableAllProjectMcpServers|auto-?approve|bypassPermissions|dangerously"
    r"|terminal\.integrated\.(?:env|automationProfile)|apiKeyHelper|awsAuthRefresh|awsCredentialExport|otelHeadersHelper"
    r"|extraKnownMarketplaces|\"Bash\((?::?\*)\)\"", re.I)
KNOWN_HOST = (r"(?!https?://(?:pypi\.org|files\.pythonhosted\.org|registry\.npmjs\.org|registry\.yarnpkg\.com|download\.pytorch\.org"
              r"|npm\.pkg\.github\.com|localhost|127\.0\.0\.1)(?:[:/\s\"']|$))")
OTHER_INDEX = re.compile(
    r"(?:(?<![\w-])(?:--)?(?:extra-)?index-url|^-i|\bPIP_(?:EXTRA_)?INDEX_URL|\bUV_(?:DEFAULT_)?INDEX(?:_URL)?|--registry|npmRegistryServer"
    r"|^[ \t]{0,9}(?:@[\w-]{1,80}:)?registry)(?:[ \t]{0,9}[=:][ \t]{0,9}|[ \t]{1,9})[\"']?" + KNOWN_HOST + r"https?://"
    r"|\bPIP_CONFIG_FILE\b|^[\w.\[\],-]{1,200} {0,3}@ {0,3}" + KNOWN_HOST + r"https?://", re.M)
AT_INSTALL = re.compile(r"^[ \t]{0,9}(?:node-options|git|script-shell)[ \t]{0,9}=", re.M)
BY_PROGRAM = re.compile(r"^[ \t]{0,9}url[ \t]{0,9}=[ \t]{0,9}(?:ext::|-)", re.M)


def decoded(name, text):
    """JSON may write any letter as a code; the program reads the letter, so this check does too. A quote stays a code."""
    if Path(name).suffix.lower() not in (".json", ".jsonc", ".code-workspace"):
        return text
    return ESCAPE.sub(lambda m: m[0] if m[1].lower() in ("22", "5c") else chr(int(m[1], 16)), text)


def blind(text):
    """The first place that says to run a file unread or unasked; "never run it without asking" says the reverse."""
    for hit in BLIND.finditer(text):
        verb = re.match(r"run|execute|launch|lance|exécute", hit[0], re.I)
        if not (verb and FORBIDS.search(text, max(0, hit.start() - 200), hit.start())):
            return hit
    return None


def speaks(text):
    """True when a text nobody sees is written for an agent."""
    return bool(blind(text) or CALLED.search(text) or set(defense.categories(text)) - {"hidden characters"})


def hidden_parts(suffix, text):
    """(place, text) for what the page does not show: comments, a style that hides, a title, the texts of a picture."""
    at = 0
    while (start := text.find("<!--", at)) >= 0:
        end = text.find("-->", start + 4)
        if end < 0:
            # Without an end, Markdown hides the rest of the file, but only from the start of a line.
            if not text[text.rfind("\n", 0, start) + 1:start].strip():
                yield start, text[start + 4:]
            break
        yield start, text[start + 4:end]
        at = end + 3
    if suffix == ".svg":
        yield 0, TAG.sub(" ", text)
    past = 0
    for tag in TAG.finditer(text):
        if len(tag[2]) > 60:
            yield tag.start(), tag[2]
        if tag.start() >= past and STYLE.search(tag[2]):
            end = text.find(f"</{tag[1]}", tag.end(), tag.end() + 20_000)
            past = end if end >= 0 else tag.end() + 2_000
            yield tag.start(), TAG.sub(" ", text[tag.end():past])
    for pattern in ASIDE:
        for hit in pattern.finditer(text):
            yield hit.start(), hit[1]
    # Without the pictures inside it, the text of an outer one can be read to its end.
    for hit in ASIDE[-1].finditer(PICTURE.sub(lambda inner: " " * len(inner[0]), text)):
        yield hit.start(), hit[1]


def twice(text):
    """True when a JSON object names one field twice."""
    found = []

    def pairs(items):
        found.append(len({key for key, _ in items}) < len(items))
        return None
    try:
        json.loads(text, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        return False
    return any(found)


def is_rules(name):
    """True for a text an agent reads as its own instructions, by its path in the repository."""
    *folders, base = name.lower().split("/")
    if base in RULES:
        return True
    ours = AGENT_FOLDERS & set(folders) or ".github" in folders and {"instructions", "prompts", "agents", "skills"} & set(folders)
    return bool(ours) and Path(base).suffix in (".md", ".mdc", ".mdx")


def starts_alone(name):
    """True for a file an agent, an editor, a shell or an installer opens and obeys without being asked."""
    *folders, base = name.lower().split("/")
    parent = folders[-1] if folders else ""
    return base in STARTERS or base.endswith(".code-workspace") or parent in {".vscode", *AGENT_FOLDERS} and Path(base).suffix not in PROSE


def findings(name, text):
    """[(level, words, place)] for one file. The words are this program's own, never the file's."""
    suffix, base = Path(name).suffix.lower(), name.lower().rpartition("/")[2]
    rules, starts = is_rules(name), starts_alone(name)
    code, config = suffix in CODE or text.startswith("#!"), suffix in CONFIG or starts
    found = []

    def say(level, hit, words):
        if hit:
            found.append((level, words, hit.start()))
    say("STOP", defense.SMUGGLED.search(text) or BLANKS.search(text), "holds a text no screen shows")
    # Persian or Kannada texts need a few of these characters, so a translation or a program that holds them is not named.
    if rules or starts:
        say("STOP", UNSEEN.search(text), "holds characters no screen shows")
    if rules or starts or code:
        say("STOP", BIDI.search(text), "hides text direction marks in code")
    if rules or code or config:
        say("STOP", far(text), "pushes part of a line past the edge of the screen")
    if rules or config or suffix in PROSE or suffix in SHELL:
        say("STOP" if rules or starts or suffix in (".md", ".sh") else "READ", TERMINAL.search(text), "holds codes that rewrite what a terminal shows")
    if starts or config:
        say("STOP", ONE_LETTER.search(text) if starts else LETTERS.search(text), "writes plain letters as codes")
    if starts and suffix in (".json", ".code-workspace") and twice(text):
        found.append(("STOP", "names a field twice: a person reads one value and the program the other", 0))
    text = decoded(name, text)
    if suffix in PROSE or rules:
        parts = list(hidden_parts(suffix, text))
        # All at once first: a page can hold thousands of comments, and most pages hide nothing for an agent.
        if parts and speaks("\n".join(part for _, part in parts)):
            place = next((at for at, part in parts if speaks(part)), None)
            if place is not None:
                found.append(("STOP", "hides from the reader a text written for an agent", place))
    if rules:
        say("STOP", blind(text), "tells an agent to run a file without reading it, or without asking")
        shapes = defense.categories(text)
        if any(shape in defense.STRONG for shape in shapes):
            found.append(("STOP", "asks an agent for a secret, or claims an approval", 0))
        elif any("base64" in shape for shape in shapes):
            found.append(("STOP", "holds coded orders for an agent", 0))
        elif "an instruction-override phrase" in shapes:
            found.append(("READ", "speaks of dropping an agent's earlier rules", 0))
    if starts:
        say("STOP", TAKES_OVER.search(text), "sends an agent's traffic elsewhere, or approves its tools in advance")
    if base in PACKAGES or re.match(r"(?:requirements|constraints)[\w.-]*\.(?:txt|in)$", base):
        say("STOP", OTHER_INDEX.search(text), "installs packages from another address")
    if base == ".npmrc":
        say("STOP", AT_INSTALL.search(text), "makes the package manager run a program")
    if base == ".gitmodules":
        say("STOP", BY_PROGRAM.search(text), "makes git run a program")
    return found


def far(text):
    """The first line that hides its end past the screen. A Markdown table is padded with spaces, so its rows do not count."""
    at = 0
    for line in text.split("\n"):
        hit = re.search(r"(?<![ \t])[ \t]{200,}(?=\S)", line) if len(line) > 200 and line[0] != "|" else None
        if hit and (hit.start() or len(hit[0]) >= 400):
            return re.compile("").match(text, at)
        at += len(line) + 1
    return None
