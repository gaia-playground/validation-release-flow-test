# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2.13.5", "ruamel-yaml>=0.19.1"]
# ///
"""Check docs/specs/ and docs/design_review_issues/ against their model, the tests and edc-regulation.

Usage:
    uv run scripts/check_specs.py                  # model + cross-check, exit 1 on any finding
    uv run scripts/check_specs.py --coverage       # additionally list the trace and its gaps
    uv run scripts/check_specs.py --strict         # a spec item without test is a finding too
    uv run scripts/check_specs.py --release v1.2.0 # release gate of edc-regulation 05.01 §5

The model is scripts/spec_model.py, the conventions .cursor/rules/functional-spec.mdc and
.cursor/rules/design-review-issues.mdc. Tests link a spec item with
``@pytest.mark.spec("FS-xxxxxx")``. The cross-check reads the YAML documents under regulation/
(or EDC_REGULATION_DIR); without them only the model and the test links are checked.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from spec_model import (
    DRI_ID,
    FS_ID,
    RELEASE_TAG,
    ROOT,
    RSK_ID,
    SCHEMAS,
    DesignReviewIssue,
    FraRerating,
    FunctionalSpec,
    Loaded,
    issue_paths,
    load,
    schema_text,
    spec_paths,
)

TEST_DIRS = [*ROOT.glob("edc-core/*/tests"), *ROOT.glob("edc-capture/*/tests")]

SPEC_MARK_RE = re.compile(r"mark\.spec\((?P<args>.*?)\)", re.DOTALL)


@dataclass
class Item:
    fs_id: str
    title: str
    line: int
    related: list[str]  # REQ ids


@dataclass
class Spec:
    path: Path
    items: list[Item] = field(default_factory=list)


class Findings(list[str]):
    def add(self, path: Path, line: int | None, message: str) -> None:
        where = path.relative_to(ROOT).as_posix() + (f":{line}" if line else "")
        self.append(f"{where}: {message}")


def report_errors(loaded: Loaded, findings: Findings) -> None:
    for line, message in loaded.errors:
        findings.add(loaded.path, line, message)


def parse_spec(path: Path, findings: Findings) -> Spec:
    loaded = load(path, FunctionalSpec)
    report_errors(loaded, findings)
    spec = Spec(path)
    if loaded.doc is not None:
        for fs_id, item in loaded.doc.items.items():
            spec.items.append(
                Item(fs_id, item.title, loaded.line("items", fs_id), item.related_requirements)
            )
    return spec


def parse_issue(path: Path, findings: Findings) -> Loaded[DesignReviewIssue]:
    loaded = load(path, DesignReviewIssue)
    if not re.fullmatch(DRI_ID, path.stem):
        findings.add(path, None, "file name must be the issue ID 'DRI-xxxxxx.yaml'")
    report_errors(loaded, findings)
    check_evidence(loaded, findings)
    return loaded


CODE_REF_RE = re.compile(r"`(?P<path>[\w./-]+\.\w+):(?P<start>\d+)(?:-(?P<end>\d+))?`")


def issue_texts(issue: DesignReviewIssue) -> Iterator[tuple[tuple, str]]:
    """(location, text) of every prose field of an issue."""
    yield ("summary",), issue.summary
    yield ("hypothesis",), issue.hypothesis
    for req_id, elements in issue.analysis.items():
        for i, element in enumerate(elements):
            yield ("analysis", req_id, i, "reading"), element.reading
            yield ("analysis", req_id, i, "finding"), element.finding
    yield ("result",), issue.result
    yield ("counter_check",), issue.counter_check
    yield ("decision", "question"), issue.decision.question
    for i, option in enumerate(issue.decision.options):
        yield ("decision", "options", i, "change"), option.change
        yield ("decision", "options", i, "consequence"), option.consequence


def check_evidence(loaded: Loaded[DesignReviewIssue], findings: Findings) -> None:
    issue, path, dri = loaded.doc, loaded.path, loaded.path.stem
    if issue is None:
        return
    for loc, text in issue_texts(issue):
        line = loaded.line(*loc)
        if loc[-1] == "finding" and not (CODE_REF_RE.search(text) or re.search(FS_ID, text)):
            findings.add(path, line, f"{dri}: finding without evidence (`path:line` or FS id)")
        for fs_id in sorted(set(re.findall(FS_ID, text)) - set(issue.related_spec_items)):
            findings.add(path, line, f"{dri}: {fs_id} is named but not in related_spec_items")
        for ref in CODE_REF_RE.finditer(text):
            target = ROOT / ref["path"]
            if not target.is_file():
                findings.add(path, line, f"{dri}: {ref['path']} does not exist")
                continue
            lines = target.read_text(encoding="utf-8").count("\n") + 1
            if int(ref["end"] or ref["start"]) > lines:
                findings.add(path, line, f"{dri}: {ref[0]} is past the end of the file")


def load_test_links(findings: Findings) -> dict[str, set[str]]:
    """FS id -> test files that carry ``mark.spec`` with that id."""
    links: dict[str, set[str]] = {}
    for test_dir in TEST_DIRS:
        for path in sorted(test_dir.rglob("test_*.py")):
            text = path.read_text(encoding="utf-8")
            for mark in SPEC_MARK_RE.finditer(text):
                ids = re.findall(r"[\"']([^\"']+)[\"']", mark["args"])
                if not ids:
                    line = text.count("\n", 0, mark.start()) + 1
                    findings.add(path, line, "mark.spec without FS id")
                for fs_id in ids:
                    if not re.fullmatch(FS_ID, fs_id):
                        line = text.count("\n", 0, mark.start()) + 1
                        findings.add(
                            path,
                            line,
                            f"mark.spec argument {fs_id!r} is not 'FS-xxxxxx'",
                        )
                        continue
                    links.setdefault(fs_id, set()).add(
                        path.relative_to(ROOT).as_posix()
                    )
    return links


# ---------------------------------------------------------------- edc-regulation


@dataclass
class Regulation:
    req_type: dict[str, str] = field(default_factory=dict)  # system | configuration | procedure
    req_risks: dict[str, set[str]] = field(default_factory=dict)  # RSK ids whose controls name it
    req_doc: dict[str, str] = field(default_factory=dict)  # file name
    doc_owner: dict[str, str] = field(default_factory=dict)  # file name -> owner
    risk_scale: dict[str, str] = field(default_factory=dict)  # RSK id -> fra | qp
    types_of_use: set[str] = field(default_factory=set)  # condition wording of 01.01 §2

    def risks_of(self, req_ids: list[str]) -> set[str]:
        return set().union(*(self.req_risks.get(r, set()) for r in req_ids))


# * container key of a risk row in 03 -> scale of 03.00
RISK_CONTAINERS = {"risks": "fra", "dpia_risks": "qp", "isra_risks": "qp"}


def _risk_rows(node: Any, container: str | None = None) -> Iterator[tuple[str, dict, str]]:
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str) and re.fullmatch(RSK_ID, key) and isinstance(value, dict):
                yield key, value, RISK_CONTAINERS.get(container or "", "?")
            else:
                yield from _risk_rows(value, key if isinstance(key, str) else container)
    elif isinstance(node, list):
        for value in node:
            yield from _risk_rows(value, container)


def _types_of_use(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "types_of_use" and isinstance(value, list):
                yield from (row["condition"] for row in value if "condition" in row)
            else:
                yield from _types_of_use(value)
    elif isinstance(node, list):
        for value in node:
            yield from _types_of_use(value)


def load_regulation() -> Regulation | None:
    base = (
        Path(os.environ.get("EDC_REGULATION_DIR", ROOT / "regulation"))
        / "documents"
    )
    if not base.is_dir():
        return None
    yaml = YAML(typ="safe", pure=True)

    def read(path: Path) -> Any:
        return yaml.load(path.read_text(encoding="utf-8")) or {}

    reg = Regulation()
    for doc in sorted((base / "02_requirements").glob("02.*.yaml")):
        data = read(doc)
        reg.doc_owner[doc.name] = data.get("owner", "?")
        for req_id, row in (data.get("requirements") or {}).items():
            reg.req_type[req_id] = row.get("type", "?")
            reg.req_doc[req_id] = doc.name
    for doc in sorted((base / "03_quality_risk_management").glob("03.*.yaml")):
        for rsk_id, row, scale in _risk_rows(read(doc)):
            reg.risk_scale[rsk_id] = scale
            for req_id in row.get("controls") or []:
                reg.req_risks.setdefault(req_id, set()).add(rsk_id)
    for doc in sorted((base / "01_concept").glob("01.01_*.yaml")):
        reg.types_of_use |= set(_types_of_use(read(doc)))
    return reg


def check_requirement(
    path: Path, line: int, who: str, req_id: str, reg: Regulation, findings: Findings
) -> None:
    if req_id not in reg.req_type:
        findings.add(path, line, f"{who}: {req_id} does not exist in edc-regulation 02")
    elif reg.req_type[req_id] == "procedure":
        findings.add(
            path, line, f"{who}: {req_id} is a procedure requirement; a document fulfils it"
        )


def cross_check_specs(specs: list[Spec], reg: Regulation, findings: Findings) -> None:
    for spec in specs:
        for item in spec.items:
            for req_id in item.related:
                check_requirement(spec.path, item.line, item.fs_id, req_id, reg, findings)


# ---------------------------------------------------------------- design review issues


def check_issues(
    issues: list[Loaded[DesignReviewIssue]],
    items: dict[str, Item],
    reg: Regulation | None,
    release: str | None,
    findings: Findings,
) -> None:
    for loaded in issues:
        issue, path, dri = loaded.doc, loaded.path, loaded.path.stem
        if issue is None:
            continue
        for fs_id in issue.related_spec_items:
            item = items.get(fs_id)
            line = loaded.line("related_spec_items")
            if item is None:
                findings.add(path, line, f"{dri}: {fs_id} is defined in no spec")
            elif not set(item.related) & set(issue.related_requirements):
                findings.add(
                    path,
                    line,
                    f"{dri}: {fs_id} relates to none of the issue's requirements",
                )
        if reg is None:
            continue
        for req_id in issue.related_requirements:
            check_requirement(
                path, loaded.line("related_requirements"), dri, req_id, reg, findings
            )
        derived = reg.risks_of(issue.related_requirements)
        ia = issue.impact_assessment
        if ia is not None:
            for use in ia.types_of_use:
                if use not in reg.types_of_use:
                    findings.add(
                        path,
                        loaded.line("impact_assessment", "types_of_use"),
                        f"{dri}: {use!r} is no condition of edc-regulation 01.01 §2",
                    )
            for rsk, rerating in ia.risks.items():
                line = loaded.line("impact_assessment", "risks", rsk)
                if rsk not in derived:
                    findings.add(
                        path,
                        line,
                        f"{dri}: {rsk} names none of the issue's requirements as control",
                    )
                    continue
                scale = "fra" if isinstance(rerating, FraRerating) else "qp"
                if reg.risk_scale.get(rsk) != scale:
                    findings.add(
                        path, line, f"{dri}: {rsk} is rated with the other scale of 03.00"
                    )
        if release is None:
            continue
        if ia is None or ia.release != release:
            findings.add(path, None, f"{dri}: no impact assessment for {release}")
            continue
        for rsk in sorted(derived - set(ia.risks)):
            findings.add(
                path,
                loaded.line("impact_assessment", "risks"),
                f"{dri}: {rsk} names a requirement of the issue as control and is not re-rated",
            )
        for rsk, rerating in ia.risks.items():
            if rerating.residual in {"High", "not acceptable"}:
                findings.add(
                    path,
                    loaded.line("impact_assessment", "risks", rsk),
                    f"{dri}: {rsk} residual {rerating.residual} is not acceptable (03.00)",
                )


def list_issues(
    issues: list[Loaded[DesignReviewIssue]],
    links: dict[str, set[str]],
    reg: Regulation | None,
) -> None:
    for loaded in issues:
        issue = loaded.doc
        if issue is None:
            continue
        print(f"{loaded.path.stem} {issue.title} [{issue.kind}]")
        print(f"  {' '.join(issue.summary.split())}")
        for req_id, elements in issue.analysis.items():
            unmet = sum(not e.met for e in elements)
            print(f"  {req_id}: {unmet} of {len(elements)} part(s) not met")
        if reg is not None:
            owners = sorted(
                {reg.doc_owner.get(reg.req_doc.get(r, ""), "?") for r in issue.related_requirements}
            )
            risks = sorted(reg.risks_of(issue.related_requirements))
            print(f"  decided by: {'; '.join(owners)}")
            print(f"  risks: {', '.join(risks) or '–'}")
        for fs_id in issue.related_spec_items:
            tests = ", ".join(sorted(links.get(fs_id, set()))) or "NO TEST"
            print(f"  {fs_id}: {tests}")
        ia = issue.impact_assessment
        print(f"  impact assessment: {ia.release if ia else '–'}")


# ---------------------------------------------------------------- coverage and test links


def coverage(specs: list[Spec], reg: Regulation) -> None:
    covered: set[str] = set()
    for spec in specs:
        for item in spec.items:
            covered |= set(item.related)
            if not item.related:
                print(f"spec item without requirement: {item.fs_id} {item.title}")
    by_doc: dict[str, list[str]] = {}
    for req_id, type_ in reg.req_type.items():
        if type_ in {"system", "configuration"} and req_id not in covered:
            by_doc.setdefault(reg.req_doc[req_id], []).append(req_id)
    for doc, ids in sorted(by_doc.items()):
        print(f"no spec item ({doc}, {len(ids)}): {', '.join(sorted(ids))}")


def check_test_links(
    specs: list[Spec], links: dict[str, set[str]], strict: bool, findings: Findings
) -> None:
    known = {item.fs_id for spec in specs for item in spec.items}
    for fs_id, files in sorted(links.items()):
        if fs_id not in known:
            for file in sorted(files):
                findings.add(
                    ROOT / file, None, f"mark.spec names {fs_id}, which no spec defines"
                )
    if strict:
        for spec in specs:
            for item in spec.items:
                if item.fs_id not in links:
                    findings.add(
                        spec.path,
                        item.line,
                        f"{item.fs_id}: no test carries mark.spec for it",
                    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--coverage", action="store_true", help="list the trace and its gaps"
    )
    parser.add_argument(
        "--strict", action="store_true", help="a spec item without test is a finding"
    )
    parser.add_argument(
        "--release",
        metavar="TAG",
        help="every open design review issue needs an acceptable impact assessment for TAG",
    )
    args = parser.parse_args()

    findings = Findings()
    if args.release is not None and not re.fullmatch(RELEASE_TAG, args.release):
        parser.error(f"--release {args.release!r} is not 'vX.Y.Z'")
    for path, model in SCHEMAS.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != schema_text(model):
            findings.add(path, None, "out of date: run `just spec-schema`")

    specs = [parse_spec(p, findings) for p in spec_paths()]
    items: dict[str, Item] = {}
    seen: dict[str, Path] = {}
    for spec in specs:
        for item in spec.items:
            if item.fs_id in seen:
                findings.add(
                    spec.path,
                    item.line,
                    f"duplicate {item.fs_id} (also in {seen[item.fs_id].name})",
                )
            seen[item.fs_id] = spec.path
            items[item.fs_id] = item
    issues = [parse_issue(p, findings) for p in issue_paths()]

    links = load_test_links(findings)
    check_test_links(specs, links, args.strict, findings)

    reg = load_regulation()
    if reg is None:
        print("edc-regulation not found: REQ/RSK cross-check skipped", file=sys.stderr)
        if args.release is not None:
            findings.add(ROOT, None, "--release needs edc-regulation to derive the risk rows")
    else:
        cross_check_specs(specs, reg, findings)
    check_issues(issues, items, reg, args.release, findings)

    count = sum(len(s.items) for s in specs)
    if findings:
        print(f"{len(findings)} finding(s):")
        for f in findings:
            print(f"  {f}")
    else:
        print(
            f"{len(specs)} spec(s), {count} spec item(s), {len(issues)} open design review "
            "issue(s) checked. No findings."
        )

    if args.coverage:
        for spec in specs:
            for item in spec.items:
                tests = ", ".join(sorted(links.get(item.fs_id, set()))) or "NO TEST"
                print(f"{item.fs_id} {item.title}: {tests}")
        if reg is not None:
            coverage(specs, reg)
        list_issues(issues, links, reg)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
