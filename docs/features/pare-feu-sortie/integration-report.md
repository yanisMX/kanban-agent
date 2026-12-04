Status: ready

## Notes
- E6 no longer says "la création du réseau échoue". It now says the option is probably ignored without error on Docker < 28. The guarantee comes from Docker ≥ 28 installed by `deploy/cloud-init.yml`. The current server runs 29.10.0. No probe proves it.
- The four remaining minors of `final-security.md` are in `durcissement-reporte.md`: the E6 probe, the two proxy `[cost]` items, the probe in a throwaway container, and the actions pinned by hash.
- `CLAUDE.md` now says inviting a proche is allowed only once the firewall is deployed and criterion 23 is verified. This matches the README.
- The project `docs/architecture.md` already describes the firewall (modules, security, limits, Docker ≥ 28). Nothing more was needed there. I did not re-check it line by line against the feature's "Changements d'architecture" section.
- Up to date with `main`: yes. `make check` is green (exit 0) on the final tree.
- Smoke test: I did not rerun it. The QA report (`qa-report.md`, `Status: pass`) holds the evidence from the real stack. `docker compose up --wait agent proxy` gave both services Healthy, and `scripts/egress_stack_check.py` printed "tous les contrôles passent" (exit 0).
- CI: not readable. The branch is not on `origin` (`gh run list` and `git ls-remote` return nothing). This is a note, not `blocked`. The `pare-feu` job will run after the push.
- Shortcut debt: No shortcut debt. (0 markers, 0 with no trigger.)

## Proposed commands
```
git add CLAUDE.md docs && git commit   # normally done by factory advance
git push -u origin feature/pare-feu-sortie
# read the CI: gh run watch --branch feature/pare-feu-sortie, wait for green
git checkout main && git merge --no-ff feature/pare-feu-sortie
git push origin main
```
Before the push to `main`, back up `/data/kanban.db`. The push triggers the deploy. After the deploy, the admin checks criterion 23 once (Google connection, then a Rapport card that reads web pages). Only then invite a proche.

## Open questions
1. Should the E6 proof go into a ticket? Recommendation: yes, after the merge, as a small `tooling` ticket (probe on the `interne` gateway, or a `docker version` ≥ 28 check in `server-deploy.sh`). It is listed in `durcissement-reporte.md`.
2. Should the main session wait for the `pare-feu` CI job before the merge to `main`? Recommendation: yes. The job depends on `nip.io`, so a red run needs a retry before it counts as a defect.
