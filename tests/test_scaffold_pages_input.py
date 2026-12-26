"""Names and copy with quotes, markup or accents must reach the page as text."""

from __future__ import annotations

import json
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

from support import ScriptCase

PAGES = "scaffold-repo-pages.py"
NAME = 'Bộ "KV" & <b>Bold</b>'
TAGLINE = "Say \"hi\" </script><script>window.pwned=1</script> it's {{OWNER}}"
DESC = 'Line one: # not a comment\n"two" \\ back {{ site.title }} </script>'


class Page(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self.meta: dict = {}
        self.scripts: list = []
        self._open: list = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._open.append(tag)
        if tag == "meta":
            self._open.pop()
            self.meta[a.get("property") or a.get("name")] = a.get("content")
        elif tag == "script":
            self.scripts.append([a, ""])

    def handle_endtag(self, tag):
        while self._open and self._open.pop() != tag:
            pass

    def handle_data(self, data):
        if "script" in self._open:
            self.scripts[-1][1] += data
        elif "title" in self._open and "body" not in self._open:
            self.title += data
        elif "h1" in self._open:
            self.h1 += data


class AwkwardInput(ScriptCase):
    def scaffold(self, *args: str, owner: str = "alice", repo: str = "demo"):
        return self.run_script(PAGES, "--owner", owner, "--repo", repo, "--out-dir", self.repo / "docs", *args)

    def out(self, rel: str) -> str:
        return (self.repo / "docs" / rel).read_text(encoding="utf-8")

    def setUp(self) -> None:
        super().setUp()
        self.proc = self.scaffold("--name", NAME, "--tagline", TAGLINE, "--desc", DESC, "--bmc", 'x" onload="y', "--wordmark", "A & <i>B</i>")
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.desc = " ".join(DESC.split())

    def test_html_shows_the_text_and_runs_none_of_it(self) -> None:
        page = Page(self.out("index.html"))
        self.assertEqual(page.title, f"{NAME}: {TAGLINE}")
        self.assertEqual(page.h1, TAGLINE)
        self.assertEqual(page.meta["description"], self.desc)
        self.assertEqual(page.meta["og:title"], f"{NAME}: {TAGLINE}")
        self.assertNotIn("window.pwned=1", [body for _, body in page.scripts])
        self.assertNotIn("<i>", self.out("index.html"))

    def test_json_ld_parses_and_holds_the_same_text(self) -> None:
        blocks = [body for attrs, body in Page(self.out("index.html")).scripts if attrs.get("type") == "application/ld+json"]
        graph = json.loads(blocks[0])["@graph"]
        self.assertEqual(graph[0]["name"], NAME)
        self.assertEqual(graph[0]["description"], self.desc)

    def test_widget_id_cannot_add_attributes(self) -> None:
        for rel in ("index.html", "_layouts/default.html"):
            widget = next(a for a, _ in Page(self.out(rel)).scripts if a.get("data-name") == "BMC-Widget")
            self.assertEqual(widget["data-id"], 'x" onload="y')
            self.assertNotIn("onload", widget)

    def test_yaml_values_are_quoted_strings(self) -> None:
        config = self.out("_config.yml")
        for key, value in (("title", "demo"), ("description", self.desc), ("wordmark", "A & <i>B</i>")):
            raw = re.search(rf"(?m)^{key}: (.*)$", config).group(1)
            self.assertEqual(json.JSONDecoder().raw_decode(raw)[0], value)

    def test_default_description_does_not_break_the_jekyll_build(self) -> None:
        proc = self.scaffold("--force")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        raw = re.search(r"(?m)^description: (.*)$", self.out("_config.yml")).group(1)
        self.assertTrue(json.JSONDecoder().raw_decode(raw)[0].startswith("[[FILL: "))

    def test_llms_txt_keeps_the_summary_on_one_line(self) -> None:
        self.assertIn(f"\n> {self.desc}\n", self.out("llms.txt"))

    def test_generated_site_only_lacks_the_image_and_the_blanks(self) -> None:
        self.git_remote("https://github.com/alice/demo")
        self.write("README.md", "# Demo\n")
        proc = self.run_script("seo-aeo-geo-harness.py", "--json", cwd=self.repo)
        site = {g["id"]: g for g in json.loads(proc.stdout)[0]["gates"][5:]}
        red = [g for g in site.values() if not g["passed"]]
        self.assertEqual([g["id"] for g in red], ["G7_SITE_JSON_LD", "G9_SITE_SOCIAL_CARD", "G10_SITE_LLMS_TXT"], red)
        self.assertIn("docs/images/cover.png", red[1]["issues"][0])
        for gate in (red[0], red[2]):
            self.assertEqual([i for i in gate["issues"] if "to fill in" not in i], [])
        ET.fromstring(self.out("sitemap.xml"))


class OptionalArguments(ScriptCase):
    def scaffold(self, *args: str):
        return self.run_script(PAGES, "--owner", "alice", "--repo", "demo", "--out-dir", self.repo / "docs", *args)

    def test_blank_values_fall_back_to_the_defaults(self) -> None:
        self.scaffold("--name", " ", "--tagline", " ", "--desc", " ", "--wordmark", " ", "--wordmark-url", " ", "--category", " ")
        page = (self.repo / "docs/index.html").read_text(encoding="utf-8")
        for expected in ("<title>Demo: [[FILL: ", 'href="https://github.com/alice">ALICE<', ">Tool · Demo<"):
            self.assertIn(expected, page)

    def test_name_made_of_dashes_falls_back_to_the_repository(self) -> None:
        self.run_script(PAGES, "--owner", "alice", "--repo=---", "--out-dir", self.repo / "docs")
        self.assertIn("<title>---: ", (self.repo / "docs/index.html").read_text(encoding="utf-8"))

    def test_wordmark_url_must_be_a_web_address(self) -> None:
        for url in ("javascript:alert(1)", "https://a.example/\nx", "/home", "https:///home", "https://:80", "https://a.example:port", "https://[broken"):
            with self.subTest(url=url):
                proc = self.scaffold("--wordmark-url", url)
                self.assertEqual(proc.returncode, 2)
                self.assertIn("--wordmark-url", proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)


class AddressesAndNextSteps(ScriptCase):
    def scaffold(self, *args: str, repo: str = "demo", out: str = "docs", cwd=None):
        proc = self.run_script(PAGES, "--owner", "alice", "--repo", repo, "--out-dir", out, *args, cwd=cwd or self.repo)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def site_text(self, folder: str = "docs") -> str:
        files = ("index.html", "_config.yml", "robots.txt", "sitemap.xml", "llms.txt")
        return "\n".join((self.repo / folder / f).read_text(encoding="utf-8") for f in files)

    def test_user_site_is_served_from_the_domain_root(self) -> None:
        for repo in ("alice.github.io", "Alice.GitHub.io"):
            with self.subTest(repo=repo):
                stdout = self.scaffold("--force", repo=repo)
                self.git_remote(f"https://github.com/alice/{repo}")
                text = self.site_text()
                self.assertNotRegex(text, r"(?i)alice\.github\.io/alice\.github\.io")
                self.assertIn('<link rel="canonical" href="https://alice.github.io/">', text)
                self.assertRegex(text, r'(?m)^baseurl: ""')
                self.assertRegex(stdout, r"Site URL: https://alice\.github\.io/\s")
                self.write("README.md", "# Demo\n")
                gates = json.loads(self.run_script("seo-aeo-geo-harness.py", "--json", cwd=self.repo).stdout)[0]["gates"]
                for gate in gates[5:]:
                    self.assertNotIn("served from", " ".join(gate["issues"]))
                    self.assertNotIn("expected https", " ".join(gate["issues"]))

    def test_project_site_keeps_its_folder(self) -> None:
        self.scaffold()
        text = self.site_text()
        self.assertIn('<link rel="canonical" href="https://alice.github.io/demo/">', text)
        self.assertIn("https://alice.github.io/demo/llms.txt", text)
        self.assertIn("Sitemap: https://alice.github.io/demo/sitemap.xml", text)
        self.assertRegex(text, r'(?m)^baseurl: "/demo"')

    def test_menu_and_footer_only_link_pages_that_exist(self) -> None:
        self.scaffold()
        config = re.sub(r"(?m)(^|\s)#.*$", "", (self.repo / "docs/_config.yml").read_text(encoding="utf-8"))
        self.assertRegex(config, r"(?m)^nav: \[\]")
        for target in re.findall(r"url: (/[^\s}]*)", config):
            self.assertTrue((self.repo / "docs" / target.lstrip("/")).exists(), target)
        self.assertNotIn("/blob/", config)

    def test_enable_command_uses_a_folder_github_pages_accepts(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.assertIn("'source[path]=/docs'", self.scaffold())
        self.assertIn("'source[path]=/'", self.scaffold(out="."))
        for out in ("site", "packages/web/docs"):
            with self.subTest(out=out):
                stdout = self.scaffold(out=out)
                self.assertNotIn("source[path]", stdout)
                self.assertIn("only from / or /docs", stdout)
        (self.repo / "packages").mkdir(exist_ok=True)
        self.assertIn("'source[path]=/docs'", self.scaffold(out="../docs", cwd=self.repo / "packages"))
        self.assertIn("only from / or /docs", self.scaffold(cwd=self.repo / "packages"))

    def test_folder_is_judged_from_here_before_git_init(self) -> None:
        self.assertIn("only from / or /docs", self.scaffold(out="sub/docs"))
        self.assertIn("'source[path]=/'", self.scaffold(out="."))
        self.assertIn("'source[path]=/docs'", self.scaffold())
        alias = self.repo.parent / (self.repo.name + "-alias")
        alias.symlink_to(self.repo)
        self.addCleanup(alias.unlink)
        self.assertIn("'source[path]=/'", self.scaffold(out=str(alias), cwd=alias))
        self.assertIn("only from / or /docs", self.scaffold(out=str(alias / "sub/docs"), cwd=alias))
        elsewhere = self.repo / "elsewhere"
        elsewhere.mkdir()
        self.assertIn("'source[path]=/docs'", self.scaffold(out=str(self.repo / "docs"), cwd=elsewhere))

    def test_page_does_not_count_the_repository_in_the_family(self) -> None:
        self.scaffold()
        self.assertNotIn("Other tools from the DESIGN:OS family", self.site_text())

    def test_printed_git_command_survives_a_folder_with_a_space(self) -> None:
        self.assertIn("git add 'my docs' &&", self.scaffold(out="my docs"))


class NamesGitHubWouldRefuse(ScriptCase):
    def test_nothing_is_written_and_the_message_says_what_to_do(self) -> None:
        bad = [("alice", r) for r in ("my repo", "công-cụ", "../x", "", "a<b", "..", "a\nb")] + [("al ice", "demo"), ("-alice", "demo"), ("", "demo")]
        for owner, repo in bad:
            with self.subTest(owner=owner, repo=repo):
                proc = self.run_script(PAGES, "--owner=" + owner, "--repo=" + repo, "--out-dir", self.repo / "docs")
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertFalse((self.repo / "docs").exists())
                self.assertIn("--name" if owner == "alice" else "--owner", proc.stderr)

    def test_real_names_are_accepted(self) -> None:
        for owner, repo in (("alice", "my.tool_2-x"), ("EaseStart", ".github"), ("octo_corp", "a")):
            with self.subTest(repo=repo):
                proc = self.run_script(PAGES, "--owner", owner, "--repo", repo, "--out-dir", self.repo / repo)
                self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
