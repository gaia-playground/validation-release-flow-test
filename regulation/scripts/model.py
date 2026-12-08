"""Data model of controlled documents (04.01): YAML is the master, loaded with ruamel.yaml (YAML 1.2), validated with pydantic.

Usage: uv run scripts/model.py   writes the JSON Schemas for the editor into schemas/
"""

from __future__ import annotations

import datetime
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Iterator, Literal, Union

from pydantic import BaseModel, ConfigDict, Discriminator, Field, StringConstraints, Tag, TypeAdapter
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "documents"
SCHEMAS = ROOT / "schemas"
OPEN_DECISIONS = ROOT / "_intern" / "open_decisions.yaml"

FILENAME_RE = re.compile(
    r"^(?P<nn>00|0[1-6])\.(?P<mm>[0-9]{2})_"
    r"(?P<subject>[a-z][a-z0-9_]*)"
    r"(?:_(?P<instance>\d{4}-\d{2}-\d{2}|v\d+\.\d+\.\d+(?:-[a-z0-9.]+)?))?\.yaml$"
)
FOLDER_RE = re.compile(r"^(?P<nn>0[1-6])_[a-z][a-z0-9_]*$")

CATEGORIES = {
    "01": "01_concept",
    "02": "02_requirements",
    "03": "03_quality_risk_management",
    "04": "04_procedures",
    "05": "05_validation",
    "06": "06_operation",
}

REQ_ID = r"REQ-[a-z2-9]{6}"
RSK_ID = r"RSK-[a-z2-9]{6}"
DC_ID = r"DC-\d{2}"
D_ID = r"D-\d{2}"
DOC_ID = r"0[0-6]\.\d{2}"
# * Instrument short name of 01.02 §2 (`MDR`, `21CFR11`, `MDCG-2020-10-1`).
INSTRUMENT_REF = r"[A-Za-z0-9][A-Za-z0-9-]*"


# * Markdown in text fields: InlineText lands in a table cell and stays on one line; BlockText may hold paragraphs and lists.
InlineText = Annotated[str, StringConstraints(pattern=r"^[^\n]*$"), Field(json_schema_extra={"x-markdown": "inline"})]
BlockText = Annotated[str, Field(json_schema_extra={"x-markdown": "block"})]

ReqId = Annotated[str, StringConstraints(pattern=rf"^{REQ_ID}$")]
RskId = Annotated[str, StringConstraints(pattern=rf"^{RSK_ID}$")]
DcId = Annotated[str, StringConstraints(pattern=rf"^{DC_ID}$")]
DId = Annotated[str, StringConstraints(pattern=rf"^{D_ID}$")]
DocId = Annotated[str, StringConstraints(pattern=rf"^{DOC_ID}$")]
InstrumentRef = Annotated[str, StringConstraints(pattern=rf"^{INSTRUMENT_REF}$")]

Level = Literal["High", "Medium", "Low"]
QpProbability = Literal["probable", "occasional", "rare"]
QpSeverity = Literal["minor", "moderate", "critical"]
QpEvaluation = Literal["acceptable", "not acceptable"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# ---------------------------------------------------------------- envelope


# * Written by scripts/signatures.py from an approving pull request review: `name` from the GitHub profile at that time,
# * `account` the GitHub login, `date` the time of the review, `commit` the approved commit.
class Signature(Model):
    name: str
    account: str
    date: datetime.datetime
    commit: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]


class VersionEntry(Model):
    version: int | None
    date: datetime.date | None
    reason: InlineText


class Envelope(Model):
    id: DocId
    title: InlineText
    # * `Source`: information documented in the structure of an IMS form (`qms_record`); approval and evidence run through the IMS (DC-09)
    state: Literal["Draft", "Approved", "Source"]
    owner: InlineText
    approval: list[Signature]
    qms_record: InlineText | None = None


# ---------------------------------------------------------------- blocks of generic sections


class Table(Model):
    # * key -> column heading; every row uses exactly these keys
    columns: dict[str, InlineText]
    rows: list[dict[str, InlineText]]


class TextBlock(Model):
    text: BlockText


class TableBlock(Model):
    table: Table


class InScopeRow(Model):
    id: InlineText  # `NN.MM` or a range `NN.aa–NN.bb`
    status: Literal["present", "reserved", "reserved (type)", "reserved (range)"]
    document: InlineText  # subject in snake_case or a template such as `<topic>`
    purpose: InlineText


class InScopeBlock(Model):
    in_scope: list[InScopeRow]


class TypeOfUse(Model):
    type_of_use: InlineText
    condition: InlineText
    gxp: Literal["yes", "no"]
    instruments: InlineText


class TypesOfUseBlock(Model):
    types_of_use: list[TypeOfUse]


class Instrument(Model):
    instrument: InlineText
    applies: Literal["yes", "benchmark", "no"]
    condition: list[InlineText] = Field(min_length=1)
    rationale: InlineText


class InstrumentsBlock(Model):
    instruments: dict[InstrumentRef, Instrument]


class Method(Model):
    method: InlineText
    governs: InlineText


class MethodsBlock(Model):
    methods: dict[InstrumentRef, Method]


class Rule(Model):
    text: InlineText
    enforced_by: list[Literal["check", "review", "ai"]] = Field(min_length=1)


class RulesBlock(Model):
    rules: dict[DcId, Rule]


class DpiaRisk(Model):
    processing: InlineText
    hazard: InlineText
    root_cause: InlineText
    harm: InlineText
    p: QpProbability
    s: QpSeverity
    evaluation: QpEvaluation
    controls: list[ReqId]
    new_risks: InlineText
    p_res: QpProbability
    s_res: QpSeverity
    residual: QpEvaluation


class DpiaRisksBlock(Model):
    dpia_risks: dict[RskId, DpiaRisk]


class IsraRisk(Model):
    asset: InlineText
    threat: InlineText
    root_cause: InlineText
    harm: InlineText
    p: QpProbability
    s: QpSeverity
    evaluation: QpEvaluation
    treatment: Literal["mitigation", "avoidance", "transfer", "acceptance"]
    annex_a: InlineText
    controls: list[ReqId]
    p_res: QpProbability
    s_res: QpSeverity
    residual: QpEvaluation


class IsraRisksBlock(Model):
    isra_risks: dict[RskId, IsraRisk]


BLOCK_TYPES: dict[str, type[Model]] = {
    "text": TextBlock,
    "table": TableBlock,
    "in_scope": InScopeBlock,
    "types_of_use": TypesOfUseBlock,
    "instruments": InstrumentsBlock,
    "methods": MethodsBlock,
    "rules": RulesBlock,
    "dpia_risks": DpiaRisksBlock,
    "isra_risks": IsraRisksBlock,
}


def _block_kind(value: Any) -> str | None:
    if isinstance(value, dict) and len(value) == 1:
        return next(iter(value))
    if isinstance(value, BaseModel):
        return next(iter(type(value).model_fields))
    return None


Block = Annotated[
    Union[tuple(Annotated[cls, Tag(kind)] for kind, cls in BLOCK_TYPES.items())],  # type: ignore[misc]
    Discriminator(_block_kind),
]


class Section(Model):
    number: str | None = None  # `2` renders `## 2. Title`, `2.1` renders `### 2.1 Title`
    title: InlineText
    blocks: list[Block] = []
    sections: list[Section] = []


# ---------------------------------------------------------------- document types


class GenericDocument(Envelope):
    intro: BlockText | None = None
    sections: list[Section] = []
    version_history: list[VersionEntry] | None = None  # absent in folder definitions (DC-07)


class Requirement(Model):
    text: InlineText
    type: Literal["system", "configuration", "procedure"]
    procedure: list[DocId] = []  # documents fulfilling a `procedure` requirement
    condition: list[InlineText] = Field(min_length=1)  # `–` or Conditions of 01.01 §2 or `US scope`
    source: list[InlineText] = Field(min_length=1)  # `Ref clause`
    part11: list[InlineText] = []


class RequirementSet(Envelope):
    intro: BlockText
    requirements: dict[ReqId, Requirement]
    version_history: list[VersionEntry]


class FraRisk(Model):
    hazard: InlineText
    harm: InlineText
    s: Level
    p: Level
    d: Level
    priority: Level
    controls: list[ReqId]
    p_res: Level
    d_res: Level
    residual: Level


class RiskAssessment(Envelope):
    intro: BlockText
    risks: dict[RskId, FraRisk]
    version_history: list[VersionEntry]


class Creates(Model):
    creates: list[ReqId] = Field(min_length=1)


class CoveredBy(Model):
    covered_by: list[ReqId] = Field(min_length=1)


class NoEdcObligation(Model):
    no_edc_obligation: InlineText


class OutOfIntendedUse(Model):
    out_of_intended_use: InlineText


DISPOSITION_TYPES: dict[str, type[Model]] = {
    "creates": Creates,
    "covered_by": CoveredBy,
    "no_edc_obligation": NoEdcObligation,
    "out_of_intended_use": OutOfIntendedUse,
}

Disposition = Annotated[
    Union[tuple(Annotated[cls, Tag(kind)] for kind, cls in DISPOSITION_TYPES.items())],  # type: ignore[misc]
    Discriminator(_block_kind),
]


class Clause(Model):
    clause: InlineText
    obligation: InlineText
    disposition: Disposition


class InstrumentCoverage(Model):
    intro: BlockText
    clauses: list[Clause]


class Coverage(Envelope):
    intro: BlockText
    coverage: dict[InstrumentRef, InstrumentCoverage]
    version_history: list[VersionEntry]


class Term(Model):
    definition: BlockText
    source: InlineText


class Glossary(Envelope):
    intro: BlockText
    terms: dict[str, Term]
    version_history: list[VersionEntry]


class Decision(Model):
    question: InlineText
    why: InlineText
    decided_by: InlineText
    status: Literal["open"]


class OpenDecisions(Model):
    title: InlineText
    intro: BlockText
    decisions: dict[DId, Decision]


Document = GenericDocument | RequirementSet | RiskAssessment | Coverage | Glossary


def document_type(doc_id: str) -> type[Model]:
    """Structure by ID; the ranges are those of 02.00 and 03.00."""
    nn, mm = doc_id.split(".")
    n = int(mm)
    if nn == "02" and 10 <= n <= 89:
        return RequirementSet
    if doc_id == "02.90":
        return Coverage
    if nn == "03" and 10 <= n <= 49:
        return RiskAssessment
    if doc_id == "04.02":
        return Glossary
    return GenericDocument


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
    if isinstance(node, bool) or node is None:
        return node
    if isinstance(node, datetime.datetime):
        return node
    if isinstance(node, datetime.date):
        return datetime.date(node.year, node.month, node.day)
    if isinstance(node, int):
        return int(node)
    if isinstance(node, float):
        return float(node)
    return node


def line_of(raw: Any, loc: tuple) -> int:
    """1-based line of the node at loc in a ruamel tree. Keys absent in the tree (union tags of pydantic) are skipped."""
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
        except (KeyError, TypeError, AttributeError):
            break
    return line


def strings(node: Any, loc: tuple = ()) -> Iterator[tuple[tuple, str]]:
    """Every string value of a YAML tree with its location; keys are IDs, not text."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from strings(v, (*loc, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from strings(v, (*loc, i))
    elif isinstance(node, str):
        yield loc, str(node)


def load_raw(path: Path) -> Any:
    return _yaml.load(path.read_text(encoding="utf-8"))


@dataclass
class Loaded:
    path: Path  # relative to ROOT
    raw: Any
    doc: Any  # validated model or None
    errors: list[tuple[int, str]]  # (line, message)
    nn: str = ""
    mm: str = ""
    subject: str = ""
    instance: str | None = None

    @property
    def doc_id(self) -> str:
        return f"{self.nn}.{self.mm}" if self.nn else ""

    @property
    def md_path(self) -> Path:
        """Path of the rendered Markdown copy, relative to ROOT; links between rendered copies use it."""
        return self.path.with_suffix(".md")

    @property
    def is_folder_definition(self) -> bool:
        return self.mm == "00" and self.nn != "00"

    def line(self, *loc: Any) -> int:
        return line_of(self.raw, loc)


def validate(path: Path, model: type[Model]) -> Loaded:
    rel = path.relative_to(ROOT)
    try:
        raw = load_raw(path)
    except Exception as exc:  # noqa: BLE001 - YAML syntax or duplicate key; reported as a finding
        mark = getattr(exc, "problem_mark", None)
        return Loaded(rel, None, None, [((mark.line + 1) if mark else 1, str(exc).splitlines()[0])])
    try:
        doc = model.model_validate(plain(raw))
        return Loaded(rel, raw, doc, [])
    except Exception as exc:  # noqa: BLE001
        errors = []
        for err in getattr(exc, "errors", lambda: [])():
            loc = tuple(err["loc"])
            errors.append((line_of(raw, loc), f"{'.'.join(str(k) for k in loc)}: {err['msg']}"))
        return Loaded(rel, raw, None, errors or [(1, str(exc))])


def load(path: Path) -> Loaded:
    match = FILENAME_RE.fullmatch(path.name)
    if match is None:
        return Loaded(path.relative_to(ROOT), None, None, [(1, "file name does not match")])
    loaded = validate(path, document_type(f"{match['nn']}.{match['mm']}"))
    loaded.nn, loaded.mm, loaded.subject, loaded.instance = match["nn"], match["mm"], match["subject"], match["instance"]
    return loaded


def document_paths() -> list[Path]:
    return sorted(DOCS.rglob("*.yaml")) if DOCS.exists() else []


def collect() -> list[Loaded]:
    return [load(p) for p in document_paths()]


def load_open_decisions() -> Loaded | None:
    if not OPEN_DECISIONS.is_file():
        return None
    return validate(OPEN_DECISIONS, OpenDecisions)


# ---------------------------------------------------------------- JSON Schema for the editor


SCHEMA_FILES: dict[str, type[Model]] = {
    "generic_document": GenericDocument,
    "requirement_set": RequirementSet,
    "risk_assessment": RiskAssessment,
    "coverage": Coverage,
    "glossary": Glossary,
    "open_decisions": OpenDecisions,
}


def schema_texts() -> dict[str, str]:
    out = {}
    for name, model in SCHEMA_FILES.items():
        schema = TypeAdapter(model).json_schema()
        out[f"{name}.schema.json"] = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
    return out


def write_schemas() -> None:
    SCHEMAS.mkdir(exist_ok=True)
    for name, text in schema_texts().items():
        (SCHEMAS / name).write_text(text, encoding="utf-8")
        print(f"schemas/{name}")


if __name__ == "__main__":
    write_schemas()
    sys.exit(0)
