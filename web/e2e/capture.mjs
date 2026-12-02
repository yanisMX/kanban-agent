/* global console, process, document, window, PerformanceObserver */
// Bout en bout léger (seam 3) : le vrai serveur de scripts/e2e_server.py, vu par un vrai navigateur.
// Avant : npm run build --prefix web, puis uv run python scripts/e2e_server.py (HTTPS sur 127.0.0.1:8443).
// Une seule fois : npm i --prefix ~/.cache/kanban-capture playwright-core (hors du dépôt : gitleaks).
// Puis : node web/e2e/capture.mjs <dossier de sortie>
// Sort avec le code 1 sur : erreur JavaScript, violation de CSP (I6), débordement à 390 px,
// CLS au moins 0,1 avec 30 cartes, animation sous reducedMotion "reduce" après un déplacement,
// colonnes non empilées sur toute la largeur à 390 px.
import { createRequire } from "node:module";
import { mkdirSync, readdirSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const BASE = "https://127.0.0.1:8443";
const TOKEN = "e2e-token";
const home = process.env.KANBAN_CAPTURE_HOME ?? join(homedir(), ".cache/kanban-capture");
const { chromium, devices } = createRequire(join(home, "package.json"))("playwright-core");
// KANBAN_CAPTURE_CHROME remplace le navigateur ; par défaut, le headless shell de Playwright sur macOS arm64.
const defaultChrome = () => {
  const cache = join(homedir(), "Library/Caches/ms-playwright");
  const shell = readdirSync(cache).filter((d) => d.startsWith("chromium_headless_shell-")).sort().pop();
  return join(cache, shell, "chrome-headless-shell-mac-arm64/chrome-headless-shell");
};
const executablePath = process.env.KANBAN_CAPTURE_CHROME ?? defaultChrome();

const out = process.argv[2] ?? ".";
mkdirSync(out, { recursive: true });
const failures = [];
const fail = (profile, message) => failures.push(`${profile} : ${message}`);

const profiles = [
  { name: "bureau", options: { viewport: { width: 1440, height: 900 } }, narrow: false },
  { name: "iphone", options: devices["iPhone 13"], narrow: true },
];

// Avant tout script de la page : violations de CSP et décalages de mise en page.
const observe = () => {
  window.__csp = [];
  window.__cls = 0;
  document.addEventListener("securitypolicyviolation", (e) => {
    window.__csp.push(`${e.violatedDirective} ${e.blockedURI}`);
  });
  new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.__cls += entry.value;
  }).observe({ type: "layout-shift", buffered: true });
};

async function open(browser, profile, extra = {}) {
  const context = await browser.newContext({ ...profile.options, ignoreHTTPSErrors: true, ...extra });
  const login = await context.request.post(`${BASE}/api/session`, {
    data: { id_token: TOKEN },
    headers: { Origin: BASE },
  });
  if (!login.ok()) throw new Error(`connexion refusée : ${login.status()}`);
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.addInitScript(observe);
  await page.goto(`${BASE}/`);
  await page.waitForSelector("article");
  return { context, page, errors };
}

async function check(browser, profile) {
  const { context, page, errors } = await open(browser, profile);
  await page.waitForTimeout(1500);
  const cards = await page.locator("article").count();
  if (cards < 30) fail(profile.name, `${cards} cartes affichées au lieu de 30`);
  const { csp, cls, scrollWidth, innerWidth } = await page.evaluate(() => ({
    csp: window.__csp,
    cls: window.__cls,
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  for (const message of errors) fail(profile.name, `erreur JavaScript : ${message}`);
  for (const violation of csp) fail(profile.name, `violation de CSP : ${violation}`);
  if (cls >= 0.1) fail(profile.name, `CLS ${cls.toFixed(3)} >= 0.1`);
  if (profile.narrow && innerWidth !== 390) fail(profile.name, `largeur ${innerWidth} au lieu de 390`);
  if (scrollWidth > innerWidth) fail(profile.name, `débordement horizontal ${scrollWidth} > ${innerWidth}`);
  // Téléphone : les 4 colonnes s'empilent de haut en bas, chacune sur toute la largeur de la page.
  if (profile.narrow) {
    const boxes = await page.evaluate(() =>
      [...document.querySelectorAll("section.col")]
        .map((c) => c.getBoundingClientRect())
        .map((r) => ({ x: r.x, y: r.y, width: r.width })),
    );
    const content = innerWidth - 32;
    const stacked = boxes.every((b, i) => i === 0 || b.y > boxes[i - 1].y);
    const full = boxes.every((b) => Math.abs(b.width - content) <= 2 && Math.abs(b.x - boxes[0].x) <= 1);
    if (boxes.length !== 4 || !stacked || !full) fail(profile.name, `colonnes non empilées : ${JSON.stringify(boxes)}`);
  }
  await page.screenshot({ path: join(out, `${profile.name}.png`) });
  console.log(`${profile.name} : ${cards} cartes, CLS ${cls.toFixed(3)}, largeur ${scrollWidth}/${innerWidth}`);
  await context.close();
}

// Sous « reduce », un déplacement ne doit lancer aucune animation (CSS, Web Animations, Motion).
async function reduced(browser, profile) {
  const { context, page, errors } = await open(browser, profile, { reducedMotion: "reduce" });
  const list = await context.request.get(`${BASE}/api/cards`, { headers: { Origin: BASE } });
  const waiting = (await list.json()).cards.find((c) => c.status === "needs_info" && !c.failed);
  const move = await context.request.post(`${BASE}/api/cards/${waiting.id}/move`, {
    data: { status: "todo" },
    headers: { Origin: BASE },
  });
  if (!move.ok()) throw new Error(`déplacement refusé : ${move.status()}`);
  let running = 0;
  for (let i = 0; i < 40; i++) {
    await page.waitForTimeout(200);
    running = Math.max(running, await page.evaluate(() => document.getAnimations().length));
  }
  for (const message of errors) fail(`${profile.name} reduce`, `erreur JavaScript : ${message}`);
  if (running > 0) fail(`${profile.name} reduce`, `${running} animation(s) après un déplacement`);
  console.log(`${profile.name} reduce : ${running} animation(s) après le déplacement`);
  await context.close();
}

const browser = await chromium.launch({ executablePath });
try {
  for (const profile of profiles) await check(browser, profile);
  for (const profile of profiles) await reduced(browser, profile);
} catch (error) {
  fail("capture", String(error));
} finally {
  await browser.close();
}
if (failures.length) {
  for (const line of failures) console.error(`ÉCHEC ${line}`);
  process.exit(1);
}
console.log("Bout en bout : aucune erreur.");
