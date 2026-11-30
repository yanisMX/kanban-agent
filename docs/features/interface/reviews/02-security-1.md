# Security review 02, cycle 1

Status: clean

## Sécurité
- [minor] [missing-mitigation] web/tests/session.test.tsx:84-95,138-153: the I18 test ("no request for 30 s after a 401") passes without proving much, because ticket 02 has no polling and the app only ever sends `GET /api/me`. Asset: server load and session state (F11). Fix: ticket 04 must repeat this test with `usePolling` running (401 during polling, then 30 s of simulated time, zero new requests) and include the mutation "polling not stopped after 401".
- [minor] [hardening] web/src/routing.ts:8 and web/src/api/client.ts:93-103: the card id in the route has no upper bound. A very long id becomes `1e+21` or `Infinity` in `/api/cards/…`. The server returns 404 or 422, so there is no attack path. Fix: accept only `Number.isSafeInteger(id)` in `parseRoute`, or treat anything else as `notFound`.
- [minor] [auth] web/src/App.tsx:50-57: already recorded in review 02-1, and I confirm it. If `DELETE /api/session` fails on a non-401 error (network, 500), the app returns to the sign-in page while the cookie stays valid. On a shared device (story 7) the user believes they are signed out. Fix: show the error and stay signed in, except on a 401.
