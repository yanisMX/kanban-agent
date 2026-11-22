# Acceptance: durcissement-4

Status: pass

All 13 acceptance criteria of durcissement-4 pass. `make check` is green (958 passed, about 175 s), including the two real-CLI tests in `tests/test_sdk_cli_settings.py`. I ran criteria 1 to 5 myself, outside the test suite. Criteria 6 to 10 and 13 rest on the suite and are only as strong as it.

1. **PDF table (pass).**
   - I built an 80-row, 3-column `rapport.md` and ran `convert_report` on it.
   - Result: 3 pages, with the header row repeated on each page.
   - `ligne-1` is on page 1 and `ligne-80` on page 3. All 80 lines come out intact in `pdftotext`, none overprinted.
2. **Column widths (pass).** In the same PDF the first column, holding the short numbers, is clearly narrower than the other two.
3. **Glob and Grep patterns (pass).**
   - `check_tool_call` refuses `{..,x}/{..,y}/*`, `a/../../b`, `a{b` and `a}b`, for both `Glob.pattern` and `Grep.glob`.
   - It accepts `**/*.md` and `notes/*.txt`.
4. **Private IP literals (pass).** `WebFetch` refuses all 12 listed forms: `127.0.0.1`, `10.0.0.5`, `172.16.0.1`, `192.168.1.1`, `169.254.169.254`, `0.0.0.0`, `[::1]`, `[fc00::1]`, `[::ffff:127.0.0.1]`, `2130706433`, `0x7f.0.0.1`, `0177.0.0.1`. It accepts `https://example.com/page` and `https://93.184.215.14/`.
5. **Scheme, host, credentials (pass).**
   - Refused: `http://`, `ftp://`, `https:///x`, `user@example.com`, `localhost`, `agent`, `caddy`, `a.localhost`.
   - Every refusal message is short and does not contain the URL.
6. **CLI offline test (pass).** Both tests in `tests/test_sdk_cli_settings.py` pass in `make check`: the one with the options of the orchestrator and the control one with the default sources.
7. **Pause cap at 24 h (pass).** The `rate_limited` pause cases in `tests/test_orchestrator_guards.py` pass (38 tests).
8. **Orphan run (pass).** The orphan-run cases in `tests/test_orchestrator_guards.py` pass.
9. **Symlinked deliverable (pass).** `tests/test_deliverable.py` passes, including the 404 case.
10. **Contract covers every orchestrator module (pass).** The contract test passes in `tests/test_kanban_contracts.py`.
11. **Cleanup (pass).**
    - `fastapi` is gone from `requirements.txt`. In `pyproject.toml` it appears only in the three forbidden-module lists of the import contracts (lines 59, 82, 129).
    - The `Caddyfile` comment now reads "Requêtes /mcp et téléchargement du livrable…".
    - A test confirms that no test sets `AGENT_TOKEN` in the process environment; it passes.
    - The server starts, as the server tests show.
12. **Documentation (pass).** `docs/features/kanban-etape-3-agents/architecture.md` has M16 as "routes en 404 (seam 7)" at line 620, and the SSRF by DNS resolution under accepted risks at line 624.
13. **Existing tests (pass).** All 958 pass.

**Non-regression:** `make check` is green. The suites of the earlier features touched here all pass: path guard, orchestrator cycle and guards, deliverable, kanban contracts and the server.

## Findings, none blocking
- `tests/test_retraits.py` and `tests/test_kanban_guard.py` still carry `AGENT_TOKEN` in a `RETIRED` dict. They pass it as an env mapping to prove the retired variable is inert or refused, not via `monkeypatch.setenv`. The test guarding criterion 11 passes, so I accept this.
- The minors listed in `reviews/final-security.md` still stand: `[.][.]/*` and `.\./*` pass the pattern guard, plus the SIIT and site-local IPv6 forms, the Lua attribute deny-list, and a hard-linked or symlinked folder component for the deliverable.
- `docs/architecture.md` still lists as open risks the stacked braces, the missing `WebFetch` host check and the uncapped `resets_at`. The integrator should update it at merge.

## Open questions
1. Should the minors above be fixed in this feature? Recommended answer: no. Put them in one later hardening ticket.
2. Should the container egress firewall, the only real fix for SSRF through DNS, get its own tooling ticket? Recommended answer: yes, as the spec says.
