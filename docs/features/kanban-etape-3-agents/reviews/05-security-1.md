# Review 05, security cycle 1

Status: clean

## Sécurité
- [minor] [cost] app/orchestrator/reconciler.py `_execute`: this ticket has no `asyncio.timeout`, no daily cap and no pause after `rate_limited`, so a `rate_limited` card would be launched again on every pass, every ~2 s. The asset at risk is the subscription quota and spend (M11). The ticket hands this to ticket 06, and nothing starts the orchestrator yet (`app/server.py` does not reference `Orchestrator`). Fix: ticket 06 must land before the orchestrator is wired in ticket 08 or 09, and the final security review should confirm it.
- [minor] [secrets] app/orchestrator/reconciler.py `_execute`: `logger.exception("Plantage du lanceur ...")` logs the full text of any runner exception. `SdkRunner` truncates only `ProcessError` (`sdk_runner.py:108`); other SDK exceptions, such as connection or JSON-decoding errors, reach this log uncut. M14 asks for log details to be truncated. The log is the only place this goes, so it is defence in depth: log the exception type plus a text cut to about 300 characters, without the traceback text.
- [minor] [bypass] app/orchestrator/reconciler.py `_close`: only `KanbanError` (from `finish_run`) and `OSError` (from `listing`) are caught. Any other exception, for example a `sqlite3` error, ends the task and leaves the run `running`, so the card stays locked until the next startup cleanup. This fails closed: the card is not launched again and no cost is spent. It is robustness, not a way around a control.
- [minor] [hardening] app/orchestrator/reconciler.py `_close`: `_REASONS.get(status, status)` puts the runner's status into the comment unfiltered. Unchanged since cycles 1 to 3. The status is a typed literal and `finish_run` refuses an unknown value, so this is defence in depth only.
- [minor] [hardening] app/orchestrator/card_files.py `listing`: the file names written by the agent go into the failure comment as they are (at most 20 names of at most 100 characters). They are read again as thread data by later runs (M6). This holds as long as the escaping in `prompts.user_message` stays in place. Removing control characters and newlines from the names would add depth.

## Open questions
1. Should the final security review require ticket 06's controls (maximum duration, daily cap, pause after a usage limit) to be in place before ticket 08 or 09 makes `run_forever` start in the server's lifespan? Recommended: yes, as an explicit check in `reviews/final-security.md`.
