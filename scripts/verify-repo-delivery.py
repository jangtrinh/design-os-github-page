#!/usr/bin/env python3
"""verify-repo-delivery.py — 5-Gate AI-Ready Repository Delivery Verifier.

Verifies that a target repository complies with the DESIGN:OS + diagram-design
AI-Ready Delivery Standard:
  [D1_PLUGIN_MANIFESTS] .claude-plugin, .codex-plugin, .agents/plugins, .factory-plugin JSON manifests that
                        name the same plugin at the same version and point to files that exist
  [D2_SKILL_AND_DOCTOR] skills/<slug>/SKILL.md + commands/doctor.md + prompts/doctor.md + scripts/self_check.py
  [D3_TRUST_GOVERNANCE] PRIVACY.md, SECURITY.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, CHANGELOG.md, LICENSE, llms.txt, docs/cookbook.md
  [D4_README_12_SECTIONS] 12-section editorial README with jump nav, comparison table, What loads when, It's working if, When not to use, 13-engine ecosystem; local links resolve
  [D5_IMAGE_PATHS_VALID] All local image paths in README.md exist on disk

Exit codes: 0 every repository passed, 1 a gate failed, 2 a path is not a directory.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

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


def missing_path_issue(root: Path, rel: str, field: str, value: object) -> list[str]:
    if isinstance(value, str) and value and not value.startswith(("http://", "https://")) and not (root / value).exists():
        return [f"{rel}: {field} points to {value}, which does not exist"]
    return []


def marketplace_issues(root: Path, rel: str, data: dict, plugin_names: set[str]) -> list[str]:
    issues = [f"{rel}: missing {field}" for field in blank_fields(data, ("name",))]
    listed = data.get("plugins")
    entries = [p for p in listed if isinstance(p, dict)] if isinstance(listed, list) else []
    if not entries:
        return issues + [f"{rel}: lists no plugins"]
    offered = {str(p.get("name")) for p in entries}
    for name in sorted(plugin_names - offered):
        issues.append(f"{rel}: does not offer {name}, only {', '.join(sorted(offered))}")
    for entry in entries:
        source = entry.get("source")
        path = source.get("path") if isinstance(source, dict) else source
        if isinstance(path, str) and path.startswith("."):
            issues += missing_path_issue(root, rel, "source", path)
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
    issues += missing_path_issue(root, CODEX_PLUGIN, "skills", codex.get("skills"))
    if isinstance(interface, dict):
        issues += missing_path_issue(root, CODEX_PLUGIN, "logo", interface.get("logo"))
    return len(issues) == 0, issues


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

    for rel in ("commands/doctor.md", "prompts/doctor.md", "scripts/self_check.py"):
        p = root / rel
        if not p.is_file() or p.stat().st_size == 0:
            issues.append(f"missing or empty {rel}")

    self_check = root / "scripts/self_check.py"
    if self_check.is_file():
        proc = subprocess.run(
            [sys.executable, "-B", str(self_check)],
            cwd=root,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            issues.append(f"scripts/self_check.py exited {proc.returncode}: {proc.stderr.strip() or proc.stdout.strip()}")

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
    return len(issues) == 0, issues


def without_code(text: str) -> str:
    """README text minus fenced blocks and inline code, where a link or an image is only an example."""
    return re.sub(r"`[^`\n]*`", "", re.sub(r"(?ms)^```.*?^```", "", text))


def local_target(root: Path, link: str) -> Path | None:
    """The file a README link or image points to, or None when it leaves the repository's files."""
    # Markdown allows a title after the address: (cover.png "The cover")
    address = re.sub(r"\s+[\"'(].*$", "", link.strip()).strip("<>")
    if not address or address.startswith(("#", "//", "../")) or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", address):
        return None
    return root / unquote(address.split("#")[0].split("?")[0]).lstrip("/")


def broken_local_links(root: Path, text: str) -> list[str]:
    prose = without_code(text)
    links = re.findall(r"(?<!!)\[[^\]]*\]\(([^)]+)\)", prose) + re.findall(r'<a\s[^>]*?href=["\']([^"\']+)["\']', prose)
    # An image inside a link, [![badge](a)](b), leaves "](b)" behind.
    links += re.findall(r"\)\]\(([^)]+)\)", prose)
    targets = {link: local_target(root, link) for link in links}
    return sorted(link for link, target in targets.items() if target is not None and not target.exists())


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

    return len(issues) == 0, issues


def gate_d5_image_paths_valid(root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    readme_path = root / "README.md"
    if not readme_path.is_file():
        return False, ["missing README.md"]
    text = readme_path.read_text(encoding="utf-8")
    stripped = without_code(text)
    html_imgs = re.findall(r'<img\s+[^>]*src=["\']([^"\']+)["\']', stripped)
    md_imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", stripped)
    all_imgs = html_imgs + md_imgs
    if not all_imgs:
        issues.append("README.md has no images")
    local_imgs = [
        src for src in all_imgs
        if not src.startswith(("http://", "https://", "data:"))
    ]
    if not local_imgs:
        issues.append("README.md has no local hero/specimen image")
    for src in local_imgs:
        target = local_target(root, src)
        if target is None or not target.is_file():
            issues.append(f"broken local image in README.md: {src}")
    return len(issues) == 0, issues


def verify_repo(root: Path) -> dict:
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
        results[name] = {"passed": ok, "issues": issues}
        if not ok:
            all_passed = False
    return {"repo": root.name, "path": str(root), "passed": all_passed, "gates": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repos", nargs="+", type=Path, help="Repository root paths to verify")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    for repo in args.repos:
        if not repo.is_dir():
            print(f"verify-repo-delivery: {repo} is not a directory", file=sys.stderr)
            return 2

    reports = [verify_repo(r) for r in args.repos]
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for rep in reports:
            status = "PASS" if rep["passed"] else "FAIL"
            print(f"[{status}] {rep['repo']} ({rep['path']})")
            for gname, gres in rep["gates"].items():
                gstatus = "OK" if gres["passed"] else "FAIL"
                print(f"  - {gname}: {gstatus}")
                for issue in gres["issues"]:
                    print(f"      * {issue}")
    return 0 if all(r["passed"] for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
