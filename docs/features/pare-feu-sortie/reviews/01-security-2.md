Status: clean

## Sécurité
- [minor] [cost] app/egress/proxy.py:140-178: nothing caps the number of connections still reading headers or waiting on `getaddrinfo`. `getaddrinfo` has no timeout of its own and runs in the default executor, so many slow lookups can tie up its threads. The cap of 64 counts only tunnels. Defense in depth, because only the agent (internal network) and Caddy can reach the proxy. Fix: one counter or semaphore taken from `accept`, with an `asyncio.wait_for` on the resolution. Carried over from 01-1, 01-2, 01-3 and 01-security-1.
- [minor] [hardening] app/egress/proxy.py:25-29: on Python 3.12.12, `is_global` already refuses all of `2002::/16`, `2001::/32` and `3fff::/20`, so none of these explicit exclusions has a red mutation. Correction to 01-2, 01-3 and 01-4: `2001:1::1` lies outside `2001::/32` (that range is `2001:0000::/32`), so it cannot be the missing case. These lines only guard against a change of `ipaddress` in another Python version. Carried over from 01-2.

## Open questions
1. Should the two carried-over minors (cap on connections before the tunnel, timeout on resolution) go into the hardening ticket proposed in 01-4, Q1? Recommendation: yes, in that same small ticket after 05, with a test that sends 65 connections that never finish their headers. They do not block ticket 02.
