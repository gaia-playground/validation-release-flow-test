"""Render controlled documents as PDF into _export/.

Usage: uv run scripts/render_pdf.py [path.yaml ...]
Without arguments, every controlled document is rendered.

The PDF is a copy. The master is the YAML file in Git. Each PDF carries ID,
source path, source commit and state in the footer. Documents that are not
Approved receive a watermark.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from model import ROOT, collect, load
from render import EXPORT, render_all

TEMPLATE = ROOT / "scripts" / "pdf_template.typ"
TABLE_FILTER = ROOT / "scripts" / "left_align_tables.lua"
ANCHOR_FILTER = ROOT / "scripts" / "html_anchors.lua"
PDF_EXPORT = ROOT / "_export"


def source_commit(path: Path) -> str:
    rel = path.relative_to(ROOT)
    sha = subprocess.run(
        ["git", "log", "-1", "--format=%h", "--", str(rel)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip() or "uncommitted"
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", str(rel)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return f"{sha}+uncommitted" if dirty else sha


def render(path: Path) -> Path:
    loaded = load(path)
    render_all([path])
    markdown = EXPORT / loaded.md_path
    out = PDF_EXPORT / loaded.path.with_suffix(".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "pandoc", str(markdown),
            "--from", "gfm",
            "--to", "pdf",
            "--pdf-engine", "typst",
            "--template", str(TEMPLATE),
            "--lua-filter", str(ANCHOR_FILTER),
            "--lua-filter", str(TABLE_FILTER),
            "-V", f"source_path={loaded.path}",
            "-V", f"doc_id={loaded.doc_id}",
            "-V", f"commit={source_commit(path)}",
            "-V", f"state={loaded.doc.state}",
            "-V", f"rendered_at={date.today().isoformat()}",
            "-o", str(out),
        ],
        cwd=ROOT, check=True,
    )
    return out


def main(argv: list[str]) -> None:
    for tool in ("pandoc", "typst"):
        if shutil.which(tool) is None:
            sys.exit(f"{tool} not found – install with: brew install {tool}")
    if argv:
        paths = [Path(a).resolve() for a in argv]
    else:
        paths = [ROOT / d.path for d in collect()]
    for path in paths:
        out = render(path)
        print(f"{path.relative_to(ROOT)} -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
