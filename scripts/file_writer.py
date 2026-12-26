"""One way for both scaffolders to write files: create what is missing, keep what the user has."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List


class FileWriter:
    """Writes under `root` and logs the outcome for every file.

    An existing file that differs from the template is kept. `force` replaces it, except
    files written with `write_once`: a licence or a changelog is never the template's to replace.
    Folders, symlinks and files below a symlinked folder are never written to.
    """

    def __init__(self, root: Path, force: bool = False, dry_run: bool = False) -> None:
        self.root = root
        self.force = force
        self.dry_run = dry_run
        self.log: Dict[str, List[str]] = {
            "created": [], "overwritten": [], "amended": [], "kept": [], "always kept": [], "unchanged": [],
        }

    def bytes(self, path: Path, data: bytes, replace: bool = False, write_once: bool = False, executable: bool = False) -> None:
        if self._off_limits(path):
            outcome = "always kept"
        elif not path.exists():
            outcome = "created"
        elif path.read_bytes() == data:
            outcome = "unchanged"
        elif write_once:
            outcome = "always kept"
        else:
            outcome = "overwritten" if self.force or replace else "kept"
        if self._write(path, data, outcome) and executable:
            path.chmod(0o755)

    def text(self, path: Path, text: str, **options: bool) -> None:
        self.bytes(path, text.encode("utf-8"), **options)

    def amend(self, path: Path, text: str) -> None:
        """Write a file whose existing content is still inside `text`."""
        self._write(path, text.encode("utf-8"), "always kept" if self._off_limits(path) else "amended")

    def _off_limits(self, path: Path) -> bool:
        """A folder, a symlink, or anything below a symlinked folder."""
        depth = len(path.relative_to(self.root).parts)
        return path.is_dir() or any(p.is_symlink() for p in (path, *path.parents)[:depth])

    def _write(self, path: Path, data: bytes, outcome: str) -> bool:
        """Log the outcome and write the file if the outcome asks for it. True when it was written."""
        self.log[outcome].append(path.relative_to(self.root).as_posix())
        if self.dry_run or outcome not in ("created", "overwritten", "amended"):
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return True

    def report(self) -> str:
        """Every file that was written or kept, then the totals."""
        lines = [f"  {outcome}: {rel}" for outcome, files in self.log.items() if outcome != "unchanged" for rel in files]
        always_shown = ("created", "overwritten", "kept", "unchanged")
        totals = ", ".join(f"{len(files)} {outcome}" for outcome, files in self.log.items() if files or outcome in always_shown)
        lines.append(f"{'Dry run, nothing written: ' if self.dry_run else ''}{totals}")
        if self.log["kept"]:
            lines.append("Kept files differ from the template. Review them, or pass --force to replace them.")
        return "\n".join(lines)
