#!/usr/bin/env python3
"""Unit and fail-closed security tests for Aeion Packs (aeion-pack/v1) and tools/aeion-pack."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".claude/hooks"))
import aeion_packs as packs  # noqa: E402
import aeion_settings as settings  # noqa: E402

CLI = ROOT / "tools/aeion-pack"


class PacksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def copy_packs(self):
        shutil.copytree(ROOT / "packs", self.root / "packs")

    def cli(self, root, *args, env=None):
        base_env = {k: v for k, v in os.environ.items() if k != "AEION_PROFILE"}
        if env:
            base_env.update(env)
        return subprocess.run(
            [sys.executable, str(CLI), "--root", str(root), *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=base_env,
            timeout=30,
        )

    def test_repo_canonical_packs_validate_and_fingerprint(self):
        loaded = packs.validate_all_packs(ROOT, check_repo_refs=True)
        self.assertIn("human-dev", loaded)
        self.assertIn("autonomous-factory", loaded)
        af = loaded["autonomous-factory"]
        self.assertEqual(af["profile_alias"], "factory")
        self.assertRegex(af["pack_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(sorted(af["formulas"]), ["default_critical", "default_standard", "release"])
        # Deterministic SHA across repeated loads.
        self.assertEqual(af["pack_sha256"], packs.load_pack(ROOT, "autonomous-factory")["pack_sha256"])

    def test_cli_list_show_validate_status_on_repo(self):
        res_val = self.cli(ROOT, "validate", "--json")
        self.assertEqual(res_val.returncode, 0, res_val.stderr)
        self.assertTrue(json.loads(res_val.stdout)["ok"])

        res_list = self.cli(ROOT, "list", "--json")
        self.assertEqual(res_list.returncode, 0, res_list.stderr)
        ids = [p["id"] for p in json.loads(res_list.stdout)["packs"]]
        self.assertEqual(ids, ["autonomous-factory", "human-dev"])

        res_show = self.cli(ROOT, "show", "factory", "--json")
        self.assertEqual(res_show.returncode, 0, res_show.stderr)
        self.assertEqual(json.loads(res_show.stdout)["id"], "autonomous-factory")

        res_status = self.cli(ROOT, "status", "--json", env={"AEION_PROFILE": "factory"})
        self.assertEqual(res_status.returncode, 0, res_status.stderr)
        st = json.loads(res_status.stdout)
        self.assertEqual(st["profile"], "factory")
        self.assertEqual(st["pack_id"], "autonomous-factory")

    def test_skill_set_reads_pack_and_fails_closed_on_corruption(self):
        self.copy_packs()
        skills_root = self.root / ".agents/skills"
        for name in ("build", "adopt", "factory-run", "goldfish-spec"):
            (skills_root / name).mkdir(parents=True)
            (skills_root / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")

        fac = settings.skill_set(self.root, "factory")
        self.assertEqual(fac["pack"], "autonomous-factory")
        self.assertIn("factory-run", fac["active"])
        self.assertIn("adopt", fac["muted"])

        # Corrupt the factory pack -> skill_set must fail closed back to human.
        (self.root / "packs/autonomous-factory/pack.toml").write_text('schema = "bad/v0"\n', encoding="utf-8")
        corrupted = settings.skill_set(self.root, "factory")
        self.assertEqual(corrupted["profile"], "human")
        self.assertNotIn("pack", corrupted)
        self.assertIn("factory-run", corrupted["muted"])

    def test_rejects_invalid_schema_and_overlap(self):
        self.copy_packs()
        pfile = self.root / "packs/human-dev/pack.toml"
        pfile.write_text(pfile.read_text(encoding="utf-8").replace('aeion-pack/v1', 'aeion-pack/v99'), encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "schema must be"):
            packs.load_pack(self.root, "human-dev")

        # Overlap between include and exclude is refused.
        self.copy_packs_fresh()
        pfile = self.root / "packs/human-dev/pack.toml"
        pfile.write_text(pfile.read_text(encoding="utf-8").replace('exclude = ["factory-run", "goldfish-spec"]', 'exclude = ["build"]'), encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "both include and exclude"):
            packs.load_pack(self.root, "human-dev")

    def copy_packs_fresh(self):
        if (self.root / "packs").exists():
            shutil.rmtree(self.root / "packs")
        shutil.copytree(ROOT / "packs", self.root / "packs")

    def test_rejects_symlink_and_path_traversal(self):
        self.copy_packs()
        outside = self.root / "outside.toml"
        outside.write_text((ROOT / "packs/human-dev/pack.toml").read_text(encoding="utf-8"), encoding="utf-8")
        target = self.root / "packs/human-dev/pack.toml"
        target.unlink()
        target.symlink_to(outside)
        with self.assertRaises(packs.PackError):
            packs.load_pack(self.root, "human-dev")

        # Formula path traversal with '..' must be rejected.
        self.copy_packs_fresh()
        af = self.root / "packs/autonomous-factory/pack.toml"
        af.write_text(af.read_text(encoding="utf-8").replace("formulas/standard-pr.toml", "../human-dev/pack.toml"), encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "path traversal"):
            packs.load_pack(self.root, "autonomous-factory")

        # Symlink inside formulas/ must be rejected by O_NOFOLLOW.
        self.copy_packs_fresh()
        formula_file = self.root / "packs/autonomous-factory/formulas/standard-pr.toml"
        real_copy = self.root / "external-formula.toml"
        real_copy.write_bytes(formula_file.read_bytes())
        formula_file.unlink()
        formula_file.symlink_to(real_copy)
        with self.assertRaises(packs.PackError):
            packs.load_pack(self.root, "autonomous-factory")

    def test_rejects_oversized_file_role_escalation_and_cyclic_or_weak_formula(self):
        self.copy_packs()
        # File > 64 KiB rejected.
        pfile = self.root / "packs/human-dev/pack.toml"
        pfile.write_text(pfile.read_text(encoding="utf-8") + "\n# " + ("x" * 70_000) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "exceeds"):
            packs.load_pack(self.root, "human-dev")

        # Author role cannot allow push to main.
        self.copy_packs_fresh()
        af = self.root / "packs/autonomous-factory/pack.toml"
        af.write_text(af.read_text(encoding="utf-8").replace("can_push_main = false", "can_push_main = true"), encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "can_push_main = false"):
            packs.load_pack(self.root, "autonomous-factory")

        # CRITICAL formula missing secops-sentinel must be rejected.
        self.copy_packs_fresh()
        crit = self.root / "packs/autonomous-factory/formulas/critical-pr.toml"
        crit.write_text(crit.read_text(encoding="utf-8").replace('target = "secops-sentinel"', 'target = "other"'), encoding="utf-8")
        with self.assertRaisesRegex(packs.PackError, "secops-sentinel"):
            packs.load_pack(self.root, "autonomous-factory")

        # Formula dependency cycle must be rejected.
        self.copy_packs_fresh()
        std = self.root / "packs/autonomous-factory/formulas/standard-pr.toml"
        std.write_text(
            std.read_text(encoding="utf-8").replace(
                'id = "quarantine_gate"\nkind = "control"',
                'id = "quarantine_gate"\nkind = "control"\nneeds = ["merge_pr"]',
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(packs.PackError, "cycle"):
            packs.load_pack(self.root, "autonomous-factory")


if __name__ == "__main__":
    unittest.main()
