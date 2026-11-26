# Review de sécurité 07, cycle 1

Status: clean

Ticket 07 has no blocking security finding. I read the diff from `794db6c~1` to `HEAD`: `app/orchestrator/prompts.py`, `app/orchestrator/results.py`, the four prompt files and `tests/test_prompts.py`. I checked it against threats R1, R3, R4 and R11 of the threat model (F9 and F10 boundaries).
- **Untrusted input.** The judge's message has four parts: the card, the report, the chart notes and the page count. `review_message` passes every free text through `_escape`. `&` is replaced first, so a closing tag cannot be forged.
- **Attributes.** The only values put in tag attributes are typed by the server: the card `id`, the comment author (a fixed list of actors), the comment date and the page count `len(pages)`.
- **System prompt.** `system_prompt("review", …)` reads only fixed files. It takes no card argument, so criterion 3 holds by its signature.
- **Validator.** `ReviewResult` refuses an inconsistent verdict, more than 5 critiques and any extra field (`extra="forbid"`). The field bounds come from ticket 00.
- **Comment length.** `review_comment` builds text only from the revalidated result. Header, line breaks and clipped lines together always fit under the 10 000-character comment limit.
- **Tests.** Each mitigation that belongs to this ticket has a test in seam 6:
  - escaping of the report: `test_a_report_with_closing_tags_does_not_close_the_envelope`;
  - escaping of the chart notes: `test_a_chart_note_with_tags_does_not_close_the_envelope`;
  - escaping of the card: `test_card_tags_stay_escaped_in_the_review_message`;
  - the validator: `test_needs_fixes_without_critique_is_invalid`, `test_satisfied_with_critiques_is_invalid`, plus the bound tests;
  - the comment limit: `test_the_longest_comment_stays_under_the_comment_limit`.
- **Not yet called.** No code in `app` calls `review_message` or `review_comment` yet; ticket 09 will. So the actor, the outcome and the entry-point test (F-014, seam 8) are checked at 09, not here.

## Sécurité
- [minor] [injection] app/orchestrator/results.py:44-48: `Critique` keeps `\n`, `\r` and control characters in `location`, `problem` and `fix`. The entry point is the judge's structured output. The judge, possibly hijacked by the report, can then write fake numbered critiques or a fake header ("Relecture satisfaisante…") in the comment signed `reviewer`. The asset at risk is how readable the comment thread is for the user and for the next writer (R4). There is no path to a wrong outcome: the core decides only from `verdict`, the author is fixed, and the text is escaped in `<carte>`. Fix: in `review_comment`, replace `\r` and `\n` with a space, or refuse control characters in `Critique` as `charts.py` does.
- [minor] [hardening] app/orchestrator/prompts.py:33-34: `_escape` handles only ASCII `<`, `>` and `&`. Look-alike Unicode characters (for example `＜/rapport＞`) and Unicode tag characters pass unchanged. They cannot close the envelope, but a model may read them as one. This adds defense on top of R1 and R3, which already hold because the judge has no tools and the verdict has only two values. Fix (optional): normalise or drop the U+E0000 to U+E007F tag characters before the text goes to a model.

## Open questions
1. Should the critique fields refuse line breaks, or should `review_comment` replace them? I recommend replacing `\n` and `\r` with a space in `review_comment`, at ticket 09 (the first caller) or in a hardening ticket. It should not reopen ticket 07. This is the same question as reviews 07-1 and 07-2.

Files reviewed: /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts.py, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/results.py, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts/review.md, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts/report/review_grid.md, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts/report/charts.md, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts/report/role.md, /Users/yanismohamed/dev/kanban-agent/app/orchestrator/prompts/common.md, /Users/yanismohamed/dev/kanban-agent/tests/test_prompts.py, /Users/yanismohamed/dev/kanban-agent/docs/features/kanban-etape-4-relecteur/architecture.md
