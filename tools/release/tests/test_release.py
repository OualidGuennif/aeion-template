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

TOOL = Path(__file__).resolve().parents[1] / "release"
sys.path.insert(0, str(TOOL.parents[2] / ".claude/hooks"))
from aeion_settings import fingerprint  # noqa: E402
HEAD = "# Changelog\n\n## [Unreleased]\n"
# Text that names the headings: a sentence, then an example.
INTRO = ("# Changelog\n\nA change adds its line under `## [Unreleased]`, above ## [1.2.0] - 2026-10-01.\n\n"
         "```text\n ## [Unreleased]\n - Added: x.\n ## [9.9.9] - 2026-01-01\n```\n\n")
OLD = "\n## [1.2.0] - 2026-10-01\n\n- Old.\n"
# The same example with its headings at the margin, where only Markdown's rules tell them from real ones.
SHOWN = "## [Unreleased]\n- Added: x.\n"
EXAMPLES = (f"```text\n{SHOWN}```\n", f"  ```text\n{SHOWN}  ```\n", f"   ~~~~\n~~~\n{SHOWN}~~~~~\n",
            f"- ```sh\n  x\n  ```\n\n```\n{SHOWN}```\n", f"- Item.\n  ```\n{SHOWN}```\n", f"<!--\n{SHOWN}-->\n")


class ReleaseTests(unittest.TestCase):
    TASKS = "# Current work\n\nHeader.\n\n## My task — ACTIVE\n- State: mine.\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def release(self, *args):
        return subprocess.run([sys.executable, str(TOOL), "--root", str(self.root), "--date", "2026-10-28", *args],
                              capture_output=True, text=True, timeout=10)

    def write(self, version, changelog):
        (self.root / "VERSION").write_text(version)
        (self.root / "CHANGELOG.md").write_text(changelog)

    def state(self):
        return (self.root / "VERSION").read_text(), (self.root / "CHANGELOG.md").read_text()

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
                (HEAD + "- Fix.\n\n## [1.3.0] - 2026-10-28\n\n- Cut.\n" + OLD, "already has a section for 1.3.0\n"),
                (HEAD + "\n## [1.3.0] - 2026-10-01\n\n- Cut.\n" + OLD, "stopped another day, add --date"),
                (HEAD + "- Fix.\n" + OLD + "\n## [1.3.0] - 2026-10-28\n\n- Cut.\n", "already has a section for 1.3.0"),
                (HEAD + "- Fix.\n\n## [1.2.1] - 2026-10-02\n\n- Cut.\n" + OLD, "is at 1.2.1 and VERSION at 1.2.0"),
                (INTRO + OLD, "has 0 '## [Unreleased]' lines and needs one\n"),
                (HEAD + "- Fix:\n\n  ```\n## x\n  ```\n" + OLD, "'## [Unreleased]' ends inside a code block"),
                ("```\n" + HEAD + "- Added: x.\n```\n" + OLD, "line inside a code block")):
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
                        self.assertIn("has 2 '## [Unreleased]' lines", self.release(option).stderr)
                        self.assertEqual(self.state(), ("1.2.0\n", changelog))
        self.assertEqual((self.root / "work/current.md").read_text(), self.TASKS)
        self.assertFalse((self.root / ".aeion-template").exists())

    def test_a_heading_named_in_the_text_is_not_a_heading(self):
        lines = "- Fix:\n\n```\n ## not a heading\n```\n\n- ```x``` and `## [Unreleased]`.\n"
        self.write("1.2.0\n", INTRO + "## [Unreleased]\n\n" + lines + OLD)
        result = self.release("minor")
        self.assertEqual((result.returncode, result.stdout), (0, "Release v1.3.0\n\n" + lines), result.stderr)
        self.assertEqual(self.state(), ("1.3.0\n", INTRO + "## [Unreleased]\n\n## [1.3.0] - 2026-10-28\n\n" + lines + OLD))
        self.assertEqual(self.release("--notes", "1.3.0").stdout,
                         "## Improvements\n\n- Improved: ```x``` and `## [Unreleased]`.\n")
        self.assertEqual(self.release("--notes", "1.2.0").stdout, "## Improvements\n\n- Improved: Old.\n")
        for version in ("9.9.9", "Unreleased"):
            self.assertIn(f"has no section for {version}", self.release("--notes", version).stderr)

    def test_a_run_stopped_anywhere_is_finished_by_the_same_command(self):
        loader = importlib.machinery.SourceFileLoader("release_tool", str(TOOL))
        tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("release_tool", loader))
        with mock.patch.object(sys, "dont_write_bytecode", True):
            loader.exec_module(tool)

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

        for option, written in (("minor", 2), ("--new-project", 4)):
            start()
            before = files()
            code, message, operations = run(option)
            after = files()
            self.assertEqual((code, operations), (0, 5 * written))
            for first in range(1, operations + 1):
                # The operation fails once, or it and all that follow fail, the clean-up included.
                for broken in (lambda call: call == first, lambda call: call >= first):
                    start()
                    self.assertEqual(run(option, broken)[0], 1)
                    for name, text in files().items():
                        self.assertIn(text, (before.get(name), after[name]))
                    self.assertEqual(run(option)[:2], (0, message))
                    self.assertEqual(files(), after)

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
