# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2.13.5", "ruamel-yaml>=0.19.1"]
# ///
"""Data model of the functional specification (docs/specs/) and the design review issues
(docs/design_review_issues/), one YAML file each per capability and per issue.

Usage: uv run scripts/spec_model.py   writes the JSON Schemas for the editor (SCHEMAS)

Conventions: .cursor/rules/functional-spec.mdc, .cursor/rules/design-review-issues.mdc.
Checked by scripts/check_specs.py.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_validator,
)
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parent.parent
SPECS_DIR = ROOT / "docs" / "specs"
ISSUES_DIR = ROOT / "docs" / "design_review_issues"

FS_ID = r"FS-[a-z2-9]{6}"
DRI_ID = r"DRI-[a-z2-9]{6}"
REQ_ID = r"REQ-[a-z2-9]{6}"
RSK_ID = r"RSK-[a-z2-9]{6}"
RELEASE_TAG = r"v\d+\.\d+\.\d+(?:-[a-z0-9.]+)?"

# * Markdown: InlineText is one line (title, scenario step), BlockText may hold paragraphs
InlineText = Annotated[str, StringConstraints(pattern=r"^[^\n]*\S[^\n]*$")]
BlockText = Annotated[str, StringConstraints(pattern=r"\S")]

FsId = Annotated[str, StringConstraints(pattern=rf"^{FS_ID}$")]
ReqId = Annotated[str, StringConstraints(pattern=rf"^{REQ_ID}$")]
RskId = Annotated[str, StringConstraints(pattern=rf"^{RSK_ID}$")]
ReleaseTag = Annotated[str, StringConstraints(pattern=rf"^{RELEASE_TAG}$")]

# * scales of edc-regulation 03.00: functional risk assessments, and QP027/QP029 for 03.02/03.03
Level = Literal["High", "Medium", "Low"]
QpProbability = Literal["probable", "occasional", "rare"]
QpSeverity = Literal["minor", "moderate", "critical"]
QpEvaluation = Literal["acceptable", "not acceptable"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def _distinct(values: list[str], what: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{what} names an ID twice")


# ---------------------------------------------------------------- functional specification


class Scenario(Model):
    name: InlineText
    given: list[InlineText] = []
    when: list[InlineText] = Field(min_length=1)
    then: list[InlineText] = Field(min_length=1)


class SpecItem(Model):
    title: InlineText
    text: BlockText
    # * thematic relation, not a claim of fulfilment; required without default, `[]` = no REQ asks for it
    related_requirements: list[ReqId]
    scenarios: list[Scenario] = Field(min_length=1)

    @field_validator("text")
    @classmethod
    def _shall(cls, value: str) -> str:
        if not re.search(r"\bSHALL\b", value):
            raise ValueError("behaviour is not stated with SHALL")
        return value

    @model_validator(mode="after")
    def _ids(self) -> SpecItem:
        _distinct(self.related_requirements, "related_requirements")
        return self


class FunctionalSpec(Model):
    title: InlineText
    purpose: BlockText
    items: dict[FsId, SpecItem] = Field(min_length=1)


# ---------------------------------------------------------------- design review issue


class FraRerating(Model):
    """Row of a functional risk assessment (03.10–03.49) without the controls the issue disables."""

    p_res: Level
    d_res: Level
    residual: Level
    basis: InlineText


class QpRerating(Model):
    """Row of 03.02 (DPIA) or 03.03 (ISRA) without the controls the issue disables."""

    p_res: QpProbability
    s_res: QpSeverity
    residual: QpEvaluation
    basis: InlineText


class ImpactAssessment(Model):
    release: ReleaseTag
    # * wording of the `condition` column of edc-regulation 01.01 §2
    types_of_use: list[InlineText] = Field(min_length=1)
    impact: BlockText
    interim_control: BlockText
    risks: dict[RskId, FraRerating | QpRerating] = {}


class Element(Model):
    """One part of the requirement text, read against its source and the design."""

    part: InlineText
    reading: BlockText
    # * evidence is behaviour: code or test as `path:line` from the repo root, or a spec item
    finding: BlockText
    met: bool


# * rows of the resolution table in .cursor/rules/design-review-issues.mdc
Action = Literal["system", "spec", "requirement", "condition", "hazard"]


class Option(Model):
    actions: list[Action] = Field(min_length=1)
    change: BlockText
    consequence: BlockText


class Decision(Model):
    question: BlockText
    options: list[Option] = Field(min_length=1)


class DesignReviewIssue(Model):
    title: InlineText
    # * what is missing, in plain words, readable without the analysis
    summary: BlockText
    kind: Literal["not_met", "contrary", "not_implementable", "not_addressed"]
    related_requirements: list[ReqId] = Field(min_length=1)
    # * empty only for not_addressed (no spec item names the requirement)
    related_spec_items: list[FsId] = []
    hypothesis: BlockText
    analysis: dict[ReqId, list[Element]]
    result: BlockText
    counter_check: BlockText
    decision: Decision
    impact_assessment: ImpactAssessment | None = None

    @model_validator(mode="after")
    def _ids(self) -> DesignReviewIssue:
        _distinct(self.related_requirements, "related_requirements")
        _distinct(self.related_spec_items, "related_spec_items")
        if self.kind != "not_addressed" and not self.related_spec_items:
            raise ValueError(
                "related_spec_items may be empty only for kind not_addressed"
            )
        if set(self.analysis) != set(self.related_requirements):
            raise ValueError("analysis must hold exactly the related_requirements")
        if any(not elements for elements in self.analysis.values()):
            raise ValueError("analysis names a requirement without parts")
        if all(e.met for elements in self.analysis.values() for e in elements):
            raise ValueError("every part is met: no issue")
        return self


# ---------------------------------------------------------------- loading


_yaml = YAML(typ="rt")


def plain(node: Any) -> Any:
    """ruamel round-trip nodes to plain Python values for strict validation."""
    if isinstance(node, dict):
        return {str(k): plain(v) for k, v in node.items()}
    if isinstance(node, list):
        return [plain(v) for v in node]
    if isinstance(node, str):
        return str(node)
    return node


def line_of(raw: Any, loc: tuple) -> int:
    """1-based line of the node at loc in a ruamel tree; stops at the deepest key it finds."""
    line, node = 1, raw
    for key in loc:
        lc = getattr(node, "lc", None)
        try:
            if isinstance(node, dict) and key in node:
                if lc is not None:
                    line = lc.key(key)[0] + 1
                node = node[key]
            elif isinstance(node, list) and isinstance(key, int) and 0 <= key < len(node):
                if lc is not None:
                    line = lc.item(key)[0] + 1
                node = node[key]
            else:
                break
        except (KeyError, TypeError, AttributeError):
            break
    return line


@dataclass
class Loaded[M: Model]:
    path: Path
    raw: Any
    doc: M | None
    errors: list[tuple[int, str]]  # (line, message)

    def line(self, *loc: Any) -> int:
        return line_of(self.raw, loc)


def load[M: Model](path: Path, model: type[M]) -> Loaded[M]:
    try:
        raw = _yaml.load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - YAML syntax or duplicate key; reported as a finding
        mark = getattr(exc, "problem_mark", None)
        line = (mark.line + 1) if mark else 1
        return Loaded(path, None, None, [(line, str(exc).splitlines()[0])])
    try:
        return Loaded(path, raw, model.model_validate(plain(raw)), [])
    except Exception as exc:  # noqa: BLE001
        errors = []
        for err in getattr(exc, "errors", list)():
            loc = tuple(err["loc"])
            where = ".".join(str(k) for k in loc)
            errors.append((line_of(raw, loc), f"{where}: {err['msg']}"))
        return Loaded(path, raw, None, errors or [(1, str(exc))])


def spec_paths() -> list[Path]:
    return sorted(SPECS_DIR.glob("*.yaml"))


def issue_paths() -> list[Path]:
    return sorted(ISSUES_DIR.glob("*.yaml")) if ISSUES_DIR.is_dir() else []


# ---------------------------------------------------------------- JSON Schemas for the editor


SCHEMAS: dict[Path, type[Model]] = {
    SPECS_DIR / "functional_spec.schema.json": FunctionalSpec,
    ISSUES_DIR / "design_review_issue.schema.json": DesignReviewIssue,
}


def schema_text(model: type[Model]) -> str:
    schema = TypeAdapter(model).json_schema()
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    for path, model in SCHEMAS.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(schema_text(model), encoding="utf-8")
        print(path.relative_to(ROOT).as_posix())
    sys.exit(0)
