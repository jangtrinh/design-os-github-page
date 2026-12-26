"""Site gates for the SEO / AEO / GEO harness: they open the built page instead of the README.

Each gate reads files on disk only. `site_gates()` returns None when the repository has
no hand-built landing page, so the caller can say "not run" instead of "passed".
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import SplitResult, quote, unquote, urlsplit

from template_blanks import site_blanks

SITE_DIRS = ("docs", "site")
SITE_GATE_IDS = (
    "G6_SITE_CANONICAL",
    "G7_SITE_JSON_LD",
    "G8_SITE_SITEMAP",
    "G9_SITE_SOCIAL_CARD",
    "G10_SITE_LLMS_TXT",
)
HIDDEN_TAGS = ("script", "style", "title", "template")
OG_REQUIRED = ("og:title", "og:description", "og:url", "og:image")

GateResult = Tuple[bool, str, List[str]]


class Site(NamedTuple):
    root: Path  # repository root
    folder: Path  # docs/ or site/
    owner: str
    repo: Optional[str]  # None when no git remote names it
    base: str  # the address the landing page is served from, with a trailing slash
    base_is_confirmed: bool  # False when only the page itself says where it is served from
    page: "PageFacts"

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def file_for(self, url: str) -> Path:
        """The file behind a URL under `base`. Jekyll also serves foo.md as foo.html and foo."""
        path = served_path(url)[len(served_path(self.base)):].lstrip("/")
        target = self.folder / path
        if not path or path.endswith("/"):
            choices = [target / "index.html", target / "index.md", target / "README.md"]
        else:
            stem = target.with_suffix("") if target.suffix == ".html" else target
            choices = [target, target / "index.html", Path(f"{stem}.html"), Path(f"{stem}.md")]
        return next((c for c in choices if os.path.isfile(c)), choices[0])

    def has_file_for(self, url: str) -> bool:
        return os.path.isfile(self.file_for(url))


class PageFacts(HTMLParser):
    """The machine-readable parts of one HTML page. Comments never count."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.canonicals: List[str] = []
        self.meta: Dict[str, str] = {}
        self.noindex = False
        self.json_ld: List[str] = []
        self._visible: List[str] = []
        self._hidden: List[str] = []  # open tags whose text a reader never sees
        self._in_json_ld = False
        self.feed(text)
        self.close()

    @property
    def visible_text(self) -> str:
        return letters("".join(self._visible))

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        a = {k: (v or "").strip() for k, v in attrs}
        if "template" in self._hidden:
            # A browser never applies what is inside a template; only nesting matters here.
            if tag in HIDDEN_TAGS:
                self._hidden.append(tag)
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href", ""))
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, a.get("content", ""))
            if key in ("robots", "googlebot"):
                # Every robots tag counts, and "none" is short for "noindex, nofollow".
                self.noindex |= not {"noindex", "none"}.isdisjoint(re.split(r"[\s,]+", a.get("content", "").lower()))
        elif tag in HIDDEN_TAGS:
            self._hidden.append(tag)
            if tag == "script" and a.get("type", "").lower().split(";")[0].strip() == "application/ld+json":
                self._in_json_ld = True
                self.json_ld.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._hidden:
            # Older parsers report tag names written in a title as open tags, so close those too.
            del self._hidden[self._hidden.index(tag):]
            self._in_json_ld = False

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self.json_ld[-1] += data
        elif not self._hidden:
            self._visible.append(data)


def letters(text: str) -> str:
    """Text without whitespace, so inline tags and line breaks never cause a mismatch."""
    return "".join(text.split())


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def url_parts(url: str) -> SplitResult:
    """All parts are empty when the URL is malformed, so it never equals a real address."""
    try:
        return urlsplit(url)
    except ValueError:
        return SplitResult("", "", "", "", "")


def served_path(url: str) -> str:
    """The decoded path with `..` and doubled slashes resolved, so it cannot climb out of the site."""
    path = unquote(url_parts(url).path)
    clean = posixpath.normpath("/" + path.lstrip("/"))
    return clean + "/" if path.endswith("/") and clean != "/" else clean


def same_url(a: str, b: str) -> bool:
    """Scheme and host ignore case; the path does not."""
    x, y = url_parts(a), url_parts(b)
    return bool(x.netloc) and (x.scheme.lower(), x.netloc.lower(), x[2:]) == (y.scheme.lower(), y.netloc.lower(), y[2:])


def is_under(url: str, base: str) -> bool:
    u, b = url_parts(url), url_parts(base)
    same_host = bool(u.netloc) and (u.scheme.lower(), u.netloc.lower()) == (b.scheme.lower(), b.netloc.lower())
    return same_host and served_path(url).startswith(served_path(base))


def links_to(text: str, address: str) -> bool:
    """The address itself, or a page under it. alice/demo-old and alice/demo.js are other projects."""
    return re.search(re.escape(address.rstrip("/")) + r"(?:\.git)?(?![\w-]|\.\w)", text, re.IGNORECASE) is not None


def find_site(root: Path, owner: str, repo: Optional[str]) -> Optional[Site]:
    folder = next((root / d for d in SITE_DIRS if (root / d / "index.html").is_file()), None)
    if folder is None:
        return None
    page = PageFacts(read_text(folder / "index.html"))
    host = f"{owner.lower()}.github.io"
    cname = folder / "CNAME"
    domain = read_text(cname).strip().strip("/") if cname.is_file() else ""
    if domain:
        base = f"https://{domain}/"
    elif repo and repo.lower() == host:
        base = f"https://{host}/"
    elif repo:
        base = f"https://{host}/{repo}/"
    else:
        # Nothing names the repository, so the page's own address is the only reference left.
        own = next((served_path(c) for c in page.canonicals if is_under(c, f"https://{host}/")), "/")
        own = re.sub(r"[^/]+\.html?$", "", own)
        base = f"https://{host}{quote(own.rstrip('/'))}/"
    return Site(root, folder, owner, repo, base, bool(domain or repo), page)


def gate_canonical(site: Site) -> GateResult:
    issues: List[str] = []
    index = site.rel(site.folder / "index.html")
    found = site.page.canonicals
    if not found:
        issues.append(f'{index} has no canonical link; add <link rel="canonical" href="{site.base}">')
    elif len(found) > 1:
        issues.append(f"{index} has {len(found)} canonical links; keep one: {', '.join(found)}")
    elif not same_url(found[0], site.base):
        issues.append(f"{index} canonical is {found[0] or 'empty'}, but this site is served from {site.base}")
    if site.page.noindex:
        issues.append(f"{index} asks search engines not to index it (robots meta says noindex)")
    source = "" if site.base_is_confirmed else " (repository name not confirmed: no git remote)"
    return not issues, f"Canonical is {site.base}{source}", issues


def json_ld_nodes(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, list):
        return [n for item in value for n in json_ld_nodes(item)]
    if isinstance(value, dict):
        return [value, *json_ld_nodes(value.get("@graph", []))]
    return []


def has_type(node: Dict[str, Any], name: str) -> bool:
    kinds = node.get("@type")
    return name in (kinds if isinstance(kinds, list) else [kinds])


def gate_json_ld(site: Site) -> GateResult:
    issues: List[str] = []
    index = site.rel(site.folder / "index.html")
    nodes: List[Dict[str, Any]] = []
    for number, block in enumerate(site.page.json_ld, 1):
        try:
            nodes += json_ld_nodes(json.loads(block))
        except ValueError as exc:
            issues.append(f"{index} JSON-LD block {number} is not valid JSON: {exc}")
    if not site.page.json_ld:
        issues.append(f"{index} has no JSON-LD block")

    questions = [
        q
        for node in nodes if has_type(node, "FAQPage")
        for q in json_ld_nodes(node.get("mainEntity", []))
    ]
    if not issues and not questions:
        issues.append(f"{index} JSON-LD has no FAQPage with questions")
    visible = site.page.visible_text
    for q in questions:
        name = " ".join(str(q.get("name") or "").split())
        answer = q.get("acceptedAnswer")
        if not name:
            issues.append(f"{index} FAQPage has a question without a name")
        elif not (isinstance(answer, dict) and str(answer.get("text") or "").strip()):
            issues.append(f"{index} FAQPage question has no answer text: {name}")
        elif letters(name) not in visible:
            issues.append(f"{index} FAQPage question is not visible on the page: {name}")
    for path in (site.folder / "index.html", site.folder / "_config.yml"):
        if path.is_file():
            issues += site_blanks(site.rel(path), read_text(path))
    return not issues, f"{len(site.page.json_ld)} JSON-LD block(s), {len(questions)} FAQ questions also visible on the page", issues


def uses_sitemap_plugin(folder: Path) -> bool:
    config = folder / "_config.yml"
    if not config.is_file() or (folder / ".nojekyll").exists():
        return False
    settings = re.sub(r"(?m)(^|\s)#.*$", "", read_text(config))
    # Both YAML spellings: a block of "- name" lines, or [name, name].
    plugins = re.search(r"(?m)^(?:plugins|gems):.*(?:\n(?:[ \t]|-|$).*)*", settings)
    return plugins is not None and "jekyll-sitemap" in re.findall(r"[\w.-]+", plugins.group())


def sitemap_issues(site: Site, path: Path) -> Tuple[List[str], int]:
    rel = site.rel(path)
    try:
        tree = ET.fromstring(path.read_bytes())
    except ET.ParseError as exc:
        return [f"{rel} is not valid XML: {exc}"], 0
    namespace, _, kind = tree.tag.rpartition("}")
    loc_tag = f"{namespace}}}loc" if namespace else "loc"  # not <image:loc>, which has its own namespace
    locs = [(entry.findtext(loc_tag) or "").strip() for entry in tree if entry.find(loc_tag) is not None]
    issues = [] if locs else [f"{rel} lists no <loc>"]
    if locs and kind == "urlset" and not any(same_url(loc, site.base) for loc in locs):
        issues.append(f"{rel} does not list the landing page {site.base}")
    for loc in locs:
        if not is_under(loc, site.base):
            issues.append(f"{rel} lists {loc}, which is not under {site.base}")
        elif not site.has_file_for(loc):
            issues.append(f"{rel} lists {loc}, but {site.rel(site.file_for(loc))} does not exist")
    return issues, len(locs)


def gate_sitemap(site: Site) -> GateResult:
    path = site.folder / "sitemap.xml"
    if path.is_file():
        issues, count = sitemap_issues(site, path)
        summary = f"{site.rel(path)} lists {count} page(s), all present"
    elif uses_sitemap_plugin(site.folder):
        issues, summary = [], "jekyll-sitemap writes the sitemap at build time"
    else:
        issues, summary = [f"missing {site.rel(path)}"], ""

    robots = site.folder / "robots.txt"
    if robots.is_file():
        rel = site.rel(robots)
        agents: List[str] = []
        previous = ""
        for line in read_text(robots).splitlines():
            key, _, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if not key:
                continue
            if key == "user-agent":
                agents = [*agents, value] if previous == "user-agent" else [value]
            previous = key
            if key == "disallow" and value == "/" and "*" in agents:
                issues.append(f"{rel} blocks every crawler from the whole site (Disallow: /)")
            elif key == "sitemap" and not same_url(value, f"{site.base}sitemap.xml"):
                issues.append(f"{rel} points to {value}, expected {site.base}sitemap.xml")
    return not issues, summary, issues


def gate_social_card(site: Site) -> GateResult:
    index = site.rel(site.folder / "index.html")
    meta = site.page.meta
    issues = [f"{index} has no {key} tag" for key in OG_REQUIRED if not meta.get(key)]
    url, image = meta.get("og:url", ""), meta.get("og:image", "")
    if url and not same_url(url, site.base):
        issues.append(f"{index} og:url is {url}, expected {site.base}")
    address = url_parts(image)
    if image and not (address.scheme.lower() in ("http", "https") and address.netloc):
        issues.append(f"{index} og:image must be an absolute http(s) URL, found {image}")
    elif image and is_under(image, site.base) and not site.has_file_for(image):
        issues.append(f"{index} og:image has no file; add {site.rel(site.file_for(image))} (1280x640) or change the tag")
    return not issues, f"Open Graph tags present, image is {image}", issues


def llms_subject_issues(rel: str, text: str, owner: str, repo: Optional[str]) -> List[str]:
    """An llms.txt that never names its own repository describes something else.

    A profile (alice/alice) or organization (alice/.github) repository describes the account.
    """
    is_profile = repo is None or repo.lower() in (owner.lower(), ".github")
    expected = f"https://github.com/{owner}" if is_profile else f"https://github.com/{owner}/{repo}"
    if links_to(text, expected):
        return []
    return [f"{rel} never links {expected}, so it does not describe this repository"]


def gate_llms_txt(site: Site) -> GateResult:
    path = site.folder / "llms.txt"
    rel = site.rel(path)
    if not path.is_file():
        return False, "", [f"missing {rel}"]
    text = read_text(path)
    issues: List[str] = []
    if not text.startswith("# "):
        issues.append(f"{rel} must start with an H1 (# Title)")
    if "\n> " not in text:
        issues.append(f"{rel} must include a blockquote (> ...) summary")
    if not links_to(text, site.base):
        issues.append(f"{rel} never links the site {site.base}")
    issues += llms_subject_issues(rel, text, site.owner, site.repo) + site_blanks(rel, text)
    return not issues, f"{rel} describes and links this site", issues


def site_gates(root: Path, owner: str, repo: Optional[str]) -> Optional[List[Tuple[str, GateResult]]]:
    site = find_site(root, owner, repo)
    if site is None:
        return None
    checks = (gate_canonical, gate_json_ld, gate_sitemap, gate_social_card, gate_llms_txt)
    return [(gate_id, check(site)) for gate_id, check in zip(SITE_GATE_IDS, checks)]
