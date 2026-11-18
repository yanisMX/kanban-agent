Status: clean

## Sécurité
- [minor] [hardening] app/kanban/board.py:178-183: the names of unknown keys in `changes` (entry point E1) are copied into the `InvalidInput` message with no length limit, so a model can send a very long key and get it back. There is no realistic cost or leak path, since the text goes straight back to the client that sent it. Fix: shorten each echoed name (for example to 50 characters) or limit how many are listed.
- [minor] [validation] app/kanban/model.py:51 (`NewCard.max_budget_usd`), reached through update_card: a boolean `True` is probably accepted as a budget of 1.0, because Pydantic's lax float mode turns booleans into numbers. I did not run this. The review in 03-1 already noted it, and `create_card` behaves the same way. M10 still holds, since the value is positive and finite. Fix: use a strict float type if budgets must be real numbers.
- [minor] [missing-mitigation] app/kanban/board.py:190-192: no test covers M6 (`CardLocked` on `update_card`) yet. Ticket 06, acceptance criterion 1, is meant to cover it, so this does not block ticket 03. When ticket 06 is reviewed, check that its test calls `update_card` and not only `move_card`.
