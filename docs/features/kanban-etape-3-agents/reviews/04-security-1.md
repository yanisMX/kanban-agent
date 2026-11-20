# Review 04, security cycle 1

Status: clean

## Sécurité
- [minor] [path] app/orchestrator/path_guard.py:21 `_unsafe_pattern`: a brace pattern such as `{..,x}/*` in `Glob.pattern` or `Grep.glob` passes (checked by hand). If the CLI's glob engine expands braces, the agent could list file names outside the card folder (other card folders under `/work/cards`). Reading them stays blocked by the guard on `Read`/`Grep.path`, so only file names are exposed. Fix: refuse `{` and `}` (or `..` anywhere in the pattern) and test `{..,x}/*`.
- [minor] [hardening] app/orchestrator/path_guard.py:31: `WebFetch` is allowed with any URL, including `http://169.254.169.254/` (Hetzner metadata, cloud-init user data) and internal Docker names (`agent:8000`). The CLI upgrades `http` to `https`, which these services do not serve, and `/mcp` still requires the bearer token. So I see no realistic path today, but this SSRF threat is missing from the threat model. Fix: add it to "Menaces", and optionally refuse in the guard any `WebFetch` URL whose host is an IP literal, a private or link-local address, or a single-label name.
- [minor] [secrets] app/orchestrator/sdk_runner.py:70 `env={"KANBAN_TOKEN_USER": ""}`: until tickets 08 and 09, the CLI still inherits `AGENT_TOKEN` and `KANBAN_TOKEN_TRIAGE/_WORKER/_REVIEWER` through the SDK's `os.environ` merge. The agent has no `Bash`, and `Read /proc/self/environ` is refused, so nothing reaches them. `SdkRunner` is not wired into production yet. Ticket 09 should check that these variables are really gone.
- [minor] [secrets] app/orchestrator/sdk_runner.py:107: `logger.warning("Plantage du SDK : %s", str(error)[:300])` includes the CLI's stderr. It is truncated and goes to the log only, as M14 requires, but it is not filtered. This is acceptable as defense in depth.

## Open questions
1. Should the path guard refuse `{` and `}` in `Glob.pattern` / `Grep.glob`? Recommended: yes, in a small hardening item (ticket 05 or a hardening ticket), with a test for `{..,x}/*`. It costs nothing and does not depend on how the CLI's glob engine behaves.
2. Should `WebFetch` to internal or metadata addresses be refused in the guard, or recorded as an accepted risk? Recommended: add it to "Menaces" now as an accepted risk, relying on the HTTPS upgrade and the bearer token on `/mcp`. Add a host check to the guard in the same hardening item if the user agrees.
