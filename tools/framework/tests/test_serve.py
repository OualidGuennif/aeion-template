#!/usr/bin/env python3
"""tools/framework/serve against a stand-in docker that records each call: what reaches the container, what is
refused before anything is built, and what is left after a failed start. No Docker, no network, no install."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_service import Service  # noqa: E402
import aeion_settings  # noqa: E402

# Each call is one JSON line; the plan names the subcommands that fail, and what they say.
DOCKER = """#!{python}
import json, sys
from pathlib import Path
here = Path(__file__).parent
plan = json.loads((here / "plan.json").read_text())
with (here / "calls").open("a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] in plan["fail"]:
    sys.exit(plan["stderr"])
print({{"inspect": plan["state"], "logs": "the log says why"}}.get(sys.argv[1], ""))
"""


class ServeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.project("app")
        self.fake = self.tmp / "fake"
        self.fake.mkdir()
        (self.fake / "docker").write_text(DOCKER.format(python=sys.executable))
        (self.fake / "docker").chmod(0o755)
        self.plan()
        self.service = Service()
        self.addCleanup(self.service.close)
        self.port = self.service.url.rsplit(":", 1)[1]

    def project(self, name):
        root = self.tmp / name
        for rel in ("tools/framework/serve", ".claude/hooks/aeion_settings.py", ".claude/hooks/project_files.py"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, root / rel)
        for rel in ("spec/spec.json", "src/a.py", "lib/b.py", "private.txt"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("{}\n")
        return root

    def plan(self, fail=(), stderr="", state="running 0"):
        (self.fake / "plan.json").write_text(json.dumps({"fail": list(fail), "stderr": stderr, "state": state}))
        (self.fake / "calls").write_text("")

    def serve(self, *args, root=None, path=None):
        """Run serve with only a PATH and a HOME, so no setting of the caller reaches it."""
        env = {"HOME": str(self.tmp), "PATH": path or f"{self.fake}{os.pathsep}{os.defpath}"}
        return subprocess.run([sys.executable, str((root or self.root) / "tools/framework/serve"), *args],
                              capture_output=True, text=True, env=env, timeout=60)

    def calls(self, name=None):
        calls = [json.loads(line) for line in (self.fake / "calls").read_text().splitlines()]
        return [call for call in calls if name in (None, call[0])]

    def test_up_serves_the_spec_and_the_code_read_only_on_this_machine(self):
        cache = self.root / aeion_settings.HEALTH_CACHE
        cache.parent.mkdir()
        cache.write_text("{}")
        result = self.serve("up", "--port", self.port)
        self.assertEqual(result.returncode, 0, result.stderr)
        run = self.calls("run")[0]
        # The spec's folder and the code, never the project's root and what else it holds.
        self.assertEqual([word for word in run if word.startswith("type=bind")],
                         [f"type=bind,source={self.root}/{folder},target=/project/{folder},readonly"
                          for folder in ("spec", "src")])
        self.assertEqual(run[run.index("--publish") + 1], f"127.0.0.1:{self.port}:8787")
        for limit in ("--read-only", "--cap-drop", "no-new-privileges:true", "--memory", "--pids-limit"):
            self.assertIn(limit, run)
        self.assertEqual(run[-4:], ["--repo", "/project", "--include", "src"])
        self.assertIn(f"tools/aeion-settings framework {self.service.url}", result.stdout)
        # A session that starts now asks the service again, not a remembered failure.
        self.assertFalse(cache.exists())
        # An existing image is not built again.
        self.assertEqual(self.calls("build"), [])

    def test_up_takes_other_code_folders_or_none(self):
        self.serve("up", "src", "lib", "--port", self.port)
        self.assertEqual(self.calls("run")[0][-6:], ["--repo", "/project", "--include", "src", "--include", "lib"])
        shutil.rmtree(self.root / "src")
        self.plan()
        result = self.serve("up", "--port", self.port)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--repo", self.calls("run")[0])
        self.assertIn("no @req comment is read", result.stdout)

    def test_the_image_is_built_once_from_the_tested_release(self):
        self.plan(fail=["image", "build"])
        result = self.serve("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("did not build", result.stderr)
        self.assertEqual(self.calls("build"), [["build", "-t", f"aeion-framework:{aeion_settings.TESTED}",
                         f"https://github.com/OualidGuennif/aeion-framework.git#v{aeion_settings.TESTED}"]])
        self.assertEqual(self.calls("run"), [])

    def test_check_runs_the_checker_without_network_and_keeps_its_exit_code(self):
        self.assertEqual(self.serve("check").returncode, 0)
        run = self.calls("run")[0]
        self.assertEqual(run[run.index("--network") + 1], "none")
        self.assertEqual(run[-3:], ["/app/AxiomSpec/axiom.py", "check", "/project/spec/spec.json"])
        self.plan(fail=["run"])
        self.assertEqual(self.serve("check").returncode, 1)

    def test_a_failed_start_says_why_and_leaves_no_container(self):
        self.service.set("/health/ready", 503, {})
        self.plan(state="restarting 1")
        result = self.serve("up", "--port", self.port)
        self.assertEqual(result.returncode, 1)
        self.assertIn("the log says why", result.stderr)
        self.assertIn("serve check", result.stderr)
        self.assertEqual([call[0] for call in self.calls()][-2:], ["logs", "rm"])
        self.plan(fail=["run"], stderr="Bind for 127.0.0.1:1 failed: port is already allocated")
        result = self.serve("up", "--port", self.port)
        self.assertEqual((result.returncode, "choose one with --port" in result.stderr), (1, True), result.stderr)
        self.assertEqual(self.calls()[-1][0], "rm")

    def test_two_checkouts_never_share_a_container_and_down_removes_its_own(self):
        names = []
        for root in (self.root, self.project("other/app")):
            self.plan()
            self.assertEqual(self.serve("down", root=root).returncode, 0)
            self.assertEqual(self.calls("rm")[0][:3], ["rm", "--force", "--volumes"])
            names.append(self.calls("rm")[0][3])
        self.assertEqual(len(set(names)), 2)
        self.assertTrue(all(name.startswith("aeion-framework-app-") for name in names))

    def test_refusals_come_before_docker(self):
        (self.root / "spec.json").write_text("{}\n")
        for args, reason in ((("up", ".."), "must be below"), (("up", "nope"), "no such code folder: nope"),
                             (("check", "--spec", "/elsewhere/spec.json"), "must be below"),
                             (("check", "--spec", "spec/none.json"), "does not exist yet"),
                             (("check", "--spec", "spec.json"), "a folder of its own")):
            result = self.serve(*args)
            self.assertEqual((result.returncode, reason in result.stderr), (1, True), result.stderr)
        for args in (("check", "src"), ("up", "--port", "0"), ("restart",)):
            self.assertEqual(self.serve(*args).returncode, 2)
        self.assertEqual(self.calls(), [])

    def test_docker_missing_or_stopped_is_said_in_one_line(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertIn("Docker is not installed", self.serve("up", path=str(empty)).stderr)
        self.plan(fail=["info"])
        result = self.serve("up")
        self.assertEqual((result.returncode, "start it" in result.stderr), (1, True), result.stderr)


if __name__ == "__main__":
    unittest.main()
