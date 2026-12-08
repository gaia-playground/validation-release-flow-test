# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2.13.5", "ruamel-yaml>=0.19.1"]
# ///
"""Staging commits (check G): `staging` holds only promotion merges and signature commits.

Usage:
    uv run scripts/check_staging.py      # in a checkout of the staging head, with origin/dev fetched

Every commit on HEAD that is not on origin/dev must be
- the merge commit of a merged pull request `dev` -> `staging`, or
- a verified commit of the workflow bot that changes only `approval` and `state` of documents
  under regulation/documents/ (regulation/scripts/signatures.py).
Env: GH_TOKEN, GITHUB_REPOSITORY.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "regulation/scripts"))

from signatures import ROBOT, _yaml, content  # noqa: E402


def sh(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def api(path: str) -> object:
    return json.loads(sh("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"))


def promotion_merge(sha: str) -> bool:
    return any(
        pr["merge_commit_sha"] == sha and pr["base"]["ref"] == "staging" and pr["head"]["ref"] == "dev"
        for pr in api(f"commits/{sha}/pulls")
    )


def signature_problem(sha: str) -> str | None:
    commit = api(f"commits/{sha}")
    if (commit["author"] or {}).get("login") != ROBOT or not commit["commit"]["verification"]["verified"]:
        return f"not a verified commit of {ROBOT}"
    for path in sh("git", "diff", "--name-only", f"{sha}^", sha).split():
        if not path.startswith("regulation/documents/"):
            return f"changes {path}"
        before, after = (_yaml.load(sh("git", "show", f"{c}:{path}")) for c in (f"{sha}^", sha))
        if content(before) != content(after):
            return f"changes more than approval and state in {path}"
    return None


def main() -> int:
    findings = []
    for sha in sh("git", "rev-list", "origin/dev..HEAD").split():
        parents = sh("git", "rev-list", "--parents", "-n1", sha).split()[1:]
        subject = sh("git", "log", "-n1", "--format=%s", sha).strip()
        if len(parents) == 2:
            if not promotion_merge(sha):
                findings.append(f"{sha[:7]} {subject}: merge commit of no pull request dev -> staging")
        elif len(parents) == 1:
            problem = signature_problem(sha)
            if problem:
                findings.append(f"{sha[:7]} {subject}: {problem}")
        else:
            findings.append(f"{sha[:7]} {subject}: neither a promotion merge nor a signature commit")
    print("\n".join(findings) or "staging commits: only promotion merges and signature commits")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
