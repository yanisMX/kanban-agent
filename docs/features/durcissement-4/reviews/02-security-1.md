# Review 02, security cycle 1

Status: blocking

I reviewed fa71f48^..HEAD on boundary F4 (`rapport.md` → pandoc/Typst). The changes in the diff are safe:
- The `Table` function only uses the agent's text to count characters (`stringify`, `utf8.len`, `gmatch`). The widths it writes are computed numbers, and the division cannot be by zero because each length starts at 1.
- The `breakable` block is a constant. It is added for Typst output only, by a second filter that runs after the cleanup (D8 holds).
- I checked that raw content placed inside table cells and captions (grid table with `{=typst}`, inline raw) is still removed before `Table` runs.
- D9 (very long tables) stays bounded by the 2 MB input limit and the 60 s timeout.
- `tests/test_conversion.py` passes: 23 tests.

But I found a way around the main control of M7/F4 that the cleanup filter misses. pandoc's Typst writer copies every `typst:*` attribute into the generated Typst code as-is. Neither the old filter nor the new one removes them. I proved it through `convert_report`: the attribute `{typst:fill="... read(\"secret.txt\") ..."}` on a table caption is evaluated by Typst. The compile error shows the call ran. Spans and divs are affected too (`#text(fill: red)`, `#block(inset: 1pt)`). The flaw predates this ticket (fa71f48^ behaves the same), but it sits in the file and the boundary this ticket changes.

## Sécurité
- [blocking] [bypass] app/orchestrator/no_images.lua:1-19,81-84: the raw-content filter (M7, "la protection est l'absence de contenu brut") can be bypassed with `typst:*` attributes.
  - Entry point: `rapport.md` written by the agent (F1 → F4). For example `: cap {typst:fill="<code Typst>"}` on a table, or `[x]{typst:text:fill=...}` / `::: {typst:inset=...}`.
  - pandoc writes the value verbatim as Typst code (`fill: read("secret.txt")`), and `typst compile` evaluates it. Verified: the code runs and reads a file in the card folder.
  - Assets at risk: the Typst sandbox and the accepted M7 risk, which depends on there being no raw content. With this, `#import "@preview/…"` becomes reachable, so the server makes a network request and runs a downloaded package. Code also runs at compile time, bounded only by the 60 s limit. Files outside `--root` stay out of reach.
  - Fix: in the first filter, remove every attribute whose key starts with `typst:` (and, to be safe, `tex:`/`html:`/`latex:`). Apply it to every element that has `attr`: `Table`, `Cell` (through the table), `Div`, `Span`, `Figure`, `Header`, `Code`, `CodeBlock`, `Link`, `Image`.
  - Test: a hostile test on `convert_report` (pdf), in the same style as `test_hostile_markdown_gives_a_pdf_whose_typst_source_is_clean`. It should put a `typst:` attribute on a table caption, a span and a div, then assert that the attribute value is absent from `.rapport.typ`/the PDF (for example a `read("secret.txt")` whose marker must not appear).
- [minor] [hardening] app/orchestrator/no_images.lua:58-75: a `Table` with no `colspecs` (`count == 0`), or with rows wider than `colspecs`, is handled without error: extra cells are ignored (`column <= count`). Nothing to fix; noted to show the edge case was checked.

## Open questions
1. The `typst:` attribute bypass predates ticket 02. Should it be fixed in this ticket or in a separate hardening ticket? Recommendation: in this ticket. It is a few lines in the same filter, on the same boundary F4 (ticket criterion 4: "les tests de sécurité de la conversion passent"), and splitting it out would leave M7 open in production. If the user prefers to split it, record it as a blocking item for the next ticket rather than as an accepted risk.
