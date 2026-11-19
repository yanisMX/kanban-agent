Status: clean

## Sécurité
- None. The method filter is on the only path to the MCP app, sits behind the guard, and fails closed. Every mitigation of the threat model for criteria 3, 4 and 9 has a test through the exposed entry point. `HEAD` and `OPTIONS` are not tested; review 03-1 already records this as minor, and both are refused by the same whitelist branch.
