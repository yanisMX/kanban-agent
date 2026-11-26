# Review de sécurité 06, cycle 1

Status: clean

I found no blocking defect in ticket 06. I checked the diff `2a37cda..7d464ff`, in `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/conversion.py` and `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/card_files.py`, against threats R5, R10, R11 and R16 and rule R-001.

The untrusted input is `rapport.md`, written by the agent. It follows two paths:
- **Reading for the judge.** `_read_report` opens it with `O_NOFOLLOW`, checks with `fstat` that it is a regular file of 2 MB at most, then cuts it to 50 000 characters.
- **Page rendering.** `render_pages` calls `_convert` → `_pandoc_and_typst`, the same chain and the same pandoc argv as the PDF deliverable. Only the Typst output changes: `--pages 1-10 --ppi 100 --format png`, written to a `TemporaryDirectory` outside the card.

The controls hold:
- The argv is fixed and no shell is used.
- The environment is reduced: no secret, and a `HOME` outside the card.
- `asyncio.timeout` applies and the process is killed when it runs out.
- An `OSError` or `TimeoutError` becomes a `ConversionError`, a subclass of `DeliveryError`, with a fixed message.
- `.rapport.typ` is removed in the `finally`.
- The values `max_pages` and `ppi` are server constants, not inputs.

The R10, R11 and R-001 mitigations are tested in `/Users/yanismohamed/dev/kanban-agent/tests/test_review_material.py`. The tests cover these points:
- nothing is left in the card;
- the PNGs are written outside the card and the temporary folder is removed;
- an `init.lua` or template planted in the card is ignored;
- no secret reaches the Typst environment;
- the process is killed on timeout;
- the limits of 10 pages, 100 ppi, 3 MB per page and 50 000 characters.

The 24 tests pass.

## Sécurité
- [minor] [missing-mitigation] tests/test_review_material.py: no hostile report (`![x](chart.png)` with a planted PNG, `data:`, local URL, raw Typst) goes through `render_pages`. The R5/R10 filter is proven only through `convert_report`. The code path is shared (`_pandoc_and_typst`, unchanged pandoc argv, same `--root`), so there is no realistic gap today. One hostile test through `LocalCardFiles.review_material`, checking that the page holds no planted image, would protect the path from a later fork.
- [minor] [hardening] app/orchestrator/conversion.py, `render_pages`: the 10-page cap comes only from Typst's `--pages 1-<max_pages>`. The list is not cut to `max_pages` on the Python side, and the sort key `int(path.stem[5:])` raises `ValueError` (not caught) if a non-numeric name appears. Only Typst writes to this temporary folder, so this is defense in depth.
- [minor] [hardening] app/orchestrator/conversion.py: `.graphiques-<nonce>/` and `.rapport.typ` are created briefly in the card, and a `.rapport.typ` left by the agent is overwritten and then deleted. No agent runs during rendering (one run at a time), and the agent has no tool that creates a link. This is the same risk as `convert_report`, already accepted.

## Open questions
None.
