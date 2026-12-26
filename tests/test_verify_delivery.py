"""The delivery verifier must go red on a package that only looks complete."""

from __future__ import annotations

import json
import unittest

from support import ScriptCase

VERIFY = "verify-repo-delivery.py"
MANIFESTS = (
    ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json",
    ".agents/plugins/marketplace.json", ".factory-plugin/plugin.json", ".factory-plugin/marketplace.json",
)


class DeliveryVerifier(ScriptCase):
    def setUp(self) -> None:
        super().setUp()
        proc = self.run_script("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.write("docs/images/cover.png", "png")

    def verify(self) -> dict:
        proc = self.run_script(VERIFY, "--json", self.repo)
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        report = json.loads(proc.stdout)[0]
        self.assertEqual(proc.returncode == 0, report["passed"])
        return report["gates"]

    def assert_red(self, gate: str, *needles: str) -> None:
        result = self.verify()[gate]
        self.assertFalse(result["passed"], needles)
        for needle in needles:
            self.assertIn(needle, " ".join(result["issues"]))

    def test_scaffolded_package_passes(self) -> None:
        for name, gate in self.verify().items():
            self.assertTrue(gate["passed"], (name, gate))

    def test_empty_manifests(self) -> None:
        for rel in MANIFESTS:
            self.write(rel, "{}\n")
        self.assert_red("D1_PLUGIN_MANIFESTS", *MANIFESTS)

    def test_versions_that_disagree(self) -> None:
        self.edit(".codex-plugin/plugin.json", '"version": "1.0.0"', '"version": "2.0.0"')
        self.assert_red("D1_PLUGIN_MANIFESTS", "2.0.0", "1.0.0", ".codex-plugin/plugin.json")

    def test_names_that_disagree(self) -> None:
        self.edit(".factory-plugin/plugin.json", '"name": "design-os-github-page"', '"name": "other"')
        self.assert_red("D1_PLUGIN_MANIFESTS", "other")

    def test_marketplace_that_offers_another_plugin_or_a_missing_folder(self) -> None:
        self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", "plugins": [{"name": "other", "source": "./"}]}))
        self.assert_red("D1_PLUGIN_MANIFESTS", "design-os-github-page")
        self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", "plugins": [{"name": "design-os-github-page", "source": "./gone"}]}))
        self.assert_red("D1_PLUGIN_MANIFESTS", "./gone")

    def test_bundle_layout_is_accepted(self) -> None:
        plugin = (self.repo / ".claude-plugin/plugin.json").read_text(encoding="utf-8")
        (self.repo / ".claude-plugin/plugin.json").unlink()
        self.write("bundles/claude-code/.claude-plugin/plugin.json", plugin)
        self.write(".claude-plugin/marketplace.json", json.dumps(
            {"name": "local", "plugins": [{"name": "design-os-github-page", "source": "./bundles/claude-code"}]}))
        self.assertEqual(self.verify()["D1_PLUGIN_MANIFESTS"]["issues"], [])

    def test_logo_without_a_file(self) -> None:
        self.edit(".codex-plugin/plugin.json", "./docs/images/cover.png", "./docs/images/gone.png")
        self.assert_red("D1_PLUGIN_MANIFESTS", "gone.png")

    def test_unusual_json_is_an_issue_not_a_crash(self) -> None:
        self.write(".codex-plugin/plugin.json", json.dumps({"name": 1, "version": [], "description": None, "interface": "x", "skills": 3}))
        self.write(".factory-plugin/marketplace.json", json.dumps({"name": "m", "plugins": ["x", {"name": "design-os-github-page", "source": 5}]}))
        self.assert_red("D1_PLUGIN_MANIFESTS", ".codex-plugin/plugin.json")

    def test_broken_local_link_in_readme(self) -> None:
        (self.repo / "docs/cookbook.md").rename(self.repo / "docs/recipes.md")
        self.assert_red("D4_README_12_SECTIONS", "docs/cookbook.md")

    def test_links_github_resolves_are_accepted(self) -> None:
        self.write("docs/my notes.md", "x")
        with (self.repo / "README.md").open("a", encoding="utf-8") as readme:
            readme.write('\n[a](docs/my%20notes.md#top "Notes") [b](/LICENSE) [c](../../issues) [d](#quickstart) [e](mailto:a@b.c) [f](docs/)\n'
                         '```md\n[sample](not/there.md)\n```\n`[sample](not/there.md)`\n')
        self.assertEqual(self.verify()["D4_README_12_SECTIONS"]["issues"], [])

    def test_image_with_a_title(self) -> None:
        with (self.repo / "README.md").open("a", encoding="utf-8") as readme:
            readme.write('\n![Cover](docs/images/cover.png "The cover")\n')
        self.assertEqual(self.verify()["D5_IMAGE_PATHS_VALID"]["issues"], [])

    def test_image_missing_or_outside_the_repository(self) -> None:
        for src in ("docs/images/gone.png", "../outside.png"):
            with self.subTest(src=src):
                (self.tmp / "outside.png").write_text("png", encoding="utf-8")
                self.edit("README.md", 'src="docs/images/cover.png"', f'src="{src}"')
                self.assert_red("D5_IMAGE_PATHS_VALID", src)
                self.edit("README.md", f'src="{src}"', 'src="docs/images/cover.png"')

    def test_missing_directory_is_a_usage_error(self) -> None:
        proc = self.run_script(VERIFY, self.repo, self.tmp / "nope")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("nope", proc.stderr)


if __name__ == "__main__":
    unittest.main()
