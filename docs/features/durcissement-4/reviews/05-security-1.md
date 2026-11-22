# Review 05, security cycle 1

Status: clean

Ticket 05 is clean on security. I reviewed b9c652a~1..HEAD, which changes `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/deliverable_http.py` and `/Users/yanismohamed/dev/kanban-agent/tests/test_deliverable.py`.
- **Entry point traced:** `GET /cards/{card_id:int}/deliverable`. The bearer guard checks the `user` token first and the route checks the actor again. The card id is an integer path parameter, and the format comes from the stored card, not from the request. `LocalCardFiles.deliverable` then checks the file (regular file, not a link, inside the card folder). Only after that does the route open it with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`, check it with `fstat`/`S_ISREG`, and stream it from that same descriptor.
- **Error handling:** every `OSError` and every non-regular file gives the fixed 404 with no path in it. The descriptor is closed on each early return.
- **Threat model:** mitigation D7 (O_NOFOLLOW, fstat regular, served from the descriptor, O_NONBLOCK against a FIFO) is fully in place and tested. The tests replace the file after the check with a link (md, pdf, docx), a directory or a FIFO, and the FIFO test has a time bound. Reviews 05-1 and 05-2 already replayed the O_NOFOLLOW and O_NONBLOCK mutations and both turned the tests red, so I did not replay them again.
- **Secrets:** none exposed. The headers (attachment, nosniff, no-store) are unchanged.

## Sécurité
- [minor] [path] app/orchestrator/deliverable_http.py:63: `O_NOFOLLOW` only protects the last path component. A card folder replaced by a symlink, or a hard link `rapport.<fmt>` pointing to `/data/kanban.db`, would still be served. The architecture already accepts this risk, and the agent has no tool that can create links or rename folders (no `Bash`). If that ever changes, the fix is to open the folder with `O_DIRECTORY | O_NOFOLLOW`, then open the file relative to it (`dir_fd`), and refuse `st_nlink > 1`.
- [minor] [hardening] app/orchestrator/deliverable_http.py:79: `Content-Length` is fixed from `fstat` before streaming. A file that changes size during the read gives a protocol error rather than a leak. The risk is low because `rapport.*` is written atomically.
