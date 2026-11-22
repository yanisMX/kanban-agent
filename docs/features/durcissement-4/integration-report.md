# Integration: durcissement-4

Status: ready

- Branch `feature/durcissement-4` has main as an ancestor (up to date, no conflict). `make check` is green locally: 958 passed in 174 s, lint and gitleaks included.
- CI is green. The latest runs on the branch (push and pull_request, 2026-11-22) are all `success`. Caveat: the remote branch head is 4a0233e, and the local HEAD (9e64676) has 3 later commits (docs, final-security, qa) that are not pushed. The pull-request run on the pushed head is green and covers everything except those 3 commits, which contain only reviews and the QA report.
- Documentation updated:
  - `docs/architecture.md`: Status line; `path_guard` row (patterns, `WebFetch` URL control); conversion row (column widths, breakable tables, `typst:*` attributes); the guards row and the reconcile-pass paragraph (24 h pause cap, orphan cancelled without `get_card`); accepted risks (SSRF by DNS, residual pattern minors, deliverable symlinked folder; obsolete brace and `resets_at` risks removed); remaining-hardening line.
  - `docs/CHANGELOG.md`: new entry "2026-11-22 : durcissement 4".
  - The feature's "Changements d'architecture" contained only two ticket-02 entries, and both are carried over.
  - M16 and SSRF in the stage-3 architecture were already done by ticket 06 (the QA report confirms it).
- Smoke test: on a real 80-row table, `convert_report(..., "pdf")` produced a 3-page PDF with `ligne-1` on page 1 and `ligne-80` on the last page. `check_tool_call` refused `WebFetch https://169.254.169.254/` ("URL refusée : adresse interne ou non publique.", no URL in the message), accepted `https://example.com/`, and refused the glob `{..,x}/*`. The server start (`create_app`) is covered by the passing server tests.

## Proposed commands (after the user's yes)

```
git push origin feature/durcissement-4      # first, so CI runs on the final head and covers the 3 unpushed commits
git checkout main
git merge --no-ff feature/durcissement-4 -m "Merge durcissement-4"
git push origin main
```

## Open questions
1. Fix the minors from `final-security.md` (`[.][.]/*`, `.\./*`, SIIT and site-local IPv6, Lua attribute deny-list, linked folder component) in this feature? Recommended: no, one later hardening ticket.
2. Create a `tooling` ticket for the container egress firewall (the only real fix for SSRF by DNS)? Recommended: yes.
3. Wait for CI on the final pushed head before merging? Recommended: yes (push first, as above).
