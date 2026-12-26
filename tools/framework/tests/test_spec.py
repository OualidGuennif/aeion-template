#!/usr/bin/env python3
"""tools/framework/spec against a local stand-in for a registry: what it writes, and everything it refuses to write."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_service import Service  # noqa: E402
import aeion_settings  # noqa: E402

CLI = ROOT / "tools/framework/spec"


def text(project="PROJECT-010", version="1.0.0", imports=(), name="Refund ledger"):
    return {"format": "axiomspec/0.4", "project": {"id": project, "name": name}, "release": {"version": version, "previous": None},
            "imports": [{"id": "IMPORT-001", "project_id": item["project"]["id"], "version": item["release"]["version"],
                         "spec_sha256": aeion_settings.fingerprint(item), "uses": []} for item in imports], "nodes": [], "edges": []}


class Registry(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.service = Service()
        self.addCleanup(self.service.close)
        self.held = {}
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("AEION_")}

    def publish(self, *specs, status="pass", tied=()):
        """The registry holds these too; the last accepted one of a project is its accepted head."""
        for spec in specs:
            digest, project = aeion_settings.fingerprint(spec), spec["project"]["id"]
            self.service.set(f"/v1/releases/{digest}", 200, spec)
            rows = self.held.setdefault(project, [])
            rows.append({"version": spec["release"]["version"], "spec_sha256": digest, "status": status})
            passed = [{key: row[key] for key in ("version", "spec_sha256")} for row in rows if row["status"] == "pass"]
            self.service.set(f"/v1/projects/{project}", 200, {"project_id": project, "releases": rows, "tied_heads": list(tied),
                                                              "accepted_head": passed[-1] if passed else None})
        self.service.set("/v1/snapshots", 200, {"mode": "organization", "snapshots": [
            {"project_id": project, **row} for project, rows in self.held.items() for row in rows]})

    def spec(self, *args, code=0, base=None, **env):
        done = subprocess.run([sys.executable, str(CLI), *args, "--root", str(self.root)], capture_output=True, text=True,
                              env={**self.env, "AEION_REGISTRY": base or self.service.url, **env}, timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stdout + done.stderr

    def files(self):
        return {str(path.relative_to(self.root)): path.read_text() for path in self.root.rglob("*") if path.is_file()}

    def test_pull_writes_what_framework_mode_reads(self):
        shared = text("PROJECT-002", "2.0.0", name="Identity")
        deeper = text("PROJECT-003", "1.0.0", [shared], name="Payments")
        self.publish(shared, deeper, text(imports=[deeper]))
        said = self.spec("pull", "PROJECT-010")
        self.assertIn("PROJECT-010 1.0.0, Refund ledger", said)
        self.assertEqual(sorted(self.files()), ["axiom.lock.json", "spec/imports/PROJECT-002-2.0.0.json", "spec/imports/PROJECT-003-1.0.0.json",
                                                "spec/spec.json"])
        found, digest, path, problem = aeion_settings.local_spec(self.root)
        self.assertEqual((found, path, problem), (text(imports=[deeper]), "spec/spec.json", None))
        self.assertEqual(json.loads(self.files()["axiom.lock.json"])["spec_sha256"], digest)

    def test_a_later_pull_follows_the_accepted_release_and_leaves_no_old_import(self):
        shared = text("PROJECT-002", "2.0.0")
        self.publish(shared, text(imports=[shared]))
        self.spec("pull", "PROJECT-010")
        self.assertIn("already here", self.spec("pull"))
        self.publish(text(version="1.1.0"))
        self.publish(text(version="1.2.0"), status="fail")
        self.assertIn("PROJECT-010 1.1.0, it was 1.0.0", self.spec("pull"))
        self.assertEqual(sorted(self.files()), ["axiom.lock.json", "spec/spec.json"])
        self.assertIn("1.0.0", self.spec("pull", "--version", "1.0.0"))
        self.assertIn("no single accepted version 1.2.0", self.spec("pull", "--version", "1.2.0", code=1))
        self.assertIn("no version 9.0.0; it holds 1.0.0 (pass)", self.spec("pull", "--version", "9.0.0", code=1))

    def test_the_place_of_an_existing_lock_is_kept(self):
        self.publish(text())
        self.spec("pull", "PROJECT-010")
        (self.root / "knowledge").mkdir()
        (self.root / "spec").rename(self.root / "knowledge/spec")
        lock = json.loads((self.root / "axiom.lock.json").read_text())
        (self.root / "axiom.lock.json").unlink()
        (self.root / "knowledge/spec/axiom.lock.json").write_text(json.dumps({**lock, "spec_path": "spec.json"}))
        self.publish(text(version="1.1.0"))
        self.spec("pull")
        self.assertEqual(sorted(self.files()), ["knowledge/spec/axiom.lock.json", "knowledge/spec/spec.json"])
        self.assertIsNone(aeion_settings.local_spec(self.root)[3])

    def test_nothing_is_written_when_the_release_cannot_be_trusted(self):
        good, other = text(), text("PROJECT-011")
        digest = aeion_settings.fingerprint(good)
        for why, prepare, said in (
                ("no program of that name", lambda: None, "NOT_FOUND"),
                ("nothing accepted", lambda: self.publish(good, status="unknown"), "no accepted release"),
                ("two last versions", lambda: self.publish(good, tied=("a" * 64, "b" * 64)), "two releases claim the last version"),
                ("two accepted ones of one version, below a newer one that is not", lambda: (
                    self.publish(good, text(name="Another")), self.publish(text(version="1.1.0"), status="fail")), "no single accepted version 1.0.0"),
                ("another content under the digest", lambda: (self.publish(good), self.service.set(f"/v1/releases/{digest}", 200, other)),
                 "the registry answered PROJECT-011"),
                ("no specification", lambda: (self.publish(good), self.service.set(f"/v1/releases/{digest}", 200, {"a": 1})), "is not a specification"),
                ("an import it does not hold", lambda: self.publish(text(imports=[other])), "NOT_FOUND"),
                ("an answer of another service", lambda: self.service.set("/v1/projects/PROJECT-010", 200, {}), "not what aeion-framework promises")):
            with self.subTest(why):
                self.held, self.service.routes = {}, {}
                prepare()
                self.assertIn(said, self.spec("pull", "PROJECT-010", code=1))
                self.assertEqual(self.files(), {})

    def test_a_specification_edited_here_is_never_replaced(self):
        self.publish(text())
        self.spec("pull", "PROJECT-010")
        self.publish(text(version="1.1.0"))
        spec = self.root / "spec/spec.json"
        spec.write_text(spec.read_text().replace("Refund ledger", "My ledger"))
        before = self.files()
        self.assertIn("was edited here", self.spec("pull", code=1))
        (self.root / "axiom.lock.json").unlink()
        self.assertIn("without a lock", self.spec("pull", "PROJECT-010", code=1))
        self.assertEqual(self.files(), {name: before[name] for name in ("spec/spec.json",)})

    def test_another_program_is_a_decision_of_the_repository(self):
        self.publish(text(), text("PROJECT-011"))
        self.spec("pull", "PROJECT-010")
        self.assertIn("this repository holds PROJECT-010", self.spec("pull", "PROJECT-011", code=1))

    def test_list_and_the_ways_to_name_a_registry(self):
        self.assertIn("holds no specification yet", (self.publish(), self.spec("list"))[1])
        self.publish(text(), text(version="1.1.0"))
        self.publish(text("PROJECT-011"), status="fail")
        self.assertEqual(self.spec("list").splitlines(), ["PROJECT-010  1.1.0    Refund ledger", "PROJECT-011  -        no accepted release"])
        self.assertIn("no registry", self.spec("list", code=1, AEION_REGISTRY=""))
        self.assertIn("name the program", self.spec("pull", code=1))
        self.assertIn("unreachable", self.spec("list", "--from", "http://127.0.0.1:9", code=1))
        self.assertIn("http:// or https://", self.spec("list", "--from", "file:///etc", code=1))
        self.assertIn("PROGRAM is an ID", self.spec("pull", "../x", code=2))
        self.spec("list", AEION_FRAMEWORK_TOKEN="t")
        self.assertEqual(self.service.seen[-1][1], "Bearer t")


if __name__ == "__main__":
    unittest.main()
