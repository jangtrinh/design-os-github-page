"""`script | head -1` must still end with the script's own verdict, and without a traceback."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest

from support import README, SCRIPTS, ScriptCase


class ReaderThatStopsEarly(ScriptCase):
    def run_into_closed_pipe(self, script: str, *args: object) -> subprocess.CompletedProcess:
        read_end, write_end = os.pipe()
        os.close(read_end)
        try:
            return subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / script), *map(str, args)],
                cwd=self.repo, stdout=write_end, stderr=subprocess.PIPE, text=True, timeout=60,
                env={**os.environ, "PATH": f"{self.tmp / 'bin'}{os.pathsep}{os.environ['PATH']}"},
            )
        finally:
            os.close(write_end)

    def assert_quiet(self, proc: subprocess.CompletedProcess, code: int) -> None:
        self.assertEqual((proc.returncode, proc.stderr), (code, ""))

    def test_verifier_keeps_its_verdict(self) -> None:
        for flags in ((), ("--json",)):
            self.assert_quiet(self.run_into_closed_pipe("verify-repo-delivery.py", *flags, self.repo), 1)
        self.run_script("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page")
        self.write("docs/images/cover.png", "png")
        for flags in ((), ("--json",)):
            self.assert_quiet(self.run_into_closed_pipe("verify-repo-delivery.py", *flags, self.repo), 0)

    def test_harness_keeps_its_verdict(self) -> None:
        self.write("README.md", README)
        for flags in ((), ("--json",)):
            self.assert_quiet(self.run_into_closed_pipe("seo-aeo-geo-harness.py", "--owner", "alice", *flags), 1)

    def test_scaffolders_finish_writing(self) -> None:
        self.assert_quiet(self.run_into_closed_pipe("scaffold-repo-pages.py", "--owner", "alice", "--repo", "demo"), 0)
        self.assertTrue((self.repo / "docs/assets/apple-touch-icon.png").is_file())
        self.assert_quiet(self.run_into_closed_pipe("scaffold-repo-delivery.py", "--repo-root", self.repo, "--slug", "design-os-github-page"), 0)
        self.assertTrue((self.repo / "README.md").is_file())


if __name__ == "__main__":
    unittest.main()
