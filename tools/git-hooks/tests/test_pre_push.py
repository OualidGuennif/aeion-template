#!/usr/bin/env python3
"""Run the real pre-push hook against a disposable repository and a local bare remote."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import isolated_git  # noqa: E402, F401

HOOK = Path(__file__).resolve().parents[1] / "pre-push"


class PrePushTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "work"
        remote = Path(self.tmp.name) / "remote.git"
        self.git("init", "-q", "--bare", str(remote), cwd=self.tmp.name)
        self.git("init", "-q", "-b", "main", str(self.root), cwd=self.tmp.name)
        self.git("remote", "add", "origin", str(remote))
        # The gate runs in the team flow only.
        self.git("config", "aeion.mode", "team")
        self.commit("initial")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "develop")

    def git(self, *args, cwd=None):
        # No host-wide hook may refuse a fixture's push; push() starts the hook under test directly.
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=t",
                               "-c", "user.email=t@example.invalid", *args],
                              cwd=cwd or self.root, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def push(self, remote_ref, sha, remote_sha="0" * 40, local=b"refs/heads/x"):
        return self.hook(local + f" {sha} {remote_ref} {remote_sha}\n".encode())

    def hook(self, given):
        """The hook with these bytes as the list git gives; a name in it need not be UTF-8."""
        done = subprocess.run([sys.executable, str(HOOK), "origin", "url"], cwd=self.root, input=given,
                              capture_output=True, timeout=10)
        done.stderr = done.stderr.decode(errors="replace")
        return done

    def review(self, sha, text):
        folder = self.root / ".aeion/reviews"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{sha}.md").write_text(text)

    def test_develop_needs_an_ok_review_of_the_exact_commit(self):
        sha = self.commit("work")
        self.assertEqual(self.push("refs/heads/develop", sha).returncode, 1)
        self.review(sha, "Review: NOT OK\n- a finding\n")
        self.assertEqual(self.push("refs/heads/develop", sha).returncode, 1)
        self.review(sha, "Review: OK\n")
        self.assertEqual(self.push("refs/heads/develop", sha).returncode, 0)
        # A review of an older commit does not cover new work.
        newer = self.commit("more work")
        self.assertIn("no 'Review: OK'", self.push("refs/heads/develop", newer).stderr)

    def test_main_is_refused_and_develop_may_catch_up_with_it(self):
        sha = self.git("rev-parse", "HEAD")
        self.assertIn("release pull request", self.push("refs/heads/main", sha).stderr)
        # After a release, develop fast-forwards to the merged main; that commit was reviewed in the release.
        self.git("fetch", "-q", "origin")
        self.assertEqual(self.push("refs/heads/develop", sha).returncode, 0)

    def test_deletions_tags_and_task_branches_pass(self):
        sha = self.commit("work")
        self.assertEqual(self.push("refs/heads/develop", "0" * 40).returncode, 0)
        self.assertEqual(self.push("refs/tags/v1.3.0", sha).returncode, 0)
        self.assertEqual(self.push("refs/heads/task/x", sha).returncode, 0)

    def test_local_mode_the_default_pushes_main_without_the_team_flow(self):
        sha = self.commit("play")
        self.git("config", "aeion.mode", "local")
        self.assertEqual(self.push("refs/heads/main", sha).returncode, 0)
        self.git("config", "--unset", "aeion.mode")
        self.assertEqual(self.push("refs/heads/main", sha).returncode, 0)
        self.git("config", "aeion.mode", "team")
        self.assertEqual(self.push("refs/heads/main", sha).returncode, 1)

    def test_a_symlinked_review_is_not_a_verdict(self):
        sha = self.commit("work")
        target = Path(self.tmp.name) / "elsewhere.md"
        target.write_text("Review: OK\n")
        (self.root / ".aeion/reviews").mkdir(parents=True)
        (self.root / ".aeion/reviews" / f"{sha}.md").symlink_to(target)
        self.assertEqual(self.push("refs/heads/develop", sha).returncode, 1)

    def test_no_space_in_the_local_name_hides_a_push_to_develop(self):
        sha = self.commit("work")
        spaces = [char for char in map(chr, range(sys.maxunicode + 1)) if char.isspace()]
        names = [name for name in (f"refs/heads/a{char}b".encode() for char in spaces)
                 if subprocess.run(["git", "check-ref-format", name], check=False).returncode == 0]
        self.assertIn("refs/heads/a\u00a0b".encode(), names)
        for name in names:
            with self.subTest(name=ascii(name.decode())):
                done = self.push("refs/heads/develop", sha, local=name)
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn("no 'Review: OK'", done.stderr)

    def test_every_form_of_local_name_meets_the_same_rules(self):
        sha = self.commit("work")
        forms = ("refs/heads/a\u00a0b".encode(), b"HEAD^{/some more words}", b"refs/heads/caf\xe9")
        for local in forms:
            with self.subTest(local=local):
                self.assertIn("no 'Review: OK'", self.push("refs/heads/develop", sha, local=local).stderr)
                self.assertIn("release pull request", self.push("refs/heads/main", sha, local=local).stderr)
                task = self.push("refs/heads/task/x", sha, local=local)
                self.assertEqual((task.returncode, task.stderr), (0, ""))
        self.review(sha, "Review: OK\n")
        for local in forms:
            with self.subTest(local=local, review="OK"):
                self.assertEqual(self.push("refs/heads/develop", sha, local=local).returncode, 0)

    def test_a_line_that_cannot_be_read_is_refused_and_no_line_passes(self):
        sha = self.commit("work")
        for given in (b"refs/heads/x\n", f"{sha} refs/heads/develop {sha}\n".encode()):
            with self.subTest(given=given):
                done = self.hook(given)
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn("could not be read", done.stderr)
        self.assertEqual(self.hook(b"").returncode, 0)


if __name__ == "__main__":
    unittest.main()
