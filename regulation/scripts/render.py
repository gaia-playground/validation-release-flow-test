"""Render the YAML masters as GFM copies into _export/md/ (04.01 DC-20). The copies are never edited or committed.

Usage: uv run scripts/render.py [path.yaml ...]
Without arguments, every controlled document, the index 00.00 and _intern/open_decisions.yaml are rendered.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

from model import (
    ROOT,
    Coverage,
    DpiaRisksBlock,
    GenericDocument,
    Glossary,
    InScopeBlock,
    InstrumentsBlock,
    IsraRisksBlock,
    Loaded,
    MethodsBlock,
    OpenDecisions,
    RequirementSet,
    RiskAssessment,
    RulesBlock,
    Section,
    TableBlock,
    TextBlock,
    TypesOfUseBlock,
    collect,
    load_open_decisions,
    strings,
)
from refs import INDEX_MD, OPEN_RE, REF_RE, Index, code_free, build_index, heading_text, relative, render_text, walk_sections

EXPORT = ROOT / "_export" / "md"
EMPTY = "–"


def open_ids(loaded: Loaded) -> list[str]:
    """D-nn of every `[[OPEN: D-nn]]` in the document."""
    ids = set()
    for _, text in strings(loaded.raw):
        for m in REF_RE.finditer(code_free(text)):
            if o := OPEN_RE.match(m.group(1).strip()):
                ids.add(o.group(1))
    return sorted(ids)


def approved(loaded: Loaded) -> bool:
    return loaded.doc.state == "Approved" and not open_ids(loaded)


class Renderer:
    def __init__(self, loaded: Loaded, index: Index, all_docs: list[Loaded]):
        self.loaded = loaded
        self.index = index
        self.all_docs = all_docs
        self.md = loaded.md_path

    # ------------------------------------------------------------ primitives

    def text(self, value: str) -> str:
        return render_text(value, self.index, self.md)

    def cell(self, value: str) -> str:
        return self.text(value).replace("|", "\\|")

    def ref(self, target: str) -> str:
        return self.text(f"[[{target}]]")

    def table(self, header: list[str], rows: list[list[str]]) -> list[str]:
        lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        return lines

    def join(self, values: list[str], sep: str = "; ") -> str:
        return sep.join(values) if values else EMPTY

    # ------------------------------------------------------------ envelope

    def envelope(self) -> list[str]:
        doc = self.loaded.doc
        approval = "; ".join(f"{s.name}, {s.date.isoformat(timespec='minutes')}, `{s.commit[:7]}`" for s in doc.approval) or EMPTY
        if doc.state == "Source":
            approval = f"Source; approval and documented evidence through the IMS: {self.cell(doc.qms_record or EMPTY)}"
        return [
            f"# {doc.id} {doc.title}",
            "",
            f"| ID | {doc.id} |",
            "|---|---|",
            f"| State | {doc.state} |",
            f"| Owner | {doc.owner} |",
            f"| Approval | {approval} |",
        ]

    def version_history(self) -> list[str]:
        entries = self.loaded.doc.version_history
        if entries is None:
            return []
        rows = [
            [str(e.version) if e.version is not None else EMPTY, e.date.isoformat() if e.date else EMPTY, self.cell(e.reason)]
            for e in entries
        ]
        return ["## Version history", "", *self.table(["Version", "Date", "Reason"], rows)]

    # ------------------------------------------------------------ blocks

    def block(self, block) -> list[str]:
        if isinstance(block, TextBlock):
            return self.text(block.text).split("\n")
        if isinstance(block, TableBlock):
            t = block.table
            return self.table(
                [self.cell(h) for h in t.columns.values()],
                [[self.cell(row[k]) for k in t.columns] for row in t.rows],
            )
        if isinstance(block, InScopeBlock):
            return self.table(
                ["ID", "Status", "Document", "Purpose"],
                [
                    [self.ref(r.id) if r.status == "present" else self.cell(r.id), r.status, f"`{r.document}`", self.cell(r.purpose)]
                    for r in block.in_scope
                ],
            )
        if isinstance(block, TypesOfUseBlock):
            return self.table(
                ["Type of use", self.cell("Condition (wording used in [[01.02]], `02`)"), "GxP", self.cell("Instruments ([[01.02]])")],
                [[self.cell(t.type_of_use), f"`{t.condition}`", t.gxp, self.cell(t.instruments)] for t in block.types_of_use],
            )
        if isinstance(block, InstrumentsBlock):
            return self.table(
                ["Ref", "Instrument", "Applies", "Condition", "Sections / rationale"],
                [
                    [f'<a id="{ref}"></a>{ref}', self.cell(i.instrument), i.applies, self.cell("; ".join(i.condition)), self.cell(i.rationale)]
                    for ref, i in block.instruments.items()
                ],
            )
        if isinstance(block, MethodsBlock):
            return self.table(
                ["Ref", "Method", "Governs"],
                [[f'<a id="{ref}"></a>{ref}', self.cell(m.method), self.cell(m.governs)] for ref, m in block.methods.items()],
            )
        if isinstance(block, RulesBlock):
            return self.table(
                ["ID", "Rule", "Enforced by"],
                [[f'<a id="{dc}"></a>**{dc}**', self.cell(r.text), ", ".join(r.enforced_by)] for dc, r in block.rules.items()],
            )
        if isinstance(block, DpiaRisksBlock):
            header = ["ID", "Processing", "Hazard", "Root cause", "Harm", "P", "S", "Evaluation", "Controls", "New risks", "P'", "S'", "Residual"]
            return self.table(header, [
                [f'<a id="{rid}"></a>{rid}', self.cell(r.processing), self.cell(r.hazard), self.cell(r.root_cause), self.cell(r.harm),
                 r.p, r.s, r.evaluation, self.controls(r.controls), self.cell(r.new_risks), r.p_res, r.s_res, r.residual]
                for rid, r in block.dpia_risks.items()
            ])
        if isinstance(block, IsraRisksBlock):
            header = ["ID", "Asset", "Threat", "Root cause", "Harm", "P", "S", "Evaluation", "Treatment", "Annex A", "Controls", "P'", "S'", "Residual"]
            return self.table(header, [
                [f'<a id="{rid}"></a>{rid}', self.cell(r.asset), self.cell(r.threat), self.cell(r.root_cause), self.cell(r.harm),
                 r.p, r.s, r.evaluation, r.treatment, self.cell(r.annex_a), self.controls(r.controls), r.p_res, r.s_res, r.residual]
                for rid, r in block.isra_risks.items()
            ])
        raise TypeError(f"unknown block {type(block).__name__}")

    def controls(self, req_ids: list[str]) -> str:
        return self.join([self.ref(r) for r in req_ids])

    def section(self, section: Section, level: int) -> list[str]:
        out = ["#" * level + " " + self.text(heading_text(section))]
        for block in section.blocks:
            out += ["", *self.block(block)]
        for sub in section.sections:
            out += ["", *self.section(sub, level + 1)]
        return out

    # ------------------------------------------------------------ document types

    def render(self) -> str:
        doc = self.loaded.doc
        if isinstance(doc, OpenDecisions):
            lines = self.open_decisions()
        else:
            lines = self.envelope()
            if getattr(doc, "intro", None):
                lines += ["", *self.text(doc.intro).split("\n")]
            lines += self.body()
            if doc.version_history is not None:
                lines += ["", *self.version_history()]
            if doc.approval:
                lines += ["", *self.signatures()]
        return "\n".join(lines) + "\n"

    def signatures(self) -> list[str]:
        rows = [
            [s.name, f"`{s.account}`", s.date.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), f"`{s.commit}`"]
            for s in self.loaded.doc.approval
        ]
        return [
            "## Signatures",
            "",
            "Each signature is an approval of this document as it is at the approved commit (04.01 DC-10).",
            "",
            *self.table(["Name", "GitHub account", "Approved at", "Approved commit"], rows),
        ]

    def body(self) -> list[str]:
        doc = self.loaded.doc
        out: list[str] = []
        if isinstance(doc, GenericDocument):
            for section in doc.sections:
                out += ["", *self.section(section, 2)]
            if self.loaded.is_folder_definition:
                out += ["", "## Documents", "", *self.documents_block()]
        elif isinstance(doc, RequirementSet):
            out += ["", *self.requirements(doc)]
        elif isinstance(doc, RiskAssessment):
            out += ["", *self.table(
                ["ID", "Hazard", "Harm", "S", "P", "D", "Priority", "Controls", "P'", "D'", "Residual"],
                [[f'<a id="{rid}"></a>{rid}', self.cell(r.hazard), self.cell(r.harm), r.s, r.p, r.d, r.priority,
                  self.controls(r.controls), r.p_res, r.d_res, r.residual] for rid, r in doc.risks.items()],
            )]
        elif isinstance(doc, Coverage):
            for ref, cov in doc.coverage.items():
                out += ["", f"## {ref}", "", *self.text(cov.intro).split("\n"), ""]
                out += self.table(["Clause", "Obligation", "Disposition"], [
                    [self.cell(c.clause), self.cell(c.obligation), self.disposition(c.disposition)] for c in cov.clauses
                ])
        elif isinstance(doc, Glossary):
            for term, t in doc.terms.items():
                out += ["", f"## {term}", "", *self.text(t.definition).split("\n"), f"Source: {self.text(t.source)}"]
        return out

    def requirements(self, doc: RequirementSet) -> list[str]:
        risks = risks_by_requirement(self.all_docs)
        rows = []
        for rid, r in doc.requirements.items():
            type_ = r.type if not r.procedure else f"procedure ({', '.join(self.ref(p) for p in r.procedure)})"
            source = "; ".join(self.cell(source_link(s)) for s in r.source)
            risk = self.join([self.ref(k) for k in sorted(risks.get(rid, ()))], ", ")
            rows.append([f'<a id="{rid}"></a>{rid}', self.cell(r.text), type_, self.cell("; ".join(r.condition)), source,
                         self.join(r.part11), risk])
        return self.table(["ID", "Requirement", "Type", "Condition", "Source", "Part 11", "Risk"], rows)

    def disposition(self, d) -> str:
        if hasattr(d, "creates"):
            return ", ".join(self.ref(r) for r in d.creates)
        if hasattr(d, "covered_by"):
            return "covered by " + ", ".join(self.ref(r) for r in d.covered_by)
        if hasattr(d, "no_edc_obligation"):
            return "no EDC obligation: " + self.cell(d.no_edc_obligation)
        return "out of intended use: " + self.cell(d.out_of_intended_use)

    def documents_block(self) -> list[str]:
        folder_docs = [d for d in self.all_docs if d.nn == self.loaded.nn and d.doc is not None]
        return ["<!-- contents:start -->", *documents_table(folder_docs, self.md), "<!-- contents:end -->"]

    def open_decisions(self) -> list[str]:
        doc = self.loaded.doc
        return [
            f"# {doc.title}", "", *self.text(doc.intro).split("\n"), "",
            *self.table(["ID", "Question", "Why it matters", "Decided by", "Status"], [
                [f'<a id="{d}"></a>{d}', self.cell(x.question), self.cell(x.why), self.cell(x.decided_by), x.status]
                for d, x in doc.decisions.items()
            ]),
        ]


def source_link(source: str) -> str:
    """`ISO14155 §7.8.3 d)` -> `[[ISO14155]] §7.8.3 d)`."""
    ref, _, clause = source.partition(" ")
    return f"[[{ref}]] {clause}"


def risks_by_requirement(all_docs: list[Loaded]) -> dict[str, set[str]]:
    """REQ -> RSK that name it as control (DC-28); the Risk column of 02 is derived from 03."""
    out: dict[str, set[str]] = {}

    def add(rsk: str, controls: list[str]) -> None:
        for req in controls:
            out.setdefault(req, set()).add(rsk)

    for d in all_docs:
        doc = d.doc
        if isinstance(doc, RiskAssessment):
            for rsk, r in doc.risks.items():
                add(rsk, r.controls)
        elif isinstance(doc, GenericDocument):
            for section in walk_sections(doc.sections):
                for block in section.blocks:
                    if isinstance(block, DpiaRisksBlock):
                        for rsk, r in block.dpia_risks.items():
                            add(rsk, r.controls)
                    elif isinstance(block, IsraRisksBlock):
                        for rsk, r in block.isra_risks.items():
                            add(rsk, r.controls)
    return out


def documents_table(docs: list[Loaded], from_md: Path) -> list[str]:
    lines = [
        "| ID | Document | Title | State | Owner | Open decisions |",
        "|---|---|---|---|---|---|",
    ]
    decisions = relative(Path("_intern/open_decisions.md"), from_md)
    for d in docs:
        rel = relative(d.md_path, from_md)
        ids = open_ids(d)
        open_str = ", ".join(f"[{i}]({decisions}#{i})" for i in ids) if ids else EMPTY
        lines.append(f"| {d.doc_id} | [`{rel}`]({rel}) | {d.doc_id} {d.doc.title} | {d.doc.state} | {d.doc.owner} | {open_str} |")
    if not docs:
        lines.append("| – | – | – | – | – | – |")
    return lines


def render_index(docs: list[Loaded]) -> str:
    valid = [d for d in docs if d.doc is not None]
    return "\n".join([
        "# 00.00 Index",
        "",
        "Generated by `uv run scripts/render.py`. Do not edit by hand.",
        "",
        *documents_table(valid, INDEX_MD),
        "",
        f"{len(valid)} controlled document(s), {sum(approved(d) for d in valid)} approved.",
        "",
    ])


def render_all(only: list[Path] | None = None) -> list[Path]:
    docs = collect()
    decisions = load_open_decisions()
    broken = [d for d in docs + ([decisions] if decisions else []) if d.doc is None]
    if broken:
        for d in broken:
            for line, msg in d.errors:
                print(f"{d.path}:{line}: {msg}", file=sys.stderr)
        sys.exit("invalid documents; run uv run scripts/check_documents.py")
    index = build_index(docs, decisions)
    targets = docs + ([decisions] if decisions else [])
    if only:
        wanted = {p.resolve() for p in only}
        targets = [d for d in targets if (ROOT / d.path).resolve() in wanted]
    written = []
    for d in targets:
        out = EXPORT / d.md_path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(Renderer(d, index, docs).render(), encoding="utf-8")
        written.append(out)
    if not only:
        out = EXPORT / INDEX_MD
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_index(docs), encoding="utf-8")
        written.append(out)
    return written


def main(argv: list[str]) -> int:
    for out in render_all([Path(a) for a in argv] or None):
        print(out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
