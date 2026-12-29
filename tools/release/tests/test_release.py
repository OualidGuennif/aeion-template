#!/usr/bin/env python3
"""Run the real release tool on disposable plain folders (no git needed)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import isolated_git  # noqa: E402, F401

TOOL = Path(__file__).resolve().parents[1] / "release"
REPO = TOOL.parents[2]
sys.path.insert(0, str(REPO / ".claude/hooks"))
from aeion_settings import fingerprint  # noqa: E402
HEAD = "# Changelog\n\n## [Unreleased]\n"
# Text that names the headings: a sentence, which is text, and an example, which is refused.
INTRO = "# Changelog\n\nA change adds its line under `## [Unreleased]`, above ## [1.2.0] - 2026-10-01.\n\n"
EXAMPLE = "```text\n ## [Unreleased]\n - Added: x.\n ## [9.9.9] - 2026-01-01\n```\n\n"
OLD = "\n## [1.2.0] - 2026-10-01\n\n- Old.\n"
# The same example with its headings at the margin, where only Markdown's rules tell them from real ones.
SHOWN = "## [Unreleased]\n- Added: x.\n"
EXAMPLES = (f"```text\n{SHOWN}```\n", f"  ```text\n{SHOWN}  ```\n", f"   ~~~~\n~~~\n{SHOWN}~~~~~\n",
            f"- ```sh\n  x\n  ```\n\n```\n{SHOWN}```\n", f"- Item.\n  ```\n{SHOWN}```\n", f"<!--\n{SHOWN}-->\n")
# Code and HTML blocks that hold a '## ' line and look closed before it when fences are only counted.
BLOCKS = ("~~~~\n~~~\n## x\n~~~~\n", "```\n```text\n## x\n```\n", "```\n    ```\n## x\n```\n", "<!--\n## x\n-->\n")


def load_tool():
    """The tool as a module, for a test that asks its functions or breaks its file operations."""
    loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOL))
    tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
    with mock.patch.object(sys, "dont_write_bytecode", True):
        loader.exec_module(tool)
    return tool


class ReleaseTests(unittest.TestCase):
    TASKS = "# Current work\n\nHeader.\n\n## My task — ACTIVE\n- State: mine.\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.next = self.root / ".VERSION.next"

    def release(self, *args):
        return subprocess.run([sys.executable, str(TOOL), "--root", str(self.root), "--date", "2026-10-28", *args],
                              capture_output=True, text=True, timeout=10)

    def write(self, version, changelog):
        (self.root / "VERSION").write_text(version)
        (self.root / "CHANGELOG.md").write_text(changelog)

    def state(self):
        return (self.root / "VERSION").read_text(), (self.root / "CHANGELOG.md").read_text()

    def files(self):
        return {str(path.relative_to(self.root)): path.read_text() for path in self.root.rglob("*") if path.is_file()}

    def refused(self, changelog, message, *args):
        """The command says why on the error output, prints nothing else and leaves every file as it was."""
        self.write("1.2.0\n", changelog)
        before = self.files()
        result = self.release(*(args or ["minor"]))
        self.assertEqual((result.returncode, result.stdout), (1, ""), result.stderr)
        self.assertTrue(result.stderr.startswith("FAIL "), result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.files(), before)

    def test_minor_release_dates_unreleased_and_keeps_history(self):
        self.write("1.2.0\n", HEAD + "\n### Added\n- Develop flow.\n\n## [1.2.0] - 2026-10-01\n\n- Old.\n")
        result = self.release("minor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "VERSION").read_text(), "1.3.0\n")
        self.assertEqual((self.root / "CHANGELOG.md").read_text(),
                         HEAD + "\n## [1.3.0] - 2026-10-28\n\n### Added\n- Develop flow.\n\n## [1.2.0] - 2026-10-01\n\n- Old.\n")
        self.assertTrue(result.stdout.startswith("Release v1.3.0\n\n### Added\n- Develop flow."))
        notes = self.release("--notes", "1.3.0")
        # The notes take their own format; the changelog keeps its lines.
        self.assertEqual((notes.returncode, notes.stdout, notes.stderr), (0, "## New\n\n- New: Develop flow.\n", ""))

    def test_notes_link_the_pull_request_and_the_version_before(self):
        # A repair of an older version stands above it: the version before is the next lower one, not the next line.
        self.write("1.3.0\n", HEAD + "\n## [1.2.1] - 2026-10-20\n\n- Fixed: a click is lost (#9).\n"
                   "\n## [1.3.0] - 2026-10-12\n\n- New: A page (#8)\n- Fixed: the AB-7 door\n" + OLD)
        plain = "## Bug fixes\n\n- Fixed: A click is lost.\n"
        self.assertEqual(self.release("--notes", "1.2.1").stdout, plain)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.assertEqual(self.release("--notes", "1.2.1").stdout, plain)
        # The origin's password stays where it is.
        subprocess.run(["git", "-C", str(self.root), "remote", "add", "origin", "https://name:word@github.com/octo/shop.git"],
                       check=True)
        page = "https://github.com/octo/shop"
        for version, lines, last in (
                ("1.2.1", f"## Bug fixes\n\n- Fixed: A click is lost. ({page}/pull/9)\n\n", "compare/v1.2.0...v1.2.1"),
                ("1.3.0", f"## New\n\n- New: A page. ({page}/pull/8)\n\n", "compare/v1.2.1...v1.3.0"),
                ("1.2.0", "## Improvements\n\n- Improved: Old.\n\n", "commits/v1.2.0")):
            result = self.release("--notes", version)
            self.assertEqual((result.returncode, result.stdout), (0, f"{lines}**Full Changelog**: {page}/{last}\n"))
            self.assertEqual("a ticket ('AB-7')" in result.stderr, version == "1.3.0", result.stderr)
        # A folder of its own inside that repository has no address.
        inner = self.root / "inner"
        inner.mkdir()
        for name in ("VERSION", "CHANGELOG.md"):
            (inner / name).write_text((self.root / name).read_text())
        self.assertEqual(self.release("--root", str(inner), "--notes", "1.2.1").stdout, plain)
        # Without git the notes are the same as in a plain folder.
        bare = subprocess.run([sys.executable, str(TOOL), "--root", str(self.root), "--notes", "1.2.1"], capture_output=True,
                              text=True, timeout=10, env={"PATH": str(inner)})
        self.assertEqual((bare.returncode, bare.stdout), (0, plain), bare.stderr)

    def test_major_and_patch_bumps(self):
        self.write("1.3.4\n", HEAD + "- Fix.\n")
        self.assertEqual(self.release("patch").returncode, 0)
        self.assertEqual((self.root / "VERSION").read_text(), "1.3.5\n")
        self.write("1.3.4\n", HEAD + "- Break.\n")
        self.assertEqual(self.release("major").returncode, 0)
        self.assertEqual((self.root / "VERSION").read_text(), "2.0.0\n")

    def test_refusals_change_nothing(self):
        self.write("1.2.0\n", HEAD + "\n## [1.2.0] - 2026-10-01\n\n- Old.\n")
        self.assertIn("no lines under", self.release("minor").stderr)
        self.assertEqual((self.root / "VERSION").read_text(), "1.2.0\n")
        self.write("v1.2\n", HEAD + "- Fix.\n")
        self.assertIn("not MAJOR.MINOR.PATCH", self.release("patch").stderr)
        self.assertEqual(self.release("--notes", "9.9.9").returncode, 1)
        # A repeated run never writes a second section for the same version.
        self.write("1.2.0\n", HEAD + "- Fix.\n\n## [1.3.0] - 2026-10-01\n\n- Cut.\n")
        self.assertIn("already has a section for 1.3.0", self.release("minor").stderr)
        self.assertEqual((self.root / "VERSION").read_text(), "1.2.0\n")
        for changelog, message in (
                # VERSION was put back the same day: the planned lines are not in the release that stands.
                (HEAD + "- Fix.\n\n## [1.3.0] - 2026-10-28\n\n- Cut.\n" + OLD, "already has a section for 1.3.0 and VERSION is at 1.2.0"),
                (HEAD + "\n## [1.3.0] - 2026-10-01\n\n- Cut.\n" + OLD, "restore the one of the two files that was changed"),
                (HEAD + "- Fix.\n" + OLD + "\n## [1.3.0] - 2026-10-28\n\n- Cut.\n", "already has a section for 1.3.0"),
                (HEAD + "- Fix.\n\n## [1.2.1] - 2026-10-02\n\n- Cut.\n" + OLD, "is at 1.2.1 and VERSION at 1.2.0"),
                (INTRO + EXAMPLE + OLD, "has 0 '## [Unreleased]' lines and needs one\n"),
                (HEAD + "- Fix:\n\n  ```\n## x\n  ```\n" + OLD, "line 6 may open a code or HTML block, so where '## [Unreleased]' starts"),
                ("```\n" + HEAD + "- Added: x.\n```\n" + OLD, "line 1 may open a code or HTML block")):
            self.write("1.2.0\n", changelog)
            self.assertIn(message, self.release("minor").stderr)
            self.assertEqual(self.state(), ("1.2.0\n", changelog))
        (self.root / "VERSION").unlink()
        missing = self.release("minor")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("FAIL VERSION and CHANGELOG.md", missing.stderr)

    def test_a_second_unreleased_line_is_refused_wherever_it_is(self):
        (self.root / "work").mkdir()
        (self.root / "work/current.md").write_text(self.TASKS)
        for example in (*EXAMPLES, SHOWN):
            for changelog in (f"# Changelog\n\n{example}\n## [Unreleased]\n\n- Real.\n{OLD}",
                              f"{HEAD}\n- Real:\n\n{example}{OLD}"):
                self.write("1.2.0\n", changelog)
                for option in ("minor", "--new-project"):
                    with self.subTest(changelog=changelog, option=option):
                        self.assertIn("has 2 '## [Unreleased]' lines and needs one; name the heading in backticks inside a "
                                      "sentence, or put the example in the pull request\n", self.release(option).stderr)
                        self.assertEqual(self.state(), ("1.2.0\n", changelog))
        self.assertEqual((self.root / "work/current.md").read_text(), self.TASKS)
        self.assertFalse((self.root / ".aeion-template").exists())

    def test_a_heading_named_in_the_text_is_not_a_heading(self):
        lines = "- Fix: the next line is text\n ## not a heading\n\n- ```x``` and `## [Unreleased]`.\n"
        self.write("1.2.0\n", INTRO + "## [Unreleased]\n\n" + lines + OLD)
        result = self.release("minor")
        self.assertEqual((result.returncode, result.stdout), (0, "Release v1.3.0\n\n" + lines), result.stderr)
        self.assertEqual(self.state(), ("1.3.0\n", INTRO + "## [Unreleased]\n\n## [1.3.0] - 2026-10-28\n\n" + lines + OLD))
        self.assertEqual(self.release("--notes", "1.3.0").stdout,
                         "## Improvements\n\n- Improved: ```x``` and `## [Unreleased]`.\n\n"
                         "## Bug fixes\n\n- Fixed: The next line is text ## not a heading.\n")
        self.assertEqual(self.release("--notes", "1.2.0").stdout, "## Improvements\n\n- Improved: Old.\n")
        for version in ("9.9.9", "Unreleased"):
            self.assertIn(f"has no section for {version}", self.release("--notes", version).stderr)
        # The same names in a code block, above the heading or under it, are refused.
        self.refused(INTRO + EXAMPLE + "## [Unreleased]\n\n" + lines + OLD, "line 5 may open a code or HTML block")
        self.refused(INTRO + "## [Unreleased]\n\n- Fix:\n\n```\n ## not a heading\n```\n" + OLD,
                     "line 9 may open a code or HTML block")

    def test_a_section_with_a_code_or_html_block_is_refused(self):
        # The last two have no '## ' line at the margin: refused as well, the tool does not parse Markdown.
        for block in (*BLOCKS, "```\n ## x\n```\n", "```\nx\n```\n"):
            with self.subTest(block=block):
                self.refused(HEAD + "\n" + block + "\n- Last.\n" + OLD, "line 5 may open a code or HTML block")
                self.refused(HEAD + "\n## [1.3.0] - 2026-10-01\n\n" + block + "\n- Last.\n" + OLD,
                             "line 7 may open a code or HTML block, so where '## [1.3.0] - 2026-10-01' starts", "--notes", "1.3.0")

    def test_a_block_above_the_heading_is_refused_by_every_command(self):
        # What --new-project would touch: the task list and, in the template, its own specification.
        (self.root / "work").mkdir()
        (self.root / "work/current.md").write_text(self.TASKS)
        (self.root / "knowledge/spec").mkdir(parents=True)
        for name in ("spec.json", "axiom.lock.json"):
            if (shipped := REPO / "knowledge/spec" / name).exists():
                (self.root / "knowledge/spec" / name).write_text(shipped.read_text())
        for block in (*BLOCKS, EXAMPLE):
            changelog = f"# Changelog\n\n{block}\n## [Unreleased]\n\n- Last.\n{OLD}"
            for command in (["minor"], ["--notes", "1.2.0"], ["--new-project"]):
                with self.subTest(block=block, command=command):
                    self.refused(changelog, "line 3 may open a code or HTML block", *command)
        self.assertFalse((self.root / ".aeion-template").exists())

    def test_new_project_drops_a_block_under_the_heading(self):
        for block in BLOCKS:
            with self.subTest(block=block):
                self.write("1.2.0\n", HEAD + "\n" + block + "\n- Last.\n" + OLD)
                result = self.release("--new-project")
                self.assertEqual((result.returncode, self.state()), (0, ("0.1.0\n", HEAD)), result.stderr)

    def test_text_that_opens_no_block_and_blocks_of_older_sections_are_released(self):
        lines = "- Fix: a wrapped\n  line, then\n```x``` in the text.\n"
        for block in BLOCKS:
            with self.subTest(block=block):
                old = OLD + "\n" + block
                self.write("1.2.0\n", HEAD + "\n" + lines + old)
                result = self.release("minor")
                self.assertEqual((result.returncode, result.stdout), (0, "Release v1.3.0\n\n" + lines), result.stderr)
                self.assertEqual(self.state(), ("1.3.0\n", HEAD + "\n## [1.3.0] - 2026-10-28\n\n" + lines + old))
                self.assertEqual(self.release("--notes", "1.3.0").stdout,
                                 "## Bug fixes\n\n- Fixed: A wrapped line, then ```x``` in the text.\n")

    def test_the_next_release_can_read_the_changelog_of_this_repository(self):
        tool, file = load_tool(), REPO / "CHANGELOG.md"
        changelog = file.read_text(encoding="utf-8") if file.is_file() else ""
        found = sum(part[0].startswith(tool.UNRELEASED) for part in tool.sections(changelog))
        # A project may keep its changelog another way; the template itself has no such excuse.
        if found != 1 and not tool.template_clone(REPO):
            self.skipTest(f"this project has no CHANGELOG.md with exactly one '{tool.UNRELEASED}' line")
        try:
            tool.body(changelog, tool.only_section(changelog, tool.UNRELEASED, "CHANGELOG.md"))
        except ValueError as error:
            self.fail(f"the next release would be refused: {error}")

    def test_a_version_put_back_the_same_day_is_refused(self):
        self.write("1.2.0\n", HEAD + "\n- Fix.\n" + OLD)
        self.assertEqual(self.release("minor").returncode, 0)
        version, changelog = self.state()
        self.assertEqual((version, self.next.exists()), ("1.3.0\n", False))
        for put_back in (changelog, changelog.replace(HEAD, HEAD + "\n- Planned.\n")):
            with self.subTest(changelog=put_back):
                self.refused(put_back, "already has a section for 1.3.0 and VERSION is at 1.2.0")
                self.assertFalse(self.next.exists())

    def test_a_prepared_version_without_its_section_starts_over(self):
        # Of another version, or of this one when the run stopped before CHANGELOG.md.
        for prepared in ("1.2.1\n", "9.9.9\n", "1.3.0\n"):
            with self.subTest(prepared=prepared):
                self.write("1.2.0\n", HEAD + "\n- Fix.\n" + OLD)
                self.next.write_text(prepared)
                result = self.release("minor")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.state(), ("1.3.0\n", HEAD + "\n## [1.3.0] - 2026-10-28\n\n- Fix.\n" + OLD))
                self.assertFalse(self.next.exists())

    def test_a_prepared_version_never_resumes_another_section(self):
        for prepared, changelog in (("1.2.1\n", HEAD + "\n## [1.3.0] - 2026-10-28\n\n- Cut.\n" + OLD),
                                    ("1.3.0\n", HEAD + OLD + "\n## [1.3.0] - 2026-10-28\n\n- Cut.\n")):
            with self.subTest(prepared=prepared):
                self.next.write_text(prepared)
                self.refused(changelog, "already has a section for 1.3.0 and VERSION is at 1.2.0")
                self.assertEqual(self.next.read_text(), prepared)

    def test_a_release_stopped_another_day_is_finished_with_its_date(self):
        cut = "\n## [1.3.0] - 2026-10-01\n\n- Fix.\n" + OLD
        self.refused(HEAD + cut, "already has a section for 1.3.0 and VERSION is at 1.2.0")
        # A line added in between waits for the next release.
        for changelog in (HEAD + cut, HEAD + "\n- Later.\n" + cut):
            with self.subTest(changelog=changelog):
                self.write("1.2.0\n", changelog)
                self.next.write_text("1.3.0\n")
                result = self.release("minor")
                self.assertEqual((result.returncode, result.stdout), (0, "Release v1.3.0\n\n- Fix.\n"), result.stderr)
                self.assertEqual(self.state(), ("1.3.0\n", changelog))
                self.assertFalse(self.next.exists())

    def test_a_release_keeps_the_mode_of_both_files(self):
        self.write("1.2.0\n", HEAD + "\n- Fix.\n" + OLD)
        modes = {"VERSION": 0o640, "CHANGELOG.md": 0o604}
        for name, mode in modes.items():
            (self.root / name).chmod(mode)
        self.assertEqual(self.release("minor").returncode, 0)
        self.assertEqual({name: (self.root / name).stat().st_mode & 0o777 for name in modes}, modes)

    def test_a_run_stopped_anywhere_is_finished_by_the_same_command(self):
        tool = load_tool()

        def run(option, broken=lambda call: False):
            """One run in which the numbered file operations that match fail. Returns code, output and their number."""
            calls = []

            def guarded(operation, real):
                def call(*args, **kwargs):
                    calls.append(operation)
                    if broken(len(calls)):
                        if operation == "fdopen":
                            os.close(args[0])
                        raise OSError(28, "No space left on device")
                    return real(*args, **kwargs)
                return call
            output = io.StringIO()
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(tool.tempfile, "mkstemp", guarded("mkstemp", tempfile.mkstemp)))
                for name in ("fdopen", "fsync", "chmod", "replace", "unlink"):
                    stack.enter_context(mock.patch.object(tool.os, name, guarded(name, getattr(os, name))))
                stack.enter_context(contextlib.redirect_stdout(output))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                code = tool.main([option, "--root", str(self.root), "--date", "2026-10-28"])
            return code, output.getvalue(), len(calls)

        def files():
            return {name: path.read_text() for name in ("VERSION", "CHANGELOG.md", "work/current.md", ".aeion-template")
                    if (path := self.root / name).exists()}

        def start():
            self.write("1.2.0\n", HEAD + "\n- Fix.\n" + OLD)
            (self.root / "work/current.md").unlink(missing_ok=True)
            (self.root / ".aeion-template").unlink(missing_ok=True)
            self.next.unlink(missing_ok=True)

        # Each file takes five operations; a release ends with one more, the rename of .VERSION.next.
        for option, expected in (("minor", 11), ("--new-project", 20)):
            start()
            before = files()
            code, message, operations = run(option)
            after = files()
            self.assertEqual((code, operations), (0, expected))
            for first in range(1, operations + 1):
                # The operation fails once, or it and all that follow fail, the clean-up included.
                for broken in (lambda call: call == first, lambda call: call >= first):
                    start()
                    self.assertEqual(run(option, broken)[0], 1)
                    if broken(operations + 1):
                        self.assertFalse(option == "--new-project" and self.next.exists())
                    else:
                        # After one failure, .VERSION.next stays only for a release whose CHANGELOG.md is already written.
                        cut = option == "minor" and files()["CHANGELOG.md"] == after["CHANGELOG.md"]
                        self.assertEqual(self.next.exists(), cut)
                    for name, text in files().items():
                        self.assertIn(text, (before.get(name), after[name]))
                    self.assertEqual(run(option)[:2], (0, message))
                    self.assertEqual(files(), after)
                    self.assertFalse(self.next.exists())

    def test_new_project_opens_the_adapt_task_and_keeps_yours(self):
        # A project's own spec and docs are never the reset's to touch.
        (self.root / "knowledge/spec").mkdir(parents=True)
        (self.root / "knowledge/spec/spec.json").write_text('{"kept": true}')
        tasks = self.root / "work/current.md"
        # A fresh copy has no task list; a session may have created an empty one, or a person may have added a task.
        for before in (None, "# Current work\n\nHeader.\n", self.TASKS):
            with self.subTest(before=before):
                self.write("1.4.0\n", INTRO + "## [Unreleased]\n\n## [1.4.0] - 2026-10-28\n\n- Old.\n")
                (self.root / ".aeion-template").unlink(missing_ok=True)
                tasks.unlink(missing_ok=True)
                if before:
                    tasks.write_text(before)
                first = self.release("--new-project")
                self.assertEqual(first.returncode, 0, first.stderr)
                written = tasks.read_text()
                self.assertTrue(written.startswith("# Current work\n\n"))
                self.assertIn("\n\n## Adapt Æion Template to this project — ACTIVE\n- Owner decision: 2026-10-28, started", written)
                self.assertNotIn("<date>", written)
                if before == self.TASKS:
                    self.assertTrue(written.endswith("\n\n## My task — ACTIVE\n- State: mine.\n"), written)
                self.assertEqual(self.state(), ("0.1.0\n", INTRO + "## [Unreleased]\n"))
                # template-update reads the template release from the marker, never from the application's VERSION.
                self.assertEqual((self.root / ".aeion-template").read_text(), "v1.4.0\n")
                # A second run changes nothing.
                self.assertEqual(self.release("--new-project").returncode, 0)
                self.assertEqual(tasks.read_text(), written)
                self.assertEqual((self.root / ".aeion-template").read_text(), "v1.4.0\n")
                # The entry the tool writes passes the check every commit runs.
                checked = subprocess.run([sys.executable, str(TOOL.parents[1] / "knowledge/knowledge-check"), "--root",
                                          str(self.root)], capture_output=True, text=True, timeout=10)
                self.assertNotIn("work/current.md", checked.stdout if before != self.TASKS else "")
        self.assertEqual((self.root / "knowledge/spec/spec.json").read_text(), '{"kept": true}')

    def test_new_project_does_not_inherit_the_preferences_of_the_templates_owner(self):
        path = self.root / "knowledge/policies/owner-preferences.md"
        path.parent.mkdir(parents=True)
        head = "---\ntitle: x\n---\n\n# The owner's preferences\n\nOne line each.\n\n"
        path.write_text(head + "## Workflow\n\n- Mine (chat, 2026-12-01)\n- Two\n  lines\n\n## UI\n\n- (none yet)\n")
        self.write("1.4.0\n", INTRO + "## [Unreleased]\n")
        self.assertEqual(self.release("--new-project").returncode, 0)
        self.assertEqual(path.read_text(), head + "## Workflow\n\n- (none yet)\n\n## UI\n\n- (none yet)\n")
        # What the project's own owner wrote since is never dropped by a second run.
        path.write_text(head + "## Workflow\n\n- Theirs\n")
        self.assertEqual(self.release("--new-project").returncode, 0)
        self.assertIn("- Theirs", path.read_text())

    def test_new_project_does_not_inherit_the_rules_of_the_template(self):
        folder, shipped = self.root / "knowledge/spec", TOOL.parents[2] / "knowledge/spec"
        if not (shipped / "axiom.lock.json").exists():
            self.skipTest("this project was made from the template: its rules are already gone")
        folder.mkdir(parents=True)
        spec, lock = (json.loads((shipped / name).read_text()) for name in ("spec.json", "axiom.lock.json"))
        edited = dict(spec, project=dict(spec["project"], description="Ours now."))

        def kept(spec, lock, fresh=True):
            self.write("1.4.0\n", HEAD)
            (folder / "spec.json").write_text(json.dumps(spec))
            (folder / "axiom.lock.json").write_text(json.dumps(lock))
            if fresh:
                (self.root / ".aeion-template").unlink(missing_ok=True)
            result = self.release("--new-project")
            self.assertEqual(result.returncode, 0, result.stderr)
            return sorted(path.name for path in folder.iterdir())
        both = ["axiom.lock.json", "spec.json"]
        self.assertEqual(kept(spec, lock), [])
        self.assertEqual(kept(edited, lock), both, "a file its lock does not vouch for was changed by someone")
        self.assertEqual(kept(edited, dict(lock, spec_sha256=fingerprint(edited))), both, "changed, with its lock")
        self.assertEqual(kept(spec, dict(lock, spec_path="other.json")), both, "a lock that names another file")
        # After the first run the project is yours, whatever its files say.
        self.assertEqual(kept(spec, lock, fresh=False), both)

    def test_new_project_refuses_in_the_template_clone(self):
        self.write("1.4.0\n", HEAD)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "remote", "add", "origin",
                        "https://github.com/OualidGuennif/aeion-template.git"], check=True)
        # A clone made before the rename keeps the old origin until its owner changes it.
        for origin in ("https://github.com/OualidGuennif/aeion-template.git", "git@github.com:OualidGuennif/aeion-factory.git"):
            subprocess.run(["git", "-C", str(self.root), "remote", "set-url", "origin", origin], check=True)
            result = self.release("--new-project")
            self.assertEqual(result.returncode, 1, origin)
            self.assertIn("own clone", result.stderr)
            self.assertEqual((self.root / "VERSION").read_text(), "1.4.0\n")
            self.assertFalse((self.root / ".aeion-template").exists())


if __name__ == "__main__":
    unittest.main()
