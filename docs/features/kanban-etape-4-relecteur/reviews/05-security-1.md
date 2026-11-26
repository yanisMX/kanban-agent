# Review de sécurité 05, cycle 1

Status: clean

I reviewed the security of ticket 05 over the diff 93277c9~1..9545a69 (`app/orchestrator/card_files.py`, `chart_draw.py`, `conversion.py`, `no_images.lua` and the new tests), checked against threats R5 to R9, R16 and R17 in `/Users/yanismohamed/dev/kanban-agent/docs/features/kanban-etape-4-relecteur/architecture.md`. I traced the three entry points.
- **`rapport.md` to the drawing:** the report is read with `O_NOFOLLOW` and checked with `fstat` (regular file, 2 MB at most). Pydantic validates it with bounds, and a pie must have non-negative values with a positive sum. `chart_draw` gets only `model_dump` output on stdin, with fixed argv and no shell. File names are checked against `^[0-9]{1,2}\.png$`. `parse_math=False` is set on every text, through `findobj(Text)` before `tight_layout`. The process runs with `python -I`, and its cwd, `HOME` and `MPLCONFIGDIR` all point to an empty `draw-empty-` folder outside the card. Its environment has no secret, and it is killed by `asyncio.timeout` or on cancellation.
- **`rapport.md` to pandoc and Typst:** only images in an exact list are admitted, passed in `KANBAN_IMAGES` with no path normalisation. They live in `.graphiques-<128-bit nonce>/`, created with an exclusive `mkdir(0o700)` and removed in a `finally`. An admitted image has no attribute and a fixed alt text.
- **`livrable.md` and its route:** the file is written to a random temporary name opened with `O_EXCL | O_NOFOLLOW`, then moved with `os.replace`. The route still reopens it with `O_NOFOLLOW`.

Every mitigation of R5 to R9, R16 and R17 has a test, and the review 05-1 mutations (F-016) confirm them. I found no blocking path and no new finding.

## Sécurité
None.

## Open questions
None.
