# Security review 04, cycle 1

Status: clean

I reviewed ticket 04 (`app/orchestrator/charts.py`, `tests/test_charts.py`) against threats R6, R7 and R9 of the threat model (boundary F8: `rapport.md` → analysis of the chart blocks). The only entry point is the `markdown` text, written by the agent, passed to `expand_charts`. Every mitigation that falls to the pure core exists and has a test. The R6 limits are the source size checked before parsing, `MAX_CHARTS`, series, points, labels, title, and values bounded with no `OverflowError`. The R7 controls are Pydantic only, `extra="forbid"` and strict types. The R9 controls are the fixed alt text, escaping of all ASCII punctuation, and refusal reasons made of fixed sentences plus filtered paths. `tests/test_charts.py` passes (130 tests) and the working tree is unchanged.

Adversarial probes run, all without exception:
- JSON nested 19,000 levels deep, an integer of 19,900 digits, a float of 19,000 digits, a BOM and a lone surrogate: all refused as "JSON invalide".
- NUL in the title: refused.
- Labels `a|b`, `<script>`, `[x](http://e)`, `&amp;`, `{=typst}`, `$x$`, `@cite`, a backslash, backticks: all escaped.
- 1,000,000 lines in an unclosed fence: 0.13 s, linear.
- 150,000 valid blocks: 0.2 s, 10 images.

No finding is blocking.

## Sécurité
- [minor] [hardening] `app/orchestrator/charts.py`, `expand_charts`: `nonce` is not validated. `nonce="../../x"` gives the image name `.graphiques-../../x/1.png`. Today the nonce comes only from `secrets.token_hex(16)` (ticket 05), never from the agent, so there is no attack path. Fix: refuse any nonce that does not match `^[0-9a-f]{32}$` (`ValueError`), to protect future callers.
- [minor] [hardening] `charts.py`, `_reason`/`_path`: a field key written by the agent is copied, filtered to `[A-Za-z0-9_.]`, into the Markdown produced by the server and into the notes. `{"__a__": 1}` gives `champ inconnu (__a__)`, which pandoc renders as bold. The effect is only emphasis (no link, no HTML, at most 3 × 40 characters). Fix: also escape `_` (`_escape(path)`) in the Markdown message.
- [minor] [cost] `charts.py`, `expand_charts`: the number of notes is still unbounded (150,000 blocks give 150,000 notes, measured in 0.2 s). Already noted in reviews 04-1 and 04-2. Bound `chart_notes` in `review_material` (ticket 06) before they reach the judge's prompt (R11).
- [minor] [hardening] `charts.py:29`: format characters (`Cf`, U+200B, U+202E) are accepted. A title made of a single U+200B passes as non-empty. The effect is visual only (already noted in 04-1 and 04-2).
- [minor] [hardening] JSON with a duplicate key (`"type":"bar","type":"pie"`) is accepted, and the last value wins. There is no attack path, because the validated spec is the only thing drawn and shown in the table.

## Open questions
1. Should `expand_charts` validate the format of `nonce`? Recommendation: yes, in one line at ticket 05 (the first caller), with a refusal test. Not needed for ticket 04.
2. Bounding the notes: same recommendation as reviews 04-1 and 04-2. Keep one note per block in `expand_charts` (criterion 4) and truncate the list in `review_material` (ticket 06).
