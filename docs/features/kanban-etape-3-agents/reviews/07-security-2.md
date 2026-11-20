# Review 07, security cycle 2

Status: clean

## Sécurité
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/conversion.py:92-110: carried over. Typst 0.15.1 has no offline flag, and the empty `--package-cache-path` does not stop a download. Only the filter blocks network access (no raw content, no metadata). I found no Markdown construct that bypasses it. This is an accepted risk recorded in M7. Defence in depth for later: run the subprocess with no network.
- [minor] [cost] /Users/yanismohamed/dev/kanban-agent/app/orchestrator/conversion.py:56: carried over. `communicate()` reads all of stderr into memory before cutting it to 500 characters. The 60 s timeout and the 2 MB input limit bound this.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/tests/test_conversion.py:203: the test only checks that `HOME` is not the card folder. It does not check that `HOME` is the empty folder outside the card, so `HOME=card_dir/..` would still pass (also raised in 07-4). Fix: assert that `HOME` equals the value passed to `--data-dir` and lies outside `card_dir`.
- [minor] [hardening] /Users/yanismohamed/dev/kanban-agent/tests/test_conversion.py:208-213: `.pandoc` and `.local/share/pandoc` are always planted together, and `HOME` is already empty. So `--data-dir` alone is not protected by a test: it is one layer of a defence that holds (also raised in 07-4).

## Open questions
1. Should the Typst subprocess run with no network (a network namespace, or an unreachable proxy through `HTTPS_PROXY`) to close the M7 gap fully? Recommended: no, not in this ticket. Raw content and metadata are both removed, and no escape through the writer is known. Look at it again in the final security review of the feature, or with OS-level isolation for the Dev role.
2. Carried over from 07-1, 07-3, 07-4 and 07-security-1: the brief gives f6872b9 (tests-fix-2) as the red commit, while the ticket's original red commit is 6eb3937. Recommended: raise at the retrospective how `factory next` finds the red commit after a tests-fix.
