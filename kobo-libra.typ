// Kobo Libra B&W (7-inch monochrome e-reader) Typst header template for Pandoc.
// Intended to be passed via:
//   pandoc "<input>.md" -o "<output>.pdf" --pdf-engine=typst --include-in-header="<path>/kobo-libra.typ"
//
// Display geometry: 107.0mm x 142.2mm with 5.5mm margins on all four sides
// (printable area: 96.0mm x 131.2mm).

#let _kobo-apply-styles(
  lang: "en",
  region: "US",
  sectionnumbering: none,
  pagenumbering: none,
  cols: 1,
  doc,
) = {
  // 1. Page geometry for 7-inch Kobo Libra B&W display
  // Keep 5.5mm bottom margin for Markdown (no page numbers); add breathing room for numbered LaTeX papers.
  let bottom-margin = if pagenumbering != none { 8.5mm } else { 5.5mm }
  set page(
    width: 107.0mm,
    height: 142.2mm,
    margin: (top: 5.5mm, bottom: bottom-margin, left: 5.5mm, right: 5.5mm),
    fill: rgb("#ffffff"),
    numbering: pagenumbering,
    columns: cols,
  )

  // 2. Crisp monochrome typography: 10pt pure black ink on pure white
  set text(
    font: ("New Computer Modern", "Libertinus Serif"),
    size: 10pt,
    fill: rgb("#000000"),
    lang: lang,
    region: region,
    hyphenate: true,
  )

  // Comfortable paragraph rhythm for e-ink reading
  set par(
    justify: true,
    leading: 0.7em,
    spacing: 0.95em,
    first-line-indent: 0pt,
  )

  // 3. Clean mathematical typography (auto-scale oversized display equations to fit printable width,
  //    keeping equation numbers (N) at full native 10pt size)
  show math.equation: set text(
    font: ("New Computer Modern Math",),
    fill: rgb("#000000"),
  )
  set math.equation(number-align: right + horizon)
  show math.equation.where(block: true): it => layout(bounds => {
    let sz = measure(it)
    if sz.width > bounds.width {
      if it.numbering != none {
        let num-text = context numbering(it.numbering, ..counter(math.equation).at(it.location()))
        let num-box = block(inset: (left: 4pt), text(size: 10pt, num-text))
        let avail = bounds.width - measure(num-box).width - 4pt
        let body-only = math.equation(block: true, numbering: none, it.body)
        let bsz = measure(body-only)
        let ratio = if bsz.width > avail and bsz.width > 0pt { (avail / bsz.width) * 100% } else { 100% }
        block(
          width: 100%,
          above: 0.8em,
          below: 0.8em,
          breakable: false,
          grid(
            columns: (1fr, auto),
            align: (center + horizon, right + horizon),
            column-gutter: 4pt,
            scale(x: ratio, y: ratio, reflow: true, body-only),
            num-box,
          ),
        )
      } else {
        let ratio = (bounds.width / sz.width) * 100%
        block(
          width: 100%,
          above: 0.8em,
          below: 0.8em,
          breakable: false,
          align(center, scale(x: ratio, y: ratio, reflow: true, it)),
        )
      }
    } else {
      block(
        width: 100%,
        above: 0.8em,
        below: 0.8em,
        breakable: true,
        align(center, it),
      )
    }
  })

  // 4. Headings: clear hierarchy, pure black, never orphaned at page bottom
  set heading(numbering: sectionnumbering)
  show heading.where(level: 4): set heading(numbering: none)
  show heading.where(level: 5): set heading(numbering: none)
  show heading: it => {
    set par(justify: false, leading: 0.55em)
    set text(fill: rgb("#000000"), weight: "bold", hyphenate: false)
    let size = if it.level == 1 {
      1.32em
    } else if it.level == 2 {
      1.16em
    } else if it.level == 3 {
      1.05em
    } else {
      1.0em
    }
    let above = if it.level == 1 { 1.15em } else { 0.9em }
    let below = if it.level == 1 { 0.55em } else { 0.45em }
    block(above: above, below: below, sticky: true, text(size: size, it))
  }

  // 5. Links & cross-references: pure black; underline external URLs only (not internal figure/eq refs)
  show link: it => if type(it.dest) == location or type(it.dest) == label {
    text(fill: rgb("#000000"), it)
  } else {
    underline(stroke: 0.4pt + rgb("#000000"), offset: 1.5pt, text(fill: rgb("#000000"), it))
  }
  show ref: set text(fill: rgb("#000000"))

  // 6. Blockquotes, lists, and horizontal rules
  show quote.where(block: true): it => block(
    width: 100%,
    inset: (left: 7pt, y: 3pt),
    stroke: (left: 1.5pt + rgb("#000000")),
    above: 0.75em,
    below: 0.75em,
    breakable: true,
    it.body,
  )
  set list(indent: 0.8em, body-indent: 0.45em, spacing: 0.45em)
  set enum(indent: 0.8em, body-indent: 0.45em, spacing: 0.45em)
  set line(stroke: 0.5pt + rgb("#000000"))

  // 7. Code (inline and fenced blocks): monochrome, wrapped cleanly within 96mm
  set raw(theme: none)
  show raw: set text(
    font: ("DejaVu Sans Mono",),
    fill: rgb("#000000"),
  )
  show raw.where(block: false): set text(size: 8.5pt)
  show raw.where(block: true): it => {
    set par(justify: false, leading: 0.55em)
    set text(size: 7.8pt, fill: rgb("#000000"), hyphenate: false)
    // Allow soft breaks inside very long unbroken tokens (URLs, paths, identifiers)
    show regex("\S{28,}"): tok => tok.text.clusters().join(sym.zws)
    block(
      width: 100%,
      inset: 5pt,
      radius: 1.5pt,
      stroke: 0.5pt + rgb("#000000"),
      fill: rgb("#ffffff"),
      above: 0.75em,
      below: 0.75em,
      breakable: true,
      it,
    )
  }

  // 8. Tables: allow multi-page breaking inside Pandoc figures, compact padding, crisp rules
  show figure.where(kind: table): set block(breakable: true)
  set table.cell(breakable: false)
  set table(
    inset: (x: 2.8pt, y: 3pt),
    stroke: 0.4pt + rgb("#000000"),
    align: left,
  )
  show table: it => {
    set par(justify: false, leading: 0.48em)
    set text(size: 7.8pt, fill: rgb("#000000"), hyphenate: true)
    show raw: set text(size: 7.2pt)
    it
  }
  show table.cell.where(y: 0): set text(weight: "bold")

  // 9. Images, figures, subfigures & algorithms: crisp numbering without inflating global counter
  set image(width: auto)
  let _subfig-num(_) = {
    let parent = counter(figure.where(kind: image)).get().first()
    let sub = counter(figure.where(kind: "kobo-subfig")).get().first()
    str(parent) + numbering("a", sub)
  }
  show figure.where(kind: "kobo-subfig"): set figure(supplement: [Figure], numbering: _subfig-num)
  show figure.where(kind: "kobo-subfig"): set block(breakable: false, below: 0.8em)
  show figure.where(kind: "kobo-subfig"): set image(width: 88%)
  show figure.where(kind: "kobo-alg"): set block(breakable: true, above: 0.9em, below: 0.9em)
  show figure.where(kind: "kobo-alg"): set figure.caption(position: top)
  show figure.where(kind: "kobo-alg"): it => {
    set text(size: 8.6pt)
    set par(leading: 0.5em, spacing: 0.35em)
    show figure.caption: cap => block(
      width: 100%,
      inset: (bottom: 0.25em),
      stroke: (bottom: 0.5pt + rgb("#000000")),
      align(left)[
        #strong[#cap.supplement #context cap.counter.display(cap.numbering):] #cap.body
      ],
    )
    it
  }
  show ref: it => {
    if it.element != none and it.element.func() == figure and it.element.kind == "kobo-subfig" {
      let loc = it.element.location()
      let parent = counter(figure.where(kind: image)).at(loc).first()
      let sub = counter(figure.where(kind: "kobo-subfig")).at(loc).first()
      link(loc)[Figure #parent#numbering("a", sub)]
    } else {
      it
    }
  }

  doc
}

// Override Pandoc's default `conf(...)` (injected right after `--include-in-header`)
// so Pandoc's default US-Letter/11pt page setup cannot overwrite Kobo Libra settings.
#let conf(
  title: none,
  subtitle: none,
  authors: (),
  keywords: (),
  date: none,
  abstract-title: none,
  abstract: none,
  thanks: none,
  cols: 1,
  margin: none,
  paper: none,
  lang: "en",
  region: "US",
  font: none,
  fontsize: 10pt,
  mathfont: none,
  codefont: none,
  linestretch: 1,
  sectionnumbering: none,
  linkcolor: none,
  citecolor: none,
  filecolor: none,
  pagenumbering: none,
  ..rest,
  doc,
) = {
  set document(
    title: title,
    keywords: keywords,
  )
  set document(
    author: authors
      .filter(author => author.at("name", default: none) != none)
      .map(author => content-to-string(author.name))
      .join(", ", last: " & "),
  ) if authors != none and authors != () and authors.any(author => author.at("name", default: none) != none)

  show: _kobo-apply-styles.with(
    lang: lang,
    region: region,
    sectionnumbering: sectionnumbering,
    pagenumbering: pagenumbering,
    cols: cols,
  )

  let has-header = (
    title != none
      or (authors != none and authors != () and authors != [])
      or date != none
      or abstract != none
  )

  if has-header {
    block(below: 0.9em, width: 100%)[
      #if title != none {
        align(center, block(below: 0.35em)[
          #text(weight: "bold", size: 1.25em, hyphenate: false)[#title #if thanks != none {
              footnote(thanks, numbering: "*")
              counter(footnote).update(n => n - 1)
            }]
          #(
            if subtitle != none {
              parbreak()
              text(weight: "bold", size: 1.08em, hyphenate: false)[#subtitle]
            }
          )
        ])
      }

      #if authors != none and authors != () and authors != [] {
        let count = authors.len()
        let ncols = calc.min(count, 2)
        let nrows = calc.ceil(count / ncols)
        block(below: 0.45em)[
          #for r in range(nrows) {
            let start = r * ncols
            let end = calc.min(start + ncols, count)
            let row-authors = authors.slice(start, end)
            let row-cols = if row-authors.len() == 1 { (1fr,) } else { (1fr,) * row-authors.len() }
            grid(
              columns: row-cols,
              gutter: 0.5em,
              ..row-authors.map(author => align(center)[
                #if author.at("name", default: none) != none [#text(size: 9pt)[#author.name]]
                #if author.at("affiliation", default: none) != none and author.affiliation != "" and author.affiliation != [] [ \ #text(size: 8pt)[#author.affiliation]]
                #if author.at("email", default: none) != none and author.email != "" and author.email != [] [ \ #text(size: 8pt)[#author.email]]
              ])
            )
            if r < nrows - 1 { v(0.25em) }
          }
        ]
      }

      #if date != none {
        align(center)[#block(inset: (y: 0.4em))[#text(size: 9pt)[#date]]]
      }

      #if abstract != none {
        block(inset: (x: 0.45em, y: 0.35em), stroke: (y: 0.4pt + rgb("#000000")), breakable: false)[
          #set par(leading: 0.45em, spacing: 0.42em)
          #if abstract-title != none [#box(inset: (right: 0.5em))[#text(weight: "bold", size: 7.9pt)[#abstract-title]]]
          #text(size: 7.9pt)[#abstract]
        ]
      }
    ]
  }

  doc
}
