#!/usr/bin/env python3
"""spec-signoff in throwaway repositories: what a change touches, what proves it, and who may approve it."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import isolated_git  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / ".claude/hooks"))
from fake_service import Service  # noqa: E402
import aeion_settings as settings  # noqa: E402

CLI = ROOT / "tools/framework/spec-signoff"
# Built by concatenation so the template's own code never carries an annotation.
MARK = "@" + "req"
SPEC, LOCK, REPORT = "knowledge/spec/spec.json", "axiom.lock.json", "out/report.xml"


def specification():
    """Two rules: the first is core and has a named test, the second is ordinary and its test is still planned."""
    common = {"revision": 1, "status": "active", "owner": "ACTOR-001", "created_by": "ACTOR-002", "source_ids": []}

    def rule(number, title, trigger, response, risk, weight):
        return {**common, "id": f"REQ-{number:03}", "kind": "Requirement", "title": title, "data": {
            "risk": risk, "weight_minor": weight, "pattern": "event", "conditions": [], "trigger": trigger, "feature": None,
            "subject": "ledger", "response": response}}

    def case(number, state):
        return {**common, "id": f"TEST-{number:03}", "kind": "TestCase", "title": f"Case {number}", "data": {"state": state}}

    def edge(number, start, relation, end):
        return {"id": f"EDGE-{number:03}", "from": start, "relation": relation, "to": end}

    def bind(number, kind, node, path, symbol=None, resolution="must_resolve"):
        return {"id": f"BIND-{number:03}", "kind": kind, "node_id": node, "path": path, "symbol": symbol, "language": "python",
                "expected_resolution": resolution}
    return {"project": {"id": "PROJECT-002", "weight_minor_units": 1}, "release": {"version": "1.0.0", "previous": None, "compatibility": []},
            "approval": {"policy": {}, "keys": []}, "exports": [], "sources": [], "imports": [], "actors": [{"id": "ACTOR-002", "type": "ai"}],
            "nodes": [rule(1, "Refunds happen once", "a refund arrives", "apply it once", "critical", 90),
                      rule(2, "Refunds are logged", "a refund is paid", "log it", "high", 60),
                      case(1, "implemented"), case(2, "planned"), {**common, "id": "COMP-001", "kind": "Component", "title": "Log", "data": {}}],
            "edges": [edge(1, "TEST-001", "verifies", "REQ-001"), edge(2, "TEST-002", "verifies", "REQ-002"),
                      edge(3, "COMP-001", "implements", "REQ-002")],
            "bindings": [bind(1, "test", "TEST-001", "tests/test_ledger.py", "test_once"),
                         bind(2, "test", "TEST-002", "tests/test_log.py", None, "planned"), bind(3, "code", "COMP-001", "src/log.py")]}


def after(old):
    """The next release of this text."""
    new = copy.deepcopy(old)
    new["release"].update(version="1.0.1", previous={"version": "1.0.0", "spec_sha256": settings.fingerprint(old)})
    return new


class Repository(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.env = {name: value for name, value in os.environ.items() if not name.startswith(("AEION_", "GIT_"))}
        self.env.pop("PYTHONDONTWRITEBYTECODE", None)      # as on a machine that keeps compiled files
        self.git("init", "-q", "-b", "main")
        self.write("src/ledger.py", f"# {MARK} REQ-001\ndef refund():\n    pass\n")
        self.write("src/log.py", "x = 1\n")
        self.write("src/other.py", "y = 1\n")
        self.write("tests/test_ledger.py", "def test_once():\n    pass\n")
        self.write(".gitignore", ".aeion/\nout/\n")

    def git(self, *args):
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null", *args],
                              cwd=self.root, env=self.env, capture_output=True, text=True, check=True)
        return done.stdout

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def commit(self, name="change"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name)

    def publish(self, spec, lock=LOCK, path=SPEC, **changes):
        """The specification and a lock that matches it, unless a test says otherwise."""
        self.write(path, json.dumps(spec, indent=2))
        self.write(lock, json.dumps({"project_id": spec["project"]["id"], "version": spec["release"]["version"],
                                     "spec_path": os.path.relpath(path, Path(lock).parent), "spec_sha256": settings.fingerprint(spec), **changes}))

    def branch(self):
        """The specification is on main; the change under test starts here."""
        self.commit("base")
        self.git("checkout", "-q", "-b", "task")

    def run_tool(self, *args, code, **extra):
        done = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "--diff", "main", *args], cwd=self.root,
                              env={**self.env, **extra}, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout

    def answer(self, *args, code, **extra):
        return json.loads(self.run_tool("--worktree", "--json", *args, code=code, **extra))

    def report(self, body='<testcase classname="tests.test_ledger" name="test_once"/>', path=REPORT):
        self.write(path, f"<testsuites><testsuite name='s'>{body}</testsuite></testsuites>")
        return "--report", str(self.root / path)


class TouchedTests(Repository):
    def test_no_specification_and_nothing_touched_are_quiet(self):
        self.branch()
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        self.assertEqual(self.run_tool("--worktree", code=0), "spec-signoff: no spec\n")
        self.git("checkout", "-q", "main")
        self.publish(specification())
        self.commit("base with a specification")
        self.git("checkout", "-q", "-B", "task")
        self.write("src/other.py", "y = 2\n")
        said = self.run_tool("--worktree", code=0)
        self.assertEqual(len(said.splitlines()), 2)
        self.assertIn("no rule touched", said)

    def test_annotations_bindings_and_removed_annotations_touch_a_rule(self):
        self.publish(specification())
        self.branch()
        for path, text, rule in (("src/ledger.py", f"# {MARK} REQ-001\nx = 2\n", "REQ-001"), ("src/log.py", "x = 2\n", "REQ-002"),
                                 ("tests/test_ledger.py", "def test_once():\n    assert True\n", "REQ-001"),
                                 ("src/ledger.py", "the annotation is gone\n", "REQ-001")):
            with self.subTest(path=path, text=text):
                self.write(path, text)
                entry, = self.answer(code=3)["specs"]
                self.assertEqual([(rule["id"], rule["why"]) for rule in entry["touched"]], [(rule, [path])])
                self.git("checkout", "-q", "--", ".")
        self.write("notes.md", f"{MARK} REQ-001\n")
        self.assertEqual(self.answer(code=0)["result"], "no rule touched")
        # Without --worktree HEAD is judged, so the tree must be HEAD: a test that ran here ran on what the commit holds.
        self.write("src/log.py", "x = 3\n")
        self.assertIn("the tree is not HEAD (notes.md, src/log.py)", self.run_tool(code=1))
        self.commit()
        self.assertIn("When a refund is paid, the ledger shall log it.", self.run_tool(code=3))
        self.report(path="kept/report.xml")
        self.assertNotIn("the tree is not HEAD", self.run_tool("--report", "kept", code=3))

    def test_a_link_removed_with_its_code_and_a_path_with_a_dot_touch_the_rule(self):
        spec = specification()
        spec["bindings"][2]["path"] = "./src/log.py"
        self.publish(spec)
        self.branch()
        self.write("src/log.py", "x = 2\n")
        self.assertEqual(self.answer(code=3)["specs"][0]["touched"][0]["why"], ["src/log.py"])
        for name, change, why in (("its binding", lambda: spec["bindings"].pop(), ["BIND-003 changed in the specification", "src/log.py"]),
                                  ("its link", lambda: spec["edges"].pop(), ["EDGE-003 changed in the specification"])):
            with self.subTest(name):
                change()
                self.publish(spec)
                touched = self.answer(code=1)["specs"][0]["touched"]
                self.assertEqual([rule["id"] for rule in touched], ["REQ-002"])
                self.assertLessEqual(set(why), set(touched[0]["why"]))

    def test_a_fingerprint_that_differs_from_the_lock_stops_even_when_nothing_is_touched(self):
        self.publish(specification(), spec_sha256="0" * 64)
        self.branch()
        self.assertIn("is not the one in axiom.lock.json", self.answer(code=1)["findings"][0])
        self.write(LOCK, "{")
        self.assertIn("unreadable", self.answer(code=1)["findings"][0])

    def test_a_removed_lock_stops(self):
        self.publish(specification())
        self.branch()
        (self.root / LOCK).unlink()
        self.assertIn("the lock was removed", self.answer(code=1)["findings"][0])

    def test_a_lock_nobody_reads_stops(self):
        self.publish(specification(), lock="docs/spec/axiom.lock.json")
        self.branch()
        self.assertIn("docs/spec/axiom.lock.json: a lock is read at the root", self.answer(code=1)["findings"][0])

    def test_git_that_cannot_answer_is_never_no_specification(self):
        self.publish(specification())
        self.branch()
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        for arguments in ((), ("--diff", "")):
            with self.subTest(arguments):
                # A machine's own git settings may trust every folder, as GitHub's do: they are left out.
                refuses = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
                self.assertEqual(self.answer(*arguments, code=1, **refuses)["result"], "stop")
        with self.assertRaises(subprocess.SubprocessError):
            settings.spec_locks(self.root / ".git")

    def test_a_file_git_was_told_to_ignore_stops(self):
        self.publish(specification())
        self.branch()
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        for flag in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(flag):
                self.git("update-index", flag, "src/ledger.py")
                self.assertIn("src/ledger.py: git was told to ignore its changes", self.answer(code=1)["findings"][0])
                self.git("update-index", flag.replace("--", "--no-"), "src/ledger.py")

    def test_a_lock_may_sit_beside_its_specification(self):
        self.publish(specification(), lock="knowledge/spec/axiom.lock.json")
        self.branch()
        self.write("src/log.py", "x = 2\n")
        self.assertEqual(self.answer(code=3)["specs"][0]["touched"][0]["id"], "REQ-002")

    def test_an_unknown_base_is_never_nothing_changed(self):
        self.publish(specification())
        self.branch()
        self.assertIn("git merge-base failed", self.answer("--diff", "absent", code=1)["findings"][0])
        self.run_tool("--unknown", code=2)

    def test_a_tag_or_a_branch_never_stands_for_the_pushed_base(self):
        """Git reads a short origin/main as a tag or a local branch of that name first: an agent can write either."""
        self.publish(specification())
        self.commit("base")
        for name in ("main", "develop"):
            self.git("update-ref", f"refs/remotes/origin/{name}", "HEAD")
        self.git("checkout", "-q", "-b", "task")
        self.write("src/log.py", "x = 2\n")
        self.commit("the change")
        for name in ("main", "develop"):
            self.git("update-ref", f"refs/tags/origin/{name}", "HEAD")
            self.git("update-ref", f"refs/heads/origin/{name}", "HEAD")
        for arguments in ((), ("--diff", "origin/main"), ("--diff", "origin/develop")):
            with self.subTest(arguments):
                done = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), *arguments, "--json"], cwd=self.root, env=self.env,
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual([rule["id"] for rule in json.loads(done.stdout)["specs"][0]["touched"]], ["REQ-002"], done.stdout)
        self.assertEqual(settings.resolve_base(self.root, settings.PUSHED_BASES), self.git("rev-parse", "main").strip())


class ProofTests(Repository):
    def setUp(self):
        super().setUp()
        self.publish(specification())
        self.branch()
        self.write("src/ledger.py", f"# {MARK} REQ-001\ndef refund():\n    return 1\n")

    def outcome(self, *args, code):
        return self.answer(*args, code=code)["specs"][0]["touched"][0]["tests"][0]["outcome"]

    def test_only_an_executed_test_of_this_tree_proves_a_rule(self):
        self.assertEqual(self.outcome(code=3), "unknown: no result for this tree")
        self.assertEqual(self.outcome(*self.report(), code=0), "pass")
        self.assertEqual(self.outcome(*self.report('<testcase file="tests/test_ledger.py" name="test_once[1]"/>'), code=0), "pass")
        self.assertEqual(self.outcome(*self.report(f'<testcase file="{self.root}/tests/test_ledger.py" name="test_once"/>'), code=0), "pass")
        for name, body in (("another test", '<testcase classname="tests.test_ledger" name="test_twice"/>'),
                           ("the same name elsewhere", '<testcase classname="tests.test_other" name="test_once"/>'),
                           ("a file of the same name", '<testcase file="packages/a/tests/test_ledger.py" classname="tests.test_ledger" name="test_once"/>'),
                           ("another worktree", '<testcase file="/elsewhere/tests/test_ledger.py" classname="tests.test_ledger" name="test_once"/>'),
                           ("a class of another package", '<testcase classname="com.other.tests.test_ledger" name="test_once"/>'),
                           ("only the end of the path", '<testcase file="test_ledger.py" name="test_once"/>'),
                           ("no test", "")):
            with self.subTest(name):
                self.assertEqual(self.outcome(*self.report(body), code=3), "unknown: no result for this tree")
        skipped = '<testcase classname="tests.test_ledger" name="test_once"><skipped/></testcase>'
        self.assertEqual(self.outcome(*self.report(skipped), code=3), "unknown: skipped")
        for mark in ("failure", "error"):
            self.assertEqual(self.outcome(*self.report(skipped.replace("skipped", mark)), code=1), "failed")
        self.report(path=".aeion/test-reports/a.xml")
        self.assertEqual(self.outcome(code=0), "pass")
        for text, problem in (("<broken", "not a readable JUnit report"), ("<project/>", "not a JUnit report"),
                              ('<!DOCTYPE t [<!ENTITY a "a">]><testsuite name="&a;"/>', "not a readable JUnit report")):
            self.write(REPORT, text)
            self.assertIn(problem, self.answer("--report", str(self.root / REPORT), code=1)["findings"][0])

    def test_a_bound_test_put_back_after_it_ran_makes_the_result_old(self):
        report = self.report()
        os.utime(self.root / "tests/test_ledger.py", (time.time() + 60,) * 2)
        self.assertEqual(self.outcome(*report, code=3), "unknown: no result for this tree")

    def test_a_test_at_the_root_is_not_its_namesake_outside(self):
        self.git("checkout", "-q", "main", "--force")
        spec = specification()
        spec["bindings"][0]["path"] = "test_ledger.py"
        self.write("test_ledger.py", "def test_once():\n    pass\n")
        self.publish(spec)
        self.commit("base")
        self.git("checkout", "-q", "-B", "task")
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        for folder, code, result in ((self.root, 0, "pass"), ("/elsewhere", 3, "unknown: no result for this tree")):
            with self.subTest(folder=folder):
                self.assertEqual(self.outcome(*self.report(f'<testcase file="{folder}/test_ledger.py" name="test_once"/>'), code=code), result)

    def test_the_class_a_symbol_names_must_be_the_one_that_ran(self):
        self.git("checkout", "-q", "main", "--force")
        spec = specification()
        spec["bindings"][0]["symbol"] = "Refund.test_once"
        self.write("tests/test_ledger.py", "class A:\n    def test_once(self): pass\nclass Refund:\n    def test_once(self): assert False\n")
        for language, path, module in (("python", "tests/test_ledger.py", "tests.test_ledger."),
                                       ("java", "app/src/test/java/com/shop/Refund.java", "com.shop.")):
            spec["bindings"][0].update(language=language, path=path)
            self.write(path, "class A test_once class Refund test_once")
            self.publish(spec)
            self.commit("base")
            self.git("checkout", "-q", "-B", "task")
            self.write("src/ledger.py", f"# {MARK} REQ-001\n# {language}\n")
            for name, code, result in (("Refund", 0, "pass"), ("A", 3, "unknown: no result for this tree"), ("OldRefund", 3, "unknown: no result for this tree")):
                with self.subTest(language=language, ran=name):
                    self.assertEqual(self.outcome(*self.report(f'<testcase classname="{module}{name}" name="test_once"/>'), code=code), result)
            self.git("checkout", "-q", "main", "--force")

    def test_a_class_is_read_from_the_folder_its_runner_started_in(self):
        """apps/shop/tests/test_ledger.py and tests/test_ledger.py both report tests.test_ledger."""
        self.git("checkout", "-q", "main", "--force")
        spec = specification()
        for path, ours, other in (("apps/shop/tests/test_ledger.py", "apps/shop/", ""), ("tests/test_ledger.py", "", "apps/shop/")):
            spec["bindings"][0]["path"] = path
            self.write(path, "def test_once():\n    pass\n")
            self.publish(spec)
            self.commit(path)
            self.git("checkout", "-q", "-B", "task")
            self.write("src/ledger.py", f"# {MARK} REQ-001\n# {path}\n")
            for place, code in ((other, 3), (ours, 0)):
                with self.subTest(path, place=place):
                    self.report(path=f".aeion/test-reports/{place}unit.xml")
                    self.outcome(code=code)
                    self.report("", path=f".aeion/test-reports/{place}unit.xml")
            self.git("checkout", "-q", "main", "--force")

    def test_javascript_reports_name_the_file_in_a_suite_or_in_the_test(self):
        self.git("checkout", "-q", "main", "--force")
        spec = specification()
        spec["bindings"][0].update(language="typescript", path="tests/ledger.test.ts", symbol="refunds (once)")
        self.write("tests/ledger.test.ts", "test('refunds (once)')")
        self.publish(spec)
        self.commit("base")
        self.git("checkout", "-q", "-B", "task")
        self.write("src/ledger.py", f"# {MARK} REQ-001\n# js\n")
        test = '<testcase name="refunds (once)"{}/>'
        for body, code in ((test.format(' file="tests/ledger.test.ts"'), 0), (f'<testsuite name="tests/ledger.test.ts">{test.format("")}</testsuite>', 0),
                           (f'<testsuite file="tests/ledger.test.ts">{test.format("")}</testsuite>', 0), (test.format(""), 3),
                           (test.format(' file="packages/a/tests/ledger.test.ts"'), 3),
                           (f'<testsuite name="tests/ledger.test.ts">{test.format(" file=%soTHER%s" % (chr(34), chr(34)))}</testsuite>', 3)):
            with self.subTest(body):
                self.outcome(*self.report(body), code=code)
        # A runner started in a folder names its files from there: the place of its report says which folder.
        short = test.format(' file="ledger.test.ts"')
        for place, code in (("", 3), ("other/", 3), ("tests/", 0)):
            with self.subTest(place):
                self.report(short, path=f".aeion/test-reports/{place}bun.xml")
                self.outcome(code=code)
                self.report("", path=f".aeion/test-reports/{place}bun.xml")

    def test_a_report_older_than_the_change_does_not_count(self):
        arguments = self.report()
        later = time.time() + 5
        os.utime(self.root / "src/ledger.py", (later, later))
        entry = self.answer(*arguments, code=3)["specs"][0]
        self.assertEqual((entry["stale_reports"], entry["touched"][0]["tests"][0]["outcome"]), (1, "unknown: no result for this tree"))
        # Naming the whole tree as the folder of reports hides nothing from the age check.
        self.write("pom.xml", "<project/>")
        entry = self.answer("--report", str(self.root), code=3)["specs"][0]
        self.assertEqual((entry["stale_reports"], entry["touched"][0]["tests"][0]["outcome"]), (1, "unknown: no result for this tree"))

    def test_a_report_kept_in_the_tree_does_not_age_the_others(self):
        self.report(path="results/a.xml")
        os.utime(self.root / "results/a.xml", ns=((self.root / "src/ledger.py").stat().st_mtime_ns + 1,) * 2)
        self.report("", path="results/b.xml")
        self.assertEqual(self.outcome("--report", str(self.root / "results"), code=0), "pass")

    def test_a_test_missing_from_the_code_is_unknown(self):
        self.write("tests/test_ledger.py", "def test_renamed():\n    pass\n")
        self.assertEqual(self.outcome(*self.report(), code=3), "unknown: not found in the code")

    def test_a_planned_test_is_never_shown_as_a_pass(self):
        self.git("checkout", "-q", "--", ".")
        self.write("src/log.py", "x = 2\n")
        for arguments, code in (((), 3), (("--allow-planned",), 0)):
            self.assertEqual(self.outcome(*arguments, code=code), "planned")
            self.assertNotIn("spec-signoff: proven", self.run_tool("--worktree", *arguments, code=code))
            self.assertIn("unknown: planned, nothing runs it yet", self.run_tool("--worktree", *arguments, code=code))

    def test_record_keeps_the_exit_status_of_a_script(self):
        spec = specification()
        spec["bindings"][0].update(path="tests/ledger.sh", symbol=None, language="generic")
        self.git("checkout", "-q", "main")
        for name, script, result, code in (("pass", "true", "pass", 0), ("fail", "exit 7", "failed", 1),
                                           ("skip", "echo 'OK (skipped=1)'", "unknown: skipped", 3)):
            with self.subTest(name):
                self.write("tests/ledger.sh", script + "\n")
                self.publish(spec)
                self.commit(name)
                self.git("checkout", "-q", "-B", "task")
                self.write("src/ledger.py", f"# {MARK} REQ-001\n# {name}\n")
                done = subprocess.run([sys.executable, str(CLI), "record", REPORT, "tests/ledger.sh", "--", "bash", "tests/ledger.sh"],
                                      cwd=self.root, env=self.env, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 7 if name == "fail" else 0)
                self.assertEqual(self.outcome("--report", str(self.root / REPORT), code=code), result)
                self.git("checkout", "-q", "main", "--force")
        self.write("old/ledger.sh", "exit 0\n")
        for name, *command in (("tests/ledger.sh", "true"), ("tests/ledger.sh", "bash", "old/ledger.sh"), ("ledger.sh", "bash", "tests/ledger.sh"),
                               ("tests/absent.sh", "bash", "tests/absent.sh"), ("tests/ledger.sh",), ("tests/ledger.sh", "bash"),
                               ("tests/ledger.sh", "bash", "-n", "tests/ledger.sh"), ("tests/ledger.sh", "cat", "tests/ledger.sh"),
                               ("tests/ledger.sh", "bash", "-c", "true", "tests/ledger.sh"), ("tests/ledger.sh", "true", "tests/ledger.sh"),
                               ("tests/ledger.sh", "bash", "tests/ledger.sh", "-v"), ("tests/ledger.sh", "python3", "tests/ledger.sh"),
                               ("tests/test_ledger.py", "python3", "tests/test_ledger.py", "-k", "none"),
                               ("tests/test_ledger.py", "python3", "tests/test_ledger.py", "T.test_a"),
                               ("tests/test_ledger.py", "python3", "-m", "py_compile", "tests/test_ledger.py"),
                               ("tests/test_ledger.py", "python3", "-c", "pass", "tests/test_ledger.py"),
                               ("tests/test_ledger.py", "bash", "tests/test_ledger.py")):
            with self.subTest(name=name, command=command):
                self.assertEqual(self.record(name, *command).returncode, 2, "the command must run the file it is recorded for, whole")

    def record(self, name, *command):
        return subprocess.run([sys.executable, str(CLI), "record", REPORT, name, "--", *command], cwd=self.root, env=self.env,
                              capture_output=True, text=True, timeout=60)

    def test_a_file_changed_while_its_test_runs_makes_the_result_old(self):
        self.write("tests/ledger.sh", "echo 'x = 2' >> src/ledger.py\n")
        spec = specification()
        spec["bindings"][0].update(path="tests/ledger.sh", symbol=None, language="generic")
        self.publish(spec)
        self.commit()
        self.git("checkout", "-q", "-B", "main")
        self.git("checkout", "-q", "-B", "task")
        self.assertEqual(self.record("tests/ledger.sh", "bash", "tests/ledger.sh").returncode, 0)
        entry = self.answer("--report", str(self.root / REPORT), code=3)["specs"][0]
        self.assertEqual((entry["stale_reports"], entry["touched"][0]["tests"][0]["outcome"]), (1, "unknown: no result for this tree"))

    def test_a_python_file_passes_only_when_its_tests_ran(self):
        case = "import unittest\nclass T(unittest.TestCase):\n    {}def test_once(self): {}\n{}"
        spec = specification()
        spec["bindings"][0]["symbol"] = None
        self.publish(spec)
        self.commit()
        self.git("checkout", "-q", "-B", "main")
        self.git("checkout", "-q", "-B", "task")
        for name, text, code in (("ran", case.format("", "pass", "unittest.main()\n"), 0), ("nothing starts them", case.format("", "self.fail()", ""), 3),
                                 ("expected failure", case.format("@unittest.expectedFailure\n    ", "self.fail()", "unittest.main()\n"), 3),
                                 ("no test", "import unittest\nif False:\n    def test_once(): pass\nprint('Ran 0 tests in 0s')\n", 3),
                                 ("its failure hidden", case.format("", "self.fail()", "unittest.main(exit=False)\n"), 1),
                                 ("bare functions", "def test_once(): assert False\n", 3)):
            with self.subTest(name):
                self.write("tests/test_ledger.py", text)
                self.assertEqual(self.record("tests/test_ledger.py", sys.executable, "tests/test_ledger.py", "-v").returncode, 0)
                self.assertEqual(self.outcome("--report", str(self.root / REPORT), code=code), {0: "pass", 1: "failed", 3: "unknown: skipped"}[code])
        # A file that says no number, such as one whose cases come from another file, counts only under a runner of its own.
        for runner, code in ((None, 3), ("unittest", 3), ("python3 -m pytest", 3), ("python3", 0)):
            with self.subTest(runner=runner):
                self.git("checkout", "-q", "main", "--force")
                spec["nodes"][2]["data"]["runner"] = runner
                self.publish(spec)
                self.write("src/ledger.py", f"# {MARK} REQ-001\n")
                self.commit(f"runner {runner}")
                self.git("checkout", "-q", "-B", "task")
                self.write("src/ledger.py", f"# {MARK} REQ-001\n# {runner}\n")
                self.write("tests/test_ledger.py", "from cases import *\nprint('3 checks')\n")
                self.write("tests/cases.py", "")
                self.assertEqual(self.record("tests/test_ledger.py", sys.executable, "tests/test_ledger.py").returncode, 0)
                self.assertEqual(self.outcome("--report", str(self.root / REPORT), code=code),
                                 "unknown: it did not say how many tests ran" if code else "pass")

    def test_record_names_the_tests_of_a_unittest_script(self):
        script = "import unittest\nclass T(unittest.TestCase):\n    def test_once(self):\n        'One refund.'\n        {}\n" \
                 "    def test_other(self):\n        {}\nunittest.main()\n"
        for name, once, other, verbose, result, code in (
                ("pass", "pass", "pass", ["-v"], "pass", 0), ("fail", "self.fail()", "pass", ["-v"], "failed", 1),
                ("another one fails", "pass", "self.fail()", ["-v"], "pass", 0), ("skip", "self.skipTest('no')", "pass", ["-v"], "unknown: skipped", 3),
                ("a line a test prints", 'print("\\ntest_once (m.T.test_once) ... ok")', "pass", [], "unknown: no result for this tree", 3),
                ("no names", "pass", "pass", [], "unknown: no result for this tree", 3)):
            with self.subTest(name):
                self.write("tests/test_ledger.py", script.format(once, other))
                subprocess.run([sys.executable, str(CLI), "record", REPORT, "tests/test_ledger.py", "--", sys.executable, "tests/test_ledger.py", *verbose],
                               cwd=self.root, env=self.env, capture_output=True, timeout=60)
                self.assertEqual(self.outcome("--report", str(self.root / REPORT), code=code), result)
                if verbose:
                    self.assertIn('classname="tests.test_ledger.T" name="test_once"', (self.root / REPORT).read_text())

    def test_the_service_informs_and_never_decides(self):
        service = Service()
        self.addCleanup(service.close)
        arguments = (*self.report(), "--instance")
        self.assertIn("framework mode is off", self.answer(*arguments, code=0)["specs"][0]["instance"])
        self.assertEqual(service.seen, [])
        self.write(".aeion/settings.json", json.dumps({"framework": service.url}))
        self.answer(*self.report(), code=0)
        self.assertEqual(service.seen, [], "without --instance nothing is asked")
        self.assertIn("unknown", self.answer(*arguments, code=0)["specs"][0]["instance"])
        sha256, user = settings.fingerprint(specification()), "b" * 64
        service.set("/v1/projects/PROJECT-002", 200, {"accepted_head": {"version": "1.0.0", "spec_sha256": sha256}})
        service.set("/v1/snapshots", 200, {"snapshots": [{"project_id": "PROJECT-003", "version": "1.0.0", "spec_sha256": user}]})
        service.set(f"/v1/releases/{user}", 200, {"project": {"id": "PROJECT-003"}, "imports": [
            {"project_id": "PROJECT-002", "uses": [{"external_id": "REQ-001"}]}]})
        self.assertEqual(self.answer(*arguments, code=0)["specs"][0]["instance"],
                         "accepted release: this one; projects that rely on the touched rules: PROJECT-003")

        def slow(query):
            time.sleep(4)
            return 200, {}, {}
        service.route("/v1/projects/PROJECT-002", slow)
        started = time.monotonic()
        self.assertIn("impact on other projects: unknown", self.answer(*arguments, code=0)["specs"][0]["instance"])
        self.assertLess(time.monotonic() - started, 4)


class ReceiptTests(Repository):
    """The Stop hook of the factory, whose receipt carries the rules a change touches."""

    def receipt(self):
        subprocess.run([sys.executable, str(self.root / ".claude/hooks/sign-off.py")], cwd=self.root, capture_output=True, text=True, timeout=90,
                       env={**self.env, "AEION_PROFILE": "factory"}, input=json.dumps({"hook_event_name": "Stop", "session_id": "spec-receipt"}))
        return json.loads((self.root / ".aeion/sign-off/spec-receipt.json").read_text())

    def test_the_receipt_names_the_touched_rules_and_an_unproven_one_is_a_finding(self):
        for name in (".claude/hooks/sign-off.py", ".claude/hooks/aeion_settings.py", ".claude/hooks/project_files.py", ".claude/hooks/secret_names.py",
                     ".claude/hooks/handovers.py", "tools/knowledge/doc-links", "tools/framework/spec-signoff", "tools/framework/spec-change"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, self.root / name)
        for kind in ("sign-off", "edited"):
            self.addCleanup((Path(tempfile.gettempdir()) / f"claude-{kind}-spec-receipt").unlink, missing_ok=True)
        self.addCleanup(settings.sign_off_run("spec-receipt").unlink, missing_ok=True)
        self.branch()
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        self.assertNotIn("spec", self.receipt(), "no specification, no entry")
        # A git that cannot list the locks of the base is a finding, not the absence of a specification.
        git = self.root / ".aeion/bin/git"
        self.write(".aeion/bin/git", f'#!/bin/sh\n[ "$1" = ls-tree ] && exit 128\nexec {shutil.which("git")} "$@"\n')
        git.chmod(0o755)
        path, self.env["PATH"] = self.env["PATH"], f"{git.parent}:{self.env['PATH']}"
        self.assertTrue([line for line in self.receipt()["findings"] if "could not check the specification (CalledProcessError)" in line])
        self.env["PATH"] = path
        self.git("checkout", "-q", "main", "--force")
        self.publish(specification())
        self.commit("base with a specification")
        self.git("checkout", "-q", "-B", "task")
        self.write("src/ledger.py", f"# {MARK} REQ-001\n")
        found = self.receipt()
        self.assertEqual([rule["id"] for rule in found["spec"]["specs"][0]["touched"]], ["REQ-001"])
        self.assertEqual(found["spec"]["specs"][0]["spec_sha256"], settings.fingerprint(specification()))
        self.assertTrue([line for line in found["findings"] if line.startswith("REQ-001") and "no result for this tree" in line], found)
        self.report(path=".aeion/test-reports/a.xml")
        found = self.receipt()
        self.assertEqual((found["spec"]["result"], [line for line in found["findings"] if "REQ-" in line]), ("proven", []))
        self.assertEqual(found["spec"]["specs"][0]["approval"]["verdict"], "ordinary")
        (self.root / "tools/framework/spec-signoff").write_text("raise SystemExit(1)\n")
        self.assertTrue([line for line in self.receipt()["findings"] if "could not check the specification" in line])


class ApprovalTests(Repository):
    """Who approves the change of the specification, in the words of spec-change; its own tests hold the attacks."""

    def setUp(self):
        super().setUp()
        self.publish(specification())
        self.branch()

    def approval(self, spec, code, *arguments):
        self.publish(spec)
        answer = self.answer("--allow-planned", *self.report(), *arguments, code=code)
        entry = next(entry for entry in answer["specs"] if entry["project"] == "PROJECT-002")
        return entry["approval"]["verdict"], answer["findings"]

    def test_agents_or_the_owner_approve_a_change_of_the_specification(self):
        new = after(specification())
        new["nodes"][1]["data"]["response"] = "log it twice"
        self.assertEqual(self.approval(new, 0), ("ordinary", []))
        self.assertIn("1 rule(s) touched, agents may approve it", self.run_tool("--worktree", "--allow-planned", *self.report(), code=0))
        new["nodes"][-1]["title"] = "Journal"
        self.publish(new)
        self.assertIn("  COMP-001 Component changed: each reviewer says whether every core rule stays as it is\n", self.run_tool("--worktree", "--allow-planned", *self.report(), code=0))
        new["nodes"][0]["data"]["response"] = "apply it twice"
        self.assertEqual(self.approval(new, 0), ("core", []), "the owner is needed at the merge, not at each sign-off")
        said = self.run_tool("--worktree", "--allow-planned", *self.report(), code=0)
        self.assertIn("only the owner approves it, by the merge with their one-time code", said)
        self.assertIn("  core: REQ-001 changed\n", said)
        self.assertIn("only the merge program's own run, on a base it fetched itself, decides", said)

    def test_the_texts_a_specification_imports_are_found_or_given(self):
        law, held = specification(), "knowledge/spec/law/"
        law["project"]["id"] = "PROJECT-000"
        old = {**specification(), "imports": [{"project_id": "PROJECT-000", "spec_sha256": settings.fingerprint(law)}]}
        self.git("checkout", "-q", "main", "--force")
        self.publish(old)
        self.publish(law, held + LOCK, held + "spec.json")
        self.commit("both")
        self.git("checkout", "-q", "-B", "task")
        new = after(old)
        new["nodes"][1]["data"]["response"] = "log it twice"
        self.publish(new)
        said = self.run_tool("--worktree", "--allow-planned", *self.report(), code=0)
        self.assertIn("  REQ-002 Rule changed: each reviewer says whether every core rule stays as it is\n", said)
        self.assertIn(("PROJECT-000", "REQ-001"), [(core["project"], core["id"]) for entry in self.answer("--allow-planned", *self.report(), code=0)["specs"] if "approval" in entry
                                                   for core in entry["approval"]["core_rules"]])
        self.publish(after(law), held + LOCK, held + "spec.json")
        self.assertEqual(self.approval(new, 0), ("ordinary", []), "the text it names is the one of the base")
        self.git("checkout", "-q", "main", "--force")
        self.publish(after(law), held + LOCK, held + "spec.json")
        self.commit("the law moved")
        self.git("checkout", "-q", "-B", "task")
        self.assertIn("PROJECT-000", self.approval(new, 1)[1][0])
        self.write("out/law.json", json.dumps(law))
        self.assertEqual(self.approval(new, 0, "--import", str(self.root / "out/law.json")), ("ordinary", []))

    def test_a_change_nobody_may_approve_stops(self):
        new = specification()
        new["nodes"][1]["data"]["response"] = "log it twice"
        verdict, findings = self.approval(new, 1)
        self.assertEqual(verdict, "invalid")
        self.assertIn(f"{SPEC}: ValueError: the text changed: raise release.version above 1.0.0", findings[0])

    def test_a_first_specification_and_one_nobody_could_read_are_the_owners(self):
        self.git("checkout", "-q", "main", "--force")
        self.write(SPEC, "{")
        self.commit("broken")
        self.git("checkout", "-q", "-B", "task")
        self.assertEqual(self.approval(specification(), 0), ("core", []))
        self.assertIn("core: the text of before cannot be read", self.run_tool("--worktree", "--allow-planned", *self.report(), code=0))
        self.git("checkout", "-q", "main", "--force")
        self.git("rm", "-q", SPEC, LOCK)
        self.commit("none")
        self.git("checkout", "-q", "-B", "task")
        self.assertEqual(self.approval(specification(), 0), ("core", []))

    def test_the_test_file_of_a_core_rule_is_read_on_both_sides(self):
        path, judged = "tests/test_ledger.py", {"path": "tests/test_ledger.py", "rules": ["REQ-001"], "why": "its body changed"}
        for name, text, why, tests, code in (
                ("its body", "def test_once():\n    assert True\n", [], [judged], 0),
                ("its name", "def test_twice():\n    pass\n", ["REQ-001: tests/test_ledger.py does not hold the test test_once"], [], 3)):
            with self.subTest(name):
                self.write(path, text)
                approval = self.answer(*self.report(), code=code)["specs"][0]["approval"]
                self.assertEqual((approval["why"], approval["tests"]), (why, tests))
        self.write(path, "def test_once():\n    assert True\n")
        self.assertIn(f"  {path}: its body changed; at the merge each reviewer says whether it still proves REQ-001\n", self.run_tool("--worktree", *self.report(), code=0))
        (self.root / path).unlink()
        self.assertIn(f"REQ-001: {path} is gone", self.answer("--allow-planned", *self.report(), code=3)["specs"][0]["approval"]["why"])
        (self.root / path).symlink_to(self.root / "src/ledger.py")
        self.assertIn(f"REQ-001: {path} changed, and its tests cannot be read (ValueError)", self.answer("--allow-planned", *self.report(), code=3)["specs"][0]["approval"]["why"])


if __name__ == "__main__":
    unittest.main()
