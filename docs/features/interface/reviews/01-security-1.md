# Security review 01, cycle 1

Status: clean

## Sécurité
- [minor] [path] `app/web/static.py`, `_read_regular_file`: the code checks `realpath`, then calls `open`. Between the two, a path can change (time-of-check to time-of-use gap). `O_NOFOLLOW` covers only the last segment, so a directory replaced by a link in that gap is not caught. Risk is low: `dist` is built into the image, and neither the agent nor a client can write there. Carried over from 01-1 and 01-2.
- [minor] [hardening] `app/web/static.py`, `_read_regular_file`: no test proves `O_NOFOLLOW` on its own. Mutation replayed: with `os.O_NOFOLLOW` removed, all 135 tests stay green, because the `realpath` check already refuses `leak.js`, `leak.txt` and `outside/`. This is defense in depth on top of a control that holds, and it only matters in the race above. Fix if wanted: a test that patches `os.path.realpath` to return the target unchanged, then checks that `/assets/leak.js` still answers 404.
- [minor] [hardening] `app/web/static.py`, `_is_reserved`: the prefix test is case-sensitive and does not handle a doubled slash. `/API/me`, `//api/me` and `/Cards/1/deliverable` therefore get `index.html`. No route is masked: no existing route answered these paths before, the response is the public front, and all security headers are set. Noted only so that a future reader does not take the prefixes for an access control.
