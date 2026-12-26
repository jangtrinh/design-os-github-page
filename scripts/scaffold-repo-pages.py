#!/usr/bin/env python3
"""
scaffold-repo-pages.py — Instant GitHub Pages Scaffolder (Generic Public Edition)

Generates an author-grade, high-converting marketing & docs site in docs/ (or specified directory)
for ANY public repository. Includes SEO, XML Sitemap, robots.txt, llms.txt (GEO),
Schema.org JSON-LD FAQPage (AEO), and optional Buy Me a Coffee widget.

Usage:
  python3 scaffold-repo-pages.py --owner <owner> --repo <repo> [options]

Examples:
  python3 scaffold-repo-pages.py --owner alice --repo fast-kv --name "FastKV" \
    --tagline "Sub-millisecond persistent key-value store in pure Go." \
    --desc "FastKV is a zero-dependency, crash-safe embedded key-value database." \
    --bmc "alicebuilds"

The page says nothing about the tool that you did not pass in. Every such place is a blank,
[[FILL: ...]], and scripts/seo-aeo-geo-harness.py stays red until all of them are filled in.

Files that already exist in the output directory are kept and listed.
Pass --force to replace them, or --dry-run to print the plan without writing.
"""

import argparse
import html
import json
import os
import re
import shlex
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from cli_output import emit
from file_writer import FileWriter
from template_blanks import FILL_RE, count_of


def get_templates_dir():
    # Relative to this script: ../templates
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(script_dir, "..", "templates"))

# GitHub's own rules, so every address built from these is safe in HTML, XML and YAML.
OWNER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")
REPO_RE = re.compile(r"(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}")
TOKEN_RE = re.compile(r"\{\{([A-Z_]+)\}\}")
JSON_LD_RE = re.compile(r'(<script type="application/ld\+json">.*?</script>)', re.DOTALL)
RAW_TOKENS = {"BMC_SCRIPT"}  # markup built below, with its id already escaped


def in_quotes(value):
    """The value inside a JSON or double-quoted YAML string."""
    return json.dumps(value, ensure_ascii=False)[1:-1]


def in_json_ld(value):
    return in_quotes(value).replace("<", "\\u003c")


def fill(text, replacements, escape):
    """Replace each {{TOKEN}} once. Values are never scanned again, and Liquid's {{ site.x }} is left alone."""
    def value(match):
        key = match.group(1)
        return replacements[key] if key in RAW_TOKENS else escape(replacements[key])

    return TOKEN_RE.sub(value, text)


def render(name, text, replacements):
    if name.endswith(".html"):
        parts = JSON_LD_RE.split(text)
        return "".join(fill(part, replacements, in_json_ld if i % 2 else html.escape) for i, part in enumerate(parts))
    if name.endswith(".yml"):
        return fill(text, replacements, in_quotes)
    if name.endswith(".xml"):
        return fill(text, replacements, html.escape)
    return fill(text, replacements, str)


def render_file(out, src_path, dst_path, replacements):
    text = Path(src_path).read_text(encoding="utf-8")
    out.text(Path(dst_path), render(os.path.basename(src_path), text, replacements))


def one_line(value):
    return " ".join((value or "").split())


def is_web_address(url):
    try:
        parts = urlsplit(url)
        parts.port  # raises when the port is not a number
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname) and not re.search(r"\s", url)


def site_address(owner, repo):
    """(URL with a trailing slash, Jekyll baseurl). A repository named owner.github.io is served from the domain root."""
    host = f"{owner}.github.io"
    baseurl = "" if repo.lower() == host.lower() else f"/{repo}"
    return f"https://{host}{baseurl}/", baseurl


def fill_in_step(out_dir):
    """What is left to write. The harness stays red until these are gone."""
    pages = [Path(out_dir, rel) for rel in ("index.html", "_config.yml", "llms.txt")]
    left = {p: len(FILL_RE.findall(p.read_text(encoding="utf-8", errors="replace"))) for p in pages if p.is_file()}
    if not sum(left.values()):
        return f"Review and refine copy in: {pages[0]}"
    files = ", ".join(str(path) for path, blanks in left.items() if blanks)
    return f"Fill in the {count_of(sum(left.values()))} marked [[FILL: ...]] in: {files}"


def branch_folder(out_dir):
    """`out_dir` as GitHub Pages names a branch folder, or None: it serves only / and /docs of a repository."""
    folder, here = Path(out_dir), Path.cwd()
    holders = (folder, *folder.parents)
    # Before `git init` the repository is taken to be the current folder, or the one that holds out_dir.
    guess = next((p for p in holders if p.exists() and p.samefile(here)), folder.parent)
    repository = next((p for p in holders if (p / ".git").exists()), guess)
    return {".": "/", "docs": "/docs"}.get(folder.relative_to(repository).as_posix())


def enable_pages_step(owner, repo, out_dir):
    path = branch_folder(out_dir)
    if path:
        return f"Enable GitHub Pages: gh api -X POST repos/{owner}/{repo}/pages -f 'source[branch]=main' -f 'source[path]={path}'"
    return (
        "GitHub Pages serves a branch only from / or /docs of the repository. Run this again with --out-dir docs there, "
        f"or publish {out_dir} with a GitHub Actions workflow: "
        "https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages"
    )


def main():
    parser = argparse.ArgumentParser(description="Scaffold an author-grade GitHub Pages site for any repository.")
    parser.add_argument("--owner", required=True, help="GitHub owner / username / organization (e.g. alice)")
    parser.add_argument("--repo", required=True, help="Repository name (e.g. my-tool)")
    parser.add_argument("--name", help="Display name of the tool (default: title-cased repo)")
    parser.add_argument("--tagline", help="Proposition sentence for the hero h1 (e.g. 'Build UI faster with code.')")
    parser.add_argument("--category", default="Tool", help="Category or ecosystem eyebrow (default: Tool)")
    parser.add_argument("--desc", help="Meta description under 160 characters for SEO/AEO")
    parser.add_argument("--bmc", default="", help="Buy Me A Coffee ID (e.g. jangtrinh). Leave empty to omit.")
    parser.add_argument("--wordmark", help="Wordmark brand name for footer/nav (default: UPPERCASE OWNER)")
    parser.add_argument("--wordmark-url", help="Wordmark target URL (default: https://github.com/OWNER)")
    parser.add_argument("--out-dir", default="./docs", help="Target output directory (default: ./docs)")
    parser.add_argument("--force", action="store_true", help="Replace files that already exist in the output directory")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be written and write nothing")
    parser.add_argument("--nojekyll", action="store_true", help="Add .nojekyll to disable Jekyll processing")

    args = parser.parse_args()

    owner = args.owner.strip()
    repo = args.repo.strip()
    if not OWNER_RE.fullmatch(owner):
        parser.error(f"--owner {owner!r} is not a GitHub account name (letters, digits, '-' and '_')")
    if not REPO_RE.fullmatch(repo):
        parser.error(
            f"--repo {repo!r} is not a GitHub repository name (letters, digits, '.', '-' and '_'). "
            "Put the display name, with spaces or accents, in --name"
        )
    name = one_line(args.name) or one_line(repo.replace("-", " ")).title() or repo
    category = one_line(args.category) or "Tool"
    tagline = one_line(args.tagline) or "[[FILL: one sentence on what it does]]"
    desc = one_line(args.desc) or "[[FILL: what it does and for whom, under 160 characters]]"
    bmc_id = args.bmc.strip()
    wordmark = one_line(args.wordmark) or owner.upper()
    wordmark_url = (args.wordmark_url or "").strip() or f"https://github.com/{owner}"
    if not is_web_address(wordmark_url):
        parser.error(f"--wordmark-url {wordmark_url!r} is not an http(s) address")
    out_dir = os.path.abspath(args.out_dir)

    bmc_script = ""
    if bmc_id:
        bmc_script = f'<script data-name="BMC-Widget" data-cfasync="false" src="https://cdnjs.buymeacoffee.com/1.0.0/widget.prod.min.js" data-id="{html.escape(bmc_id)}" data-description="Support me on Buy me a coffee!" data-message="" data-color="#fca849" data-position="Right" data-x_margin="18" data-y_margin="18"></script>'

    site_url, baseurl = site_address(owner, repo)
    now_date = datetime.now().strftime("%Y-%m-%d")
    replacements = {
        "OWNER": owner,
        "REPO": repo,
        "SITE_URL": site_url,
        "BASEURL": baseurl,
        "NAME": name,
        "CATEGORY": category,
        "EYEBROW": category,
        "LOGO_PATH": "/images/cover.png",
        "TAGLINE": tagline,
        "PROPOSITION_SENTENCE": tagline,
        "META_DESCRIPTION": desc,
        "BMC_ID": bmc_id,
        "BMC_SCRIPT": bmc_script,
        "WORDMARK": wordmark,
        "WORDMARK_URL": wordmark_url,
        "DATE_TODAY": now_date,
        "LASTMOD": now_date,
    }

    templates_dir = get_templates_dir()
    if not os.path.isdir(templates_dir):
        print(f"Error: Templates directory not found at {templates_dir}", file=sys.stderr)
        sys.exit(1)

    emit(f"\n🚀 Scaffolding GitHub Pages for {owner}/{repo} into {out_dir}...\n")
    out = FileWriter(Path(out_dir), force=args.force, dry_run=args.dry_run)

    # Files to copy and replace
    files_to_render = [
        ("index.html", "index.html"),
        ("_config.yml", "_config.yml"),
        ("robots.txt", "robots.txt"),
        ("sitemap.xml", "sitemap.xml"),
        ("llms.txt", "llms.txt"),
        ("_layouts/default.html", "_layouts/default.html"),
        ("assets/site.css", "assets/site.css"),
    ]

    for rel_src, rel_dst in files_to_render:
        src = os.path.join(templates_dir, rel_src)
        dst = os.path.join(out_dir, rel_dst)
        if os.path.isfile(src):
            render_file(out, src, dst, replacements)
        else:
            emit(f"  ⚠️ Warning: Source template missing: {src}")

    fonts_src = os.path.join(templates_dir, "assets", "fonts")
    fonts_dst = os.path.join(out_dir, "assets", "fonts")
    if os.path.isdir(fonts_src):
        for font_name in sorted(os.listdir(fonts_src)):
            src = os.path.join(fonts_src, font_name)
            if os.path.isfile(src):
                out.bytes(Path(fonts_dst, font_name), Path(src).read_bytes())

    for icon_name in ("favicon.ico", "favicon-32.png", "favicon-512.png", "apple-touch-icon.png"):
        icon_src = os.path.join(templates_dir, "assets", icon_name)
        icon_dst = os.path.join(out_dir, "assets", icon_name)
        if os.path.isfile(icon_src):
            out.bytes(Path(icon_dst), Path(icon_src).read_bytes())

    if args.nojekyll:
        out.text(Path(out_dir, ".nojekyll"), "")

    emit(out.report())
    if args.dry_run:
        return
    emit("\n✅ Scaffolding complete!")
    emit("\nNext steps:")
    emit(f"  1. {fill_in_step(out_dir)}")
    emit(f"  2. Add your hero screenshot, also used as the social image: {os.path.join(out_dir, 'images/cover.png')}")
    emit(f"  3. Commit and push: git add {shlex.quote(args.out_dir)} && git commit -m 'docs: scaffold GitHub Pages site'")
    emit(f"  4. {enable_pages_step(owner, repo, out_dir)}")
    emit(f"  5. Site URL: {site_url}\n")

if __name__ == "__main__":
    main()
