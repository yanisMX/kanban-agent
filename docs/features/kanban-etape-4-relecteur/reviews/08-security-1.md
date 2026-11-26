# Review de sécurité 08, cycle 1

Status: clean

I reviewed ticket 08 (Security boundary: yes, F9) from 0e4f265~1 to HEAD. Only `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/sdk_runner.py` and `/Users/yanismohamed/dev/kanban-agent/tests/test_sdk_runner.py` changed. I found no blocking issue.

- **R1 (the judge has no tools, so injection has nothing to hijack):** the SDK 0.2.183 turns `tools=[]` into `--tools ""`, which turns off every built-in tool. The empty `allowed_tools` sends no `--allowedTools` flag, and `permission_mode="dontAsk"` refuses anything not on the list. The judge also gets `setting_sources=[]`, `mcp_servers={}`, `strict_mcp_config=True` and an empty `KANBAN_TOKEN_USER`, and the path-guard hook stays on every path. Tests now build the request from the real `PROFILES["review"]`, so giving the judge tools or switching it to another model turns a test red (F-016).
- **R11 (cost):** the profile's 3 turns and 0.15 $ reach `build_options`, and tests pin both values. The 120 s limit is tested only as a profile constant.
- **R16 (leaks):** images are never logged. Logs hold only the SDK subtype and a crash message cut to 300 characters.
- **Prompt:** one message, with the text and the images as base64 data blocks and a fixed `image/png` type. No shell, path or template is built from the input.
- `tests/test_sdk_runner.py`: 28 passed.

## Sécurité
- [minor] [missing-mitigation] `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/sdk_runner.py:74`: `_prompt` sends `AgentRequest.images` unchecked. The R11 limits (10 pages, a page over 3 MB left out) are enforced upstream in `review_material` (ticket 06), and the reconciler does not pass images yet (ticket 09). Nothing in this ticket leads to unbounded cost. Fix: ticket 09 should test, through the orchestrator seam, that only the limited `material.pages` reach `AgentRequest.images`.
- [minor] [hardening] `/Users/yanismohamed/dev/kanban-agent/tests/test_sdk_runner.py:303`: the judge's 120 s limit (R11) is only checked as a profile constant, because it does not appear in the SDK options. Fix: ticket 10 should prove that the reconciler actually cuts a judge run off at 120 s.
- [minor] [hardening] `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/sdk_runner.py:82`: `media_type` is always `image/png`. This is harmless today, since the only image source is the server's own PNG renderer, but the type should travel with the image if another source is ever added.

## Open questions
None.
