# Final security review: durcissement-4

Status: clean

I found no blocking defect in the full durcissement-4 diff (92da7c2..HEAD), and the threat model is fully covered: each of D1 to D12 has a working control and a test.
- **What I traced:** every entry point the diff touches:
  - `rapport.md` going into pandoc/Typst (`app/orchestrator/no_images.lua`)
  - the agent's tool calls going through the `PreToolUse` hook into `check_tool_call` (`app/orchestrator/path_guard.py`). The hook still has `matcher=None` and `on_failure="block"`, and the `WebFetch` branch runs before `OPEN_TOOLS`.
  - `resets_at` from the SDK and orphan runs (`app/orchestrator/reconciler.py`)
  - `GET /cards/{id}/deliverable` (`app/orchestrator/deliverable_http.py`)
- **Probes:** I sent about 20 extra URLs and patterns through `check_tool_call`: a zoned IPv4-mapped address, `[::ffff:7f00:1]`, `https:/x`, `https:x`, `0`, `[::]`, `xn--`, `%41`, circled digits, U+3002, `#@`, and `a.b@c`. Every internal form was refused. Only the gaps listed below get through.
- **Earlier findings:** the blocking findings from earlier cycles are fixed: the `typst:*` attributes (02-security-1), and the FIFO and F-016 mutation gaps (03-1, 05-1).
- **Tests:** `tests/test_path_guard.py` and `tests/test_deliverable.py` pass (144). A wider run that also includes `tests/test_orchestrator_guards.py`, `tests/test_conversion.py` and `tests/test_kanban_contracts.py` had not finished when I wrote this, so I don't have its result. Earlier reviews reported `make check` green (958).

## Sécurité
- [minor] [path] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/path_guard.py:27-32 `_unsafe_pattern`: glob character classes and escapes still spell a parent segment without the `..` substring. `[.][.]/*` and `.\./*` are both accepted (I checked both). The difference from braces is that braces expand to a literal `..` before the directory walk, while a directory walk normally never lists `..`, so these probably match nothing. At worst they would expose file names, never file contents (`Read` and `Grep.path` stay resolved under the card). Fix: refuse `\` anywhere and refuse a segment made only of `.`, `[`, `]` and `?`, with a test.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/path_guard.py:40-51 `_embedded_ipv4`, carried over from 03-security-1: `[::ffff:0:7f00:1]` (SIIT) and `[fec0::1]` (site-local) are accepted. The Docker network is IPv4 only and there is no translator, so neither is reachable here. Fix: add the `::ffff:0:0/96` prefix and refuse `is_site_local`.
- [minor] [ssrf] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/path_guard.py `_check_host`: names that resolve to internal addresses still pass, such as `169.254.169.254.nip.io` or `metadata.google.internal`. This is the DNS risk the spec accepts (choice A), and it is now documented in `docs/features/kanban-etape-3-agents/architecture.md`. The only remedy is an egress firewall on the container. The gap between Python's `idna` codec (IDNA 2003) and WHATWG's UTS 46 also stays theoretical: no exploitable case was found.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/no_images.lua:119-122, carried over from 02-security-2:
  - The `Cell`, `Row`, `TableHead` and `TableFoot` keys are never called by pandoc's Lua filters, so attributes on table rows and cells are not cleaned. The Markdown reader cannot set them, so this is only a latent gap.
  - The prefix list (`typst:`, `tex:`, `latex:`, `html:`) is a deny-list. An allow-list, or dropping every key that contains `:`, would hold if a future pandoc adds a new prefix.
- [minor] [path] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/deliverable_http.py:63, carried over from 05-security-1: `O_NOFOLLOW` only protects the last path component. A card folder replaced by a symlink, or a hard link `rapport.<fmt>` pointing at the database, is not covered. The agent has no tool that can create links. Fix if that ever changes: open the folder with `O_DIRECTORY|O_NOFOLLOW`, open the file through `dir_fd`, and refuse `st_nlink > 1`.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/tests/test_sdk_cli_settings.py:25-36 `_offline`: on macOS the CLI can still read a Keychain credential. Any request goes to `127.0.0.1:9`, a closed port, so nothing leaves the machine. Setting `ANTHROPIC_API_KEY` to a dummy value would make this explicit.
- [minor] [docs] /Users/yanismohamed/dev/kanban-agent/docs/architecture.md, sections Sécurité and Limites: they still list the stacked braces, the missing `WebFetch` host check and the uncapped `resets_at` as open risks. The integrator should update them at merge and add the new remaining risks (DNS, redirects, the IPv6 forms above).

## Open questions
1. Should the minors above (glob classes and escapes, SIIT and site-local IPv6, the attribute allow-list, the ineffective table keys) be fixed in this feature? Recommended answer: no. None has a realistic attack path in this deployment, so they belong in one later hardening ticket, together with the absolute floor for column widths carried over from 02-2.
2. Should the egress firewall on the container, the only real fix for SSRF through DNS, get its own ticket? Recommended answer: yes, as an infrastructure (tooling) ticket that blocks private ranges on the Docker network. It stays out of scope here, as the spec says.
