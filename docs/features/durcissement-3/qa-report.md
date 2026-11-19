Status: pass

All 11 acceptance criteria pass. Criteria 1, 2, 3, 4, 8 and 9 were checked by running the real app with a black-box script, and the rest through the existing tests. `make check` is green: ruff, mypy, lint-imports and gitleaks pass, and pytest reports 415 passed. No regression found.

## Critères
1. pass. `create_app` with `KANBAN_TOKEN_WORKER` equal to `AGENT_TOKEN` raised `TokenConfigError`: "Configuration des jetons refusée : KANBAN_TOKEN_WORKER a la même valeur que AGENT_TOKEN." The message contained no token value. Without `AGENT_TOKEN` (stdio mode), `create_app` started normally.
2. pass. `agent_options(...).env` was `{AGENT_TOKEN, KANBAN_TOKEN_USER, KANBAN_TOKEN_TRIAGE, KANBAN_TOKEN_WORKER, KANBAN_TOKEN_REVIEWER}`, all `""`. `os.environ["AGENT_TOKEN"]` was unchanged. `ANTHROPIC_API_KEY` is not in `env`, so it passes through. The existing tests in `tests/test_agent_env.py` pass.
3. pass. With a valid token, `GET`, `DELETE`, `PUT` and `PATCH` on `/mcp` each returned 405 with `Allow: POST`. A `POST` `tools/list` returned 200.
4. pass. Without a token, `GET`, `DELETE` and `POST` on `/mcp` each returned 401.
5. pass. `tests/test_kanban_internal_errors.py` passes in the full run. It checks the exact message `Error executing tool <name>: Erreur interne du serveur.` for all six tools, over stdio and over HTTP, and checks that the message contains neither the exception text nor its type.
6. pass. `test_unexpected_error_logs_type_and_stack_at_error_level` passes: the ERROR record carries the `RuntimeError` type and its traceback.
7. pass. The existing business-refusal tests pass unchanged, and `test_business_refusal_keeps_its_text_and_logs_no_error` passes.
8. pass. `BearerGuard(None, {"user": "", ...})` raised `TokenConfigError`: "jeton vide pour l'acteur user". No value was shown.
9. pass. A `POST /mcp` with a valid token and `Origin: http://evil.example` returned 403.
10. pass. `tests/test_agent_env.py::test_real_dockerfile_ends_with_user_app` passes against the real Dockerfile, whose last `USER` is `app`. The parser tests reject another last `USER`, a missing `USER`, `USER 1000`, `USER app:app`, and a `USER root` that comes after `USER app`. This is a static check, so no Docker run was needed.
11. pass. All 415 tests pass.

## Findings
- [minor] [hardening] The minor findings in `docs/features/durcissement-3/reviews/final-security.md` still stand. This QA run does not exercise them and they do not block. The main ones are that no test compares the token-name lists in `app/main.py` and `app/kanban/guard.py`, that `claude_agent_sdk` is not pinned, and that `HEAD` and `OPTIONS` are not covered by the 405 tests.
- [minor] [spec] The post-merge production checks from the spec Notes (405 on `GET /mcp` and startup with the real `.env`) could not be exercised from here. They stay a manual step after deployment.

## Questions ouvertes
1. Should the test that compares the token-name lists in `app/main.py` and `guard.py` be added before step 3? Recommended: yes, as a small ticket.
2. Should `claude_agent_sdk` be pinned in `requirements.txt`? Recommended: yes, during the step 3 hardening.
