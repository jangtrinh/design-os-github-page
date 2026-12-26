"""Neither scaffolder may replace a file the user already has unless told to."""

from __future__ import annotations

import json
import unittest

from support import ScriptCase

DELIVERY = "scaffold-repo-delivery.py"
PAGES = "scaffold-repo-pages.py"


class DeliveryScaffolder(ScriptCase):
    MINE = {
        "README.md": "# My own README\n",
        "PRIVACY.md": "# My own privacy policy\n",
        "scripts/self_check.py": "print('my own checks')\n",
        "commands/doctor.md": "# my doctor\n",
        "prompts/doctor.md": "# my doctor\n",
        ".codex-plugin/plugin.json": '{"name": "design-os-apple", "version": "0.3.0"}\n',
    }

    def scaffold(self, *args: str):
        return self.run_script(DELIVERY, "--repo-root", self.repo, "--slug", "design-os-apple", *args)

    def read(self, rel: str) -> str:
        return (self.repo / rel).read_text(encoding="utf-8")

    def seed(self) -> None:
        for rel, text in self.MINE.items():
            self.write(rel, text)

    def test_existing_files_are_kept_and_named(self) -> None:
        self.seed()
        proc = self.scaffold()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for rel, text in self.MINE.items():
            self.assertEqual(self.read(rel), text, rel)
            self.assertIn(rel, proc.stdout)
        self.assertTrue((self.repo / "SECURITY.md").is_file())

    def test_new_manifests_take_the_version_the_repository_already_has(self) -> None:
        self.seed()
        self.scaffold()
        self.assertEqual(json.loads(self.read(".claude-plugin/plugin.json"))["version"], "0.3.0")

    def test_version_comes_from_a_bundled_manifest_or_the_package(self) -> None:
        for rel, text in (("bundles/claude-code/.claude-plugin/plugin.json", '{"version": "2.1.0"}'), ("package.json", '{"version": "0.4.1"}'),
                          ("pyproject.toml", '[project] # x\nname = "x"\nversion = "0.2.0"\n[tool.y]\nversion = "9"\n')):
            with self.subTest(rel=rel):
                source = self.write(rel, text)
                self.write(".codex-plugin/plugin.json", '{"version": "  "}')
                self.scaffold()
                self.assertIn(json.loads(self.read(".factory-plugin/plugin.json"))["version"], text)
                source.unlink()
                (self.repo / ".factory-plugin/plugin.json").unlink()
                (self.repo / ".claude-plugin/plugin.json").unlink()

    def test_front_matter_after_a_byte_order_mark_is_recognised(self) -> None:
        text = "\ufeff---\nname: own\ndescription: x\n---\n"
        self.write("skills/own/SKILL.md", text)
        self.scaffold()
        self.assertEqual(self.read("skills/own/SKILL.md"), text)

    def test_force_does_not_write_through_a_link_inside_the_repository(self) -> None:
        notes = self.write("notes.md", "mine\n")
        (self.repo / "commands").mkdir()
        (self.repo / "commands/doctor.md").symlink_to(notes)
        self.scaffold("--force")
        self.assertEqual(self.read("notes.md"), "mine\n")

    def test_linked_files_are_not_offered_to_force(self) -> None:
        (self.tmp / "shared").mkdir()
        (self.tmp / "shared/doctor.md").write_text("theirs", encoding="utf-8")
        (self.repo / "commands").symlink_to(self.tmp / "shared")
        (self.repo / "prompts").symlink_to("prompts")
        proc = self.scaffold()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for rel in ("commands/doctor.md", "prompts/doctor.md"):
            self.assertIn(f"always kept: {rel}", proc.stdout)

    def test_symlinks_and_folders_are_left_alone(self) -> None:
        outside = self.tmp / "outside.md"
        (self.repo / "PRIVACY.md").symlink_to(outside)
        (self.repo / "docs/cookbook.md").mkdir(parents=True)
        (self.tmp / "shared").mkdir()
        (self.repo / "commands").symlink_to(self.tmp / "shared")
        proc = self.scaffold("--force")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(outside.exists())
        self.assertEqual(list((self.tmp / "shared").iterdir()), [])
        self.assertIn("always kept: PRIVACY.md", proc.stdout)

    def test_force_replaces_files_but_not_the_version(self) -> None:
        self.seed()
        proc = self.scaffold("--force")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotEqual(self.read("PRIVACY.md"), self.MINE["PRIVACY.md"])
        self.assertEqual(json.loads(self.read(".codex-plugin/plugin.json"))["version"], "0.3.0")

    def test_force_never_replaces_files_only_the_owner_can_write(self) -> None:
        owned = ("LICENSE", "CHANGELOG.md", "SECURITY.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "llms.txt", "docs/cookbook.md")
        for rel in owned:
            self.write(rel, f"mine: {rel}\n")
        proc = self.scaffold("--force")
        for rel in owned:
            self.assertEqual(self.read(rel), f"mine: {rel}\n")
            self.assertIn(f"always kept: {rel}", proc.stdout)

    def test_skill_without_frontmatter_keeps_its_body(self) -> None:
        self.write("skills/mine/SKILL.md", "# Body\n")
        proc = self.scaffold()
        text = self.read("skills/mine/SKILL.md")
        self.assertTrue(text.startswith("---\nname: mine\n"), text)
        self.assertTrue(text.endswith("# Body\n"), text)
        self.assertIn("amended: skills/mine/SKILL.md", proc.stdout)

    def test_write_readme_replaces_only_the_readme(self) -> None:
        self.seed()
        self.scaffold("--write-readme")
        self.assertIn("## Why this exists", self.read("README.md"))
        self.assertEqual(self.read("PRIVACY.md"), self.MINE["PRIVACY.md"])

    def test_no_readme_never_touches_the_readme(self) -> None:
        self.scaffold("--no-readme", "--force")
        self.assertFalse((self.repo / "README.md").exists())

    def test_dry_run_writes_nothing(self) -> None:
        self.write("README.md", "# Mine\n")
        proc = self.scaffold("--dry-run", "--force")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("SECURITY.md", proc.stdout)
        self.assertEqual([p.name for p in self.repo.iterdir()], ["README.md"])
        self.assertEqual(self.read("README.md"), "# Mine\n")

    def test_second_run_changes_nothing(self) -> None:
        self.scaffold()
        before = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        proc = self.scaffold()
        self.assertEqual({p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}, before)
        self.assertIn("0 created", proc.stdout)

    def test_missing_hero_image_is_reported(self) -> None:
        self.assertIn("docs/images/cover.png", self.scaffold().stdout)

    def test_wrong_target_is_a_clean_error(self) -> None:
        missing = self.tmp / "typo" / "design-os-apple"
        proc = self.run_script(DELIVERY, "--repo-root", missing)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertFalse(missing.exists())
        proc = self.run_script(DELIVERY, "--repo-root", self.repo)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("demo", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_doctor_never_suggests_a_command_that_writes(self) -> None:
        self.run_script(DELIVERY, "--repo-root", self.repo, "--slug", "design-os-github-page")
        from support import ROOT
        for text in (self.read("commands/doctor.md"), *((ROOT / d / "doctor.md").read_text(encoding="utf-8") for d in ("commands", "prompts"))):
            line = next(l for l in text.splitlines() if "Domain command readiness" in l)
            self.assertIn("--dry-run", line)


class PagesScaffolder(ScriptCase):
    def scaffold(self, *args: str):
        return self.run_script(PAGES, "--owner", "alice", "--repo", "demo", "--out-dir", self.repo / "docs", *args)

    def test_second_run_keeps_edits_and_restores_missing_files(self) -> None:
        self.assertEqual(self.scaffold().returncode, 0)
        self.write("docs/index.html", "<!doctype html><title>Mine</title>")
        self.write("docs/assets/favicon.ico", "my icon")
        (self.repo / "docs/llms.txt").unlink()
        proc = self.scaffold()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Mine", (self.repo / "docs/index.html").read_text(encoding="utf-8"))
        self.assertEqual((self.repo / "docs/assets/favicon.ico").read_text(encoding="utf-8"), "my icon")
        self.assertTrue((self.repo / "docs/llms.txt").is_file())
        self.assertIn("kept", proc.stdout)
        self.assertIn("--force", proc.stdout)

    def test_force_replaces_the_page(self) -> None:
        self.write("docs/index.html", "Mine")
        proc = self.scaffold("--force")
        self.assertNotIn("Mine", (self.repo / "docs/index.html").read_text(encoding="utf-8"))
        self.assertIn("overwritten", proc.stdout)

    def test_dry_run_writes_nothing(self) -> None:
        self.assertEqual(self.scaffold("--dry-run").returncode, 0)
        self.assertFalse((self.repo / "docs").exists())

    def test_next_step_names_the_image_the_page_loads(self) -> None:
        self.assertIn("images/cover.png", self.scaffold().stdout)


if __name__ == "__main__":
    unittest.main()
