"""Exercise actual lean CLI with observed body bytes. Synthetic fixtures, not live HTTP."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "lean_cards.mjs"


class TestLeanObservedProductionData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.full = Path(self.tmp.name) / "full.json"
        self.lean = Path(self.tmp.name) / "lean.json"
        self.observed = Path(self.tmp.name) / "observed.json"
        self.full.write_text(json.dumps({"cards": [
            {"id": "A", "title": "기존 카드 수정", "fact": "new", "internal": "not public"},
            {"id": "B", "title": "보존", "related": ["A"]}
        ]}, ensure_ascii=False), encoding="utf-8")
        self.env = dict(os.environ, CARDS_FULL_PATH=str(self.full),
                        CARDS_PUBLIC_PATH=str(self.lean))
        self.assertEqual(self.run_cli().returncode, 0)
        self.observed.write_bytes(self.lean.read_bytes())

    def run_cli(self, *args):
        return subprocess.run(["node", str(SCRIPT), *args], env=self.env,
                              capture_output=True, text=True, encoding="utf-8")

    def test_exact_bytes_and_no_write(self):
        before = [p.read_bytes() for p in (self.full, self.lean, self.observed)]
        r = self.run_cli("--check", "--observed-file", str(self.observed))
        self.assertEqual(r.returncode, 0, r.stderr)
        receipt = json.loads(r.stdout.splitlines()[0])
        self.assertEqual(receipt["status"], "PASS_DATA_BYTES_ONLY")
        self.assertEqual(receipt["card_count"], 2)
        for key, raw in zip(("full_sha256", "lean_sha256", "observed_sha256"), before):
            self.assertEqual(receipt[key], hashlib.sha256(raw).hexdigest())
        for key in ("http_capture_verified", "deployment_verified", "ui_verified"):
            self.assertIs(receipt[key], False)
        self.assertEqual(before, [p.read_bytes() for p in (self.full, self.lean, self.observed)])

    def test_stale_update_same_count_fails(self):
        self.observed.write_bytes(self.lean.read_bytes().replace(b'"new"', b'"old"'))
        self.assertNotEqual(self.run_cli("--check", "--observed-file", str(self.observed)).returncode, 0)

    def test_truncated_and_extra_bytes_fail(self):
        for raw in (b'{"cards":', self.lean.read_bytes() + b"\n"):
            with self.subTest(raw=raw):
                self.observed.write_bytes(raw)
                self.assertNotEqual(self.run_cli("--check", "--observed-file", str(self.observed)).returncode, 0)

    def test_observed_alias_fails(self):
        self.assertNotEqual(self.run_cli("--check", "--observed-file", str(self.lean)).returncode, 0)
        self.observed.unlink()
        os.link(self.lean, self.observed)
        self.assertNotEqual(self.run_cli("--check", "--observed-file", str(self.observed)).returncode, 0)

    def test_bad_flags_do_not_write(self):
        before = self.lean.read_bytes()
        for args in (("--observed-file", str(self.observed)),
                     ("--check", "--observed-file"),
                     ("--check", "--observed-file", str(self.observed),
                      "--observed-file", str(self.observed)),
                     ("--check", "--dry", "--observed-file", str(self.observed))):
            with self.subTest(args=args):
                self.assertNotEqual(self.run_cli(*args).returncode, 0)
        self.assertEqual(before, self.lean.read_bytes())

    def test_stale_repo_projection_fails_even_with_matching_observation(self):
        old = self.lean.read_bytes().replace(b'"new"', b'"old"')
        self.lean.write_bytes(old)
        self.observed.write_bytes(old)
        self.assertNotEqual(self.run_cli("--check", "--observed-file", str(self.observed)).returncode, 0)

    def test_legacy_check_preserved(self):
        self.assertEqual(self.run_cli("--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
