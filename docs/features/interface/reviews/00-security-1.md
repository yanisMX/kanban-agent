# Security review 00, cycle 1

Status: clean

## Sécurité
- [minor] [bypass] `web/eslint.config.js:30`: the I1/I2 rules (`no-restricted-syntax` for innerHTML, insertAdjacentHTML, document.write, localStorage, indexedDB, cookie, sessionStorage) apply only to `**/*.{ts,tsx}`. I checked this in a copy outside the repository. A `src/x.js` that assigns `e.innerHTML` and reads `globalThis.localStorage`, imported from a `.ts` file through a `src/x.d.ts`, passes `tsc --noEmit` and ESLint (exit 0) and would reach the bundle. Entry point: front code written by an agent. Asset: card text rendered in the DOM (F18), browser storage. Fix: widen `files` to `**/*.{js,jsx,mjs,cjs,ts,tsx}`, or refuse `.js` files under `src/`. Then add a `src/x.js` case to the parametrized ESLint test.
- [minor] [bypass] `web/eslint.config.js:24`: no `linterOptions: { noInlineConfig: true }`. A `// eslint-disable-next-line no-restricted-syntax` comment turns off the XSS and storage rules (checked: exit 0 on `e.innerHTML = "x"`). Fix: `linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: "error" }`, plus a test that a disable comment does not stop the error.
- [minor] [hardening] `web/eslint.config.js:9-17`: the selectors miss computed and indirect access, such as `document["cookie"]`, `globalThis.document.cookie` and `e["innerHTML"] = …` (checked: none of these are flagged). This is defense in depth: the session cookie is `HttpOnly`, and the CSP and review remain. It adds to the `window["localStorage"]` / `document.writeln` finding already in review 00-1.
- [minor] [hardening] `.github/workflows/ci.yml:20`: `actions/setup-node@v4` is pinned by tag, not by commit SHA. This matches the other actions in the repository; it is dependency pinning with no realistic attack path here.
