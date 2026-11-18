Status: pass

I checked every criterion of spec.md against the real server over stdio. I ran it through an MCP client against a throwaway database in the scratchpad, using `uv run python -m app.kanban`. I changed no project file.

**Non-regression**
- `make check` passes: ruff, mypy, 5 import contracts kept, gitleaks with no leaks, and 211 pytest tests passed.
- No earlier feature touches this one. The `agent-hetzner` API was not modified, and the contracts confirm the API and the Kanban ignore each other.

**Criteria**
1. Pass. `create_card` for a valid benchmark/pdf card returns `status=todo`, `revision_count=0`, `failed=false`.
2. Pass. Each of these is refused with an explicit message:
   - `output_format` set to `xls`: "params.output_format : Input should be 'md', 'pdf' or 'docx'".
   - Role `x`: "role : Input should be 'report'".
   - A 5000-character title: "title : String should have at most 200 characters".
   - Missing `goal`: "params.goal : Field required".
   - On `update_card`, `output_format` set to `zip` and `max_budget_usd=0` are also refused.
   - `list_cards` showed no extra card after the failed creates, so nothing was written.
3. Pass. `list_cards` with no filter returns the card, `status=done` returns an empty list, and `role=report` with `status=todo` returns the card.
4. Pass. `get_card` returns the card with its comments in order. An unknown id gives "Carte inconnue : 99."
5. Pass. `update_card` takes its changes in a `changes` object. It changed `title`, `params` and `max_budget_usd`. It refuses `status` and `revision_count` with "Champ non modifiable ou inconnu … Champs modifiables : title, description, params, workflow_override, max_budget_usd."
6. Pass. `in_progress` to `done` is refused with "Transitions possibles : needs_info, in_review". `todo` to `in_progress` is accepted. The pytest suite covers the full transition matrix (`test_kanban_moves`, 39 tests).
7. Pass. Two `in_review` to `in_progress` moves give `revision_count` 1 and 2. The third is accepted and gives `in_progress`, `revision_count=3`, `failed=true`, `failure_reason=too_many_rejections`. After that, `in_review` and `needs_info` are refused with "Transitions possibles : todo, in_progress", and a move to `todo` clears the badge and resets the counter to 0 (criterion 15).
8. Pass. A comment is signed `user`. A call passing `author="worker"` was accepted but ignored, and the stored author is still `user`. No tool declares an author argument.
9. Pass. With `KANBAN_ACTOR` unset the server prints "Acteur inconnu : None…" and exits with code 1. With `KANBAN_ACTOR=bob` it prints "Acteur inconnu : 'bob'…" and exits with code 1.
10. Pass for the tool list, checked through an MCP client rather than the Inspector UI. It returns exactly `list_cards`, `get_card`, `create_card`, `update_card`, `move_card`, `add_comment`, each with a description. There is no delete tool and no run tool.
11. Pass for the sequence, partly by proxy. The create, list, `in_progress`, comment, then refused `done` sequence worked over real stdio. The refusal message states the possible transitions, so a model can explain it. I did not drive it through Claude Code itself.
12. Pass. A second server launch on the same file still had the card, with `title=T2`, and both comments (comments count 2).
13. Pass. The file database contains the tables `cards`, `comments` and `runs`.
14. Pass, with limits on what I could confirm.
   - pytest passes locally.
   - `.github/workflows/ci.yml` runs `make check` on every push and pull request.
   - The README has the badge and documents `claude mcp add` with `KANBAN_ACTOR`.
   - I could not check that the CI run is green, because I did not query GitHub.
15. Pass. See criterion 7 for the refusals and the acknowledgement.
16. Pass. Updates to `params` and `max_budget_usd` on a card in the failed state are covered by `test_kanban_update`. In the live run, `update_card` on a card in `in_progress` is refused with "Modification refusée : la carte est en in_progress. Elle est permise en todo, en needs_info ou avec le badge Échec."
17. Pass through pytest, which includes the test of concurrent run opening from two connections. I did not reproduce the race live.
18. Pass. I inserted a `running` run for the card and launched the server. The run went to `failed` with an `ended_at`, and the card showed `failed=1, failure_reason=interrupted`.
19. Pass. `PRAGMA journal_mode` returns `wal` on the file database.

**Notes (not failures)**
- Cleanup at startup crashes the server with `TypeError: can't subtract offset-naive and offset-aware datetimes` (`board.py:359`, `recover_interrupted_runs`). It happens if a `runs.started_at` value has no timezone. I triggered it with a hand-inserted row `2026-01-01`; with the `Z` format the code writes, it works. Only the core writes `runs` today, so this does not affect the spec. I recommend making that parsing tolerant before step 3 adds other writers.
- `update_card` has an `id` and a `changes` object. The spec writes `update_card(id, …)`. This is compatible and the descriptions explain it.
- A call that omits `changes` fails with a raw pydantic validation message ("1 validation error for update_cardArguments… Field required"). It is not a business error, so it reads less clearly than the others.
