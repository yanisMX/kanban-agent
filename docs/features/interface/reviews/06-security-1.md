# Security review 06, cycle 1

Status: clean

## Sécurité
- [minor] [hardening] web/src/routing.ts:9 and web/src/api/client.ts:96: a very long id in the address bar (`/cartes/99999999999999999999999`) becomes a decimal number in JavaScript, so the app requests `/api/cards/1e+23`. Nothing leaks: the id can only be digits, and the server rejects it (404 or 422). But any refusal other than a 404 is swallowed (see 06-1), so the drawer just shows "Carte". Fix: in `parseRoute`, send ids above `Number.MAX_SAFE_INTEGER` to `notFound`.
- [minor] [cost] web/src/board/CardDrawer.tsx:29-34: after « Carte introuvable », the drawer keeps re-reading the card every 5 s until it is closed. The cost is one small request every 5 s per open tab, and it stops when the tab is hidden, so it is not a real attack path. Fix: stop the 5 s refresh once the card is missing.
- [minor] [hardening] web/tests/drawer.test.tsx:273-291: the I1 test plants hostile text in the description and comments, but not in `subject`, `goal`, `audience` or `title`. These are shown the same plain-text way, so this only widens the test. Fix: add a hostile string in the card details.
