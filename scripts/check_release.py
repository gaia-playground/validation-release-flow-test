# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Release gate (check E), the part check_specs.py --release does not cover.

Usage:
    uv run scripts/check_release.py

- `VERSION` is `vX.Y.Z` and greater than every release tag;
- the validation report `05.02_validation_report_<VERSION>.yaml` exists;
- it names every open design review issue;
- every FS, DRI, REQ and RSK ID it names exists now or existed at the last release tag.

The impact assessments themselves are checked by `check_specs.py --release <VERSION>`.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE_TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-([a-z0-9.]+))?")
ID_RE = re.compile(r"\b(FS|DRI|REQ|RSK)-[a-z2-9]{6}\b")
ISSUES = ROOT / "docs/design_review_issues"
REPORTS = "regulation/documents/05_validation/05.02_validation_report_"
SOURCES = ["docs/specs", "docs/design_review_issues", "regulation/documents", f":!{REPORTS}*"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def order(tag: str) -> tuple:
    """Semantic version order; a pre-release sorts before its release."""
    major, minor, patch, pre = RELEASE_TAG.fullmatch(tag).groups()
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in (pre or "").split(".") if p]
    return int(major), int(minor), int(patch), pre is None, parts


def ids_at(tag: str | None) -> set[str]:
    """IDs named in specs, design review issues and documents, validation reports excluded."""
    if tag is None:
        paths = [p for s in SOURCES[:-1] for p in (ROOT / s).rglob("*.yaml") if REPORTS not in p.as_posix()]
        text = "".join(p.read_text(encoding="utf-8") for p in paths)
        return named_ids(text) | {p.stem for p in ISSUES.glob("DRI-*.yaml")}
    names = git("ls-tree", "-r", "--name-only", tag, "--", "docs/design_review_issues").split()
    found = subprocess.run(
        ["git", "grep", "-ohE", ID_RE.pattern.replace(r"\b", ""), tag, "--", *SOURCES],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout
    return set(found.split()) | {Path(n).stem for n in names if Path(n).name.startswith("DRI-")}


def named_ids(text: str) -> set[str]:
    return {m.group(0) for m in ID_RE.finditer(text)}


def main() -> int:
    findings: list[str] = []
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not RELEASE_TAG.fullmatch(version):
        print(f"VERSION: {version!r} is not vX.Y.Z")
        return 1
    tags = sorted((t for t in git("tag", "--list", "v*").split() if RELEASE_TAG.fullmatch(t)), key=order)
    last = tags[-1] if tags else None
    if last is not None and order(version) <= order(last):
        findings.append(f"VERSION: {version} is not greater than the last release {last}; set the next version")

    report = ROOT / f"{REPORTS}{version}.yaml"
    if not report.is_file():
        findings.append(f"{report.relative_to(ROOT)}: missing; draft the validation report for {version}")
    else:
        text = report.read_text(encoding="utf-8")
        named = named_ids(text)
        for dri in sorted(p.stem for p in ISSUES.glob("DRI-*.yaml")):
            if dri not in named:
                findings.append(f"{report.name}: open design review issue {dri} is not in the report")
        known = ids_at(None) | (ids_at(last) if last else set())
        for unknown in sorted(named - known):
            findings.append(f"{report.name}: {unknown} exists neither now nor at {last or 'any release'}")

    print("\n".join(findings) or f"release gate for {version}: ok (last release {last or 'none'})")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
