"""Entry point.

Usage:
    python main.py --help
    python main.py init
    python main.py demo
"""

from __future__ import annotations

import sys

from library.presentation.cli import main

if __name__ == "__main__":
    # Force UTF-8 on the console so that box-drawing and accented characters
    # print correctly on legacy Windows code pages.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    sys.exit(main())
