# Review de sécurité 01, cycle 1

Status: clean

I read the diff from d44a3ca~1 to HEAD. It changes `/Users/yanismohamed/dev/kanban-agent/app/orchestrator/conversion.py`, `/Users/yanismohamed/dev/kanban-agent/tests/test_review_material.py` and `/Users/yanismohamed/dev/kanban-agent/tests/test_conversion.py`. I checked each one against the threat model in `/Users/yanismohamed/dev/kanban-agent/docs/features/durcissement-5/architecture.md`. This ticket covers threats H3, H4, H5 and H9. It crosses boundaries F4 (`rapport.md` → pandoc/Typst) and F9 (pages → judge).

The only new input comes from Typst: the names of the files it writes in the temporary folder. The server creates that folder with `tempfile`, outside the card, so the agent cannot write there. In `render_pages`:
- Only names that pass `re.fullmatch(r"page-([0-9]+)\.png", ...)` are kept. The pattern uses ASCII digits only, and `fullmatch` rejects a trailing newline.
- `int` cannot hit the 4 300-digit limit, because a file name is 255 bytes at most.
- Pages are sorted by number and cut to `max_pages`. Pages over 3 MB are dropped after the cut. Symlinks and non-regular files are still skipped.
- `--pages 1-<max_pages>` is still passed to Typst.

Each mitigation in this ticket exists and has a test:
- **H3:** 12 pages written by a fake typst give 10 pages, through both `render_pages` and `review_material`. A heavy page 3 does not let page 11 in.
- **H4:** `page-x.png`, `autre.png` and `page-٣.png` are ignored without an exception.
- **H5:** a hostile report goes through `LocalCardFiles.review_material` and the real Typst. The test checks for a single `image(`, no `chart.png`, no nonce-zero folder, no `#read`, no `data:`, and no local connection.
- **H9:** the PID comes from the `Process` object, the timeout is 2 s, and a 15 s bound fails the test if the process is not killed.

I found no injection, path traversal, secret exposure, unbounded cost or bypassable control. I did not replay any mutation, because I must leave the files unchanged. I relied on the four mutations the reviewer replayed in `reviews/01-1.md`.

## Sécurité
- [minor] [hardening] app/orchestrator/conversion.py:255-261: each page is checked by path (`is_symlink`, `is_file`, `stat`), then read with `read_bytes()`. This leaves a time-of-check/time-of-use gap. There is no realistic attack path: only Typst writes in the server's private temporary folder, and the agent has no access to it. Possible hardening: open each page with `O_NOFOLLOW` and read it from the descriptor (`fstat`), as the deliverable route does.
- [minor] [hardening] tests/test_review_material.py, hostile-report test: `listener.accept()` is tried only once, right after rendering. That is enough today because Typst opens no delayed connection. A short wait loop would also catch a delayed connection, if the rendering chain ever changes (H5).

## Open questions
None.
