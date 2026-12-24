#!/usr/bin/env python3
"""Raise the version in every file that carries it, and open its entry in CHANGELOG.md.

    python tools/bump.py 0.2.0 "What changed, in a sentence." ["Another line." ...]
    python tools/bump.py patch "Tables follow their sources."
"""
import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACES = {  # file -> pattern whose group 2 is the version
    "pyproject.toml": r'(?m)^(version = ")([\d.]+)(")',
    "src/dubai_rules_mcp/__init__.py": r'(__version__ = ")([\d.]+)(")',
    "server.json": r'("version": ")([\d.]+)(")',
    "CITATION.cff": r"(?m)^(version: )([\d.]+)()$",
}


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), "w", encoding="utf-8") as f:
        f.write(text)


def versions():
    """Every version number found, by file: they must all be the same."""
    return {rel: sorted({m.group(2) for m in re.finditer(pattern, read(rel))}) for rel, pattern in PLACES.items()}


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    now = versions()["pyproject.toml"][0]
    new = sys.argv[1]
    if new == "patch":
        a, b, c = now.split(".")
        new = "%s.%s.%d" % (a, b, int(c) + 1)
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):
        sys.exit("not a version: %r" % new)
    for rel, pattern in PLACES.items():
        write(rel, re.sub(pattern, lambda m: m.group(1) + new + m.group(3), read(rel)))
    today = datetime.date.today().isoformat()
    write("CITATION.cff", re.sub(r"(?m)^date-released: .*$", "date-released: " + today, read("CITATION.cff")))
    entry = "## %s\n\n%s\n" % (new, "\n".join("- " + line for line in sys.argv[2:]))
    write("CHANGELOG.md", read("CHANGELOG.md").replace("# Changes\n", "# Changes\n\n" + entry, 1))
    json.loads(read("server.json"))
    print("%s -> %s" % (now, new))


if __name__ == "__main__":
    main()
