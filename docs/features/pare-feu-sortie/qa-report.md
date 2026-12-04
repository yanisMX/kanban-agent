Status: pass

Docker Desktop was stopped, so I launched it with `open -a Docker`. I then brought the stack up with a throwaway `.env` written like the CI `pare-feu` job, and never read the real `.env`. Afterwards I ran `docker compose down` (no `-v`), deleted the fake `.env`, and `git status` is clean. The three pre-existing `agent-hetzner_*` volumes are untouched.

Run on the real stack:
- `docker compose up -d --build --wait agent proxy`: proxy and agent both Healthy.
- `.venv/bin/python scripts/egress_stack_check.py`: "pare-feu : tous les contrôles passent", exit 0. The system python (3.9) fails on `str | None`; CI uses 3.12, so this is not a finding.
- `make check`: exit 0, with 2484 Python tests and 217 web tests passing, ruff clean and the web build OK.

Per criterion:
1. pass. From `agent`, a direct connection to 1.1.1.1:443 gives `Network is unreachable`.
2. pass. From `agent`, resolving `example.com` gives `Temporary failure in name resolution`.
3. pass. The proxy logged a refusal for all 7 addresses (169.254.169.254, 10.0.0.1, 127.0.0.1, 172.17.0.1, 100.64.0.1, [::1], [fd00::1]), reason `adresse non globale`.
4. pass. Both `127.0.0.1.nip.io:443` and `169.254.169.254.nip.io:443` were refused with `adresse non globale`.
5. pass. `example.com` on ports 80, 22 and 8443 was refused with `port interdit`.
6. pass. The stack-check script includes the public-443 success case and ended green.
7. pass. The proxy logs show exactly one line per refusal, 12 lines for 12 probes, in the form `2026-12-04T14:22:44+00:00 refus 10.0.0.1:443 adresse non globale`.
8. pass. The stack check ended green. I did not read its code for this case, so the evidence is only the green result and the 12-line log above.
9. pass. The script scans the logs for authorization, bearer or token, and found nothing.
10. pass. The script stops the proxy, checks that both direct and proxied connections fail, then restarts the proxy. It ended green.
11, 12, 13, 14, 15. pass (via `make check` tests only, not on the live stack).
- 11, 12, 14: the `create_app` and Firebase-verifier tests.
- 13: the orchestrator tests.
- 15: the SDK-options environment tests.
- Live evidence for 14 and 15: `agent` has `EGRESS_PROXY_URL=http://proxy:3128` and `EGRESS_PROXY_REQUIRED=1`, and `app/server.py` makes a missing proxy a startup error.
16. pass. `docker inspect` shows restart `unless-stopped`, user 65534:65534 and no port bindings. The image is pinned by `@sha256` in `docker-compose.yml`.
17. pass. The `interne` network is `Internal=true` and `agent` is only on it. Caddy is on both networks. The project name stays `agent-hetzner` and the volumes kept their names.
18. pass. The `ci.yml` `pare-feu` job runs the real compose and `scripts/egress_stack_check.py`. I ran that same flow locally.
19. pass (contract only). `scripts/server-deploy.sh` has the proxy and 169.254.169.254 probes, covered by the contract tests in `make check`. It was not run on a real server.
20. pass (contract only). The proxy writes its refusals to stdout, which the `logs.yml` workflow reads. I did not run `logs.yml`.
21. pass (contract only). `deploy/cloud-init.yml` has no pare-feu step, and the tests passed.
22. pass. The README, `CLAUDE.md` (line 22) and the architecture describe the pare-feu. `grep "aucun proche"` finds nothing left in the README or `CLAUDE.md`, and the README says that inviting a proche is now allowed.
23. production. Not checked here.

Non-regression: `make check` is fully green.

## Open questions
1. Gateway isolation (E6): `gateway_mode_ipv4: isolated` is only proven by a Compose contract test, with no probe on the real stack. Docker here is 28.4.0, so it is applied. Recommendation: after acceptance, add a small `tooling` ticket with a probe of the `interne` gateway, and correct now the architecture sentence "la création du réseau échoue" (architecture.md:211), which is not proven.
2. Carried-over `[cost]` findings (refused connections above the 64-pending cap are not counted, and `getaddrinfo` threads outlive the 5 s timeout). Recommendation: add them to `durcissement-reporte.md`.
