# Security review 08, cycle 1

Status: clean

## Sécurité
- None. Server text, `detail` included, is shown as JSX text, and the I1 test covers a hostile `detail` on a 409 from the move request. The deliverable file name is cleaned on the client, and the I20 test at the drawer level fails when the cleanup is removed. No user input picks the request path or the move target. The new code uses no raw-HTML API, no `eval` and no browser storage. The server stays the authority.
