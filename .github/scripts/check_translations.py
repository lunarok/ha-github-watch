"""Check that every translation file has exactly the keys of strings.json."""

from __future__ import annotations

import json
from pathlib import Path
import sys

INTEGRATION = Path("custom_components/github_watch")
LANGUAGES = ("en", "fr")


def keys(data: dict, prefix: str = "") -> set[str]:
    found: set[str] = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        found |= keys(value, path) if isinstance(value, dict) else {path}
    return found


def main() -> int:
    reference = keys(json.loads((INTEGRATION / "strings.json").read_text(encoding="utf-8")))
    failed = False
    for lang in LANGUAGES:
        path = INTEGRATION / "translations" / f"{lang}.json"
        found = keys(json.loads(path.read_text(encoding="utf-8")))
        for key in sorted(reference - found):
            print(f"::error file={path}::missing key {key}")
            failed = True
        for key in sorted(found - reference):
            print(f"::error file={path}::unknown key {key} (not in strings.json)")
            failed = True
    if not failed:
        print(f"Translations {', '.join(LANGUAGES)}: {len(reference)} keys, same as strings.json")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
