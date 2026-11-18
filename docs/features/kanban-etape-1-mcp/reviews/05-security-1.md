Status: clean

## Sécurité
- [minor] [hardening] /Users/macdeisra/dev/kanban-agent/app/kanban/board.py:259: `body.strip()` runs before the length check, so an oversized body is copied once before it is refused. Checking `len(body)` against a raw upper bound first would avoid that copy. The cost is limited by the MCP transport, and nothing gets written, so there is no realistic attack path.
- [minor] [hardening] /Users/macdeisra/dev/kanban-agent/app/kanban/board.py:258: `card_id` and `body` have no runtime type check in the core. A non-`str` body raises `AttributeError` instead of `InvalidInput`, and a non-`int` `card_id` goes to SQLite unchanged, still as a bound parameter. The MCP adapter types `id: int` and `body: str` (ticket 07), so this would only add defense in depth for the future HTTP and orchestrator entry points.
