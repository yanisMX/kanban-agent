# Review 06, security cycle 1

Status: clean

## Sécurité
- [minor] [cost] app/orchestrator/reconciler.py:249-256: `_pause` has no upper bound on `resets_at`. A far-future reset time from the SDK (agent output) would stop the orchestrator until the next restart. This harms availability, not cost. Hardening: limit the pause, for example to 24 h, and log any value above the limit.
- [minor] [bypass] app/orchestrator/reconciler.py:123: in `_cancel`, the `board.get_card` call on the orphan path sits outside any `try`. Cancellations run before the launch on every pass. A persistent `KanbanError` there would make every `reconcile_once` raise, and no card would start again. There is no realistic trigger today, because the foreign key guarantees the card exists. Fix: use `run.card_id` and drop the call.
- [minor] [hardening] app/orchestrator/reconciler.py:241-242: a cancellation that arrives during `files.deliver`, or before the task's first step, escapes the `except asyncio.CancelledError`. The run is then closed as an orphan on the next pass, at its budget marked estimated. The result is safe (the cost is overstated, so the cap is stricter, and the card does not move to "En revue"), but the real cost is lost and this path has no test.
- [minor] [hardening] app/orchestrator/reconciler.py:70: `_cap_notified` (and the set of cancellations seen) only grows for the life of the process, by one entry per card per day. The amount is negligible on this single-user deployment.

## Open questions
None.
