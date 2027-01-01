#!/usr/bin/env python3
"""Fixture tests for tools/osv/osv-scan, without network: all it decides around the scanner.

What needs the scanner itself is `tools/osv/osv-scan --self-test`, which CI runs before each scan.
Run with: python3 tools/osv/tests/test_osv_scan.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import isolated_git  # noqa: E402, F401

sys.dont_write_bytecode = True
LOADER = SourceFileLoader("osv_scan", str(ROOT / "tools/osv/osv-scan"))
osv = module_from_spec(spec_from_loader("osv_scan", LOADER))
LOADER.exec_module(osv)
TODAY = date(2027, 1, 10)
FLAW = {"ids": ["GHSA-x"], "aliases": ["CVE-1", "GHSA-x"], "max_severity": "7.5"}


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tree = Path(folder.name).resolve()

    def write(self, files):
        for path, text in files.items():
            (self.tree / path).parent.mkdir(parents=True, exist_ok=True)
            (self.tree / path).write_text(text, encoding="utf-8")
        return list(files)

    def inventory(self, files):
        return osv.inventory(self.tree, self.write(files))

    def refusal(self, call, *args):
        with self.assertRaises(osv.Refusal) as caught:
            call(*args)
        return str(caught.exception)


class Inventory(Fixture):
    def test_nothing_to_scan_is_refused(self):
        configuration = {"README.md": "x", "web/package.json": '{"type": "module"}', "go.mod": "module x\n\ngo 1.25\n",
                         "pom.xml": "<project/>", "pyproject.toml": "[tool.ruff]\nline-length = 120\n"}
        for files in ({}, configuration):
            self.assertIn("no dependency file", self.refusal(self.inventory, files))

    def test_every_kind_of_lockfile_is_scanned_wherever_it_lies(self):
        files = {"bun.lock": "", "a/deno.lock": "", "b/uv.lock": "", "requirements-dev.txt": "",
                 "c/dev-requirements.txt": "", "requirements/base.txt": "", "notes.txt": "",
                 "d/requirements.lock": "", "requirements-dev.lock": "",
                 "go.mod": "module x\nrequire a.b/c v1.0.0\n", "pom.xml": "<dependency>"}
        self.assertEqual(sorted(set(files) - {"notes.txt"}), sorted(self.inventory(files)[0]))

    def test_a_manifest_that_names_a_dependency_or_cannot_be_read_counts(self):
        for name, text in (("package.json", '{"devDependencies": {"a": "1"}}'), ("package.json", "{ broken"),
                           ("package.json", "[]"), ("pyproject.toml", '[project]\ndependencies = ["a"]\n'),
                           ("pyproject.toml", "= broken"), ("build.gradle.kts", ""), ("App.csproj", "")):
            with self.subTest(name=name, text=text):
                self.assertEqual([name], list(self.inventory({name: text})[1]))

    def test_only_the_packages_of_a_registry_are_looked_up_by_name(self):
        text = json.dumps({"dependencies": {"a": "^1", "ui": "workspace:*", "old": "npm:@real/b@2", "c": "catalog:",
                                            "g": "github:x/y"}})
        self.assertEqual({"a", "@real/b", "c"}, osv.wanted("package.json", text))
        self.assertIsNone(osv.wanted("package.json", '{"dependencies": {"ui": "workspace:*"}}'))

    def test_a_sibling_of_the_workspace_is_not_looked_up(self):
        files = {"apps/web/package.json": '{"dependencies": {"@x/ui": "*", "a": "^1"}}',
                 "packages/ui/package.json": '{"name": "@x/ui"}'}
        self.assertEqual({"a"}, self.inventory(files)[1]["apps/web/package.json"][1])

    def test_the_git_folder_of_a_hook_is_not_the_one_judged(self):
        subprocess.run(["git", "init", "-q", str(self.tree)], check=True)
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.tree / "elsewhere")}):
            self.assertEqual(str(self.tree), osv.git(self.tree, "rev-parse", "--show-toplevel").strip())

    def test_a_folder_without_git_is_refused(self):
        self.assertIn("needs a git repository", self.refusal(osv.git, self.tree, "ls-files"))


class Judge(Fixture):
    def answer(self, code, packages, scanned=("bun.lock",), manifests=None, text=None, errors="", entries=(),
               version="1"):
        """packages: {file: [package name, or (name, groups)]}; entries: [(file, id)]."""
        results = [{"source": {"path": str(self.tree / path)}, "packages": [
            {"package": {"name": item if isinstance(item, str) else item[0], "version": version},
             "groups": [] if isinstance(item, str) else item[1]} for item in items]}
            for path, items in packages.items()]
        text = json.dumps({"results": results}) if text is None else text
        entries = [{"file": file, "id": name} for file, name in entries]
        return osv.judge(code, text, errors, self.tree, list(scanned), manifests or {}, entries)

    def judge(self, *args, **options):
        return self.answer(*args, **options)[0]

    def test_a_scan_that_read_every_file_passes(self):
        self.assertEqual([], self.judge(0, {"bun.lock": ["a"]}))

    def test_every_other_exit_code_is_refused_with_its_word(self):
        for code, word in ((1, "vulnerability"), (127, "failed"), (128, "nothing was scanned"),
                           (129, "did not answer"), (130, "settings"), (2, "not an answer"), (-9, "not an answer")):
            with self.subTest(code=code):
                self.assertIn(word, self.judge(code, {"bun.lock": ["a"]})[0])

    def test_an_answer_that_cannot_be_read_is_refused_at_exit_0_and_1(self):
        outside = json.dumps({"results": [{"source": {"path": "/elsewhere/bun.lock"}, "packages": []}]})
        for text in ("", "{", "[]", "null", "{}", '{"results": null}', '{"results": [{}]}', outside):
            with self.subTest(text=text):
                for code in (0, 1):
                    self.assertEqual([f"osv-scanner exit {code}, but its answer is not readable"],
                                     self.judge(code, {}, text=text))

    def test_a_file_the_scanner_did_not_read_is_named(self):
        for read in ({"bun.lock": ["a"]}, {"bun.lock": ["a"], "deno.lock": []}):
            problems = self.judge(0, read, scanned=("bun.lock", "deno.lock"))
            self.assertEqual(1, len(problems))
            self.assertIn("deno.lock: the scanner read no package", problems[0])

    def test_a_scan_without_any_package_names_the_files(self):
        self.assertIn("bun.lock", self.judge(128, {}, text="")[1])

    def test_a_vulnerability_is_named_with_what_to_do(self):
        problems = self.judge(1, {"bun.lock": [("a", [FLAW])], osv.SEMGREP: [("b", [FLAW])]})
        self.assertIn("bun.lock: a 1: GHSA-x, CVE-1, severity 7.5: update the package, or add a dated", problems[1])
        self.assertIn("update the template, or add a dated entry for this file, with its reason", problems[2])

    def test_an_entry_accepts_its_advisory_in_its_own_file_only(self):
        both = {"bun.lock": [("a", [FLAW])], "app/bun.lock": [("a", [FLAW])]}
        for name in ("GHSA-x", "CVE-1"):
            self.assertEqual([], self.judge(1, {"bun.lock": [("a", [FLAW])]}, entries=[("bun.lock", name)]))
            # Exit 0 with a finding that no entry covers is refused like exit 1.
            for code, count in ((0, 1), (1, 2)):
                problems = self.judge(code, both, scanned=both, entries=[("bun.lock", name)])
                self.assertEqual(count, len(problems))
                self.assertTrue(problems[-1].startswith("app/bun.lock: a 1: GHSA-x"))
        entries = [("bun.lock", "GHSA-x"), ("app/bun.lock", "CVE-1")]
        self.assertEqual([], self.judge(1, both, scanned=both, entries=entries))

    def test_an_entry_for_another_advisory_accepts_nothing(self):
        self.assertIn("GHSA-x", self.judge(1, {"bun.lock": [("a", [FLAW])]}, entries=[("bun.lock", "GHSA-y")])[1])
        two = {"bun.lock": [("a", [FLAW, {"ids": ["GHSA-z"], "max_severity": ""}])]}
        problems = self.judge(1, two, entries=[("bun.lock", "GHSA-x")])
        self.assertEqual(2, len(problems))
        self.assertIn("GHSA-z", problems[1])

    def test_exit_1_without_a_finding_is_refused(self):
        self.assertEqual(["osv-scanner exit 1: but its answer names no vulnerability"],
                         self.judge(1, {"bun.lock": ["a"]}))

    def test_an_accepted_finding_hides_no_failure(self):
        accepted = {"packages": {"bun.lock": [("a", [FLAW])]}, "entries": [("bun.lock", "GHSA-x")]}
        for code in (127, 128, 129, 130, 2, -9):
            with self.subTest(code=code):
                self.assertIn(f"exit {code}:", self.judge(code, **accepted)[0])
        self.assertEqual(["osv-scanner reported a failure: Error: bom.json"],
                         self.judge(1, errors="Error: bom.json\n", **accepted))

    def test_an_entry_whose_file_is_not_scanned_is_refused(self):
        # A typo, a folder, a pattern and another spelling of the path are no file of the answer.
        for file in ("web/bun.lock", ".", "*.lock", "./bun.lock"):
            with self.subTest(file=file):
                self.assertIn(f"GHSA-x: {file} is not a file this scan reads",
                              self.judge(0, {"bun.lock": ["a"]}, entries=[(file, "GHSA-x")])[0])
        # A file the scanner reads and the tables do not know counts too.
        self.assertEqual([], self.judge(1, {"bun.lock": ["a"], "bom.json": [("b", [FLAW])]},
                                        entries=[("bom.json", "GHSA-x")]))

    def test_an_entry_that_matches_nothing_is_reported_and_passes(self):
        entries = [("bun.lock", "GHSA-x"), ("bun.lock", "GHSA-old")]
        problems, _, unused, _ = self.answer(1, {"bun.lock": [("a", [FLAW])]}, entries=entries)
        self.assertEqual(([], ["GHSA-old"]), (problems, [entry["id"] for entry in unused]))

    def test_a_requirements_line_without_a_version_is_named(self):
        good = ("six==1.17.0", "a.b_c[x, y] == 1!2.0.post1+cu124 ; python_version < '3.15'  # why", "", "# a word", "--index-url https://x.test/simple",
                "-c limits.txt", "six==1.17.0 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb", "-r base-requirements.txt", "--requirement=base-requirements.txt",
                "  --index-url https://x.test/simple", "# a word \\", "six==1.17.0 \\\n  # a word \\", "six==1.17.0 \\")
        bad = ("pyyaml", "pyyaml>5.0", "pyyaml>=5.1", "pyyaml<5.4", "pyyaml!=6.0", "pyyaml~=6.0", "pyyaml==5.*", "pyyaml===6.0", "pyyaml==6.0,>5", "pyyaml==6.0 six==1.17.0",
               "pyyaml @ git+https://x.test/y", "git+https://x.test/y", "https://x.test/y.whl", "./local", "-e .", "-e.", "--editable=.", "-r absent.txt", "-rabsent.txt",
               "-r ../app/other.txt", "pyyaml==${V}", "pyyaml \\\n    --hash=sha256:aa", "pyyaml \\\n  ==6.0 \\\n  ,>5",
               "  --editable .", "\t--requirement absent.txt", "  -r absent.txt", "--edit .", "--pre -e .", "--index-url https://x.test/simple --requirement absent.txt",
               "-r base-requirements.txt -e .")
        paths = self.write({"app/requirements.txt": "\n".join(good), "app/base-requirements.txt": "six==1.17.0", "uv.lock": "nothing of it is read here"})
        self.assertEqual([], osv.unpinned(self.tree, paths))
        for line in bad:
            with self.subTest(line=line):
                self.write({"app/requirements.txt": f"six==1.17.0 \\\n  --hash=sha256:aa\n{line}\nsix==1.17.0\n"})
                problems = osv.unpinned(self.tree, paths)
                self.assertEqual(1, len(problems), problems)
                self.assertTrue(problems[0].startswith("app/requirements.txt:3: no exact version"), problems)
        for text, line in (("six==1.17.0\n# a word \\\npyyaml>=5.0\n", 3), ("six==1.17.0\npyyaml>=5.0 \\", 2)):
            with self.subTest(text=text):
                self.write({"app/requirements.txt": text})
                self.assertEqual([f"app/requirements.txt:{line}"], [problem.split(": ")[0] for problem in osv.unpinned(self.tree, paths)])

    def test_a_long_line_of_a_requirements_file_is_read_in_time(self):
        for line in ("six" + " " * 200_000 + ">=1", "a" * 200_000, "-r" + " =" * 100_000, "six[" + "a, " * 70_000, "six==" + "1" * 200_000 + " " * 200_000 + "x"):
            with self.subTest(line=line[:9]):
                paths, start = self.write({"requirements.txt": line}), time.monotonic()
                self.assertEqual(1, len(osv.unpinned(self.tree, paths)))
                self.assertLess(time.monotonic() - start, 5)

    def test_a_package_the_scanner_gives_no_version_is_named(self):
        read = {"requirements.txt": ["six"]}
        self.assertEqual(["requirements.txt: the scanner gives no version for six, so nothing was checked"],
                         self.judge(0, read, scanned=read, version=""))
        # A lockfile may hold the project itself, which has none.
        self.assertEqual([], self.judge(0, {"uv.lock": ["mine"]}, scanned=("uv.lock",), version=""))

    def test_a_manifest_needs_a_lockfile_that_holds_its_packages(self):
        def manifest(path, *names):
            return {path: (osv.NPM_LOCKS, set(names))}

        lock = {"bun.lock": ["a"]}
        self.assertEqual([], self.judge(0, lock, manifests=manifest("apps/web/package.json", "a")))
        self.assertIn("does not hold b", self.judge(0, lock, manifests=manifest("x/package.json", "b"))[0])
        self.assertIn("no lockfile covers it", self.judge(0, {"web/bun.lock": ["a"]}, scanned=("web/bun.lock",),
                                                          manifests=manifest("api/package.json", "a"))[0])


class Exceptions(Fixture):
    ENTRY = '[[IgnoredVulns]]\nid = "GHSA-x"\nfile = "a/uv.lock"\neffectiveUntil = 2027-03-31\nreason = "CI only"\n'

    def read(self, text, path="osv-scanner.toml"):
        return osv.exceptions(self.tree, self.write({path: text}), TODAY)

    def test_a_complete_entry_is_accepted(self):
        self.assertEqual([], osv.exceptions(self.tree, [], TODAY))
        self.assertEqual(["GHSA-x"], [entry["id"] for entry in self.read(self.ENTRY)])

    def test_an_incomplete_or_ended_entry_is_refused(self):
        bad = "an entry is"
        for old, new, words in (
                ('id = "GHSA-x"\n', "", "without id"), ("effectiveUntil = 2027-03-31\n", "", bad),
                ('file = "a/uv.lock"\n', "", bad), ('"a/uv.lock"', '" "', bad), ('"a/uv.lock"', '["a/uv.lock"]', bad),
                ('reason = "CI only"\n', "", bad), ("CI only", " ", bad), ("2027-03-31", '"2027-03-31"', bad),
                ("effectiveUntil", "ignoreUntil", "write effectiveUntil"),
                ("2027-03-31", "2027-01-09", "ended on 2027-01-09"),
                ("2027-03-31", "2027-01-10", "ended on 2027-01-10")):
            with self.subTest(new=new, words=words):
                self.assertIn(words, self.refusal(self.read, self.ENTRY.replace(old, new)))

    def test_the_end_is_at_most_184_days_away(self):
        for days, refused in ((184, False), (185, True)):
            text = self.ENTRY.replace("2027-03-31", str(TODAY + timedelta(days=days)))
            if refused:
                self.assertIn("the latest date allowed today is 2027-07-13", self.refusal(self.read, text))
            else:
                self.assertEqual(1, len(self.read(text)))

    def test_any_other_way_to_ignore_is_refused(self):
        for text in ('[[PackageOverrides]]\nname = "a"\nignore = true\n', 'IgnoredVulns = "all"', "IgnoredVulns = [1]"):
            with self.subTest(text=text):
                self.assertIn("entries only", self.refusal(self.read, text))
        self.assertIn("not readable", self.refusal(self.read, "= broken"))
        self.assertIn("web/osv-scanner.toml", self.refusal(self.read, self.ENTRY, "web/osv-scanner.toml"))


class Scan(Fixture):
    def scan(self, code):
        """What a scan prints when a stand-in for the scanner answers one clean package and this exit code."""
        subprocess.run(["git", "init", "-q", str(self.tree)], check=True)
        self.write({"uv.lock": "", "osv-scanner.toml": Exceptions.ENTRY.replace("a/uv.lock", "uv.lock")})
        subprocess.run(["git", "-C", str(self.tree), "add", "--all"], check=True)
        # The stand-in fails when it is given settings that are not empty.
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "scanner"
            binary.write_text(f"""#!{sys.executable}
import json, pathlib, sys
assert pathlib.Path(sys.argv[sys.argv.index("--config") + 1]).read_bytes() == b"", "settings"
print(json.dumps({{"results": [{{"source": {{"path": sys.argv[-1] + "/uv.lock"}},
                                "packages": [{{"package": {{"name": "a", "version": "1"}}}}]}}]}}))
sys.exit({code})
""", encoding="utf-8")
            binary.chmod(0o700)
            with contextlib.redirect_stdout(io.StringIO()) as said:
                if code:
                    self.assertIn(f"exit {code}", self.refusal(osv.scan, self.tree, binary, TODAY))
                else:
                    osv.scan(self.tree, binary, TODAY)
        return said.getvalue()

    def test_the_scanner_never_sees_the_entries_and_an_unused_one_is_printed(self):
        self.assertIn("unused exception GHSA-x in uv.lock", self.scan(0))

    def test_a_failed_scan_calls_no_entry_unused(self):
        said = self.scan(127)
        self.assertIn("exception GHSA-x in uv.lock until", said)
        self.assertNotIn("unused", said)


class Change(Fixture):
    """A repository of two commits. The stand-in finds one vulnerability, GHSA-<line>, for each line of a requirements file."""
    SCANNER = f"""#!{sys.executable}
import json, pathlib, sys
tree, results = pathlib.Path(sys.argv[-1]), []
for file in sorted(tree.rglob("*requirements.txt")):
    results.append({{"source": {{"path": str(file)}}, "packages": [
        {{"package": {{"name": line.split("==")[0], "version": "1"}},
          "groups": [{{"ids": ["GHSA-" + line], "aliases": [], "max_severity": "7.5"}}]}} for line in file.read_text().split()]}})
if "broken==1" in (tree / "requirements.txt").read_text():
    sys.stderr.write("a file was not read")
print(json.dumps({{"results": results}}))
sys.exit(1)
"""

    def git(self, *words):
        return osv.git(self.tree, "-c", "user.name=t", "-c", "user.email=t@example.test", *words).strip()

    def commit(self, files):
        self.write(files)
        self.git("add", "--all")
        self.git("commit", "-qm", "x")
        return self.git("rev-parse", "HEAD")

    def change(self, before, after):
        """What the scan of a change says: its refusal, "" when it passes, and what it printed."""
        self.git("init", "-q")
        start = self.commit(before)
        self.commit(after)
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            binary = Path(folder) / "scanner"
            binary.write_text(self.SCANNER, encoding="utf-8")
            binary.chmod(0o700)
            try:
                osv.scan(self.tree, binary, TODAY, start)
                return "", said.getvalue()
            except osv.Refusal as refusal:
                return str(refusal), said.getvalue()

    def test_what_was_there_before_is_told_and_stops_nothing(self):
        refused, said = self.change({"requirements.txt": "old==1"}, {"README.md": "x"})
        self.assertEqual("", refused)
        self.assertIn("::warning::requirements.txt: old 1: GHSA-old==1, severity 7.5: known before this change", said)
        self.assertIn("known before this change: 1)", said)

    def test_only_what_the_change_adds_is_refused(self):
        # Another package, another vulnerability of the same package, and the same one in another file.
        for added in ({"requirements.txt": "old==1\nnew==1"}, {"requirements.txt": "old==1\nold==2"}, {"app/requirements.txt": "old==1"}):
            with self.subTest(added=added):
                self.setUp()
                refused, _ = self.change({"requirements.txt": "old==1"}, added)
                self.assertIn("a known vulnerability, named below", refused)
                self.assertEqual(1, refused.count("GHSA-"))

    def test_a_line_without_a_version_stops_the_scan(self):
        refused, _ = self.change({"requirements.txt": "old==1"}, {"requirements.txt": "old==1\nnew>=1"})
        self.assertIn("requirements.txt:2: no exact version", refused)

    def test_a_start_that_was_not_read_whole_excuses_nothing(self):
        refused, _ = self.change({"requirements.txt": "old==1 broken==1"}, {"requirements.txt": "old==1"})
        self.assertIn("GHSA-old==1", refused)

    def test_only_ci_names_the_start_of_a_change(self):
        self.git("init", "-q")
        told = tempfile.NamedTemporaryFile("w+", suffix=".json")
        self.addCleanup(told.close)

        def event_says(before):
            Path(told.name).write_text(json.dumps({"before": before}), encoding="utf-8")

        event_says("0" * 40)
        with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": "x",
                                          "GITHUB_EVENT_PATH": told.name}):
            self.assertIsNone(osv.start_of_change(self.tree))  # no commit yet
        first, second = self.commit({"a": "1"}), self.commit({"a": "2"})
        merge = self.git("commit-tree", "HEAD^{tree}", "-p", first, "-p", second, "-m", "m")
        pull, main = "refs/pull/7/merge", "refs/heads/main"
        for head, event, ref, sha, start in (
                (merge, "pull_request", pull, merge, first), (second, "push", main, second, first),
                # Another branch, another commit than the one CI judges, no merge, another event, nothing before.
                (merge, "pull_request", "refs/heads/task", merge, None), (merge, "pull_request", pull, second, None),
                (second, "pull_request", pull, second, None), (second, "push", "refs/heads/task", second, None),
                (second, "schedule", main, second, None), (first, "push", main, first, None)):
            for before in (first, "0" * 40):
                with self.subTest(event=event, ref=ref, start=start, before=before):
                    self.git("checkout", "-q", "--detach", head)
                    event_says(before)
                    with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": event, "GITHUB_REF": ref, "GITHUB_SHA": sha,
                                                      "GITHUB_EVENT_PATH": told.name}):
                        # A push of several commits started before the parent of the last one: no start is known.
                        expected = None if event == "push" and before != first else start
                        self.assertEqual(expected, osv.start_of_change(self.tree))


class Fetch(Fixture):
    @unittest.skipUnless((os.uname().sysname, os.uname().machine) == ("Linux", "x86_64"), "the scanner is Linux x86-64")
    def test_other_bytes_than_the_pinned_ones_are_never_written(self):
        answer = contextlib.closing(io.BytesIO(b"other"))
        with mock.patch.object(osv.urllib.request, "urlopen", return_value=answer):
            self.assertIn("wrong checksum", self.refusal(osv.fetch, self.tree))
        self.assertEqual([], list(self.tree.iterdir()))


if __name__ == "__main__":
    unittest.main()
