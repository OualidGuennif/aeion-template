#!/usr/bin/env python3
"""What the public docs tell a reader to run or click exists: each tool path, each action of the tools that take one,
and each #section a relative link names. Offline; nothing a doc names is executed beyond --help."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
DOCS = [path for name in ("README.md", "command.md", "Workflow_Agent.md", "CONTRIBUTING.md", "AGENTS.md",
                          "knowledge/operations/getting-started.md", "knowledge/operations/setups.md",
                          "knowledge/operations/template-update.md", "knowledge/operations/loops.md",
                          "knowledge/components/framework-mode.md")
        if (path := ROOT / name).is_file()]
TOOL = re.compile(r"(?<![\w./>-])(?:tools|loops)/[\w./-]*\w")
# These tools take an action as their first word; a doc that names a wrong one sends the reader to an error.
ACTIONS = re.compile(r"(tools/aeion-settings|tools/framework/serve|tools/framework/axiom-api|tools/aeion-pack) +"
                     r"([a-z][a-z-]*(?:\|[a-z][a-z-]*)*)")
FENCE = re.compile(r"^```.*?^```", re.M | re.S)
LINK = re.compile(r"\]\(([^)\s]+)\)")


def code(text):
    """The commands of a doc: its fenced blocks and its inline code."""
    inline = re.findall(r"`([^`\n]+)`", FENCE.sub("", text))
    return FENCE.findall(text) + inline


def slug(heading):
    """The anchor GitHub gives a heading."""
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).replace("`", "").strip().lower()
    return re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")


def anchors(path):
    return {slug(heading) for heading in re.findall(r"^#{1,6} +(.+)$", FENCE.sub("", path.read_text(encoding="utf-8")), re.M)}


class PublicDocsTests(unittest.TestCase):
    def test_every_tool_a_doc_names_exists(self):
        missing = sorted({f"{doc.relative_to(ROOT)}: {name}" for doc in DOCS for part in code(doc.read_text(encoding="utf-8"))
                          for name in TOOL.findall(part)
                          # A .jsonl is what a tool writes later, not something a reader opens.
                          if not name.endswith(".jsonl") and not (ROOT / name).exists()})
        self.assertEqual(missing, [])

    def test_every_action_a_doc_names_is_accepted(self):
        named = {(tool, action) for doc in DOCS for part in code(doc.read_text(encoding="utf-8"))
                 for tool, actions in ACTIONS.findall(part) for action in actions.split("|")}
        self.assertTrue(named)
        for tool, action in sorted(named):
            with self.subTest(command=f"{tool} {action}"):
                done = subprocess.run([sys.executable, str(ROOT / tool), action, "--help"], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_every_section_a_doc_links_to_exists(self):
        broken = []
        for doc in DOCS:
            for target in LINK.findall(doc.read_text(encoding="utf-8")):
                path, _, anchor = target.partition("#")
                page = (doc.parent / path).resolve() if path else doc
                if anchor and "://" not in target and page.suffix == ".md" and page.is_file() and anchor not in anchors(page):
                    broken.append(f"{doc.relative_to(ROOT)}: {target}")
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
