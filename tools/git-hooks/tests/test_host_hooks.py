#!/usr/bin/env python3
"""Run the suites that push to disposable remotes under a host-wide pre-push hook that refuses every push,
and refuse a suite whose verdict hangs on a random draw."""
import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import isolated_git  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[3]
REFUSAL = "synthetic host hook: push refused"


class HostHooksTests(unittest.TestCase):
    def setUp(self):
        # Outside /tmp: a host's hook may exempt it, and would then hide a suite that is not isolated.
        self.tmp = tempfile.TemporaryDirectory(dir="/var/tmp", prefix="aeion-host-hooks.")
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        hooks, self.scratch = base / "hooks", base / "scratch"
        hooks.mkdir()
        self.scratch.mkdir()
        # Every push, not only main: loops/orchestrator.sh pushes a task branch itself.
        hook = hooks / "pre-push"
        hook.write_text(f"#!/bin/sh\necho '{REFUSAL}' >&2\nexit 1\n")
        hook.chmod(0o755)
        config = base / "gitconfig"
        config.write_text(f'[core]\n\thooksPath = "{hooks}"\n')
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(config), "TMPDIR": str(self.scratch)}

    def run_suite(self, path):
        result = subprocess.run([sys.executable, str(ROOT / path)], cwd=ROOT, env=self.env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, f"{path} under a host pre-push hook:\n{result.stdout}")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                              cwd=self.scratch, env=self.env, capture_output=True, text=True, timeout=30)

    def test_control_the_host_hook_refuses_a_plain_push(self):
        for args in (("init", "-q", "--bare", "remote.git"), ("init", "-q", "-b", "main", "."),
                     ("remote", "add", "origin", "remote.git"), ("commit", "-q", "--allow-empty", "-m", "initial")):
            done = self.git(*args)
            self.assertEqual(done.returncode, 0, done.stderr)
        push = self.git("push", "-q", "origin", "main")
        self.assertNotEqual(push.returncode, 0)
        self.assertIn(REFUSAL, push.stderr)

    def test_the_pre_push_suite_ignores_the_host_hook(self):
        self.run_suite("tools/git-hooks/tests/test_pre_push.py")

    def test_the_loops_suite_ignores_the_host_hook(self):
        self.run_suite("tools/loops/tests/test_loops.py")


def unseeded(source):
    """The lines that take from random anything but Random(seed): a failure there does not repeat."""
    nodes = list(ast.walk(ast.parse(source)))
    modules = {name.asname or name.name for node in nodes if isinstance(node, ast.Import) for name in node.names if name.name == "random"}
    return sorted({node.lineno for node in nodes if
                   isinstance(node, ast.ImportFrom) and node.module == "random" and any(name.name != "Random" for name in node.names)
                   or isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules and node.attr != "Random"
                   or isinstance(node, ast.Call) and not node.args and ast.unparse(node.func).split(".")[-1] == "Random"})


@unittest.skipIf((ROOT / ".aeion-template").exists(), "this repository adopted the template (.aeion-template): its tests are its own")
class SeededSuitesTests(unittest.TestCase):
    def test_no_suite_draws_without_a_seed(self):
        self.assertEqual(unseeded("import random as r\nr.choices('ab')\nr.Random()\nr.Random(1).random()\nfrom random import shuffle"), [2, 3, 5])
        suites = [*ROOT.glob(".claude/hooks/test_*.py"), *ROOT.glob("tools/**/test_*.py")]
        self.assertEqual([f"{path.relative_to(ROOT)}:{line}" for path in suites for line in unseeded(path.read_text(encoding="utf-8"))], [])


if __name__ == "__main__":
    unittest.main()
