Status: clean

## Sécurité
- [minor] [hardening] tests/test_kanban_mcp.py:113-122: the M12 test only covers in-process tool calls. It does not cover the startup error path of `main()` (`app/kanban/mcp_server.py:147-150`), which must write to stderr only. The code is correct on review. Possible fix: add a test that calls `main()` with no `KANBAN_ACTOR` under `capsys`, and asserts an empty stdout and `SystemExit(1)`.
- [minor] [hardening] app/kanban/mcp_server.py:43-44: an error at startup that is not a `KanbanError` (for example an unwritable or invalid `KANBAN_DB`, or `sqlite3.OperationalError`) ends in a full Python traceback on stderr, not a clean one-line message with exit code 1. This leaks nothing to the model, since stderr is not the protocol channel and `KANBAN_DB` is trusted configuration (E2). Possible fix: also catch `OSError` and `sqlite3.Error` there, print a short message and exit 1.
- [minor] [hardening] app/kanban/mcp_server.py:44: the database file and its folder `~/.kanban-agent` are created with the default umask, not mode 0600/0700. This is already an accepted risk in the threat model, recorded here so it gets counted.
