"""Printing that survives a reader who stops early, as in `script | head -1`."""

from __future__ import annotations

import os
import sys


def emit(text: str = "") -> None:
    """Print and flush. Once the reader has gone, output is dropped and the script keeps its exit code."""
    try:
        print(text, flush=True)
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
