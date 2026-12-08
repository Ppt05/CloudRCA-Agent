// Render architecture.svg to architecture.png with the Patrick Hand font (Google Fonts, OFL, has Vietnamese).
// Usage (from repo root): node docs/assets/render_png.mjs [path/to/frontend]
// Uses the Playwright already installed for frontend/ and the Microsoft Edge on this machine.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const frontend = resolve(process.argv[2] ?? join(here, "..", "..", "frontend"));
const { chromium } = createRequire(join(frontend, "package.json"))("@playwright/test");

const svg = readFileSync(join(here, "architecture.svg"), "utf8");
const [, w, h] = svg.match(/viewBox="0 0 (\d+) (\d+)"/).map(Number);
const html = `<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Patrick+Hand&display=block&subset=vietnamese" rel="stylesheet">
<style>html,body{margin:0;background:#FDFBF7}</style></head><body>${svg}</body></html>`;

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? "msedge" });
const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
await page.setContent(html, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
await page.locator("svg").first().screenshot({ path: join(here, "architecture.png") });
await browser.close();
console.log("wrote", join(here, "architecture.png"));
