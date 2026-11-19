Status: clean

## Sécurité
- [minor] [hardening] app/kanban/mcp_server.py, `list_cards`: the `return {"cards": [... model_dump ...]}` line sits outside `with _tool_errors("list_cards")`. A serialisation failure there would still reach the client as the SDK's generic `Error executing tool list_cards` (no leak), but without our French message or our own log line. Fix: move the `return` inside the block, like the other five tools.
- [minor] [hardening] app/kanban/mcp_server.py, `_tool_errors`: the logged detail (exception text, stack) can contain card values, paths or SQL. It goes to the server's standard error only, never to the client, which is what spec story 6 asks for. The risk that a future root logging configuration silences these lines is already listed in the feature architecture.
