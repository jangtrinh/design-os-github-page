"""Blanks that a template leaves for its author. A gate stays red while a file still has one.

A site template writes [[FILL: what goes here]]. The README templates write {{TOKEN}}; only the
tokens those templates use count, so a README may still show other template syntax.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
README_TEMPLATES = ("repository-readme.template.md", "profile-readme.template.md")
FILL_RE = re.compile(r"\[\[FILL:\s*([^\[\]]*)\]\]")
TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def count_of(blanks: int) -> str:
    return f"{blanks} blank{'' if blanks == 1 else 's'}"


def report(rel: str, text: str, found: List["re.Match[str]"]) -> List[str]:
    if not found:
        return []
    first = min(found, key=lambda m: m.start())
    line = text.count("\n", 0, first.start()) + 1
    return [f"{rel} has {count_of(len(found))} to fill in, first on line {line}: {' '.join(first.group(1).split())}"]


def site_blanks(rel: str, text: str) -> List[str]:
    return report(rel, text, list(FILL_RE.finditer(text)))


def readme_blanks(rel: str, text: str) -> List[str]:
    sources = [TEMPLATES / name for name in README_TEMPLATES]
    tokens = {t for path in sources if path.is_file() for t in TOKEN_RE.findall(path.read_text(encoding="utf-8"))}
    return report(rel, text, [*FILL_RE.finditer(text), *(m for m in TOKEN_RE.finditer(text) if m.group(1) in tokens)])
