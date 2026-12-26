"""The delivery verifier must go red on a package that only looks complete."""

from __future__ import annotations

import json
import subprocess
import time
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

    def verify(self, *flags: str) -> dict:
        proc = self.run_script(VERIFY, "--json", *flags, self.repo)
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        report = json.loads(proc.stdout)[0]
        self.assertEqual(proc.returncode == 0, report["passed"])
        return report["gates"]

    def self_check(self, body: str) -> None:
        self.write("scripts/self_check.py", body)

    def test_self_check_runs_only_when_asked(self) -> None:
        self.self_check("import pathlib\npathlib.Path('ran.txt').write_text('ran')\nraise SystemExit('manifest is broken')\n")
        gate = self.verify()["D2_SKILL_AND_DOCTOR"]
        self.assertFalse((self.repo / "ran.txt").exists())
        self.assertTrue(gate["passed"], gate)
        self.assertIn("not run", " ".join(gate["notes"]))
        self.assertIn("--run-self-check", " ".join(gate["notes"]))

        gate = self.verify("--run-self-check")["D2_SKILL_AND_DOCTOR"]
        self.assertTrue((self.repo / "ran.txt").exists())
        self.assertFalse(gate["passed"])
        self.assertIn("manifest is broken", " ".join(gate["issues"]))
        self.assertEqual(gate["notes"], [])

    def test_text_report_says_the_self_check_did_not_run(self) -> None:
        proc = self.run_script(VERIFY, self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("scripts/self_check.py was not run", proc.stdout)
        proc = self.run_script(VERIFY, "--run-self-check", self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertNotIn("not run", proc.stdout)

    def assert_stopped(self, pid: int) -> None:
        for _ in range(50):
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.1)
        self.fail(f"process {pid} is still running: {state}")

    def test_nothing_the_self_check_started_outlives_it(self) -> None:
        self.self_check(
            "import pathlib, subprocess, sys\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(50)'])\n"
            "pathlib.Path('child.txt').write_text(str(child.pid))\n"
        )
        self.assertTrue(self.verify("--run-self-check")["D2_SKILL_AND_DOCTOR"]["passed"])
        self.assert_stopped(int((self.repo / "child.txt").read_text()))

    def test_long_output_is_cut_to_its_end(self) -> None:
        self.self_check("print('first line')\nprint('é' * 30000)\nraise SystemExit('the reason')\n")
        issue = " ".join(self.verify("--run-self-check")["D2_SKILL_AND_DOCTOR"]["issues"])
        self.assertIn("(only the last 2000 characters)", issue)
        self.assertIn("the reason", issue)
        self.assertNotIn("first line", issue)
        self.assertLess(len(issue), 2300)

    def test_blank_in_llms_txt(self) -> None:
        self.write("llms.txt", "# Demo\n\n> A demo tool that is long enough.\n\n- [[FILL: what goes in]]\n")
        self.assertIn("llms.txt has 1 blank to fill in", " ".join(self.verify()["D3_TRUST_GOVERNANCE"]["issues"]))

    def test_self_check_that_never_ends_is_stopped_with_everything_it_started(self) -> None:
        self.self_check(
            "import pathlib, subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(50)'])\n"
            "pathlib.Path('child.txt').write_text(str(child.pid))\n"
            "print('still working', flush=True)\n"
            "time.sleep(50)\n"
        )
        started = time.monotonic()
        gate = self.verify("--run-self-check", "--self-check-timeout", "3")["D2_SKILL_AND_DOCTOR"]
        self.assertLess(time.monotonic() - started, 30)
        self.assertFalse(gate["passed"])
        self.assertIn("did not finish in 3 seconds", " ".join(gate["issues"]))
        self.assertIn("still working", " ".join(gate["issues"]))
        self.assert_stopped(int((self.repo / "child.txt").read_text()))

    def test_time_limit_must_be_a_positive_number(self) -> None:
        for limit in ("0", "-1", "nan", "inf", "soon"):
            with self.subTest(limit=limit):
                proc = self.run_script(VERIFY, "--run-self-check", f"--self-check-timeout={limit}", self.repo)
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertIn("--self-check-timeout", proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)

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

    def test_paths_that_leave_the_repository_or_are_the_wrong_kind(self) -> None:
        codex = json.loads((self.repo / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        for field, value in (("logo", "/etc/hosts"), ("logo", "./"), ("logo", "javascript:alert(1)"), ("skills", "../"), ("skills", "./README.md"), ("skills", "loop")):
            (self.repo / "loop").unlink(missing_ok=True)
            (self.repo / "loop").symlink_to("loop")
            with self.subTest(field=field, value=value):
                changed = {**codex, "interface": {**codex["interface"]}}
                (changed["interface"] if field == "logo" else changed)[field] = value
                self.write(".codex-plugin/plugin.json", json.dumps(changed))
                self.assert_red("D1_PLUGIN_MANIFESTS", value)

    def test_marketplace_source_without_a_dot_and_entry_without_a_name(self) -> None:
        name = "design-os-github-page"
        for plugins, needle in (([{"name": name, "source": "bundles/gone"}], "bundles/gone"), ([{}], "without a name"), ([{"name": name, "source": ".."}], ".."),
                                ([{"name": name}], "no source"), ([{"name": name, "source": {"source": "local", "path": " "}}], "no source")):
            with self.subTest(needle=needle):
                self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", "plugins": plugins}))
                self.assert_red("D1_PLUGIN_MANIFESTS", needle)

    def test_marketplace_sources_that_are_somewhere_else(self) -> None:
        name = "design-os-github-page"
        for extra, source in (({}, {"source": "git-subdir", "url": "https://github.com/alice/x.git", "path": "plugins/x"}), ({}, "https://github.com/alice/x.git"),
                              ({"metadata": {"pluginRoot": "./bundles"}}, "claude-code")):
            with self.subTest(source=source):
                (self.repo / "bundles/claude-code").mkdir(parents=True, exist_ok=True)
                self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", **extra, "plugins": [{"name": name, "source": source}]}))
                self.assertEqual(self.verify()["D1_PLUGIN_MANIFESTS"]["issues"], [])

    def test_names_no_file_system_accepts_are_red_not_a_crash(self) -> None:
        for value in ("a\0b", "x" * 400):
            with self.subTest(value=value[:5]):
                self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", "plugins": [{"name": "design-os-github-page", "source": value}]}))
                self.add_to_readme(f"[x]({value.replace(chr(0), '%00')}) ![x]({value.replace(chr(0), '%00')})")
                for gate in ("D1_PLUGIN_MANIFESTS", "D4_README_12_SECTIONS", "D5_IMAGE_PATHS_VALID"):
                    self.assertFalse(self.verify()[gate]["passed"])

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

    def add_to_readme(self, text: str) -> None:
        with (self.repo / "README.md").open("a", encoding="utf-8") as readme:
            readme.write(f"\n{text}\n")

    def test_links_that_leave_the_repository(self) -> None:
        (self.tmp / "sibling.txt").write_text("x", encoding="utf-8")
        for link in ("../sibling.txt", "./../sibling.txt", "%2e%2e/sibling.txt", "../../../elsewhere"):
            with self.subTest(link=link):
                self.add_to_readme(f"[x]({link})")
                self.assert_red("D4_README_12_SECTIONS", link)

    def test_html_links_and_images_are_read_as_html(self) -> None:
        self.add_to_readme('<A data-href="LICENSE" HREF="gone.md">x</A> <IMG alt="x" SRC="gone.png" data-src="LICENSE">')
        self.assert_red("D4_README_12_SECTIONS", "gone.md")
        self.assert_red("D5_IMAGE_PATHS_VALID", "gone.png")

    def test_examples_do_not_swallow_the_text_after_them(self) -> None:
        readme = (self.repo / "README.md").read_text(encoding="utf-8")
        for example in ("```md\n- ```\n```", "<!--\n```\ndraft\n-->", "<!-- a ` -->", 'Compare <a "><b>">.'):
            with self.subTest(example=example):
                self.write("README.md", readme)
                self.add_to_readme(f"{example}\n[x](gone.md) <!-- b ` -->\n\n![A [v2] preview](gone.png)")
                self.assert_red("D4_README_12_SECTIONS", "gone.md")
                self.assert_red("D5_IMAGE_PATHS_VALID", "gone.png")

    def test_brackets_in_prose_and_a_link_to_the_repository(self) -> None:
        self.add_to_readme("value](optional) and [the repository](../../)")
        self.assertEqual(self.verify()["D4_README_12_SECTIONS"]["issues"], [])

    def test_markdown_that_is_not_a_link(self) -> None:
        self.write("docs/guide(v2).md", "x")
        self.write("docs/guide (v3).md", "x")
        self.add_to_readme("[a](docs/guide(v2).md) [b](<docs/guide (v3).md>)\n<!-- [old](gone1.md) ![old](gone1.png) -->\n"
                           "``[x](gone2.md)``\n\n- item\n\n  ```md\n  [x](gone3.md)\n  ```\n\n~~~md\n[x](gone4.md)\n~~~\n\n"
                           "````md\n```bash\nls\n```\n[x](gone5.md)\n````")
        gates = self.verify()
        self.assertEqual(gates["D4_README_12_SECTIONS"]["issues"], [])
        self.assertEqual(gates["D5_IMAGE_PATHS_VALID"]["issues"], [])
        self.add_to_readme("[x](gone6.md)")
        self.assert_red("D4_README_12_SECTIONS", "gone6.md")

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
