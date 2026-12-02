# Revue de sécurité 11, cycle 1

Status: clean

## Sécurité
- None. Two things hold:
  - I21: the server listens on `127.0.0.1` only, the refusal is tested on 5 hosts plus the default case, and the Dockerfile copies neither `scripts/` nor `tests/` (both proven by mutation).
  - I6: removing the CSP detector from `capture.mjs` makes a test fail.
- Accepted residual risk: the fixed test token and the fixed `/mcp` token are documented in the docstring. The listening address is local and the data is fake.
