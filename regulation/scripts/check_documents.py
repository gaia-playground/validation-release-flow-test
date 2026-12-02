"""Mechanical enforcement of 04.01 DC-nn on the YAML masters. Exit 1 on any violation."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from model import (
    CATEGORIES,
    DOC_ID,
    DOCS,
    FILENAME_RE,
    FOLDER_RE,
    ROOT,
    SCHEMAS,
    Coverage,
    DpiaRisksBlock,
    GenericDocument,
    InScopeBlock,
    InstrumentsBlock,
    IsraRisksBlock,
    Loaded,
    RequirementSet,
    RiskAssessment,
    TypesOfUseBlock,
    collect,
    load_open_decisions,
    schema_texts,
    strings,
)
from refs import LINK_RE, REF_RE, UnresolvedReference, build_index, code_free, resolve, walk_sections
from render import open_ids

GERMAN_RE = re.compile(
    r"\b(und|nicht|für|werden|wird|bzw|sowie|zwischen|über|"
    r"Änderung|Dokument|Ordner|Freigabe|Anforderung)\b",
    re.IGNORECASE,
)
FORBIDDEN_NARRATIVE_RE = re.compile(r"re-?validated|corrected on", re.IGNORECASE)
PASSED_RATIO_RE = re.compile(r"\bPassed \d+/\d+\b", re.IGNORECASE)
# * Slop check (.cursor/rules/slop-pruefung.mdc, not a rule of 04.01 §2): phrases that are filler
# * in a controlled document regardless of context.
FILLER_RE = re.compile(
    r"\b(it is important|it should be noted|note that|please note|in order to|"
    r"as (mentioned|described|stated) (above|below|earlier)|going forward|in the future|"
    r"does not yet exist|until then|will be (created|added|defined|written)|"
    r"plays? an? (crucial|key|important|vital) role|"
    r"this (document|table|section) (is|serves|provides|describes|aims|intends)|"
    r"comprehensive|robust|seamless|holistic|crucial|state-of-the-art|best[- ]practices?|"
    r"leverag(e|es|ed|ing)|full formality|where appropriate|as needed)\b",
    re.IGNORECASE,
)
COMMIT_SHA_RE = re.compile(r"(?:commit\s+`?|#)([0-9a-f]{7,40})\b|`([0-9a-f]{40})`", re.IGNORECASE)
# * DC-26: non-standard terms with a GAMP 5 equivalent.
NON_STANDARD_TERM_RE = re.compile(
    r"\b(software owner|product owner|business owner|requalification|re-qualification|"
    r"user stor(y|ies)|quality assurance department|applicability assessment|intended purpose)\b",
    re.IGNORECASE,
)
QUOTED_RE = re.compile(r"“[^”]*”")
CODE_SPAN_RE = re.compile(r"`[^`]*`")
# * DC-20: Markdown constructs a text field must not contain.
MD_HEADING_RE = re.compile(r"^ {0,3}#{1,6} ", re.MULTILINE)
MD_TABLE_RE = re.compile(r"^\s*\|", re.MULTILINE)
MD_HTML_RE = re.compile(r"<[A-Za-z/!][^>]*>")
# * DC-27: IDs that are references and therefore [[...]]; bare row IDs and document IDs in text are violations.
ROW_ID_RE = re.compile(r"(?<![\w-])((?:D|DC)-\d{2}|(?:REQ|RSK)-[a-z2-9]{6})(?![\w-])")
DOC_ID_RE = re.compile(rf"(?<![\d.])({DOC_ID})(?![\d.])")
# * Fields that hold IDs or `Ref clause` values, not prose; they are checked structurally.
STRUCTURED_FIELDS = {"id", "title", "state", "owner", "qms_record", "status", "document", "procedure", "controls", "creates",
                     "covered_by", "source", "part11", "condition", "enforced_by", "applies", "gxp", "type"}
PART11_RE = re.compile(r"^§11\.\d+")
LEVELS = ("High", "Medium", "Low")
# * GAMP 5 (2nd Ed.) Appendix M3 Figure 11.5: Risk Class = Severity × Probability, Risk Priority = Class × Detectability.
RISK_CLASS = {
    ("High", "Low"): 2, ("High", "Medium"): 1, ("High", "High"): 1,
    ("Medium", "Low"): 3, ("Medium", "Medium"): 2, ("Medium", "High"): 1,
    ("Low", "Low"): 3, ("Low", "Medium"): 3, ("Low", "High"): 2,
}
RISK_PRIORITY = {
    (1, "High"): "Medium", (1, "Medium"): "High", (1, "Low"): "High",
    (2, "High"): "Low", (2, "Medium"): "Medium", (2, "Low"): "High",
    (3, "High"): "Low", (3, "Medium"): "Low", (3, "Low"): "Medium",
}
# * QP027 §5.5 Table 4 = QP029 §5.6 Table 1: acceptable cells of the 3 × 3 matrix.
QP_ACCEPTABLE = {("rare", "minor"), ("rare", "moderate"), ("occasional", "minor")}
FOLDER_SECTIONS_START = ["In scope", "Out of scope"]
FOLDER_SECTIONS_END = ["Naming", "Derived from"]
LOCAL_ONLY = ("_references", "_intern")


class Findings(list[str]):
    def add(self, dc: str, where: Path | str, message: str) -> None:
        self.append(f"{dc} {where}: {message}")


def _rel(path: Path) -> Path:
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def at(d: Loaded, *loc) -> str:
    return f"{d.path}:{d.line(*loc)}"


# ---------------------------------------------------------------- tree and files


def check_tree(findings: Findings) -> None:
    if not DOCS.is_dir():
        findings.add("DC-01", "documents/", "directory missing")
        return
    for path in DOCS.rglob("*"):
        rel = _rel(path)
        if path.is_dir():
            if path.parent != DOCS:
                findings.add("DC-19", rel, "nested directory is not allowed")
            elif FOLDER_RE.fullmatch(path.name) is None:
                findings.add("DC-02", rel, "folder name must be NN_<topic> with NN 01–06")
            elif CATEGORIES.get(path.name[:2]) != path.name:
                findings.add("DC-02", rel, f"unknown category; expected {CATEGORIES.get(path.name[:2], '–')}")
            continue
        if path.suffix in {".pdf", ".md"}:
            findings.add("DC-20", rel, f"{path.suffix} copies must not live under documents/; the YAML is the master")
            continue
        if path.name == "README.md":
            findings.add("DC-19", rel, "README.md is not allowed under documents/")
            continue
        if path.parent == DOCS or FILENAME_RE.fullmatch(path.name) is None:
            findings.add("DC-03", rel, "file does not match NN_<topic>/<NN>.<MM>_<subject>[_<instance>].yaml")


def check_category_definitions(docs: list[Loaded], findings: Findings) -> None:
    for nn, folder in CATEGORIES.items():
        if not (DOCS / folder).is_dir():
            findings.add("DC-02", f"documents/{folder}", "category folder missing")
            continue
        zeros = [d for d in docs if d.nn == nn and d.mm == "00"]
        if len(zeros) != 1:
            findings.add("DC-05", f"documents/{folder}", f"exactly one {nn}.00_<topic>.yaml required, found {len(zeros)}")


def schema_rule(loc: str) -> str:
    head = loc.split(".", 1)[0]
    if head == "state":
        return "DC-09"
    if head in {"requirements", "risks", "coverage"} or "risks" in loc:
        return "DC-28"
    return "DC-07"


def check_schema(loaded: list[Loaded], findings: Findings) -> None:
    for d in loaded:
        for line, message in d.errors:
            findings.add(schema_rule(message), f"{d.path}:{line}", message)


def check_schemas_current(findings: Findings) -> None:
    for name, text in schema_texts().items():
        path = SCHEMAS / name
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            findings.add("SCHEMA", f"schemas/{name}", "stale; run uv run scripts/model.py")


# ---------------------------------------------------------------- per document


def check_document(d: Loaded, findings: Findings, known_open: set[str] | None) -> None:
    doc = d.doc
    if doc.id != d.doc_id:
        findings.add("DC-08", at(d, "id"), f"id {doc.id!r} != filename ID {d.doc_id!r}")
    expected_folder = CATEGORIES.get(d.nn)
    if expected_folder and d.path.parent.name != expected_folder:
        findings.add("DC-18", d.path, f"NN {d.nn} must live in {expected_folder}/")
    ids = open_ids(d)
    if doc.state == "Approved":
        if ids:
            findings.add("DC-10", at(d, "state"), f"Approved document has OPEN markers: {', '.join(ids)}")
        if not doc.approval:
            findings.add("DC-10", at(d, "approval"), "Approved document has an empty approval block")
    if doc.state == "Source":
        if not doc.qms_record:
            findings.add("DC-09", at(d, "state"), "Source document names no IMS form in qms_record")
        if doc.approval:
            findings.add("DC-09", at(d, "approval"), "Source document is approved through the IMS process of its form; approval block must be empty")
    elif doc.qms_record:
        findings.add("DC-09", at(d, "qms_record"), "qms_record is only for documents in state Source")
    if known_open is not None:
        for open_id in ids:
            if open_id not in known_open:
                findings.add("DC-11", d.path, f"{open_id} has no entry in _intern/open_decisions.yaml")
    if d.is_folder_definition:
        check_folder_definition(d, findings)
    elif doc.version_history is None:
        findings.add("DC-07", d.path, "version_history missing")


def check_folder_definition(d: Loaded, findings: Findings) -> None:
    doc = d.doc
    if doc.version_history is not None:
        findings.add("DC-07", at(d, "version_history"), "a folder definition has no version_history")
    titles = [s.title for s in doc.sections]
    ok = (
        titles[:2] == FOLDER_SECTIONS_START
        and titles[-2:] == FOLDER_SECTIONS_END
        and "Documents" not in titles
    )
    if not ok:
        findings.add("DC-07", at(d, "sections"),
                     "sections must be In scope, Out of scope, [further], Naming, Derived from; Documents is generated")
        return
    first = doc.sections[0].blocks[0] if doc.sections[0].blocks else None
    if not isinstance(first, InScopeBlock):
        findings.add("DC-07", at(d, "sections", 0), "In scope starts with an in_scope block")


def check_text(d: Loaded, findings: Findings) -> None:
    for loc, text in strings(d.raw):
        where = at(d, *loc)
        body = QUOTED_RE.sub("“”", text)
        if GERMAN_RE.search(body):
            findings.add("DC-12", where, "German function word")
        if FORBIDDEN_NARRATIVE_RE.search(body):
            findings.add("DC-13", where, "narrative / history phrasing")
        if PASSED_RATIO_RE.search(body):
            findings.add("DC-14", where, "pass/fail count")
        if COMMIT_SHA_RE.search(body):
            findings.add("DC-14", where, "commit SHA")
        for hit in FILLER_RE.finditer(body):
            findings.add("SLOP", where, f"filler phrase {hit.group(0)!r}")
        for hit in NON_STANDARD_TERM_RE.finditer(body):
            findings.add("DC-26", where, f"non-standard term {hit.group(0)!r}; use the GAMP 5 term")
        if field_of(loc) not in STRUCTURED_FIELDS:
            check_markdown(text, where, findings)


def field_of(loc: tuple) -> str:
    return next((k for k in reversed(loc) if isinstance(k, str)), "")


def check_markdown(text: str, where: str, findings: Findings) -> None:
    """DC-20: text fields are GFM without headings, tables, HTML or file links other than `_references/`."""
    code_free = CODE_SPAN_RE.sub("``", text)
    if MD_HEADING_RE.search(code_free):
        findings.add("DC-20", where, "heading in a text field; headings come from sections")
    if MD_TABLE_RE.search(code_free):
        findings.add("DC-20", where, "table in a text field; use a table block")
    if MD_HTML_RE.search(code_free):
        findings.add("DC-20", where, "raw HTML in a text field")
    for _, target in LINK_RE.findall(REF_RE.sub("", code_free)):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if not target.startswith("_references/"):
            findings.add("DC-27", where, f"file link {target!r}; use a [[...]] reference")
        elif (ROOT / "_references").is_dir() and not (ROOT / target).exists():
            findings.add("DC-27", where, f"link target {target!r} missing")


def check_references(d: Loaded, index, existing: set[str], findings: Findings, bare_ids: bool = True) -> None:
    """DC-27: every [[...]] resolves; IDs in prose outside [[...]] are violations."""
    for loc, text in strings(d.raw):
        where = at(d, *loc)
        for m in REF_RE.finditer(code_free(text)):
            try:
                resolve(m.group(1), m.group(2), index)
            except UnresolvedReference as exc:
                findings.add("DC-27", where, str(exc))
        if not bare_ids or field_of(loc) in STRUCTURED_FIELDS:
            continue
        stripped = LINK_RE.sub(" ", REF_RE.sub(" ", code_free(text)))
        for row_id in ROW_ID_RE.findall(stripped):
            if row_id not in ("REQ-xxxxxx", "RSK-xxxxxx"):
                findings.add("DC-27", where, f"{row_id} is a reference without [[...]]")
        for doc_id in DOC_ID_RE.findall(stripped):
            if doc_id in existing:
                findings.add("DC-27", where, f"{doc_id} is a reference without [[...]]")


# ---------------------------------------------------------------- across documents


def in_scope_rows(docs: list[Loaded]):
    for d in docs:
        if not d.is_folder_definition:
            continue
        for s_i, section in enumerate(d.doc.sections):
            for b_i, block in enumerate(section.blocks):
                if isinstance(block, InScopeBlock):
                    for r_i, row in enumerate(block.in_scope):
                        yield d, ("sections", s_i, "blocks", b_i, "in_scope", r_i), row


def check_reserved(docs: list[Loaded], existing: set[str], findings: Findings) -> None:
    """DC-04: every present document has an In-scope row in its .00, and `present` means the file exists."""
    listed: dict[str, set[str]] = {}
    for d, loc, row in in_scope_rows(docs):
        listed.setdefault(d.nn, set()).update(DOC_ID_RE.findall(re.sub(r"\[\[([^\]|]+).*?\]\]", r"\1", row.id)))
        single = re.fullmatch(DOC_ID, row.id)
        if row.status == "present" and (single is None or row.id not in existing):
            findings.add("DC-04", at(d, *loc), f"{row.id} is `present` but no such document exists")
        if single and row.status not in ("present", "reserved (type)") and row.id in existing:
            findings.add("DC-04", at(d, *loc), f"{row.id} exists but is marked {row.status!r}")
    for d in docs:
        if d.mm != "00" and d.doc_id not in listed.get(d.nn, set()):
            findings.add("DC-04", d.path, f"{d.doc_id} has no In-scope row in the .00 of its category")


def by_id(docs: list[Loaded]) -> dict[str, Loaded]:
    return {d.doc_id: d for d in docs}


def allowed_conditions(docs: list[Loaded]) -> set[str]:
    """DC-17 vocabulary: `–`, `US scope`, and every Condition of 01.01 §2."""
    allowed = {"–", "US scope"}
    intended = by_id(docs).get("01.01")
    if intended is not None:
        for section in walk_sections(intended.doc.sections):
            for block in section.blocks:
                if isinstance(block, TypesOfUseBlock):
                    allowed.update(t.condition for t in block.types_of_use)
    return allowed


def instruments(docs: list[Loaded]) -> dict[str, tuple[Loaded, tuple, str]]:
    """Ref -> (01.02, location, Applies) from 01.02 §2.1–2.4; methods of §2.5 have no Applies."""
    out = {}
    assessment = by_id(docs).get("01.02")
    if assessment is None:
        return out

    def walk(sections, loc):
        for s_i, section in enumerate(sections):
            here = (*loc, s_i)
            for b_i, block in enumerate(section.blocks):
                if isinstance(block, InstrumentsBlock):
                    for ref, i in block.instruments.items():
                        out[ref] = (assessment, (*here, "blocks", b_i, "instruments", ref), i)
            walk(section.sections, (*here, "sections"))

    walk(assessment.doc.sections, ("sections",))
    return out


def plain_condition(value: str) -> str:
    """Condition with references reduced to their text and OPEN markers removed."""

    def text(m: re.Match[str]) -> str:
        target, alias = m.group(1).strip(), m.group(2)
        if target.startswith("OPEN: "):
            return ""
        return alias or target.removeprefix("term:")

    return REF_RE.sub(text, value).strip()


def check_conditions(docs: list[Loaded], findings: Findings) -> None:
    """DC-17: Condition values in 01.02 §2 and in 02 are `–`, `US scope` or a Condition of 01.01 §2."""
    allowed = allowed_conditions(docs)
    for ref, (d, loc, instrument) in instruments(docs).items():
        for i, value in enumerate(instrument.condition):
            if plain_condition(value) not in allowed:
                findings.add("DC-17", at(d, *loc, "condition", i), f"condition {value!r} is not `–`, `US scope` or a Condition of 01.01 §2")
    for d, req_id, req in requirements(docs):
        for i, value in enumerate(req.condition):
            if plain_condition(value) not in allowed:
                findings.add("DC-17", at(d, "requirements", req_id, "condition", i), f"condition {value!r} is not `–`, `US scope` or a Condition of 01.01 §2")


def requirements(docs: list[Loaded]):
    for d in docs:
        if isinstance(d.doc, RequirementSet):
            for req_id, req in d.doc.requirements.items():
                yield d, req_id, req


def norm_clause(clause: str) -> str:
    return re.sub(r"\s+", " ", clause.strip())


def check_requirements(docs: list[Loaded], findings: Findings) -> None:
    """DC-28: IDs unique across documents; Type and procedure agree; Source is an instrument with Applies other than no; Part 11."""
    applies = {ref: i.applies for ref, (_, _, i) in instruments(docs).items()}
    existing = {d.doc_id for d in docs}
    seen: dict[str, str] = {}
    for d, req_id, req in requirements(docs):
        where = at(d, "requirements", req_id)
        if req_id in seen:
            findings.add("DC-28", where, f"duplicate {req_id} (also {seen[req_id]})")
        seen[req_id] = where
        if (req.type == "procedure") != bool(req.procedure):
            findings.add("DC-28", where, "type procedure requires procedure documents, and only it")
        for doc_id in req.procedure:
            if doc_id not in existing:
                findings.add("DC-28", at(d, "requirements", req_id, "procedure"), f"procedure document {doc_id} does not exist")
        for i, source in enumerate(req.source):
            ref, _, clause = source.partition(" ")
            if not clause:
                findings.add("DC-28", at(d, "requirements", req_id, "source", i), f"source {source!r} is not `Ref clause`")
            elif ref not in applies:
                findings.add("DC-28", at(d, "requirements", req_id, "source", i), f"{ref} is no instrument of 01.02 §2.1–2.4")
            elif applies[ref] == "no":
                findings.add("DC-28", at(d, "requirements", req_id, "source", i), f"{ref} has Applies = no")
        for i, part in enumerate(req.part11):
            if not PART11_RE.match(part):
                findings.add("DC-28", at(d, "requirements", req_id, "part11", i), f"Part 11 {part!r} is not `§11.…`")


def check_coverage(docs: list[Loaded], findings: Findings) -> None:
    """DC-28: Source clause -> 02.90 clause -> requirement, in both directions; every applicable instrument has a section."""
    coverage_doc = by_id(docs).get("02.90")
    if coverage_doc is None or not isinstance(coverage_doc.doc, Coverage):
        return
    known = instruments(docs)
    table: dict[str, dict[str, tuple[int, set[str], set[str]]]] = {}
    for ref, cov in coverage_doc.doc.coverage.items():
        if ref not in known:
            findings.add("DC-28", at(coverage_doc, "coverage", ref), f"{ref} is no instrument of 01.02 §2")
        rows = table.setdefault(ref, {})
        for i, c in enumerate(cov.clauses):
            key = norm_clause(c.clause)
            if key in rows:
                findings.add("DC-28", at(coverage_doc, "coverage", ref, "clauses", i), f"clause {ref} {key!r} listed twice")
            reqs = set(getattr(c.disposition, "creates", []) or getattr(c.disposition, "covered_by", []))
            reason = getattr(c.disposition, "no_edc_obligation", None) or getattr(c.disposition, "out_of_intended_use", "")
            # * a reason that names a requirement disposes the clause to it as well
            named = {m.group(1) for m in REF_RE.finditer(reason) if m.group(1).startswith("REQ-")}
            rows[key] = (i, reqs, named)
    for ref, (_, _, instrument) in known.items():
        if instrument.applies != "no" and ref not in table:
            findings.add("DC-28", coverage_doc.path, f"no section for {ref} (Applies = {instrument.applies})")
    sources: dict[str, set[tuple[str, str]]] = {}
    for d, req_id, req in requirements(docs):
        for i, source in enumerate(req.source):
            ref, _, clause = source.partition(" ")
            key = norm_clause(clause)
            sources.setdefault(req_id, set()).add((ref, key))
            row = table.get(ref, {}).get(key)
            where = at(d, "requirements", req_id, "source", i)
            if row is None:
                findings.add("DC-28", where, f"{req_id}: clause {ref} {key!r} has no row in 02.90")
            elif req_id not in row[1] | row[2]:
                findings.add("DC-28", where, f"{req_id}: 02.90 clause {ref} {key!r} does not dispose to it")
    for ref, rows in table.items():
        for key, (i, reqs, _) in rows.items():
            for req_id in sorted(reqs):
                if req_id not in sources:
                    findings.add("DC-28", at(coverage_doc, "coverage", ref, "clauses", i), f"{req_id} is no requirement in 02")
                elif (ref, key) not in sources[req_id]:
                    findings.add("DC-28", at(coverage_doc, "coverage", ref, "clauses", i),
                                 f"{req_id} does not list {ref} {key} as Source")


def risk_rows(docs: list[Loaded]):
    """(document, location, RSK, row, kind) for every risk in 03."""
    for d in docs:
        doc = d.doc
        if isinstance(doc, RiskAssessment):
            for rsk, r in doc.risks.items():
                yield d, ("risks", rsk), rsk, r, "fra"
        elif isinstance(doc, GenericDocument) and d.nn == "03":
            for s_i, section in enumerate(doc.sections):
                for b_i, block in enumerate(section.blocks):
                    if isinstance(block, DpiaRisksBlock):
                        for rsk, r in block.dpia_risks.items():
                            yield d, ("sections", s_i, "blocks", b_i, "dpia_risks", rsk), rsk, r, "qp"
                    elif isinstance(block, IsraRisksBlock):
                        for rsk, r in block.isra_risks.items():
                            yield d, ("sections", s_i, "blocks", b_i, "isra_risks", rsk), rsk, r, "qp"


def priority(s: str, p: str, d: str) -> str | None:
    cls = RISK_CLASS.get((s, p))
    return None if cls is None else RISK_PRIORITY.get((cls, d))


def qp_evaluation(p: str, s: str) -> str:
    return "acceptable" if (p, s) in QP_ACCEPTABLE else "not acceptable"


def check_risks(docs: list[Loaded], findings: Findings) -> None:
    """DC-28: RSK IDs unique, ratings follow the matrices of 03.00, controls are requirements of 02."""
    req_ids = {req_id for _, req_id, _ in requirements(docs)}
    seen: dict[str, str] = {}
    for d, loc, rsk, r, kind in risk_rows(docs):
        where = at(d, *loc)
        if rsk in seen:
            findings.add("DC-28", where, f"duplicate {rsk} (also {seen[rsk]})")
        seen[rsk] = where
        if kind == "fra":
            expected = priority(r.s, r.p, r.d)
            if r.priority != expected:
                findings.add("DC-28", where, f"priority {r.priority!r}; Figure 11.5 gives {expected!r}")
            expected = priority(r.s, r.p_res, r.d_res)
            if r.residual != expected:
                findings.add("DC-28", where, f"residual {r.residual!r}; Figure 11.5 gives {expected!r}")
            if r.residual == "High":
                findings.add("DC-28", where, "residual priority High is not acceptable (03.00)")
            if r.priority in ("High", "Medium") and not r.controls:
                findings.add("DC-28", where, f"priority {r.priority} without a control")
        else:
            if r.evaluation != qp_evaluation(r.p, r.s):
                findings.add("DC-28", where, f"evaluation {r.evaluation!r}; matrix gives {qp_evaluation(r.p, r.s)!r}")
            if r.residual != qp_evaluation(r.p_res, r.s_res):
                findings.add("DC-28", where, f"residual {r.residual!r}; matrix gives {qp_evaluation(r.p_res, r.s_res)!r}")
            if r.evaluation == "not acceptable" and not r.controls:
                findings.add("DC-28", where, "not acceptable risk without a control")
        for req_id in r.controls:
            if req_id not in req_ids:
                findings.add("DC-28", where, f"control {req_id} is no requirement in 02")


def check_unique_ids(docs: list[Loaded], findings: Findings) -> None:
    seen: dict[str, str] = {}
    for d in docs:
        key = d.doc_id if d.instance is None else f"{d.doc_id}_{d.instance}"
        if key in seen:
            findings.add("DC-04", d.path, f"duplicate ID {key} (also {seen[key]})")
        seen[key] = str(d.path)


# ---------------------------------------------------------------- run


def run_checks() -> int:
    findings = Findings()
    check_tree(findings)
    loaded = collect()
    decisions = load_open_decisions()
    check_schema(loaded + ([decisions] if decisions else []), findings)
    check_schemas_current(findings)
    docs = [d for d in loaded if d.doc is not None]
    check_category_definitions(loaded, findings)
    check_unique_ids(docs, findings)
    known_open = set(decisions.doc.decisions) if decisions is not None and decisions.doc is not None else None
    index = build_index(loaded, decisions if decisions is not None and decisions.doc is not None else None)
    existing = {d.doc_id for d in loaded if d.doc_id}
    for d in docs:
        check_document(d, findings, known_open)
        check_text(d, findings)
        check_references(d, index, existing, findings)
    if decisions is not None and decisions.doc is not None:
        # * _intern/ is no controlled document: only its references must resolve
        check_references(decisions, index, existing, findings, bare_ids=False)
    check_reserved(docs, existing, findings)
    check_conditions(docs, findings)
    check_requirements(docs, findings)
    check_coverage(docs, findings)
    check_risks(docs, findings)

    if findings:
        print(f"{len(findings)} check(s) failed:")
        for line in findings:
            print(f"  {line}")
        return 1
    print(f"{len(loaded)} document(s) checked. No DC violations.")
    return 0


def main() -> int:
    return run_checks()


if __name__ == "__main__":
    sys.exit(main())
