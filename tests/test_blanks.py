"""Templates leave a visible blank where only the author knows the answer, and a gate stays red until it is filled."""

from __future__ import annotations

import json
import re
import unittest

from support import INDEX, LLMS, README, ROBOTS, ROOT, SITEMAP, ScriptCase
from test_scaffold_pages_input import Page

BLANK = re.compile(r"\[\[FILL: ([^\[\]]+)\]\]")
SITE_FILES = ("index.html", "_config.yml", "llms.txt")
# Sentences the templates used to print about tools nobody had looked at.
INVENTED = (
    "telemetry", "deterministic", "verified", "offline", "zero ", "local-first", "production", "make build", "./bin/", "--dry-run",
    "input schema", "guarantee", "no cloud", "free.", "silent failures", "engineering teams", "package manager",
)


class FreshSite(ScriptCase):
    def setUp(self) -> None:
        super().setUp()
        self.git_remote("https://github.com/alice/demo")
        self.write("README.md", README)
        self.write("llms.txt", LLMS)
        self.proc = self.run_script("scaffold-repo-pages.py", "--owner", "alice", "--repo", "demo", "--out-dir", self.repo / "docs")
        self.write("docs/images/cover.png", "png")

    def text(self, rel: str) -> str:
        return (self.repo / "docs" / rel).read_text(encoding="utf-8")

    def gates(self) -> dict:
        proc = self.run_script("seo-aeo-geo-harness.py", "--json", cwd=self.repo)
        return {g["id"]: g for g in json.loads(proc.stdout)[0]["gates"]}

    def fill_in(self, rel: str) -> None:
        self.write(f"docs/{rel}", BLANK.sub(lambda m: f"Answer to {m.group(1)}", self.text(rel)))

    def test_nothing_is_claimed_about_the_tool(self) -> None:
        for rel in SITE_FILES:
            # The list of DESIGN:OS repositories describes those repositories, not this one.
            own = "\n".join(line for line in self.text(rel).splitlines() if "ds-icon-row-label" not in line and "jangtrinh.github.io" not in line)
            own = BLANK.sub("", own).casefold()
            for phrase in INVENTED:
                with self.subTest(rel=rel, phrase=phrase):
                    self.assertNotIn(phrase, own)

    def test_every_file_with_blanks_turns_its_gate_red(self) -> None:
        gates = self.gates()
        for gate, rel in (("G7_SITE_JSON_LD", "docs/index.html"), ("G7_SITE_JSON_LD", "docs/_config.yml"), ("G10_SITE_LLMS_TXT", "docs/llms.txt")):
            with self.subTest(rel=rel):
                self.assertFalse(gates[gate]["passed"])
                self.assertRegex(" ".join(gates[gate]["issues"]), rf"{rel} has \d+ blanks? to fill in, first on line \d+: \w")

    def test_filled_site_passes(self) -> None:
        for rel in SITE_FILES:
            self.fill_in(rel)
        for gate in self.gates().values():
            self.assertTrue(gate["passed"] or gate["id"] == "G2_GITHUB_METADATA", gate)

    def test_config_token_nobody_replaced_is_a_blank(self) -> None:
        for each in SITE_FILES:
            self.fill_in(each)
        self.write("docs/_config.yml", self.text("_config.yml") + 'cover: "{{LOGO_PATH}}"\n')
        self.assertIn("LOGO_PATH", " ".join(self.gates()["G7_SITE_JSON_LD"]["issues"]))

    def test_one_blank_left_is_enough_to_fail(self) -> None:
        for rel, gate in (("index.html", "G7_SITE_JSON_LD"), ("_config.yml", "G7_SITE_JSON_LD"), ("llms.txt", "G10_SITE_LLMS_TXT")):
            for each in SITE_FILES:
                self.fill_in(each)
            with self.subTest(rel=rel):
                self.write(f"docs/{rel}", self.text(rel) + "\n# [[FILL: one more thing]]\n")
                self.assertIn("1 blank to fill in", " ".join(self.gates()[gate]["issues"]))

    def test_answers_match_between_the_page_and_its_json_ld(self) -> None:
        page = Page(self.text("index.html"))
        graph = json.loads(next(body for a, body in page.scripts if a.get("type") == "application/ld+json"))["@graph"]
        visible = "".join(re.sub(r"<[^>]+>", "", self.text("index.html").split("</script>", 1)[1]).split())
        for question in graph[1]["mainEntity"]:
            self.assertIn("".join(question["acceptedAnswer"]["text"].split()), visible)

    def test_next_steps_say_what_is_left(self) -> None:
        total = sum(len(BLANK.findall(self.text(rel))) for rel in SITE_FILES)
        self.assertIn(f"Fill in the {total} blanks marked [[FILL: ...]]", self.proc.stdout)
        for rel in SITE_FILES:
            self.assertIn(str(self.repo / "docs" / rel), self.proc.stdout)

    def test_given_copy_leaves_no_blank_for_it(self) -> None:
        self.run_script("scaffold-repo-pages.py", "--owner", "alice", "--repo", "demo", "--out-dir", self.repo / "docs", "--force", "--tagline", "Folds paper.", "--desc", "Demo folds paper.")
        self.assertEqual(BLANK.findall(self.text("_config.yml")), [])
        self.assertIn("<title>Demo: Folds paper.</title>", self.text("index.html"))


class OtherFiles(ScriptCase):
    def setUp(self) -> None:
        super().setUp()
        self.git_remote("https://github.com/alice/demo")
        self.write("README.md", README)
        self.write("llms.txt", LLMS)

    def gate(self, gate: str) -> dict:
        proc = self.run_script("seo-aeo-geo-harness.py", "--json", cwd=self.repo)
        return next(g for g in json.loads(proc.stdout)[0]["gates"] if g["id"] == gate)

    def test_blank_in_the_root_llms_txt(self) -> None:
        self.write("llms.txt", LLMS + "\n- [[FILL: what it does]]\n")
        gate = self.gate("G3_GEO_LLMS_TXT")
        self.assertFalse(gate["passed"])
        self.assertIn("what it does", gate["issues"][0])

    def test_readme_made_from_the_template_is_red_until_every_token_is_replaced(self) -> None:
        template = (ROOT / "templates/repository-readme.template.md").read_text(encoding="utf-8")
        self.run_script("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page")
        self.write("docs/images/cover.png", "png")
        for text, left in ((template, r"\d+ blanks to fill in"), (template.replace("{{QUICKSTART_COMMAND}}", "x"), r"\d+ blanks to fill in"),
                           (README + "```bash\n{{QUICKSTART_COMMAND}}\n```\n", "1 blank to fill in, first on line .*QUICKSTART_COMMAND"),
                           (README + "{{EXAMPLE_PROMPT_1}}", "EXAMPLE_PROMPT_1"), (README + "[[FILL: a thing]]", "a thing")):
            self.write("README.md", text)
            with self.subTest(left=left):
                report = json.loads(self.run_script("verify-repo-delivery.py", "--json", self.repo).stdout)[0]
                self.assertRegex(" ".join(report["gates"]["D4_README_12_SECTIONS"]["issues"]), f"README.md has {left}" if "blank" in left else left)
                self.assertRegex(" ".join(self.gate("G4_AEO_FAQ_INDEX")["issues"]), left)

    def test_report_names_the_first_blank_in_the_file(self) -> None:
        self.write("README.md", README + "{{EXAMPLE_PROMPT_1}}\n[[FILL: later]]\n")
        self.assertRegex(self.gate("G4_AEO_FAQ_INDEX")["issues"][0], r"2 blanks .*: EXAMPLE_PROMPT_1$")
        self.write("README.md", README + "[[FILL: sooner]]\n{{EXAMPLE_PROMPT_1}}\n")
        self.assertRegex(self.gate("G4_AEO_FAQ_INDEX")["issues"][0], r"2 blanks .*: sooner$")

    def test_site_template_tokens_nobody_replaced_are_blanks(self) -> None:
        self.write("llms.txt", LLMS + "\n{{PROPOSITION_SENTENCE}} {{ site.title }} {{USER_NAME}}\n")
        self.assertRegex(self.gate("G3_GEO_LLMS_TXT")["issues"][0], "1 blank to fill in, .*: PROPOSITION_SENTENCE$")

    def test_blank_whose_hint_holds_brackets(self) -> None:
        self.write("llms.txt", LLMS + "\n[[FILL: a link such as [Name](address)]]\n")
        self.assertIn("1 blank to fill in", self.gate("G3_GEO_LLMS_TXT")["issues"][0])

    def test_writing_about_the_marker_is_not_a_blank(self) -> None:
        self.write("README.md", README + "\nBlanks look like `[[FILL: ...]]`.\n")
        self.assertTrue(self.gate("G4_AEO_FAQ_INDEX")["passed"])

    def test_filled_readme_template_passes_the_delivery_gate(self) -> None:
        self.run_script("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page")
        self.write("docs/images/cover.png", "png")
        template = (ROOT / "templates/repository-readme.template.md").read_text(encoding="utf-8")
        filled = template.replace("{{HERO_IMAGE_PATH}}", "docs/images/cover.png").replace("{{SKILL_SLUG}}", "design-os-github-page")
        self.write("README.md", re.sub(r"\{\{[A-Z0-9_]+\}\}", "something", filled))
        report = json.loads(self.run_script("verify-repo-delivery.py", "--json", self.repo).stdout)[0]
        self.assertTrue(report["passed"], report)

    def test_other_template_syntax_is_not_a_blank(self) -> None:
        self.write("README.md", README + "\nUse `{{ site.title }}`, `{{name}}` or `{{USER_NAME}}`, [[wiki links]] and `[[ -f x ]]`.\n")
        self.assertTrue(self.gate("G4_AEO_FAQ_INDEX")["passed"])

    def test_readme_template_claims_nothing(self) -> None:
        text = (ROOT / "templates/repository-readme.template.md").read_text(encoding="utf-8").split("## DESIGN:OS Ecosystem")
        own = (text[0] + text[1].split("\n---\n", 1)[1]).casefold()
        for phrase in ("telemetry", "audited", "zero", "one of the 13", "badge/free", "**free", "deterministic", "guesswork", "axonometric", "150 lines", "local-first", "buymeacoffee.com/{{github_owner}}"):
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, own)
        self.assertNotIn("one of the 13 engines", text[1])


    def test_profile_template_claims_nothing_and_is_red_until_it_is_filled_in(self) -> None:
        text = (ROOT / "templates/profile-readme.template.md").read_text(encoding="utf-8")
        shown = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        self.assertNotRegex(shown, r"(?i)engineered|precision|according to|zero|verified")
        for left in (text, README + "{{CLOSING_LINE}}\n"):
            self.write("README.md", left)
            self.assertRegex(" ".join(self.gate("G4_AEO_FAQ_INDEX")["issues"]), r"README has \d+ blanks? to fill in")


class HandBuiltSite(ScriptCase):
    def test_page_without_blanks_is_unaffected(self) -> None:
        self.git_remote("https://github.com/alice/demo")
        for rel, text in (("README.md", README), ("llms.txt", LLMS), ("docs/index.html", INDEX), ("docs/llms.txt", LLMS), ("docs/sitemap.xml", SITEMAP), ("docs/robots.txt", ROBOTS), ("docs/images/cover.png", "png")):
            self.write(rel, text)
        proc = self.run_script("seo-aeo-geo-harness.py", cwd=self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)


if __name__ == "__main__":
    unittest.main()
