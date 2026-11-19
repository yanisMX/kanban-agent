Status: clean

## Sécurité
- [minor] [hardening] app/kanban/guard.py:30-38: `load_tokens` accepts a token made only of whitespace if it is at least 32 characters long, and `BearerGuard.__init__` only refuses `""`. The startup configuration is trusted and this behaviour predates the ticket, so there is no realistic attack path. Fix later: refuse a token that is empty after `strip()`, in both places.
- [minor] [hardening] app/kanban/guard.py:39-43: the board's check reads `AGENT_TOKEN` from the `env` it receives, while `app/main.py` always reads it from `os.environ`. If `create_app(env)` were ever called in production with an explicit `env` that leaves out `AGENT_TOKEN`, the check would be skipped silently. Production passes `env=None`, so the two sources are the same today. This divergence is documented in the architecture.
