Status: clean

## Sécurité
- [minor] [hardening] app/kanban/board.py:211: `update_card` still walks every key in `changes` to build the list of unknown names before capping it. The work grows with the size of the MCP request, which nothing limits at the stdio entry (risk already accepted for the local MCP server). The message itself is bounded, so there is no realistic attack path today. Fix if wanted: stop collecting after 11 names and count the rest.
- [minor] [tests] tests/test_kanban_unknown_fields.py:78-94: the MCP test does not check that the message still ends with `EDITABLE_TAIL`, so the end of the message is not proven at the exposed entry. Review 02-1 already noted this; it does not weaken the size cap.
