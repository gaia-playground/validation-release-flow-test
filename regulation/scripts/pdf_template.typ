// Typst-Template für pandoc (-t pdf --pdf-engine=typst).
// Variablen werden von scripts/render_pdf.py per -M gesetzt:
//   source_path, commit, state, rendered_at

// --- pandoc-Kompatibilität (aus dem pandoc-Standardtemplate) ---
#set terms(hanging-indent: 1.5em)
#let horizontalRule = line(start: (25%, 0%), end: (75%, 0%))
#let divider = if "divider" in std { divider } else { horizontalRule }
#show figure.where(kind: table): set figure.caption(position: top)
#show figure.where(kind: image): set figure.caption(position: bottom)

// --- Dokumentmetadaten ---
#let state = "$state$"
#let approved = state == "Approved"

// --- Seite ---
#set page(
  paper: "a4",
  margin: (x: 2cm, top: 2.4cm, bottom: 2.4cm),
  header: text(8pt, fill: gray)[
    GAIA EDC – edc-regulation
    #h(1fr)
    #raw("$doc_id$")
    #h(0.6em)
    #raw("$source_path$")
  ],
  footer: context text(8pt, fill: gray)[
    Controlled copy – master is Git. Source commit #raw("$commit$"), state #state, rendered $rendered_at$.
    #h(1fr)
    Page #counter(page).display("1 / 1", both: true)
  ],
  background: if approved { none } else {
    place(center + horizon, rotate(-35deg,
      stack(spacing: 0.4em,
        text(110pt, weight: "bold", fill: rgb("#f3d6d6"))[#if state == "Source" [SOURCE] else [DRAFT]],
        text(22pt, fill: rgb("#f3d6d6"))[#if state == "Source" [approval and evidence through the IMS] else [not approved – not for use]],
      )
    ))
  },
)

// --- Typografie ---
#set text(size: 10pt, lang: "en")
#set par(justify: false)
#show heading.where(level: 1): set text(16pt)
#show heading.where(level: 2): set text(13pt)
#show heading.where(level: 3): set text(11pt)
#show heading: set block(above: 1.4em, below: 0.8em)
// ! Signaturen (render.py) stehen geschlossen auf der letzten Seite
#show heading.where(level: 2): it => if it.body == [Signatures] { pagebreak(weak: true) + it } else { it }
#show link: set text(fill: rgb("#1a4d80"))

// --- Tabellen ---
// ! pandoc packt jede Tabelle in ein figure; figures brechen sonst nicht um und laufen über den Seitenrand
#show figure.where(kind: table): set block(breakable: true)
#show figure.where(kind: table): set align(left)
#set table(inset: 5pt, stroke: 0.4pt + luma(170))
#show table: set text(8.5pt)
#show table.cell.where(y: 0): set text(weight: "bold")

$body$
