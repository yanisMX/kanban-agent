Status: clean

Ticket 05 (`pare-feu-sortie`, job CI du pare-feu) has no blocking security finding. The diff covers `b3c3818~1..HEAD`: `.github/workflows/ci.yml`, `scripts/egress_probe.py`, `scripts/egress_stack_check.py` and their tests.

## Sécurité
- [minor] [hardening] .github/workflows/ci.yml, job `pare-feu`: the workflow declares no `permissions:`, so the new job gets the repository's default `GITHUB_TOKEN`. `actions/checkout@v4` keeps that token in the job's git configuration, and the job then builds and runs branch code (`docker compose up --build`). No realistic attack path: a fork pull request gets a read-only token, a push comes from a collaborator who already has write access, and `.dockerignore` keeps the git folder out of the image. Fix: add `permissions: {contents: read}` (or `{}`) and `with: persist-credentials: false`, as `backup.yml` and `logs.yml` already do with `permissions: {}`.
- [minor] [hardening] .github/workflows/ci.yml: `actions/checkout@v4` is pinned by tag, not by commit hash. This matches the existing `check` job. Pin by hash if the project wants its third-party actions pinned.

## Evidence
- Threat model (architecture.md, « Menaces »): what must be protected is the server's metadata and internal services, the secrets in the logs, and the CI chain. The inputs are the CONNECT requests from `agent`, the proxy logs and the CI workflow. The trust boundaries are agent to proxy to Internet, and the CI chain. This ticket proves E1, E4, E5, E7, E8 and E12 on the real stack (spec criteria 1 to 10).
- Untrusted input traced:
  - The driver only runs `docker compose` commands with fixed arguments. Nothing from the stack reaches a shell.
  - The probe JSON is parsed with `json.loads`. If it cannot be read, the check fails.
  - The proxy logs must match a strict pattern. Every refused destination must appear exactly once with its exact reason, and any unknown line, unknown destination or text matching `authorization|bearer` is a failure. So a leaked token or request body fails even without the word "Bearer".
  - The fake `Authorization: Bearer egress-probe-token` header goes only to the proxy in the CONNECT request. It never reaches an outside server.
  - The proxy is restarted on every path once it has been stopped.
- Secrets: the job reads nothing from the repository's secrets and no `GITHUB_TOKEN`. `KANBAN_TOKEN_USER` comes from `openssl rand`, the other values are fake, and the `.env` is thrown away after the job. Printing the logs when the job fails exposes nothing sensitive.
- Targeted tests: `tests/test_egress_ci.py`, `tests/test_egress_stack_check.py`, `tests/test_egress_probe_stack.py` and `tests/test_egress_probe.py` gave 117 passed.
- Mutations, replayed in a copy in the scratchpad (without the dependency folders; `.venv` linked by symlink), copy deleted afterwards. Every mutation was caught:

| Mutation | Result |
|---|---|
| Secret-in-logs check disabled | 3 failed |
| "Exactly one line per refusal" relaxed to "at least one" | 12 failed |
| Unknown destination in the logs ignored | 1 failed |
| Proxy-stopped probes skipped (criterion 10) | 5 failed |
| Direct-connection probe removed (criterion 1) | 2 failed |
| Fake `Authorization` header removed from the probes (criterion 9) | 1 failed |

- Residual risk, already accepted in the architecture: these tests use a fake stack. Only the first real CI run proves the job against the real Docker stack. It fails safe: if `nip.io` or Docker 28+ is missing, the job goes red.

## Open questions
1. Should the job pass green on the real CI before the merge? Recommended answer: yes, it is the only proof of criterion 18 on the real stack. One mutation replayed on the real stack would also help (for example `agent` attached to `default`, which must turn the job red), but it should not block.
2. Should least privilege be applied to the whole `ci.yml` file now (top-level `permissions: {contents: read}`), or only to the `pare-feu` job? Recommended answer: the whole file, since it costs nothing and the `check` job does not need write access either.
