#!/usr/bin/env python3
"""What the pre-commit adds to its three checks, in a throwaway repository: it refuses a staged secret where gitleaks is installed, and
only tells which docs a change left behind. The checks themselves have suites of their own.
Run with: python3 tools/git-hooks/tests/test_pre_commit.py
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import isolated_git  # noqa: E402, F401

# Stand-ins: the checks pass, and doc-links has something to say about a change only.
PASS = "#!/bin/sh\nexit 0\n"
LINKS = "#!/bin/sh\n[ $# -eq 0 ] && exit 0\necho RULE L3 src/a.py changed, knowledge/a.md did not\necho 'RESULT: FAIL (1)'\nexit 1\n"
GITLEAKS = "#!/bin/sh\ngit diff --cached | grep -q '^+made-up-secret' && echo leaks found: 1 && exit 1\nexit 0\n"


class PreCommit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.repo = self.home / "repo"
        for name, text in (("knowledge/knowledge-check", PASS), ("knowledge/doc-links", LINKS), ("repo-health/repo-health", PASS)):
            self.program(self.repo / "tools" / name, text)
        shutil.copytree(ROOT / "tools/git-hooks", self.repo / "tools/git-hooks", ignore=shutil.ignore_patterns("tests"), symlinks=True)
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "tools/git-hooks")
        self.assertEqual(0, self.commit("first")[0])

    def program(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def git(self, *words):
        path = f"{self.home}/bin:/usr/bin:/bin:{Path(sys.executable).parent}"
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *words], cwd=self.repo, capture_output=True,
                              text=True, check=False, env={"PATH": path, "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1"})
        return done.returncode, done.stdout + done.stderr

    def commit(self, text):
        (self.repo / "a.txt").write_text(text, encoding="utf-8")
        self.git("add", "--all")
        return self.git("commit", "-m", "x")

    def test_a_staged_secret_is_refused_where_gitleaks_is_installed(self):
        self.assertEqual(0, self.commit("made-up-secret 1")[0])
        self.program(self.home / "bin/gitleaks", GITLEAKS)
        code, said = self.commit("made-up-secret 2")
        self.assertEqual((1, True), (code, "leaks found: 1" in said), said)
        self.assertEqual(0, self.commit("nothing")[0])

    def test_a_doc_left_behind_is_told_and_the_commit_goes_on(self):
        code, said = self.commit("no origin yet")
        self.assertEqual((0, False), (code, "RULE L3" in said), said)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        code, said = self.commit("changed")
        self.assertEqual((0, True), (code, "RULE L3 src/a.py changed, knowledge/a.md did not" in said), said)


if __name__ == "__main__":
    unittest.main()
