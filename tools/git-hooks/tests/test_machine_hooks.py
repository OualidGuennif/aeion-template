#!/usr/bin/env python3
"""A clone that turns on tools/git-hooks keeps the hooks its machine already had (core.hooksPath of the account or the
system): each one still runs, and what it refuses is refused. Every machine here is a throwaway home folder."""
import gzip
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import isolated_git  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[3]
HOOKS = ROOT / "tools/git-hooks"
DOC = ROOT / "knowledge/operations/build-and-test.md"
# githooks(5) of this version of git: change both together.
GIT_VERSION = "2.53"
GIT_HOOKS = set("""applypatch-msg pre-applypatch post-applypatch pre-commit pre-merge-commit prepare-commit-msg commit-msg
post-commit pre-rebase post-checkout post-merge pre-push pre-receive update proc-receive post-receive post-update
reference-transaction push-to-checkout pre-auto-gc post-rewrite sendemail-validate fsmonitor-watchman p4-changelist
p4-prepare-changelist p4-post-changelist p4-pre-submit post-index-change""".split())
MANUAL = next((page for page in (Path("/usr/share/man/man5/githooks.5.gz"), Path("/usr/share/man/man5/githooks.5")) if page.is_file()), None)
REFUSAL = "the hook of the machine refuses"


def hook_names():
    """Every hook of the repository: what git would start from the folder, whoever added it."""
    return sorted(path.name for path in HOOKS.iterdir() if not path.is_dir() and path.name != "machine-hook")


class Machine(unittest.TestCase):
    """A clone with the repository's hooks turned on, on a machine whose git configuration each test writes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home, self.system, self.clone = self.base / "home", self.base / "system-config", self.base / "clone"
        self.folder, self.seen = self.home / "machine-hooks", self.base / "seen"
        for folder in (self.home, self.folder, self.seen):
            folder.mkdir()
        # Nothing of the real machine: its git settings, and the mark a hook of its own leaves when it runs this suite.
        self.env = {name: value for name, value in os.environ.items() if not re.match("GIT_|AEION_|XDG_", name)}
        self.env |= {"HOME": str(self.home), "GIT_CONFIG_SYSTEM": str(self.system), "SEEN": str(self.seen)}
        for who in ("AUTHOR", "COMMITTER"):
            self.env |= {f"GIT_{who}_NAME": "t", f"GIT_{who}_EMAIL": "t@example.invalid"}
        # The clone, its remote, and the hooks as they are in this working tree.
        self.git("init", "-q", "--bare", "remote.git", cwd=self.base)
        self.git("init", "-q", "-b", "main", "clone", cwd=self.base)
        self.git("remote", "add", "origin", "../remote.git")
        shutil.copytree(HOOKS, self.clone / "tools/git-hooks", symlinks=True, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        # The checks of pre-commit have suites of their own.
        for check in ("knowledge/knowledge-check", "knowledge/doc-links", "repo-health/repo-health"):
            self.program(self.clone / "tools" / check, "exit 0")
        self.git("commit", "-q", "--allow-empty", "-m", "first")
        self.git("config", "core.hooksPath", "tools/git-hooks")

    def git(self, *args, cwd=None, code=0):
        done = subprocess.run(["git", *args], cwd=cwd or self.clone, env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30)
        if code is not None:
            self.assertEqual(done.returncode, code, f"git {' '.join(args)}\n{done.stdout}{done.stderr}")
        return done

    def program(self, path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def machine_hook(self, name, end="exit 0", folder=None):
        """A hook of the machine that records its arguments and its input, then ends as told."""
        self.program((folder or self.folder) / name, f'printf "%s\\n" "$@" >"$SEEN/{name}.args"\ncat >"$SEEN/{name}.input"\n{end}')

    def account(self, value, config=".gitconfig"):
        path = self.home / config
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'[core]\n\thooksPath = "{value}"\n')

    def refuses_main(self):
        """The usual guard of an account: no push to main, whatever the repository."""
        self.machine_hook("pre-push", f'if grep -q " refs/heads/main " "$SEEN/pre-push.input"; then echo "{REFUSAL}" >&2; exit 1; fi')

    def push_main(self, refused):
        done = self.git("push", "-q", "origin", "HEAD:main", code=1 if refused else 0)
        if refused:
            self.assertIn(REFUSAL, done.stderr)


@unittest.skipIf((ROOT / ".aeion-template").exists(), "this repository adopted the template (.aeion-template): its hooks are its own")
class EveryHookTests(Machine):
    def test_every_hook_passes_all_on_and_fails_as_the_machine_does(self):
        self.account(self.folder)
        given = self.base / "input"
        given.write_bytes(b"refs/heads/x 1 refs/heads/\xe9 2\nlast line, no end")
        self.assertIn("pre-push", hook_names())
        for name in hook_names():
            with self.subTest(hook=name):
                self.machine_hook(name, "exit 7")
                self.git("hook", "run", f"--to-stdin={given}", name, "--", "one", "two words", "", code=7)
                self.assertEqual((self.seen / f"{name}.args").read_text(), "one\ntwo words\n\n")
                self.assertEqual((self.seen / f"{name}.input").read_bytes(), given.read_bytes())

    def test_the_hooks_left_out_are_the_ones_the_document_names(self):
        sentence = re.search(r"Left out: (.*?)\.\s", DOC.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(sentence, f"{DOC.name} names the hooks tools/git-hooks leaves out")
        self.assertEqual(set(re.findall(r"`([^`]+)`", sentence[1])), GIT_HOOKS - set(hook_names()))
        self.assertEqual(set(hook_names()) - GIT_HOOKS, set(), "git starts no hook of this name")

    @unittest.skipUnless(MANUAL, "the manual page of git's hooks is not installed")
    def test_the_list_of_this_suite_is_the_one_of_the_manual(self):
        page = (gzip.decompress(MANUAL.read_bytes()) if MANUAL.suffix == ".gz" else MANUAL.read_bytes()).decode()
        self.compare_with_manual(page)

    def compare_with_manual(self, page):
        """The list against the text of a manual page; the page of another git may rightly name other hooks."""
        text = page.replace("\\&", "").replace("\\-", "-")
        found = re.search(r'^\.TH .*"Git (\d+\.\d+)', text, re.M)
        version = found[1] if found else "an unknown version"
        if version != GIT_VERSION:
            self.skipTest(f"the manual page is the one of git {version}, the list of this suite the one of git {GIT_VERSION}")
        self.assertEqual(set(re.findall(r'^\.SS "([^"]+)"', text, re.M)), GIT_HOOKS)

    def test_only_the_manual_of_the_same_git_is_compared(self):
        def page(version, hooks):
            title = '.TH "GITHOOKS" "5" "11/30/2026" "Git %s\\&.0" "Git Manual"' % version.replace(".", "\\&.")
            return "\n".join([title, *(f'.SS "{name}"'.replace("-", "\\-") for name in sorted(hooks))])
        self.compare_with_manual(page(GIT_VERSION, GIT_HOOKS))
        with self.assertRaisesRegex(self.failureException, "one-more-hook"):
            self.compare_with_manual(page(GIT_VERSION, GIT_HOOKS | {"one-more-hook"}))
        with self.assertRaisesRegex(unittest.SkipTest, rf"git 1\.0,.* git {re.escape(GIT_VERSION)}"):
            self.compare_with_manual(page("1.0", GIT_HOOKS | {"one-more-hook"}))


@unittest.skipIf((ROOT / ".aeion-template").exists(), "this repository adopted the template (.aeion-template): its hooks are its own")
class RealCommandTests(Machine):
    def test_a_push_to_main_the_machine_refuses_is_refused_in_local_mode(self):
        self.account(self.folder)
        self.refuses_main()
        self.push_main(refused=True)
        self.git("push", "-q", "origin", "HEAD:task")

    def test_a_switch_runs_the_post_checkout_of_the_machine(self):
        self.account(self.folder)
        self.machine_hook("post-checkout")
        head = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("switch", "-q", "-c", "other")
        self.assertEqual((self.seen / "post-checkout.args").read_text().split(), [head, head, "1"])

    def test_a_commit_the_machine_refuses_by_its_message_is_refused(self):
        self.account(self.folder)
        self.machine_hook("commit-msg", 'if grep -q secret "$1"; then exit 1; fi')
        self.git("commit", "-q", "--allow-empty", "-m", "a secret", code=1)
        self.git("commit", "-q", "--allow-empty", "-m", "a change")

    def test_a_machine_that_agrees_does_not_open_the_review_gate(self):
        self.account(self.folder)
        self.machine_hook("pre-push")
        self.git("config", "aeion.mode", "team")
        self.git("switch", "-q", "-c", "develop")
        head = self.git("rev-parse", "HEAD").stdout.strip()
        self.assertIn("no 'Review: OK'", self.git("push", "origin", "develop", code=1).stderr)
        self.assertEqual((self.seen / "pre-push.input").read_text(), f"refs/heads/develop {head} refs/heads/develop {'0' * 40}\n")
        self.assertEqual((self.seen / "pre-push.args").read_text().split(), ["origin", "../remote.git"])
        # The review opens it, and the machine can still refuse.
        (self.clone / ".aeion/reviews").mkdir(parents=True)
        (self.clone / f".aeion/reviews/{head}.md").write_text("Review: OK\n")
        self.machine_hook("pre-push", "exit 1")
        self.git("push", "origin", "develop", code=1)
        self.machine_hook("pre-push")
        self.git("push", "origin", "develop")

    def test_the_review_gate_reads_a_local_name_with_a_space_as_git_gives_it(self):
        self.account(self.folder)
        self.machine_hook("pre-push")
        self.git("config", "aeion.mode", "team")
        self.git("commit", "-q", "--allow-empty", "-m", "some words")
        self.git("branch", "a\u00a0b")
        head = self.git("rev-parse", "HEAD").stdout.strip()
        for source, local in (("a\u00a0b", "refs/heads/a\u00a0b"), ("HEAD^{/some words}", "HEAD^{/some words}")):
            with self.subTest(source=ascii(source)):
                refused = self.git("push", "--dry-run", "origin", f"{source}:refs/heads/develop", code=None)
                self.assertEqual((self.seen / "pre-push.input").read_text(encoding="utf-8"),
                                 f"{local} {head} refs/heads/develop {'0' * 40}\n")
                self.assertEqual(refused.returncode, 1, "the push went through")
                self.assertIn("no 'Review: OK'", refused.stderr)


@unittest.skipIf((ROOT / ".aeion-template").exists(), "this repository adopted the template (.aeion-template): its hooks are its own")
class MachineFolderTests(Machine):
    def setUp(self):
        super().setUp()
        self.refuses_main()

    def test_no_folder_changes_nothing(self):
        self.push_main(refused=False)
        self.assertEqual(list(self.seen.iterdir()), [])

    def test_a_home_path_with_a_space(self):
        self.folder.rename(self.home / "my hooks")
        self.account("~/my hooks")
        self.push_main(refused=True)

    def test_a_folder_named_by_an_included_file(self):
        self.account(self.folder, "included")
        (self.home / ".gitconfig").write_text("[include]\n\tpath = included\n")
        self.push_main(refused=True)

    def test_a_folder_named_by_the_second_file_of_the_account(self):
        self.account(self.folder, ".config/git/config")
        (self.home / ".gitconfig").write_text("[user]\n\tname = t\n")
        self.push_main(refused=True)

    def test_the_system_names_the_folder_until_the_account_does(self):
        self.system.write_text(f'[core]\n\thooksPath = "{self.folder}"\n')
        self.push_main(refused=True)
        self.account(self.home / "empty")
        self.push_main(refused=False)

    def test_a_hook_that_is_not_executable_is_skipped(self):
        self.account(self.folder)
        (self.folder / "pre-push").chmod(0o644)
        self.push_main(refused=False)

    def test_the_folder_of_this_clone_is_not_run_twice(self):
        for value in ("tools/git-hooks", self.clone / "tools/git-hooks"):
            self.account(value)
            self.push_main(refused=False)

    def test_a_folder_git_cannot_read_refuses(self):
        self.account("~no-such-user-here/hooks")
        self.assertIn("could not read core.hooksPath", self.git("commit", "--allow-empty", "-m", "x", code=1).stderr)

    def test_a_loop_is_refused_and_names_the_file_to_change(self):
        self.account(self.folder)
        self.machine_hook("post-commit", 'exec tools/git-hooks/post-commit "$@"')
        self.machine_hook("pre-push", 'exec tools/git-hooks/pre-push "$@" <"$SEEN/pre-push.input"')
        self.assertIn(f"Remove that call from {self.folder}/pre-push", self.git("push", "origin", "HEAD:main", code=1).stderr)
        self.assertIn(f"Remove that call from {self.folder}/post-commit", self.git("commit", "--allow-empty", "-m", "x").stderr)

    def test_the_mark_of_a_loop_set_by_hand_does_not_turn_the_machine_off(self):
        self.account(self.folder)
        self.env["AEION_MACHINE_HOOK"] = "pre-push"
        self.git("push", "origin", "HEAD:task", code=1)

    def test_a_machine_that_calls_the_hooks_of_a_clone_without_the_setting_is_no_loop(self):
        self.account(self.folder)
        self.git("config", "--unset", "core.hooksPath")
        self.machine_hook("pre-push", 'exec tools/git-hooks/pre-push "$@" <"$SEEN/pre-push.input"')
        self.push_main(refused=False)


if __name__ == "__main__":
    unittest.main()
