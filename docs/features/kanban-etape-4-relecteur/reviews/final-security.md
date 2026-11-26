# Review de sécurité finale, cycle 1

Status: blocking

I reviewed the full feature diff (`33df259..15adecc`) against threats R1 to R17. Status: blocking. Most of the diff is sound:
- The judge has no tools, and only `user` can move a card to "Terminé", from every entry point.
- The retouch cap is in the core.
- The judge's failure causes are fixed phrases.
- Cancellation and restart are handled.
- Charts are drawn in an isolated process that reads no configuration from the card (R-001), and only the server's own images are admitted (exact list, 128-bit nonce).
- `livrable.md` is written with `O_EXCL | O_NOFOLLOW`.

The one blocking finding: the chart notes sent to the judge have no size limit, so R11 does not hold. A `rapport.md` under 2 MB puts 9.4 million characters into the judge's prompt, while the report text itself is cut to 50 000.

## Sécurité
- [blocking] [cost] app/orchestrator/card_files.py:121 (`LocalCardFiles.review_material`): `chart_notes` reaches the judge's prompt (`app/orchestrator/prompts.py:77-81`, `<graphiques>`) with no limit. The report text is cut to 50 000 characters, but the notes are not. The entry point is `rapport.md`, written by the agent (and a web page read by the agent can steer it). The asset at risk is the daily spend: R11 promises that one judgment stays small. Proof (my run on HEAD, through `review_material`, format `md`): 150 000 empty blocks (` ```chart ` then a closing fence) make a 1.95 MB report, under the 2 MB limit. The report is cut to 50 020 characters, but 150 000 notes totalling 9 433 390 characters reach the prompt; the run took 0.17 s. The 0.15 $ budget is checked only after a model call. So one call with a prompt that nearly fills the context costs several times the judge's budget. This can happen on each of the 3 reviews of a cycle, and only the daily cap limits it. Reviews 04-1, 04-2 and 04-security-1 asked for this limit "at ticket 06 at the latest", but ticket 06 did not add it. Fix: in `review_material`, keep at most `MAX_CHARTS + 1` notes (for example the first 10, then one line "… N autres blocs omis"), or cut the joined notes to a fixed size. Add a test through `review_material` that fails if the limit is removed (F-016), and add the control to the R11 row of `architecture.md`.
- [minor] [hardening] app/orchestrator/results.py:44-48 (`Critique`, `review_comment`): line breaks and control characters stay in `location`, `problem` and `fix`. A hijacked judge can therefore write fake numbered critiques or a fake "Relecture satisfaisante" header in the comment signed `reviewer`. The outcome still depends only on `verdict`, and the text is escaped for the next writer (R4). Raised in 07-1, 07-2 and 07-security-1, still open. Fix: replace `\r` and `\n` with a space in `review_comment`.
- [minor] [hardening] app/orchestrator/conversion.py:975 (`render_pages`): the 10-page limit comes only from Typst's `--pages`. The list is not cut to `max_pages` in Python, and `int(path.stem[5:])` can raise an uncaught `ValueError`. Only Typst writes to this temporary folder, so this is defence in depth (06-security-1).
- [minor] [missing-mitigation] tests/test_review_material.py: no hostile report (an agent image under a planted name, `data:`, a local URL, raw Typst) goes through `render_pages`. The R5 and R10 filter is tested only through `convert_report`, although the code (`_pandoc_and_typst`) is shared today (06-security-1).
- [minor] [missing-mitigation] Seam 9 (`create_app` started on a database with a `review` run still `running`) has no test. Criterion 15 is covered by the core and by `reconcile_once`, but not through the exposed entry point (10-1).
- [minor] [hardening] app/orchestrator/charts.py, `expand_charts`: `nonce` is not checked. Today it always comes from `secrets.token_hex(16)`, never from the agent (04-security-1).
- [minor] [hardening] requirements.txt: the `fonttools<4.69` constraint from `[tool.uv]` is missing. The Docker image can install a different fonttools from the one tested (01-1).
- [minor] [missing-mitigation] R15: the backup of `/data/kanban.db` before deploying is a manual step that no code enforces (02-security-1).

## Open questions
1. How should the notes be limited: by count or by size? Recommended answer: by count, the first `MAX_CHARTS` notes plus one line "… N autres blocs de graphique omis". The judge still sees that there are too many blocks, and the size stays below about 1 000 characters.
2. Should `review_comment` replace line breaks in the same fix ticket? Recommended answer: yes, with a one-line test. It costs little and closes a finding raised four times.
