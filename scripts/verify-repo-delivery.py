#!/usr/bin/env python3
"""verify-repo-delivery.py — 5-Gate AI-Ready Repository Delivery Verifier.

Verifies that a target repository complies with the DESIGN:OS + diagram-design
AI-Ready Delivery Standard:
  [D1_PLUGIN_MANIFESTS] .claude-plugin, .codex-plugin, .agents/plugins, .factory-plugin JSON manifests that
                        name the same plugin at the same version and point to files that exist
  [D2_SKILL_AND_DOCTOR] skills/<slug>/SKILL.md + commands/doctor.md + prompts/doctor.md + scripts/self_check.py
                        (the script must exist; it runs only with --run-self-check)
  [D3_TRUST_GOVERNANCE] PRIVACY.md, SECURITY.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, CHANGELOG.md, LICENSE, llms.txt, docs/cookbook.md
  [D4_README_12_SECTIONS] 12-section editorial README with jump nav, comparison table, What loads when, It's working if, When not to use, 13-engine ecosystem; local links resolve;
                        no {{TOKEN}} left from the README template
  [D5_IMAGE_PATHS_VALID] All local image paths in README.md exist on disk

By default this only reads files. --run-self-check also runs scripts/self_check.py from each repository,
so pass it only for a repository whose code you would run yourself.

Exit codes: 0 every repository passed, 1 a gate failed, 2 a path is not a directory.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import posixpath
import re
import signal
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from cli_output import emit
from template_blanks import readme_blanks, site_blanks

ECOSYSTEM_REPOS = (
    "design-os",
    "design-os-knowledge-builder",
    "design-os-figma-plugin",
    "design-os-svg-animation",
    "design-os-3d-blender",
    "design-os-drone-showcase",
    "design-os-github-page",
    "design-os-apple",
    "design-os-pedagogy",
    "design-os-origami",
    "design-os-voice-ux",
    "design-os-code2flow",
    "design-os-generative-ui",
)


MARKETPLACES = (
    ".claude-plugin/marketplace.json",
    ".agents/plugins/marketplace.json",
    ".factory-plugin/marketplace.json",
)
CODEX_PLUGIN = ".codex-plugin/plugin.json"
FACTORY_PLUGIN = ".factory-plugin/plugin.json"
CLAUDE_PLUGIN_PLACES = (".claude-plugin/plugin.json", "bundles/claude-code/.claude-plugin/plugin.json")


def load_manifest(root: Path, rel: str) -> tuple[dict | None, str]:
    path = root / rel
    if not path.is_file():
        return None, f"missing {rel}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return None, f"{rel}: invalid JSON: {exc}"
    if not isinstance(data, dict):
        return None, f"{rel}: not a JSON object"
    return data, ""


def blank_fields(data: dict, fields: tuple[str, ...]) -> list[str]:
    return [f for f in fields if not (isinstance(data.get(f), str) and data[f].strip())]


WEB = ("http://", "https://")


def is_inside(root: Path, path: Path) -> bool:
    try:
        resolved = path.resolve()
    except (OSError, ValueError, RuntimeError):  # a name no file system accepts, or a symlink to itself
        return False
    return resolved == root or root in resolved.parents


def path_issue(root: Path, rel: str, field: str, value: object, wants_folder: bool) -> list[str]:
    if not isinstance(value, str) or not value or value.startswith(WEB):
        return []
    path = root / value
    if not is_inside(root, path):
        return [f"{rel}: {field} points to {value}, which is outside the repository"]
    if not (os.path.isdir(path) if wants_folder else os.path.isfile(path)):
        return [f"{rel}: {field} points to {value}, which is not a {'folder' if wants_folder else 'file'} in this repository"]
    return []


def source_issues(root: Path, rel: str, data: dict, entry: dict) -> list[str]:
    """Whether a marketplace entry installs from a folder that exists in this repository."""
    source = entry.get("source")
    metadata = data.get("metadata")
    prefix = metadata.get("pluginRoot") if isinstance(metadata, dict) else None
    if isinstance(source, dict):
        if source.get("source", "local") != "local":
            return []  # installs from another repository
        source, prefix = source.get("path"), None
    if not isinstance(source, str) or not source.strip():
        return [f"{rel}: {entry.get('name') or 'a plugin'} has no source to install from"]
    if isinstance(prefix, str) and not source.startswith(WEB):
        source = posixpath.join(prefix, source)
    return path_issue(root, rel, "source", source, wants_folder=True)


def marketplace_issues(root: Path, rel: str, data: dict, plugin_names: set[str]) -> list[str]:
    issues = [f"{rel}: missing {field}" for field in blank_fields(data, ("name",))]
    listed = data.get("plugins")
    entries = [p for p in listed if isinstance(p, dict)] if isinstance(listed, list) else []
    if not entries:
        return issues + [f"{rel}: lists no plugins"]
    offered = {p["name"] for p in entries if not blank_fields(p, ("name",))}
    issues += [f"{rel}: lists a plugin without a name" for p in entries if blank_fields(p, ("name",))]
    for name in sorted(plugin_names - offered):
        issues.append(f"{rel}: does not offer {name}, only {', '.join(sorted(offered)) or 'unnamed plugins'}")
    for entry in entries:
        issues += source_issues(root, rel, data, entry)
    return issues


def gate_d1_plugin_manifests(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    claude_plugin = next((rel for rel in CLAUDE_PLUGIN_PLACES if (root / rel).is_file()), CLAUDE_PLUGIN_PLACES[0])
    plugins: dict[str, dict] = {}
    for rel in (claude_plugin, CODEX_PLUGIN, FACTORY_PLUGIN):
        data, problem = load_manifest(root, rel)
        if data is None:
            issues.append(problem)
            continue
        blank = blank_fields(data, ("name", "version", "description"))
        issues += [f"{rel}: missing {field}" for field in blank]
        if not blank:
            plugins[rel] = data

    for field in ("name", "version"):
        if len({data[field] for data in plugins.values()}) > 1:
            found = ", ".join(f"{rel} says {data[field]}" for rel, data in plugins.items())
            issues.append(f"plugin manifests disagree on {field}: {found}")

    plugin_names = {data["name"] for data in plugins.values()}
    for rel in MARKETPLACES:
        data, problem = load_manifest(root, rel)
        issues += [problem] if data is None else marketplace_issues(root, rel, data, plugin_names)

    codex = plugins.get(CODEX_PLUGIN, {})
    interface = codex.get("interface")
    issues += path_issue(root, CODEX_PLUGIN, "skills", codex.get("skills"), wants_folder=True)
    if isinstance(interface, dict):
        issues += path_issue(root, CODEX_PLUGIN, "logo", interface.get("logo"), wants_folder=False)
    return len(issues) == 0, issues


SELF_CHECK = "scripts/self_check.py"


def stop_with_children(proc: subprocess.Popen) -> None:
    if hasattr(os, "killpg"):
        # The process leads its own group, see start_new_session below. The group may be gone already.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
    elif proc.returncode is None:
        proc.kill()
    proc.wait()


def self_check_issues(root: Path, limit: float) -> list[str]:
    """Run the repository's own self-check. This executes code from `root`."""
    # A file, not a pipe: reading a pipe waits for every process that still holds it open.
    with tempfile.TemporaryFile() as output:
        proc = subprocess.Popen(
            [sys.executable, "-B", str(root / SELF_CHECK)],
            cwd=root, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        )
        try:
            proc.wait(timeout=limit)
            verdict = f"exited {proc.returncode}"
        except subprocess.TimeoutExpired:
            verdict = f"did not finish in {limit:g} seconds and was stopped"
        finally:
            stop_with_children(proc)
        if verdict == "exited 0":
            return []
        # A character takes at most 4 bytes, so this holds the last 2000 without loading the rest.
        cut = output.seek(max(0, output.seek(0, os.SEEK_END) - 8000))
        said = output.read().decode("utf-8", errors="replace").strip()
    if cut or len(said) > 2000:
        said = f"(only the last 2000 characters) {said[-2000:]}"
    return [f"{SELF_CHECK} {verdict}: {said or 'it printed nothing'}"]


def gate_d2_skill_and_doctor(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    skills_dir = root / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []
    if not skill_files:
        issues.append("missing skills/<slug>/SKILL.md")
    else:
        for sf in skill_files:
            text = sf.read_text(encoding="utf-8")
            if not text.startswith("---\n") or "name:" not in text or "description:" not in text:
                issues.append(f"{sf.relative_to(root)}: missing YAML frontmatter (name/description)")

    for rel in ("commands/doctor.md", "prompts/doctor.md", SELF_CHECK):
        p = root / rel
        if not p.is_file() or p.stat().st_size == 0:
            issues.append(f"missing or empty {rel}")

    return len(issues) == 0, issues


def gate_d3_trust_governance(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    required = (
        "PRIVACY.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        "CHANGELOG.md",
        "LICENSE",
        "llms.txt",
        "docs/cookbook.md",
    )
    for rel in required:
        p = root / rel
        if not p.is_file() or p.stat().st_size < 40:
            issues.append(f"missing or stub {rel}")
    if (root / "llms.txt").is_file():
        issues += site_blanks("llms.txt", (root / "llms.txt").read_text(encoding="utf-8", errors="replace"))
    return len(issues) == 0, issues


# Whichever of these starts first wins, so a fence inside a comment, or the reverse, is only text.
EXAMPLES_RE = re.compile(
    r"""(?msx)
    ^[ \t>]* (?:(?:[-*+]|\d+[.)])[ \t]+)? (?P<fence>`{3,}(?=[^`\n]*$)|~{3,}) [^\n]*$
        .*? (?:^[ \t>]*(?P=fence)[`~]*[ \t]*$|\Z)
    | <!--.*?-->
    | (?<!`)(?P<ticks>`+)(?!`) (?:(?!\n\s*\n).)+? (?<!`)(?P=ticks)(?!`)
    """
)
# (address "title"), where the address is <in brackets> or holds balanced parentheses.
TARGET = r"""\(\s*(<[^<>\n]*>|(?:[^\s()<]|\((?:[^\s()]|\([^\s()]*\))*\))+)(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)"""
LABEL = r"\[(?:[^\[\]]|\[[^\[\]]*\])*\]"
IMAGE_RE = re.compile("!" + LABEL + TARGET)
LINK_RE = re.compile(LABEL + TARGET)
HTML_TAG_RE = re.compile(r"""(?i)<(?:a|img)\s(?:=\s*"[^"]*"|=\s*'[^']*'|[^>"'])*>""")


def prose_only(text: str) -> str:
    """README text minus code and HTML comments, where a link or an image is only an example."""
    return EXAMPLES_RE.sub("", text)


class TagAddresses(HTMLParser):
    """The href of every <a> and the src of every <img>."""

    def __init__(self, prose: str) -> None:
        super().__init__()
        self.found: dict[str, list[str]] = {"a": [], "img": []}
        self.feed("".join(HTML_TAG_RE.findall(prose)))
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        address = dict(attrs).get({"a": "href", "img": "src"}[tag])
        if address:
            self.found[tag].append(address.strip())


def readme_addresses(text: str) -> tuple[list[str], list[str]]:
    """Every link and every image address in a README."""
    prose = prose_only(text)
    tags = TagAddresses(prose).found
    images = IMAGE_RE.findall(prose)
    links = LINK_RE.findall(IMAGE_RE.sub("", prose))
    return [a.strip("<>") for a in links] + tags["a"], [a.strip("<>") for a in images] + tags["img"]


def local_target(root: Path, address: str) -> Path | None:
    """The file a README address points to, or None when GitHub serves it from somewhere else."""
    if not address or address.startswith(("#", "//")) or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", address):
        return None
    path = posixpath.normpath(unquote(address.split("#")[0].split("?")[0]).lstrip("/"))
    # GitHub shows the README at <repo>/blob/<branch>/, so ../../ is the repository and ../../issues its issue list.
    return None if re.match(r"\.\./\.\.(?!/\.\.)(/|$)", path) else root / path


def broken_local_links(root: Path, text: str) -> list[str]:
    targets = {link: local_target(root, link) for link in readme_addresses(text)[0]}
    return sorted(link for link, path in targets.items() if path is not None and not (is_inside(root, path) and os.path.exists(path)))


def gate_d4_readme_12_sections(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    readme_path = root / "README.md"
    if not readme_path.is_file():
        return False, ["missing README.md"]
    text = readme_path.read_text(encoding="utf-8")
    lower = text.casefold()

    required_markers = [
        ("202020", "monochrome #202020 badge strip"),
        ("#quickstart", "top jump-nav #quickstart anchor"),
        ("#what-it-makes", "top jump-nav #what-it-makes anchor"),
        ("## why this exists", "## Why this exists section"),
        ("## quickstart", "## Quickstart section"),
        ("## what it makes", "## What it makes section"),
        ("## installation", "## Installation section"),
        ("## how it works", "## How it works section"),
        ("### what loads when", "### What loads when context table"),
        ("## file structure", "## File structure section"),
        ("### it's working if", "### It's working if... verification checklist"),
        ("### when not to use", "### When not to use boundary list"),
        ("## design:os ecosystem", "## DESIGN:OS Ecosystem section"),
        ("privacy.md", "PRIVACY.md reference"),
        ("security.md", "SECURITY.md reference"),
        ("contributing.md", "CONTRIBUTING.md reference"),
        ("code_of_conduct.md", "CODE_OF_CONDUCT.md reference"),
        ("docs/cookbook.md", "docs/cookbook.md reference"),
        ("scripts/self_check.py", "scripts/self_check.py reference"),
    ]
    for needle, label in required_markers:
        if needle not in lower:
            issues.append(f"README.md missing {label} ({needle!r})")

    missing_eco = [
        slug for slug in ECOSYSTEM_REPOS
        if f"https://jangtrinh.github.io/{slug}/" not in text
    ]
    if missing_eco:
        issues.append(f"README.md missing ecosystem Pages links: {', '.join(missing_eco)}")
    issues += [f"broken local link in README.md: {link}" for link in broken_local_links(root, text)]
    issues += readme_blanks("README.md", text)

    return len(issues) == 0, issues


def gate_d5_image_paths_valid(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    readme_path = root / "README.md"
    if not readme_path.is_file():
        return False, ["missing README.md"]
    text = readme_path.read_text(encoding="utf-8")
    all_imgs = readme_addresses(text)[1]
    if not all_imgs:
        issues.append("README.md has no images")
    local_imgs = [
        src for src in all_imgs
        if not src.startswith(("//", "data:", *WEB))
    ]
    if not local_imgs:
        issues.append("README.md has no local hero/specimen image")
    for src in local_imgs:
        target = local_target(root, src)
        if target is None or not is_inside(root, target) or not os.path.isfile(target):
            issues.append(f"broken local image in README.md: {src}")
    return len(issues) == 0, issues


def verify_repo(root: Path, self_check_limit: float | None = None) -> dict:
    """Run every gate. The repository's own self-check runs only when a time limit is given."""
    root = root.resolve()
    gates = [
        ("D1_PLUGIN_MANIFESTS", gate_d1_plugin_manifests),
        ("D2_SKILL_AND_DOCTOR", gate_d2_skill_and_doctor),
        ("D3_TRUST_GOVERNANCE", gate_d3_trust_governance),
        ("D4_README_12_SECTIONS", gate_d4_readme_12_sections),
        ("D5_IMAGE_PATHS_VALID", gate_d5_image_paths_valid),
    ]
    results = {}
    all_passed = True
    for name, fn in gates:
        ok, issues = fn(root)
        notes: list[str] = []
        if name == "D2_SKILL_AND_DOCTOR" and (root / SELF_CHECK).is_file():
            if self_check_limit is None:
                notes.append(f"{SELF_CHECK} was not run; pass --run-self-check to run this repository's code")
            else:
                issues += self_check_issues(root, self_check_limit)
                ok = not issues
        results[name] = {"passed": ok, "issues": issues, "notes": notes}
        if not ok:
            all_passed = False
    return {"repo": root.name, "path": str(root), "passed": all_passed, "gates": results}


def seconds(text: str) -> float:
    value = float(text)
    if not (math.isfinite(value) and value > 0):
        raise ValueError(text)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repos", nargs="+", type=Path, help="Repository root paths to verify")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--run-self-check", action="store_true", help="Also run scripts/self_check.py from each repository; this executes its code")
    parser.add_argument("--self-check-timeout", type=seconds, default=60, metavar="SECONDS", help="Stop a self-check that runs longer than this (default: 60)")
    args = parser.parse_args()

    for repo in args.repos:
        if not repo.is_dir():
            print(f"verify-repo-delivery: {repo} is not a directory", file=sys.stderr)
            return 2

    limit = args.self_check_timeout if args.run_self_check else None
    reports = [verify_repo(r, limit) for r in args.repos]
    if args.json:
        emit(json.dumps(reports, indent=2))
    else:
        for rep in reports:
            status = "PASS" if rep["passed"] else "FAIL"
            emit(f"[{status}] {rep['repo']} ({rep['path']})")
            for gname, gres in rep["gates"].items():
                gstatus = "OK" if gres["passed"] else "FAIL"
                emit(f"  - {gname}: {gstatus}")
                for issue in gres["issues"]:
                    emit(f"      * {issue}")
                for note in gres["notes"]:
                    emit(f"      note: {note}")
    return 0 if all(r["passed"] for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
