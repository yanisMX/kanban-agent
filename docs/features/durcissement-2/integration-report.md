Status: ready

The branch has 17 commits over main, is up to date with it, and `make check` is green (283 tests). I could not read the CI: `gh run list` timed out reaching api.github.com, so this is a note, not a block. The architecture (modules, invariants, tests, limits, log) and the changelog now describe the durcissement-2 changes. Smoke test: `create_server` on a fresh SQLite file, called in memory. `create_card` accepted `max_budget_usd=2`; `update_card` with 1000 unknown fields was refused with a short message (210 characters): "Champ non modifiable ou inconnu : f0 … f9, … 990 autres omis".

## Notes
- The `## Changements d'architecture` section of the feature architecture is empty, and no ticket adds any. I carried the code changes into `docs/architecture.md` anyway, from the diff and the QA report. The changes: `_lenient_datetime`, `Run.started_at` that can be `None`, the bounds on `finish_run`, the bounded messages, and the cap on unknown fields. I also replaced the old "Durcissement restant" limit with the minor findings still open from `reviews/final-security.md`.
- Everything is documentation. My smoke-test script sits in the scratchpad, outside the repo.

## Commandes proposées
Run them from `/Users/macdeisra/dev/kanban-agent` after `factory advance` has committed the documentation:
```
git checkout main
git merge --no-ff feature/durcissement-2 -m "Merge feature/durcissement-2"
git push origin main
```
Once the network is back, run `gh run list --branch feature/durcissement-2` before the merge to confirm the CI is green.

## Questions ouvertes
1. Should the CI be checked by hand before the merge, since I could not read it (network timeout)? Recommended answer: yes, run `gh run list --branch feature/durcissement-2` (or `gh run watch`) before `git merge`.
2. Should the refusals of `start_run` and `finish_run` also be tested through the orchestrators' adapter at step 3 (F-014)? Recommended answer: yes, as an acceptance criterion of the step 3 ticket that creates that adapter. This question comes from `reviews/final-security.md`.
