# Review de sécurité finale, cycle 1

Status: clean

I found no blocking issue in the full diff of durcissement-5 (`main...HEAD`). The threat model is in `/Users/yanismohamed/dev/kanban-agent/docs/features/durcissement-5/architecture.md`, section « Menaces ». It adds no new trust boundary: it reuses F3, F4, F8, F9 and F10 from étape 4.

Entry points:
- the judge's text going into the `reviewer` comment;
- the `chart` blocks written by the agent in `rapport.md`;
- the file names Typst writes in the server's temporary pages folder;
- the `nonce` passed to `expand_charts`;
- `requirements.txt`.

Each entry point is traced, and each mitigation H1 to H10 exists and has a test:
- **H1:** `_flat` (`/Users/yanismohamed/dev/kanban-agent/app/orchestrator/results.py`) replaces the ten `str.splitlines` separators with a space in all three fields, before `_clip`. It is the only path from judge text to a comment.
- **H2 and H10:** past `MAX_CHARTS`, blocks are counted and no note is built. The omission line is a fixed phrase plus a number computed by the server (`/Users/yanismohamed/dev/kanban-agent/app/orchestrator/charts.py`).
- **H3 and H4:** the ASCII `fullmatch` filter and the sort by number (`/Users/yanismohamed/dev/kanban-agent/app/orchestrator/conversion.py:249-261`). The cut to `max_pages` happens before heavy pages are dropped, and `--pages` is kept.
- **H5:** the hostile report goes through `review_material` and the real Typst renderer.
- **H6:** proven through `create_app`.
- **H7:** the `nonce` is checked first. In `conversion._convert`, the check runs before `mkdir`/`rmtree`. All three callers use `secrets.token_hex(16)`.
- **H8:** `fonttools<4.69` is in `requirements.txt`. The test reads the real value from `pyproject.toml`.
- **H9:** the PID comes from the `Process` object, with a 2 s timeout.

The seven test files of the feature pass: 323 tests, exit 0. I found no injection, path traversal, secret exposure, unbounded cost or skippable control.

## Sécurité
- [minor] [hardening] app/orchestrator/conversion.py:255-261: each page is checked by path (`is_symlink`, `is_file`, `stat`), then read with `read_bytes()`. This leaves a TOCTOU gap. There is no realistic attack path: only Typst writes in the server's private temporary folder, outside the card. Possible fix: open with `O_NOFOLLOW` and read from the descriptor. Already noted in 01-security-1.
- [minor] [hardening] app/orchestrator/charts.py:208: the `where` f-string is still built for every block past `MAX_CHARTS`, then thrown away. This is O(1) per block, bounded by the 2 MB limit on `rapport.md`, so H2 still holds. Fix: build it inside the `number <= MAX_CHARTS` branch. Already noted in 03-1 and 03-security-1.
- [minor] [hardening] tests/test_review_material.py:482: in the hostile-report test (H5), `listener.accept()` is tried only once, right after rendering. A delayed connection would not be seen if the rendering chain ever changes. Fix: a short wait loop.
- [minor] [hardening] Visual separators outside `splitlines` (U+202E, zero-width spaces) can still make the text on one line of a `reviewer` comment misleading. This risk is accepted by the feature's architecture: the verdict alone decides what happens next.

## Open questions
None.
