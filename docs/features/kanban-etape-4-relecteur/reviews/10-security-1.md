# Review de sécurité 10, cycle 1

Status: clean

Ticket 10 changes one line of code in /Users/yanismohamed/dev/kanban-agent/app/orchestrator/reconciler.py. In `_cancel`, the line is now `profile = self._profiles.get(run.kind)`. An orphan `review` run is now closed `cancelled` under `reviewer`, at the run's budget, and `get_card` is still not called (D4-04). I traced the judge's failure paths: SDK status, crash, timeout, invalid output and `DeliveryError` from `review_material`. Each one gives a fixed cause from `_REVIEW_CAUSES` or `_REVIEW_REASONS`, so no SDK text or error text reaches the thread. Error details go to the log only (R12, R16). The daily cap and the usage-limit pause apply to the `review` profile and to the retouch with no special case (R2, R11). The pause is capped at 24 h. Cancellation is checked again when the run closes (R13). The restart cleanup is covered by the restart test (R14). Each of these mitigations has a test in /Users/yanismohamed/dev/kanban-agent/tests/test_orchestrator_judge_guards.py. I replayed two mutations: bringing back the `run.kind == "review"` condition in `_cancel`, and skipping the daily cap for `review`. Each one made its test fail (2 failed, 12 passed).

## Sécurité
- None.

## Open questions
None.
