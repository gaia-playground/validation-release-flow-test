"""Publish one regulation release per push to prod, with the PDF of every changed Approved document.

Usage: uv run scripts/archive.py <before> <after> [<tag>]
Tag <tag> if given (the release tag vX.Y.Z), else `regulation-YYYY-MM-DD` (UTC), `.2`, `.3` ... for a
further release on the same day. Asset name
`<id>[_<instance>]-v<version>.pdf`, `<id>.pdf` for a folder definition (no version_history, DC-07).
Needs pandoc, typst and gh (GH_TOKEN with contents: write) and the tags in the checkout.
"""

from __future__ import annotations

import datetime
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from model import ROOT, load
from render_pdf import render


def sh(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def tag_for(day: str) -> str:
    existing = set(sh("git", "tag", "-l", f"regulation-{day}*").split())
    tag, n = f"regulation-{day}", 1
    while tag in existing:
        n += 1
        tag = f"regulation-{day}.{n}"
    return tag


def main(before: str, after: str, tag: str | None = None) -> None:
    if set(before) == {"0"}:
        print("branch created; no release")
        return
    notes, assets = [], []
    with tempfile.TemporaryDirectory() as tmp:
        # * --relative: ROOT is regulation/ inside the code repository; paths stay relative to it.
        for rel in sh("git", "diff", "--relative", "--name-only", f"{before}..{after}", "--", "documents/").split():
            path = ROOT / rel
            if not path.exists():
                notes.append(f"- `{rel}`: removed")
                continue
            loaded = load(path)
            doc = loaded.doc
            if doc is None:
                continue
            versions = [e.version for e in doc.version_history or [] if e.version is not None]
            name = f"{loaded.doc_id}{'_' + loaded.instance if loaded.instance else ''}"
            notes.append(f"- `{rel}`: {doc.state}" + (f", version {max(versions)}" if versions else ""))
            if doc.state != "Approved":
                continue
            asset = Path(tmp) / (f"{name}-v{max(versions)}.pdf" if versions else f"{name}.pdf")
            shutil.copy(render(path), asset)
            assets.append(str(asset))
            notes += [f"  - {s.name} ({s.account}), {s.date.isoformat(timespec='minutes')}, approved commit `{s.commit}`" for s in doc.approval]
        tag = tag or tag_for(datetime.datetime.now(datetime.UTC).date().isoformat())
        sh("gh", "release", "create", tag, *assets, "--target", after, "--title", tag,
           "--notes", "Changed documents:\n\n" + ("\n".join(notes) or "none"))
    print(f"{tag}: released {len(assets)} PDF(s)")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:4])
