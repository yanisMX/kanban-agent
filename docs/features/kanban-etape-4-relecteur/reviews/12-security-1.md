# Review de sécurité 12, cycle 1

Status: clean

**Scope:** ticket 12 (`Security boundary: yes`), diff from d114a6d~1 to HEAD (839a887). The code changes are in `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/card_files.py`, `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/results.py` and `/Users/yanismohamed/dev/kanban-agent/tests/test_judge_bounds.py`. R11 in `/Users/yanismohamed/dev/kanban-agent/docs/features/kanban-etape-4-relecteur/architecture.md` was also updated.

**Threat model used:**
- **Assets:** the « Terminé » decision, the polish budget, deliverable integrity.
- **Entry points and boundaries:** F9 (untrusted report and pages go to the judge, then its verdict goes to the orchestrator and the board) and F10 (judge critiques go to the thread, then into the next worker prompt).
- **Threats in this ticket:** R11 (cost of one judgement) and R3/R4 (the judge forging lines or a header in the comment signed `reviewer`).

**Tracing:**
- **Chart notes (R11):** `ReviewMaterial.chart_notes` is built in one place only, `LocalCardFiles.review_material` (card_files.py:121-124). The bound is applied there, after `expand_charts`, so it holds on every path. Each note is a fixed phrase plus numbers (charts.py:208-216). The notes are escaped in `<note>` tags in the prompt (prompts.py:77). The test with a report of about 2 MB made of empty blocks checks `MAX_CHARTS + 1` notes and a total under 5,000 characters.
- **Critiques (R3/R4):** `review_comment` is the only path from critiques to the thread (reconciler.py:270). `_flat` is applied to all three fields (`location`, `problem`, `fix`) before `_clip`, in both branches (under the cap and at the cap). Tests cover forging a numbered line or a header, and the at-cap branch.
- **Mitigation tests:** R11 now names the note bound. Its test exists and is red when the bound is removed (F-016, replayed by review 12-1). The `_flat` mitigation also has tests that go red when it is neutralised. I ran `uv run pytest tests/test_judge_bounds.py`: 8 passed.

## Sécurité
- [minor] [injection] app/orchestrator/results.py:75-77: `_flat` only replaces `\r` and `\n`. In a critique field (F9 entry point, judge output), the other separators recognised by `str.splitlines` (`\v`, `\f`, `\x1c`-`\x1e`, `\x85`, U+2028, U+2029) still let a judge forge a visual line on some clients, putting the integrity of the `reviewer` comment at risk. Fix: one translation table over all `splitlines` separators, with one test per separator. This is the same finding as review 12-1. It is hardening without a realistic path to « Terminé » (R1 still holds).
- [minor] [cost] app/orchestrator/card_files.py:121: `expand_charts` builds every note (about 146,000 for 2 MB of empty blocks) before the cut. The cost sent to the judge is bounded. Local memory and CPU are already limited by `rapport.md` ≤ 2 MB, so this is defense in depth only. Fix, if wanted: stop collecting notes after `MAX_CHARTS` and count the rest.

## Open questions
1. Should `_flat` also replace the other Unicode line separators? Recommended answer: yes, in the hardening ticket that takes the remaining minor findings of the final security review.
