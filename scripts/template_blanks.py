"""Blanks that a template leaves for its author. A gate stays red while a file still has one.

A site template writes [[FILL: what goes here]]. Templates also write {{TOKEN}} where a script or an author
puts a value; only the tokens those templates use count, so a file may still show other template syntax.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
README_TEMPLATES = ("repository-readme.template.md", "profile-readme.template.md")
SITE_TEMPLATES = ("index.html", "_config.yml", "llms.txt")
# [[FILL: ...]] with three dots is how the documentation writes about the marker.
FILL_RE = re.compile(r"\[\[FILL:(?!\s*\.\.\.\]\])\s*(.*?)\]\]", re.DOTALL)
TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def count_of(blanks: int) -> str:
    return f"{blanks} blank{'' if blanks == 1 else 's'}"


def report(rel: str, text: str, found: List["re.Match[str]"]) -> List[str]:
    if not found:
        return []
    first = min(found, key=lambda m: m.start())
    line = text.count("\n", 0, first.start()) + 1
    return [f"{rel} has {count_of(len(found))} to fill in, first on line {line}: {' '.join(first.group(1).split())}"]


def blanks(rel: str, text: str, templates: Tuple[str, ...]) -> List[str]:
    sources = [TEMPLATES / name for name in templates]
    tokens = {t for path in sources if path.is_file() for t in TOKEN_RE.findall(path.read_text(encoding="utf-8"))}
    return report(rel, text, [*FILL_RE.finditer(text), *(m for m in TOKEN_RE.finditer(text) if m.group(1) in tokens)])


def site_blanks(rel: str, text: str) -> List[str]:
    return blanks(rel, text, SITE_TEMPLATES)


def readme_blanks(rel: str, text: str) -> List[str]:
    return blanks(rel, text, README_TEMPLATES)
