Status: blocking

## Sécurité
- [blocking] [bypass] app/egress/proxy.py:21 : `_AUTHORITY` ends with `$`, which also matches before a final `\n`. An agent sends `CONNECT a.test:80\n HTTP/1.1` (the request line is split only on `\r\n`, line 155). The `target` with its `\n` then goes into the log (lines 170, 177, 180, 183, 196). One refusal becomes two lines, which breaks criterion 7 and mitigation E9 (« nom validé par motif strict avant tout log »). Fix: use `\Z` or `_AUTHORITY.fullmatch`. Add a test through the socket: a target that ends with `\n` gets `400` and one line with destination `-`. Then check that the test goes red when `$` is put back.
- [minor] [cost] app/egress/proxy.py:140-178 : nothing limits connections that are still reading headers or waiting for `getaddrinfo`, which has no time limit of its own in the proxy. The cap of 64 counts only tunnels. This is defense in depth: only the agent can reach the proxy. Carried over from 01-1 and 01-2.
- [minor] [hardening] app/egress/proxy.py:25-29 : on Python 3.12, `is_global` already refuses the explicit exclusions `2002::/16` and `3fff::/20`. `2001::/32` has no test that uses a global address of the range, such as `2001:1::1`. These lines guard against a change in another Python version but have no proof. Carried over from 01-2.

## Open questions
1. Should one regression test of this kind cover every line terminator (`\n` alone, `\r` alone)? Recommendation: yes, a parametrized test with `\n` and `\r` at the end of the target. `\r` is already refused by the character class, so only `\n` changes the behaviour, but that test keeps the guarantee if the code changes.
