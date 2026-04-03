#!/usr/bin/env python3
"""Write the CHANGELOG.md section for a given Git tag to stdout (for GitHub Release body)."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> None:
    raw = sys.argv[1] if len(sys.argv) > 1 else ""
    tag = raw.removeprefix("refs/tags/")
    if not tag.startswith("v"):
        tag = f"v{tag}" if tag and tag[0].isdigit() else tag
    ver = tag.removeprefix("v")
    path = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    if not path.is_file():
        print(f"## {tag}\n\nSee the repository for changes.")
        return
    text = path.read_text(encoding="utf-8")
    pattern = rf"## \[{re.escape(ver)}\][^\n]*\n(.*?)(?=\n## \[|\Z)"
    m = re.search(pattern, text, re.DOTALL)
    if not m:
        print(f"## {tag}\n\nNo `## [{ver}]` section in CHANGELOG.md; see the file in the repo for history.")
        return
    print(m.group(1).strip())


if __name__ == "__main__":
    main()
