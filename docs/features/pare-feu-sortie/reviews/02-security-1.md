Status: clean

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/docker-compose.yml, service `proxy`: there is no `pids_limit` and no `cpus`. E11 holds through the 64-tunnel cap, the timeouts and `mem_limit: 128m`, and the proxy is a single asyncio process. Adding `pids_limit: 64` and `cpus: 0.5` would cap a runaway proxy without changing its behaviour.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/docker-compose.yml, network `interne`: only `gateway_mode_ipv4` is isolated. If IPv6 were turned on for the network later (`enable_ipv6`, or a daemon default), the host's IPv6 address on the bridge would be reachable from `agent` (E6). Today IPv6 is off (checked by `docker network inspect`), so there is no attack path. Fix: add `com.docker.network.bridge.gateway_mode_ipv6: isolated`, or a seam 4 test that `interne` does not enable IPv6.

## Open questions
None. The digest question from review 02-1 is settled: the current digest matches the pinned one, so no `needs-ticket` is needed.
