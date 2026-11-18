Status: clean

## Sécurité
- [minor] [hardening] /Users/macdeisra/dev/kanban-agent/app/kanban/board.py:342: `session_id` is written without a length cap (M9). It can only be reached from the core, not over MCP (M8), so there is no attack path at this step. Cap it, for example at 200 characters, before the step-3 orchestrators pass SDK output to it.
- [minor] [hardening] /Users/macdeisra/dev/kanban-agent/app/kanban/board.py:324-326: `finish_run` does not check the types of `cost_usd` and `duration_ms`. A `bool` or a non-integer `duration_ms` would pass, and `model_copy` does not revalidate, so the stored run telemetry could have the wrong type. The internal API is typed and is not reachable from E1. Reject `bool` and require `int` for `duration_ms` before step 3.
- [minor] [hardening] /Users/macdeisra/dev/kanban-agent/tests/test_kanban_runs.py:157: no test covers `nan` or `inf` as `cost_usd` (M10 for runs), although the code rejects them (`math.isfinite`). Add one so the check cannot regress unnoticed.
