"""Add the notes of a release at the top of CHANGELOG.md.

Usage: update_changelog.py TAG DATE NOTES_FILE
"""

from __future__ import annotations

from pathlib import Path
import sys

CHANGELOG = Path("CHANGELOG.md")
HEADER = "# Changelog\n"


def main(argv: list[str]) -> int:
    tag, date, notes_file = argv
    notes = Path(notes_file).read_text(encoding="utf-8").strip()
    # Release headings go one level down inside the changelog.
    notes = "\n".join("#" + line if line.startswith("##") else line for line in notes.splitlines())
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else HEADER
    if f"\n## {tag} " in text or f"\n## {tag}\n" in text:
        print(f"{tag} is already in {CHANGELOG}")
        return 0
    head, sep, rest = text.partition("\n## ")
    entry = f"## {tag} ({date})\n\n{notes}\n"
    text = f"{head.rstrip()}\n\n{entry}" + (f"\n## {rest}" if sep else "")
    CHANGELOG.write_text(text, encoding="utf-8")
    print(f"Added {tag} to {CHANGELOG}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
