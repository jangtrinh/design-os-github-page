"""The SEO / AEO / GEO harness: documented commands, honest reports, and gates that open the site."""

from __future__ import annotations

import json
import shutil
import unittest

from support import INDEX, LLMS, README, ROBOTS, SITEMAP, ScriptCase, gh_repo

HARNESS = "seo-aeo-geo-harness.py"


class HarnessCase(ScriptCase):
    def setUp(self) -> None:
        super().setUp()
        self.write("README.md", README)
        self.write("llms.txt", LLMS)

    def add_site(self, folder: str = "docs") -> None:
        self.write(f"{folder}/index.html", INDEX)
        self.write(f"{folder}/sitemap.xml", SITEMAP)
        self.write(f"{folder}/robots.txt", ROBOTS)
        self.write(f"{folder}/llms.txt", LLMS)
        self.write(f"{folder}/images/cover.png", "png")

    def gates(self, *args: object) -> dict:
        proc = self.run_script(HARNESS, "--json", *args, cwd=self.repo)
        self.assertTrue(proc.stdout, proc.stderr)
        report = json.loads(proc.stdout)[0]
        return {g["id"]: g for g in report["gates"]}


class DocumentedCommands(HarnessCase):
    def test_bare_command_audits_the_current_repository(self) -> None:
        for url in ("https://github.com/alice/demo.git", "git@github.com:alice/demo.git", "git@github.com-work:alice/demo",
                    "ssh://git@github.com:22/alice/demo.git", "ssh://git@ssh.github.com:443/alice/demo.git", "https://GitHub.com/alice/demo"):
            with self.subTest(url=url):
                self.git_remote(url)
                proc = self.run_script(HARNESS, cwd=self.repo)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("alice/demo (README.md)", proc.stdout)

    def test_repo_dir_and_owner_flags_from_the_docstring(self) -> None:
        proc = self.run_script(HARNESS, "--repo-dir", self.repo, "--owner", "alice")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_unknown_owner_is_a_usage_error_that_names_the_flag(self) -> None:
        proc = self.run_script(HARNESS, cwd=self.repo)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--owner", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_another_host_is_not_github(self) -> None:
        for url in ("https://notgithub.com/alice/demo.git", "https://github.com-mirror.example/alice/demo.git", "https://gitlab.com/mirrors/github.com/alice/demo.git"):
            with self.subTest(url=url):
                self.git_remote(url)
                self.assertEqual(self.run_script(HARNESS, cwd=self.repo).returncode, 2)

    def test_owner_is_not_borrowed_from_a_parent_repository(self) -> None:
        self.git_remote("https://github.com/alice/demo")
        self.write("nested/README.md", README)
        proc = self.run_script(HARNESS, "--repo-dir", self.repo / "nested")
        self.assertEqual(proc.returncode, 2, proc.stdout)

    def test_missing_directory_and_missing_readme_are_reported_without_a_traceback(self) -> None:
        empty = self.tmp / "empty"
        empty.mkdir()
        for target in (self.tmp / "nope", empty):
            with self.subTest(target=target.name):
                proc = self.run_script(HARNESS, "--target", target, "alice")
                self.assertEqual(proc.returncode, 2)
                self.assertIn(str(target), proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)


class HonestReports(HarnessCase):
    def test_repository_past_the_first_sixty_is_found(self) -> None:
        self.set_gh([gh_repo(f"other-{i}") for i in range(200)] + [gh_repo("demo")])
        self.assertTrue(self.gates("--owner", "alice")["G2_GITHUB_METADATA"]["passed"])

    def test_unknown_repository_is_still_reported(self) -> None:
        self.set_gh([gh_repo("other")])
        gate = self.gates("--owner", "alice")["G2_GITHUB_METADATA"]
        self.assertFalse(gate["passed"])
        self.assertIn("alice/demo", gate["issues"][0])

    def test_clone_url_and_sentence_full_stop_are_not_part_of_the_name(self) -> None:
        self.edit("README.md", "[repo](https://github.com/alice/demo)",
                  "Clone https://github.com/alice/demo.git or see https://github.com/alice/demo.")
        self.assertTrue(self.gates("--owner", "alice")["G2_GITHUB_METADATA"]["passed"])

    def test_placeholder_link_is_not_a_repository(self) -> None:
        self.edit("README.md", "**What is it?**", "See https://github.com/alice/... **What is it?**")
        self.assertEqual(self.gates("--owner", "alice")["G2_GITHUB_METADATA"]["issues"], [])

    def test_links_that_were_not_requested_are_not_called_verified(self) -> None:
        summary = self.gates("--owner", "alice")["G1_LINKS_NO_404"]["summary"]
        self.assertNotIn("Verified", summary)
        self.assertIn("--check-links", summary)

    def test_failing_gate_summary_does_not_claim_success(self) -> None:
        self.write("README.md", README.replace("<details>", "<div>").replace("**What", "What") + '<img src="x.png" alt="x">')
        gates = self.gates("--owner", "alice")
        self.assertFalse(gates["G4_AEO_FAQ_INDEX"]["passed"])
        self.assertNotIn("Verified", gates["G4_AEO_FAQ_INDEX"]["summary"])
        self.assertFalse(gates["G5_SEMANTIC_IMG_ALT"]["passed"])
        self.assertNotIn("all card alts", gates["G5_SEMANTIC_IMG_ALT"]["summary"])


class ProfileRepositories(HarnessCase):
    def test_profile_llms_txt_describes_the_account_not_the_repository(self) -> None:
        self.write("llms.txt", "# Alice\n\n> Tools by Alice.\n\n- [GitHub](https://github.com/alice)\n")
        for name in ("alice", ".github"):
            with self.subTest(repo=name):
                self.git_remote(f"https://github.com/alice/{name}.git")
                self.assertEqual(self.gates()["G3_GEO_LLMS_TXT"]["issues"], [])


class SiteGates(HarnessCase):
    CANONICAL, JSON_LD, SITEMAP, SOCIAL, LLMS = (
        "G6_SITE_CANONICAL", "G7_SITE_JSON_LD", "G8_SITE_SITEMAP", "G9_SITE_SOCIAL_CARD", "G10_SITE_LLMS_TXT",
    )

    def setUp(self) -> None:
        super().setUp()
        self.git_remote("https://github.com/alice/demo.git")
        self.add_site()

    def assert_red(self, gate_id: str, needle: str) -> None:
        gate = self.gates()[gate_id]
        self.assertIs(gate["passed"], False, gate)
        self.assertIn(needle, " ".join(gate["issues"]))

    def test_healthy_site_passes_ten_gates_in_docs_or_site(self) -> None:
        for folder in ("docs", "site"):
            with self.subTest(folder=folder):
                if folder == "site":
                    (self.repo / "docs").rename(self.repo / "site")
                proc = self.run_script(HARNESS, cwd=self.repo)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(proc.stdout.count("[PASS]"), 10, proc.stdout)
                self.assertIn("10/10", proc.stdout)

    def test_missing_or_commented_out_canonical(self) -> None:
        tag = '<link rel="canonical" href="https://alice.github.io/demo/">'
        self.edit("docs/index.html", tag, f"<!-- {tag} -->")
        self.assert_red(self.CANONICAL, "no canonical")

    def test_canonical_copied_from_another_repository(self) -> None:
        self.edit("docs/index.html", 'rel="canonical" href="https://alice.github.io/demo/"', 'rel="canonical" href="https://alice.github.io/other/"')
        self.assert_red(self.CANONICAL, "https://alice.github.io/demo/")

    def test_noindex_page(self) -> None:
        self.edit("docs/index.html", "<title>", '<meta name="robots" content="noindex"><title>')
        self.assert_red(self.CANONICAL, "noindex")

    def test_noindex_in_a_second_robots_tag(self) -> None:
        for value, passed in (("noindex", False), ("follow, none", False), ("max-image-preview:none", True)):
            with self.subTest(value=value):
                self.write("docs/index.html", INDEX.replace("<title>", f'<meta name="robots" content="index"><meta name="robots" content="{value}"><title>'))
                self.assertIs(self.gates()[self.CANONICAL]["passed"], passed)

    def test_folder_without_a_remote_takes_the_address_from_the_page(self) -> None:
        shutil.rmtree(self.repo / ".git")
        self.edit("docs/index.html", 'rel="canonical" href="https://alice.github.io/demo/"', 'rel="canonical" href="https://alice.github.io/demo/index.html?v=1"')
        gates = self.gates("--owner", "alice")
        self.assertIn("served from https://alice.github.io/demo/", gates[self.CANONICAL]["issues"][0])
        self.assertTrue(gates[self.SITEMAP]["passed"], gates[self.SITEMAP])

    def test_encoded_address_without_a_remote(self) -> None:
        shutil.rmtree(self.repo / ".git")
        self.edit("docs/index.html", 'rel="canonical" href="https://alice.github.io/demo/"', 'rel="canonical" href="https://alice.github.io/caf%C3%A9%3Fb/"')
        self.write("docs/sitemap.xml", SITEMAP.replace("https://alice.github.io/demo/", "https://alice.github.io/caf%C3%A9%3Fb/etc/hosts"))
        gates = self.gates("--owner", "alice")
        self.assertEqual(gates[self.CANONICAL]["issues"], [])
        self.assertIn("docs/etc/hosts does not exist", " ".join(gates[self.SITEMAP]["issues"]))

    def test_custom_domain_and_mixed_case_owner(self) -> None:
        self.write("docs/CNAME", "demo.example/\n")
        for rel in ("docs/index.html", "docs/sitemap.xml", "docs/robots.txt", "docs/llms.txt"):
            self.edit(rel, "https://alice.github.io/demo/", "https://demo.example/")
        self.assertEqual(self.run_script(HARNESS, cwd=self.repo).returncode, 0)
        proc = self.run_script(HARNESS, "--owner", "Alice", cwd=self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_host_case_does_not_matter_but_path_case_does(self) -> None:
        self.edit("docs/index.html", "https://alice.github.io/", "https://Alice.GitHub.io/")
        self.assertEqual(self.run_script(HARNESS, cwd=self.repo).returncode, 0)
        self.edit("docs/index.html", "https://Alice.GitHub.io/demo/", "https://alice.github.io/Demo/")
        self.assert_red(self.CANONICAL, "https://alice.github.io/Demo/")

    def test_user_site_repository_lives_at_the_host_root(self) -> None:
        self.git_remote("https://github.com/alice/alice.github.io")
        self.set_gh([gh_repo("alice.github.io"), gh_repo("demo")])
        for rel in ("docs/index.html", "docs/sitemap.xml", "docs/robots.txt", "docs/llms.txt"):
            self.edit(rel, "https://alice.github.io/demo/", "https://alice.github.io/")
        self.edit("docs/llms.txt", "https://github.com/alice/demo", "https://github.com/alice/alice.github.io")
        self.edit("llms.txt", "https://github.com/alice/demo", "https://github.com/alice/alice.github.io")
        proc = self.run_script(HARNESS, cwd=self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_broken_json_ld(self) -> None:
        self.edit("docs/index.html", '"@context": ', '"@context" ')
        self.assert_red(self.JSON_LD, "not valid JSON")

    def test_faq_that_visitors_cannot_see(self) -> None:
        self.edit("docs/index.html", "<summary>What is Demo &amp; why?", "<summary>Something else")
        self.assert_red(self.JSON_LD, "What is Demo & why?")

    def test_faq_question_with_inline_markup_is_visible(self) -> None:
        self.edit("docs/index.html", "<summary>What is Demo &amp; why?", "<summary>What is <code>Demo</code>\n &amp; <b>why</b>?")
        self.assertTrue(self.gates()[self.JSON_LD]["passed"])

    def test_faq_question_only_in_the_title_or_a_template(self) -> None:
        self.edit("docs/index.html", "<title>Demo</title>", "<title>What is Demo &amp; why?</title><template><p>What is Demo &amp; why?</p></template>")
        self.edit("docs/index.html", "<summary>What is Demo &amp; why?", "<summary>Something else")
        self.assert_red(self.JSON_LD, "What is Demo & why?")

    def test_tag_names_in_the_title_do_not_hide_the_page(self) -> None:
        self.edit("docs/index.html", "<title>Demo</title>", "<title>Using <template> in HTML</title>")
        self.assertEqual(self.gates()[self.JSON_LD]["issues"], [])

    def test_template_content_is_not_part_of_the_page(self) -> None:
        inert = '<template><link rel="canonical" href="{{x}}"><meta name="robots" content="noindex"><script type="application/ld+json">{{x}}</script></template>'
        self.edit("docs/index.html", "<title>", inert + "<title>")
        gates = self.gates()
        self.assertEqual(gates[self.CANONICAL]["issues"] + gates[self.JSON_LD]["issues"], [])

    def test_json_ld_type_may_carry_a_charset(self) -> None:
        self.edit("docs/index.html", 'type="application/ld+json"', 'type="application/ld+json; charset=utf-8"')
        self.assertTrue(self.gates()[self.JSON_LD]["passed"])

    def test_missing_faq_schema(self) -> None:
        self.edit("docs/index.html", '"FAQPage"', '"WebPage"')
        self.assert_red(self.JSON_LD, "FAQPage")

    def test_sitemap_pointing_elsewhere_or_to_a_missing_page(self) -> None:
        self.edit("docs/sitemap.xml", "https://alice.github.io/demo/", "https://evil.example/")
        self.assert_red(self.SITEMAP, "https://evil.example/")
        self.write("docs/sitemap.xml", SITEMAP.replace("</urlset>", "<url><loc>https://alice.github.io/demo/gone.html</loc></url></urlset>"))
        self.assert_red(self.SITEMAP, "gone.html")

    def test_addresses_outside_the_site_folder_are_red_not_a_crash(self) -> None:
        (self.repo / "docs/README.md").unlink(missing_ok=True)
        for path in ("/missing.html", "/etc/hosts", "../README.md", "%2e%2e/README.md", "vi/../../README.md"):
            with self.subTest(path=path):
                url = f"https://alice.github.io/demo/{path}"
                self.write("docs/sitemap.xml", SITEMAP.replace("</urlset>", f"<url><loc>{url}</loc></url></urlset>"))
                self.assert_red(self.SITEMAP, url)

    def test_malformed_addresses_are_red_not_a_crash(self) -> None:
        bad = "https://[broken/"
        self.write("docs/sitemap.xml", SITEMAP.replace("</urlset>", f"<url><loc>{bad}</loc></url></urlset>"))
        self.write("docs/robots.txt", f"Sitemap: {bad}\n")
        self.edit("docs/index.html", 'rel="canonical" href="https://alice.github.io/demo/"', f'rel="canonical" href="{bad}"')
        self.edit("docs/index.html", 'content="https://alice.github.io/demo/images/cover.png"', f'content="{bad}"')
        for gate_id in (self.CANONICAL, self.SITEMAP, self.SOCIAL):
            self.assert_red(gate_id, bad)

    def test_sitemap_may_list_subfolders_and_markdown_pages(self) -> None:
        self.write("docs/vi/index.html", INDEX)
        self.write("docs/cookbook.md", "# Cookbook")
        extra = "".join(f"<url><loc>https://alice.github.io/demo/{p}</loc></url>" for p in ("vi/", "cookbook.html", "cookbook"))
        self.write("docs/sitemap.xml", SITEMAP.replace("</urlset>", extra + "</urlset>"))
        self.assertTrue(self.gates()[self.SITEMAP]["passed"])

    def test_unreadable_or_absent_sitemap(self) -> None:
        self.write("docs/sitemap.xml", "<urlset><url>")
        self.assert_red(self.SITEMAP, "not valid XML")
        (self.repo / "docs/sitemap.xml").unlink()
        self.assert_red(self.SITEMAP, "docs/sitemap.xml")
        for config, passed in (("plugins:\n  - jekyll-sitemap\n", True), ("gems:\r\n  - a\r\n\r\n  - jekyll-sitemap\r\n", True), ('plugins: [jekyll-seo-tag, "jekyll-sitemap"]\n', True),
                               ("plugins:\n  - jekyll-sitemap-custom\n", False), ("# - jekyll-sitemap\n", False)):
            with self.subTest(config=config):
                self.write("docs/_config.yml", config)
                self.assertIs(self.gates()[self.SITEMAP]["passed"], passed)

    def test_robots_txt_that_blocks_or_misdirects(self) -> None:
        self.write("docs/robots.txt", ROBOTS.replace("Allow: /", "Disallow: /"))
        self.assert_red(self.SITEMAP, "Disallow")
        self.write("docs/robots.txt", ROBOTS.replace("alice", "bob"))
        self.assert_red(self.SITEMAP, "bob")

    def test_robots_txt_may_block_one_crawler(self) -> None:
        self.write("docs/robots.txt", "User-agent: GPTBot\nUser-agent: CCBot\nDisallow: /\n\n" + ROBOTS)
        self.assertEqual(self.gates()[self.SITEMAP]["issues"], [])

    def test_sitemap_index_and_image_entries_are_not_pages(self) -> None:
        image = '<image:image xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"><image:loc>https://cdn.example/a.png</image:loc></image:image>'
        self.write("docs/sitemap.xml", SITEMAP.replace("</url>", image + "</url>"))
        self.assertEqual(self.gates()[self.SITEMAP]["issues"], [])
        self.write("docs/pages.xml", SITEMAP)
        self.write("docs/sitemap.xml", '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
                   "<loc>https://alice.github.io/demo/pages.xml</loc></sitemap></sitemapindex>")
        self.assertEqual(self.gates()[self.SITEMAP]["issues"], [])

    def test_social_card_without_its_image_file(self) -> None:
        (self.repo / "docs/images/cover.png").unlink()
        self.assert_red(self.SOCIAL, "docs/images/cover.png")

    def test_social_image_must_be_a_web_address(self) -> None:
        for image in ("images/cover.png", "data:image/png;base64,AAAA", "https:///cover.png"):
            with self.subTest(image=image):
                self.write("docs/index.html", INDEX.replace("https://alice.github.io/demo/images/cover.png", image))
                self.assert_red(self.SOCIAL, image)

    def test_missing_social_tag(self) -> None:
        self.edit("docs/index.html", '<meta property="og:title" content="Demo">', "")
        self.assert_red(self.SOCIAL, "og:title")

    def test_llms_txt_about_something_else(self) -> None:
        wrong = "# Cooking\n\n> A recipe app.\n\nSee https://example.com\n"
        self.write("docs/llms.txt", wrong)
        self.write("llms.txt", wrong)
        self.assert_red(self.LLMS, "https://github.com/alice/demo")
        self.assert_red("G3_GEO_LLMS_TXT", "https://github.com/alice/demo")

    def test_llms_txt_about_a_repository_with_a_similar_name(self) -> None:
        self.write("docs/llms.txt", LLMS.replace("alice.github.io/demo/", "alice.github.io/demo-old/").replace("github.com/alice/demo", "github.com/alice/demo.js"))
        self.assert_red(self.LLMS, "https://alice.github.io/demo/")
        self.assert_red(self.LLMS, "https://github.com/alice/demo,")
        self.write("docs/llms.txt", "# Demo\n\n> A demo.\n\nSee https://alice.github.io/demo. Clone https://github.com/alice/demo.git.\n")
        self.assertEqual(self.gates()[self.LLMS]["issues"], [])

    def test_repository_without_a_site_is_marked_not_run(self) -> None:
        shutil.rmtree(self.repo / "docs")
        gates = self.gates()
        self.assertIsNone(gates[self.CANONICAL]["passed"])
        proc = self.run_script(HARNESS, cwd=self.repo)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertNotIn("10/10", proc.stdout)
        self.assertIn("5 not run", proc.stdout)


if __name__ == "__main__":
    unittest.main()
