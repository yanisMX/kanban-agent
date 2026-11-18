Status: clean

## Sécurité
- [minor] [hardening] app/kanban/board.py:82: `_clip` catches only `ValueError`. An object whose `__str__` raises something else would let a non-business exception escape. This cannot happen today: only Python callers reach `Board`, and JSON values (str, int, float, list, dict, None) do not trigger it. Fix at step 3 if needed: catch `Exception` and return the fixed text.
- [minor] [tests] tests/test_kanban_run_bounds.py:118: only the cost is tested with `10**5000`. Nothing tests `duration_ms=10**5000` (or `kind`/`status` at that size). The probe shows they are refused properly, through the same `_clip` path. A parametrized case would protect against a regression.
- [minor] [cost] app/kanban/board.py:344: `cost_error` calls `_clip(cost_usd)` on every call, including accepted ones. The cost is bounded (`str()` is capped at about 4,300 digits), so there is no real attack path. This confirms the style finding of review 01-1: write the message inline.
