# Review 02, security cycle 2

Status: clean

Ticket 02 has no blocking security finding. The blocking finding from 02-security-1 (`typst:*` attributes copied into Typst code that gets evaluated) is fixed for everything the Markdown reader can produce.

**Scope.** I reviewed `fa71f48^..HEAD`, focusing on `01bb242..HEAD`, on boundary F4 (`rapport.md` → pandoc/Typst). The files are `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/no_images.lua` and `/Users/yanismohamed/dev/kanban-agent/tests/test_conversion.py`. `conversion.py` is unchanged.

**Threat model.**
- **Asset:** the Typst sandbox, plus the server files and network that a Typst `read` or `#import` could reach.
- **Entry point:** `rapport.md`, written by the agent, which reads untrusted web content.
- **Boundary:** F1 → F4.
- **Threats in scope:** D8 (the constant block brings back raw content) and D9 (a very long table used for denial of service), plus M7 from step 3.

**What I checked.**
- **Typst writer probe.** I ran pandoc 3.14 with the project filter, then typst 0.15.1, on a hostile document. It had `typst:` attributes on:
  - HTML `<span>`/`<div>` (native_spans/native_divs)
  - a link, code, a code block, a header, an image
  - a table caption, an HTML `<table>`/`<td>`, a task list item, a footnote

  No `typst:` value reaches `.typ` as code. I also tried code smuggled through identifiers (`id='x>#read(...)'`), a link URL, a code block language and TeX math (`\text`, `\operatorname`, `\mathrm`). All of it comes out escaped, as `#label("...")`, a percent-encoded `#link`, a string in `upright("...")` or escaped text. The output compiles with no error and no evaluation.
- **D8 holds.** The `breakable` block is constant, Typst output only, and added by a second filter after the cleanup.
- **D9 stays bounded.** The 2 MB input limit, the 60 s timeout with `kill`, and one run at a time still apply. `Table` only counts characters (`stringify`, `utf8.len`, `gmatch`), and each length starts at 1, so there is no division by zero.
- **Tests.** The mitigation has a test, `test_typst_attributes_never_reach_the_typst_source`. It covers a span, a div and a table caption, and asserts on the captured Typst source. Review 02-3 re-ran its mutations. `tests/test_conversion.py` passes: 24 tests.

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/no_images.lua:119-122:
  - The `Cell`, `Row`, `TableHead` and `TableFoot` keys are not element types that pandoc's Lua filters call, so they do nothing. Cell and row attributes inside a `Table` are never cleaned.
  - Today the Markdown reader (`_READ = "markdown"`) cannot set those attributes, and my HTML `<table>`/`<td>` probe was dropped as raw HTML, so there is no realistic path.
  - Fix, if the input format ever changes: inside `Table`, clean `tbl.head`, `tbl.bodies`, `tbl.foot`, every row and every cell. Otherwise, remove the four keys and correct the note in "Changements d'architecture".
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/no_images.lua:24: the attribute prefix list (`typst:`, `tex:`, `latex:`, `html:`) is a deny-list.
  - It holds for the Typst and docx writers of pandoc 3.14. A future pandoc could add a new prefix that writes code.
  - Fix, defense in depth: keep only an allow-list of attribute keys (none are needed for the report), or drop every key that contains `:`.

## Open questions
1. Should the two hardening items be fixed in ticket 02 or later? Recommendation: in a later hardening ticket, together with the absolute floor for column widths carried over from 02-2 and 02-3. Neither can be reached from `rapport.md` today, and the mitigation for M7 holds and is tested.
