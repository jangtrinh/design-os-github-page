"""The self-check of this repository, and the one the delivery scaffolder writes, must reject empty manifests."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest

from support import SCRIPTS, ScriptCase

MANIFESTS = (
    ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json",
    ".factory-plugin/plugin.json", ".factory-plugin/marketplace.json",
)


class SelfCheck(ScriptCase):
    def setUp(self) -> None:
        super().setUp()
        proc = self.run_script("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", "scripts/self_check.py"], cwd=self.repo, capture_output=True, text=True, timeout=60)

    def test_scaffolded_repository_passes(self) -> None:
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_manifest_without_content_is_named(self) -> None:
        for rel in MANIFESTS:
            original = (self.repo / rel).read_text(encoding="utf-8")
            for bad in ("{}", '{"name": " "}', '{"name": 7}', "[]", "null", "{"):
                with self.subTest(rel=rel, bad=bad):
                    self.write(rel, bad)
                    proc = self.check()
                    self.assertEqual(proc.returncode, 1, proc.stdout)
                    self.assertIn(rel, proc.stderr)
                    self.assertNotIn("Traceback", proc.stderr)
            self.write(rel, original)

    def test_marketplace_without_plugins_is_named(self) -> None:
        for rel in (m for m in MANIFESTS if m.endswith("marketplace.json")):
            original = (self.repo / rel).read_text(encoding="utf-8")
            for plugins in ([], None, "all"):
                with self.subTest(rel=rel, plugins=plugins):
                    self.write(rel, json.dumps({"name": "demo", "plugins": plugins}))
                    proc = self.check()
                    self.assertEqual(proc.returncode, 1, proc.stdout)
                    self.assertIn(rel, proc.stderr)
            self.write(rel, original)

    def test_this_repository_uses_the_generated_script(self) -> None:
        self.assertEqual((SCRIPTS / "self_check.py").read_bytes(), (self.repo / "scripts/self_check.py").read_bytes())


if __name__ == "__main__":
    unittest.main()
