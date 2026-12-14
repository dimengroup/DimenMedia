#!/usr/bin/env python3
"""Compatibility entry point for Codex and MCPB; business code lives in the package."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from local_image_gen.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
