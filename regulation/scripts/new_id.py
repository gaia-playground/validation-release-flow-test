"""Generate row IDs (04.01 DC-28): REQ- or RSK- plus six characters from a-z2-9, unique across documents/.

Usage: uv run scripts/new_id.py [count] [--prefix REQ|RSK]
"""

from __future__ import annotations

import re
import secrets
import sys

from model import DOCS

ALPHABET = "abcdefghijklmnopqrstuvwxyz23456789"
PREFIXES = ("REQ", "RSK")
ID_RE = re.compile(r"(?:REQ|RSK)-[a-z2-9]{6}")


def existing_ids() -> set[str]:
    ids: set[str] = set()
    for path in DOCS.rglob("*.yaml"):
        ids.update(ID_RE.findall(path.read_text(encoding="utf-8")))
    return ids


def new_ids(count: int, taken: set[str] | None = None, prefix: str = "REQ") -> list[str]:
    if prefix not in PREFIXES:
        raise ValueError(f"prefix must be one of {PREFIXES}")
    taken = set(taken if taken is not None else existing_ids())
    out: list[str] = []
    while len(out) < count:
        candidate = f"{prefix}-" + "".join(secrets.choice(ALPHABET) for _ in range(6))
        if candidate in taken:
            continue
        taken.add(candidate)
        out.append(candidate)
    return out


def main() -> int:
    args = sys.argv[1:]
    prefix = "REQ"
    if "--prefix" in args:
        i = args.index("--prefix")
        prefix = args[i + 1]
        del args[i : i + 2]
    count = int(args[0]) if args else 1
    print("\n".join(new_ids(count, prefix=prefix)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
