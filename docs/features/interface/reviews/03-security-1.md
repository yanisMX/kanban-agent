# Security review 03, cycle 1

Status: clean

## Sécurité
- [minor] [auth] web/src/identity/firebase.ts:36-43: if `getIdToken()` throws, `signOut` is never called, so the Firebase session stays in memory in the tab until reload. Nothing is persisted (`inMemoryPersistence`). Fix: wrap it in `try { return await user.getIdToken(); } finally { await sdk.signOut(auth); }` and add a seam 2b test (same as review 03-1).
- [minor] [missing-mitigation] [tests] web/src/pages/SignInPage.tsx:66 / web/tests/signin.test.tsx (I4): replacing `navigate("/", { replace: true })` with `navigate("/")` (`pushState`) keeps all 26 tests green. The URL with `oobCode` then stays in the tab history (back button). The risk is low because the code was just used and cannot be used again. Fix: in the I4 test, compare `window.history.length` before and after sign-in, or spy on `history.replaceState`.
- [minor] [tests] web/tests/firebase-identity.test.ts ("déconnecte le SDK avant de rendre le jeton"): if `signOut` is started without `await` (`void Promise.resolve().then(() => signOut(auth))`), the test stays green. It checks the order of the calls, not that `signOut` ends before the token is returned. Fix: give the fake `signOut` a promise that the test resolves itself, and check that the token is not returned before it resolves.
- [minor] [auth] web/src/pages/SignInPage.tsx:45-69: after a failed email-link attempt (401/403/503, or `unavailable` caused by the network), `oobCode` stays in the address and the pending address stays in `sessionStorage`. On an `unavailable` failure the code may still be valid. `Referrer-Policy: same-origin` limits the leak. Fix: replace the address with `/connexion` after every attempt (same as review 03-1).
