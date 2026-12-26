"""Shared helpers: run a script as a user would, and build a small repository to run it on."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

README = """# Demo

[site](https://alice.github.io/demo/) [repo](https://github.com/alice/demo) [llms.txt](llms.txt)

| A | B |
| :--- | :--- |
| 1 | 2 |

<details><summary>FAQ</summary>

**What is it?** A demo.

**What does it cost?** Nothing.

</details>
"""

LLMS = """# Demo

> A demo tool.

- [Site](https://alice.github.io/demo/)
- [Repository](https://github.com/alice/demo)
"""

JSON_LD = {
    "@context": "https://schema.org",
    "@graph": [
        {"@type": "SoftwareSourceCode", "name": "Demo"},
        {
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": "What is Demo & why?",
                    "acceptedAnswer": {"@type": "Answer", "text": "A demo."},
                }
            ],
        },
    ],
}

INDEX = """<!doctype html>
<html lang="en"><head>
<title>Demo</title>
<link rel="canonical" href="https://alice.github.io/demo/">
<meta property="og:title" content="Demo">
<meta property="og:description" content="A demo tool.">
<meta property="og:url" content="https://alice.github.io/demo/">
<meta property="og:image" content="https://alice.github.io/demo/images/cover.png">
<script type="application/ld+json">%s</script>
</head><body><h1>Demo</h1>
<details><summary>What is Demo &amp; why? <svg></svg></summary><p>A demo.</p></details>
</body></html>
""" % json.dumps(JSON_LD)

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://alice.github.io/demo/</loc></url>
</urlset>
"""

ROBOTS = "User-agent: *\nAllow: /\n\nSitemap: https://alice.github.io/demo/sitemap.xml\n"


def gh_repo(name: str, **extra) -> dict:
    return {
        "name": name,
        "description": "A described repository.",
        "homepageUrl": "",
        "repositoryTopics": [{"name": t} for t in ("a", "b", "c")],
        "visibility": "PUBLIC",
        **extra,
    }


class ScriptCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="pages-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "demo"
        self.repo.mkdir()
        self.set_gh([gh_repo("demo")])

    def set_gh(self, repos: list) -> None:
        """Put a fake `gh` on PATH that honours --limit, like the real `gh repo list`."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        (bin_dir / "repos.json").write_text(json.dumps(repos), encoding="utf-8")
        gh = bin_dir / "gh"
        gh.write_text(
            f"#!{sys.executable}\n"
            "import json, pathlib, sys\n"
            "repos = json.loads(pathlib.Path(__file__).with_name('repos.json').read_text())\n"
            "limit = int(sys.argv[sys.argv.index('--limit') + 1])\n"
            "print(json.dumps(repos[:limit]))\n",
            encoding="utf-8",
        )
        gh.chmod(0o755)

    def run_script(self, script: str, *args: object, cwd: Path | None = None) -> subprocess.CompletedProcess:
        env = {**os.environ, "PATH": f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(
            [sys.executable, str(SCRIPTS / script), *map(str, args)],
            cwd=cwd or self.tmp, env=env, capture_output=True, text=True, timeout=60,
        )

    def git_remote(self, url: str) -> None:
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "remote.origin.url", url], check=True)

    def write(self, rel: str, text: str) -> Path:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def edit(self, rel: str, old: str, new: str) -> None:
        """Replace text, and fail the test if the fixture no longer contains it."""
        path = self.repo / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"fixture {rel} has no {old!r}")
        path.write_text(text.replace(old, new), encoding="utf-8")
