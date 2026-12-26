"""Names and copy with quotes, markup or accents must reach the page as text."""

from __future__ import annotations

import json
import re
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
        self.assertTrue(json.JSONDecoder().raw_decode(raw)[0].startswith("Demo: "))

    def test_llms_txt_keeps_the_summary_on_one_line(self) -> None:
        self.assertIn(f"\n> {self.desc}\n", self.out("llms.txt"))

    def test_generated_site_passes_every_gate_but_the_missing_image(self) -> None:
        self.git_remote("https://github.com/alice/demo")
        self.write("README.md", "# Demo\n")
        proc = self.run_script("seo-aeo-geo-harness.py", "--json", cwd=self.repo)
        site = {g["id"]: g for g in json.loads(proc.stdout)[0]["gates"][5:]}
        red = [g for g in site.values() if not g["passed"]]
        self.assertEqual([g["id"] for g in red], ["G9_SITE_SOCIAL_CARD"], red)
        self.assertIn("docs/images/cover.png", red[0]["issues"][0])
        ET.fromstring(self.out("sitemap.xml"))


class OptionalArguments(ScriptCase):
    def scaffold(self, *args: str):
        return self.run_script(PAGES, "--owner", "alice", "--repo", "demo", "--out-dir", self.repo / "docs", *args)

    def test_blank_values_fall_back_to_the_defaults(self) -> None:
        self.scaffold("--name", " ", "--tagline", " ", "--desc", " ", "--wordmark", " ", "--wordmark-url", " ", "--category", " ")
        page = (self.repo / "docs/index.html").read_text(encoding="utf-8")
        for expected in ("<title>Demo: Demo: deterministic", 'href="https://github.com/alice">ALICE<', ">Tool · Demo<"):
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
