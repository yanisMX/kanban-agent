// PROTOTYPE — captures d'écran de la maquette, pour que Claude (ou toi) la voie sans l'ouvrir.
// Sur le Mac, une seule fois :  npm i --prefix ~/.cache/kanban-capture playwright-core
// Puis :  node prototype/interface/capture.mjs prototype/interface/maquette-v5.html <dossier de sortie>
// Produit bureau.png, mobile.png, nouvelle.png, detail.png et affiche les erreurs JavaScript.
// playwright-core vit hors du dépôt (gitleaks parcourt tout le dossier) ; le navigateur est celui du cache Playwright.
import { createRequire } from "node:module";
import { readdirSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const home = process.env.KANBAN_CAPTURE_HOME ?? join(homedir(), ".cache/kanban-capture");
const { chromium, devices } = createRequire(join(home, "package.json"))("playwright-core");
const cache = join(homedir(), "Library/Caches/ms-playwright");
const shell = readdirSync(cache).filter((d) => d.startsWith("chromium_headless_shell-")).sort().pop();
const exe = join(cache, shell, "chrome-headless-shell-mac-arm64/chrome-headless-shell");

const [file, out = "."] = process.argv.slice(2);
const url = pathToFileURL(resolve(file)).href;
const shots = [
  ["bureau", { viewport: { width: 1440, height: 900 } }, async () => {}],
  ["mobile", devices["iPhone 13"], async () => {}],
  ["nouvelle", { viewport: { width: 1440, height: 900 } }, async (p) => { await p.click("text=Nouvelle carte"); await p.click("text=Créer la carte"); }],
  ["detail", { viewport: { width: 1440, height: 900 } }, async (p) => { await p.click("text=Sécuriser un serveur MCP"); }],
];
const browser = await chromium.launch({ executablePath: exe });
for (const [name, opts, act] of shots) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(url);
  await page.waitForSelector("[data-card]");
  await act(page);
  await page.waitForTimeout(500);
  const [sw, iw] = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  await page.screenshot({ path: join(out, name + ".png") });
  console.log(`${name}: ${sw > iw ? "DÉBORDE horizontalement" : "largeur ok"}, erreurs: ${errors.length ? errors.join(" | ") : "aucune"}`);
  await ctx.close();
}
await browser.close();
