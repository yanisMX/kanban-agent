# Review de sécurité 03, cycle 1

Status: clean

I found no blocking security issue in ticket 03. The diff is 04f78c4..611056f, in `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/charts.py` and `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/card_files.py`. The ticket covers threats H2, H7 and H10, and each has a test.
- **H7, nonce:** `expand_charts` now checks its `nonce` first, with `re.fullmatch(r"[0-9a-f]{32}")`. The check runs for both `target` values, even when there is no `chart` block. A bad value raises `ValueError("nonce invalide")`, and the message does not copy the value. In `conversion._convert` (lines 144 to 153), `expand_charts` runs before `.graphiques-<nonce>` is built and before `mkdir`/`rmtree`, so no path chosen by the agent is ever written. All three callers draw the nonce from `secrets.token_hex(16)`, so the new `ValueError` is never raised in practice.
- **H2, cost:** for a block past `MAX_CHARTS`, `_parse` returns at once without parsing JSON, and no note is built. Notes stay at `MAX_CHARTS + 1`. The rewritten Markdown still grows with the input, but `rapport.md` is capped at 2 MB, as before.
- **H10, omission line:** it is a fixed phrase plus a number computed by the server. It copies no text from the agent.
- **Tests:** the eight refused nonces of seam 4, the check that the error does not echo the value, the near-2 MB report and the singular/plural cases are all present. `tests/test_charts.py` and `tests/test_judge_bounds.py` pass (158 tests). I did not replay the F-016 mutations myself; review 03-1 reports all four turn tests red.

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/charts.py:208: the `where` f-string is still built for every block past `MAX_CHARTS`, then thrown away. The cost is O(1) per block and stays under the 2 MB cap on `rapport.md`, so H2 still holds. The fix is to build `where` inside the `number <= MAX_CHARTS` branches.

## Open questions
None.
