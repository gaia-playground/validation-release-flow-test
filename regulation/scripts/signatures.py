"""Signatures from approving pull request reviews (04.01 DC-10) and the branch checks of check.yml.

  sign      adds REVIEWER's approval of APPROVED_COMMIT to every document the pull request changes and
            commits it through the GitHub API as the workflow bot (GitHub signs it: "Verified").
            The name is taken from the reviewer's GitHub profile at that moment; without a name, nothing is signed.
  check     on every base: the version of each changed document is the next one after `prod` (04.01 DC-03).
            Base `dev` or `staging`: each changed document is Draft with an empty approval block.
            Any other base: every approval entry matches an approving review on GitHub and every requested
            reviewer has signed. Exit 1 on any finding.
  selftest  asserts the version rule.

The signers are the reviewers ever requested on the pull request; removing a request does not remove the signer.
Run from a checkout of the pull request head; this script comes from the base branch.
Env: GH_TOKEN, GITHUB_REPOSITORY, PR, BASE (sha), BASE_REF (branch); for sign also BRANCH, REVIEWER, APPROVED_COMMIT, APPROVED_AT.
"""

from __future__ import annotations

import base64
import datetime
import functools
import io
import json
import os
import subprocess
import sys
from typing import Any

from model import plain
from refs import OPEN_RE, REF_RE, code_free
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

ROBOT = "github-actions[bot]"
PROD = "origin/prod"
UNSIGNED_BASES = ("dev", "staging")

_yaml = YAML()
_yaml.preserve_quotes = True
_yaml.width = 4096
_yaml.indent(mapping=2, sequence=4, offset=2)


def sh(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True, input=stdin).stdout


def ok(*args: str) -> bool:
    return subprocess.run(args, capture_output=True).returncode == 0


# ponytail: one page of 100 reviews or timeline events per pull request; paginate if one ever exceeds it.
def api(path: str, *fields: str) -> Any:
    return json.loads(sh("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}", *fields))


def changed_docs(commit: str) -> list[str]:
    return sh("git", "diff", "--name-only", "--diff-filter=d", f"{os.environ['BASE']}...{commit}", "--", "documents/").split()


def at(commit: str, path: str) -> Any:
    return _yaml.load(sh("git", "show", f"{commit}:{path}"))


def content(doc: Any) -> Any:
    """The document without the fields a signature may change."""
    return {k: v for k, v in plain(doc).items() if k not in ("approval", "state")}


def has_open(commit: str, path: str) -> bool:
    """The document has an `[[OPEN: D-nn]]` marker; it stays Draft (DC-10)."""
    text = code_free(sh("git", "show", f"{commit}:{path}"))
    return any(OPEN_RE.match(m.group(1).strip()) for m in REF_RE.finditer(text))


@functools.cache
def only_robot_after(sha: str) -> bool:
    """Every commit after `sha` up to HEAD is a verified commit of the workflow bot."""
    for c in sh("git", "rev-list", f"{sha}..HEAD").split():
        commit = api(f"commits/{c}")
        if (commit["author"] or {}).get("login") != ROBOT or not commit["commit"]["verification"]["verified"]:
            return False
    return True


def latest(sha: str) -> bool:
    """`sha` is in the history of HEAD and only signature commits follow it."""
    return ok("git", "merge-base", "--is-ancestor", sha, "HEAD") and only_robot_after(sha)


class PullRequest:
    def __init__(self) -> None:
        pr = os.environ["PR"]
        self.reviews = [r for r in api(f"pulls/{pr}/reviews?per_page=100") if r["state"] == "APPROVED"]
        self.head = sh("git", "rev-parse", "HEAD").strip()
        # ponytail: user review requests only; team requests are not expanded.
        self.requested = {
            e["requested_reviewer"]["login"]
            for e in api(f"issues/{pr}/timeline?per_page=100")
            if e["event"] == "review_requested" and e.get("requested_reviewer")
        }

    def problem(self, entry: dict, path: str) -> str | None:
        """Why an approval entry is not valid on the head, or None."""
        if not any(
            r["user"]["login"] == entry["account"]
            and r["commit_id"] == entry["commit"]
            and datetime.datetime.fromisoformat(r["submitted_at"]) == entry["date"]
            for r in self.reviews
        ):
            return "no matching approval on GitHub"
        if content(at(entry["commit"], path)) != content(at(self.head, path)):
            return "content changed after the approval"
        if not latest(entry["commit"]):
            return f"a commit after the approval is not by {ROBOT}"
        return None

    def missing(self, entries: list[dict]) -> list[str]:
        """Requested reviewers without a valid entry."""
        return sorted(self.requested - {e["account"] for e in entries})

    def approved(self, entries: list[dict]) -> bool:
        return bool(self.requested) and not self.missing(entries)


def version(doc: Any) -> int:
    return max((e.get("version") or 0 for e in doc.get("version_history") or []), default=0)


def next_version(prod: Any) -> int:
    """The version a changed document carries: one after an approved `prod` version, else the unapproved number or 1."""
    if prod is None:
        return 1
    return version(prod) + 1 if prod.get("state") == "Approved" else max(version(prod), 1)


def sign() -> None:
    env = os.environ
    reviewer, approved = env["REVIEWER"], env["APPROVED_COMMIT"]
    paths = changed_docs(approved)
    if not paths:
        print("the pull request changes no document; nothing to sign")
        return
    name = json.loads(sh("gh", "api", f"users/{reviewer}"))["name"]
    if not name:
        api(f"issues/{env['PR']}/comments", "-f", f"body=@{reviewer} your approval was not signed: your GitHub profile has no name. "
            "Set your full name under https://github.com/settings/profile, then approve again.")
        sys.exit(f"{reviewer} has no name in the GitHub profile; no signature written")
    pr = PullRequest()
    if not latest(approved):
        sys.exit(f"{name} approved {approved[:7]}, which is not the latest content; approve again")
    entry = CommentedMap(name=name, account=reviewer, date=datetime.datetime.fromisoformat(env["APPROVED_AT"]), commit=approved)
    additions = []
    for path in paths:
        doc = at(pr.head, path)
        # * DC-09: a source document is approved through the IMS process of its form, never here.
        if doc.get("state") == "Source":
            continue
        # * Only valid entries of other signers survive; the signer's own earlier entry is replaced.
        keep = [e for e in doc["approval"] if e["account"] != reviewer and pr.problem(e, path) is None]
        doc["approval"] = CommentedSeq([*keep, entry])
        doc["state"] = "Approved" if pr.approved(doc["approval"]) and not has_open(pr.head, path) else "Draft"
        out = io.StringIO()
        _yaml.dump(doc, out)
        additions.append({"path": path, "contents": base64.b64encode(out.getvalue().encode()).decode()})
    if not additions:
        print("the pull request changes only source documents; nothing to sign")
        return
    query = "mutation($input: CreateCommitOnBranchInput!) { createCommitOnBranch(input: $input) { commit { oid } } }"
    variables = {
        "input": {
            "branch": {"repositoryNameWithOwner": env["GITHUB_REPOSITORY"], "branchName": env["BRANCH"]},
            "message": {"headline": f"Signature {name}", "body": f"Approval of {approved} by {reviewer} on {env['APPROVED_AT']}"},
            "expectedHeadOid": pr.head,
            "fileChanges": {"additions": additions},
        }
    }
    result = json.loads(sh("gh", "api", "graphql", "--input", "-", stdin=json.dumps({"query": query, "variables": variables})))
    print(f"signed {len(additions)} document(s) as {name}: {result['data']['createCommitOnBranch']['commit']['oid']}")


def version_findings(head: str, paths: list[str]) -> list[str]:
    if not ok("git", "rev-parse", "--verify", "-q", PROD):
        return []
    findings = []
    for path in paths:
        doc = at(head, path)
        if doc.get("state") == "Source" or "version_history" not in doc:
            continue
        prod = at(PROD, path) if ok("git", "cat-file", "-e", f"{PROD}:{path}") else None
        if prod is not None and content(prod) == content(doc):
            continue
        want = next_version(prod)
        if version(doc) != want:
            findings.append(f"{path}: version {version(doc) or 'empty'} in version_history, expected {want} (04.01 DC-03)")
    return findings


def draft_findings(head: str, paths: list[str]) -> list[str]:
    findings = []
    for path in paths:
        doc = at(head, path)
        if doc.get("state") != "Source" and (doc["state"] != "Draft" or doc["approval"]):
            findings.append(f"{path}: must be Draft with an empty approval block on {os.environ['BASE_REF']}; signatures are given on the pull request into prod")
    return findings


def signature_findings(paths: list[str]) -> list[str]:
    pr = PullRequest()
    findings = []
    for path in paths:
        doc = at(pr.head, path)
        if doc.get("state") == "Source":
            continue
        valid = []
        for e in doc["approval"]:
            problem = pr.problem(e, path)
            if problem:
                findings.append(f"{path}: {e['name']} ({e['account']}): {problem}")
            else:
                valid.append(e)
        if pr.requested and pr.missing(valid):
            findings.append(f"{path}: waiting for the approval of {', '.join(pr.missing(valid))}")
        if doc["state"] == "Approved" and not pr.approved(valid):
            findings.append(f"{path}: Approved without the approval of every requested reviewer")
    return findings


def check() -> None:
    head = sh("git", "rev-parse", "HEAD").strip()
    paths = changed_docs(head)
    findings = version_findings(head, paths)
    if os.environ.get("BASE_REF") in UNSIGNED_BASES:
        findings += draft_findings(head, paths)
    else:
        findings += signature_findings(paths)
    print("\n".join(findings) or "signatures and versions: ok")
    sys.exit(1 if findings else 0)


def selftest() -> None:
    def doc(state: str, *versions: int | None) -> dict:
        return {"state": state, "version_history": [{"version": v} for v in versions]}

    assert next_version(None) == 1
    assert next_version(doc("Draft", None)) == 1
    assert next_version(doc("Draft", 1)) == 1
    assert next_version(doc("Approved", 1)) == 2
    assert next_version(doc("Approved", 1, 2)) == 3
    assert next_version(doc("Draft", 1, 2)) == 2
    print("selftest: ok")


if __name__ == "__main__":
    {"sign": sign, "check": check, "selftest": selftest}[sys.argv[1]]()
