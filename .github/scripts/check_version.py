"""Check that manifest.json carries a SemVer version above the last tag.

Usage: check_version.py [TAG...]  (tags are read from git when none is given)
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

MANIFEST = Path("custom_components/github_watch/manifest.json")
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?$")


def parse(version: str) -> tuple:
    match = SEMVER.match(version)
    if match is None:
        raise ValueError(version)
    major, minor, patch, pre = match.groups()
    # A pre-release sorts before the release of the same number.
    pre_key = (
        (1,)
        if pre is None
        else (0, *((0, int(part)) if part.isdigit() else (1, part) for part in pre.split(".")))
    )
    return (int(major), int(minor), int(patch), pre_key)


def main(argv: list[str]) -> int:
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    try:
        current = parse(version)
    except ValueError:
        print(f"::error file={MANIFEST}::version {version!r} is not SemVer (X.Y.Z)")
        return 1
    tags = (
        argv
        or subprocess.run(
            ["git", "tag", "--list", "v*"], capture_output=True, text=True, check=True
        ).stdout.split()
    )
    released = []
    for tag in tags:
        try:
            released.append((parse(tag.removeprefix("v")), tag))
        except ValueError:
            continue
    if not released:
        print(f"No release yet: version {version} is fine")
        return 0
    latest_key, latest = max(released)
    if current <= latest_key:
        print(
            f"::error file={MANIFEST}::version {version} must be above the last release "
            f"{latest}: bump it in manifest.json"
        )
        return 1
    print(f"Version {version} is above the last release {latest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
