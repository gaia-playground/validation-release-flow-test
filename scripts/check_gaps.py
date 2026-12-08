# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2.13.5", "ruamel-yaml>=0.19.1"]
# ///
"""Coverage ratchet (check C): the gaps of the trace equal docs/specs/known_gaps.txt.

Usage:
    uv run scripts/check_gaps.py           # exit 1 on a new gap or on a closed gap still listed
    uv run scripts/check_gaps.py --write   # write the current gaps to the list

A gap is a spec item without requirement, a spec item without test, or a `system` or
`configuration` requirement without spec item that no open design review issue names.
A pull request may close gaps; a new gap is either closed in the same pull request or recorded
in the list, where the reviewer sees it.
"""

from __future__ import annotations

import argparse
import sys

from check_specs import Findings, load_regulation, load_test_links, parse_issue, parse_spec
from spec_model import ROOT, issue_paths, spec_paths

KNOWN = ROOT / "docs/specs/known_gaps.txt"
HEADER = "# Known gaps of the trace (check C), written by `uv run scripts/check_gaps.py --write`.\n"


def current_gaps() -> set[str]:
    ignored = Findings()  # check_specs.py reports these
    specs = [parse_spec(p, ignored) for p in spec_paths()]
    links = load_test_links(ignored)
    issues = [parse_issue(p, ignored) for p in issue_paths()]
    gaps: set[str] = set()
    covered: set[str] = set()
    for spec in specs:
        for item in spec.items:
            covered |= set(item.related)
            if not item.related:
                gaps.add(f"{item.fs_id}: no requirement")
            if item.fs_id not in links:
                gaps.add(f"{item.fs_id}: no test")
    reg = load_regulation()
    if reg is not None:
        recorded = {r for i in issues if i.doc is not None for r in i.doc.related_requirements}
        for req_id, type_ in reg.req_type.items():
            if type_ in {"system", "configuration"} and req_id not in covered | recorded:
                gaps.add(f"{req_id}: no spec item")
    return gaps


def known_gaps() -> set[str]:
    if not KNOWN.is_file():
        return set()
    lines = (line.strip() for line in KNOWN.read_text(encoding="utf-8").splitlines())
    return {line for line in lines if line and not line.startswith("#")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="write the current gaps to the list")
    args = parser.parse_args()
    gaps = current_gaps()
    if args.write:
        KNOWN.write_text(HEADER + "".join(f"{g}\n" for g in sorted(gaps)), encoding="utf-8")
        print(f"{len(gaps)} gap(s) written to {KNOWN.relative_to(ROOT)}")
        return 0
    known = known_gaps()
    findings = [f"new gap {g}: close it, or record it with --write" for g in sorted(gaps - known)]
    findings += [f"closed gap {g} is still listed: run --write" for g in sorted(known - gaps)]
    print("\n".join(findings) or f"{len(gaps)} known gap(s), no new gap")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
