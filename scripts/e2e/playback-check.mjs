// Measures Explore playback in a real browser, frame by frame, for one simulation.
//
//   node scripts/e2e/playback-check.mjs [--sim sim_ref_visual-reference-64-run] [--view 3d|map] [--mode snapshots|smooth]
//                                       [--out docs/portal/playback/<label>] [--seconds 90] [--latency 0]
//
// Needs the dev stack (scripts/dev-portals.sh) and Playwright (PW_CHANNEL=chrome uses an installed Chrome).
// What it records, without trusting the app's own bookkeeping:
//   - every WebGL drawArrays(POINTS) call per animation frame: the particle count actually drawn
//   - per animation frame: the HUD redshift text, the "shown" count text, the loading marker, the <img> state (map view)
//   - window.__playback (if the app exposes it): snapshot id, LOD and timing of each frame the viewer committed
//   - a CDP screencast of the page; frames are saved as JPEG with timestamps for luminance analysis
//   - every /particles and /density request with timings
// Output: <out>/timeline.json, <out>/requests.json, <out>/frames/*.jpg, <out>/frames.json
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const arg = (k, d) => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d);
const SIM = arg("--sim", "sim_ref_visual-reference-64-run");
const VIEW = arg("--view", "3d");
const MODE = arg("--mode", "snapshots");
const SECONDS = Number(arg("--seconds", "150"));
const LATENCY = Number(arg("--latency", "0")); // ms added to every request (slow-network test)
const OUT = path.resolve(ROOT, arg("--out", `docs/portal/playback/${VIEW}-${MODE}`));
const USER = "http://localhost:5173";
const { chromium } = createRequire(import.meta.url)("playwright");
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(path.join(OUT, "frames"), { recursive: true });

const browser = await chromium.launch(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {});
const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
await ctx.addInitScript(() => {
  // Count points drawn per animation frame, straight from WebGL.
  const log = (window.__probe = { draws: [], frames: [] });
  let pending = 0;
  for (const C of [WebGLRenderingContext, WebGL2RenderingContext]) {
    const orig = C.prototype.drawArrays;
    C.prototype.drawArrays = function (mode, first, count) {
      if (mode === this.POINTS) pending += count;
      return orig.call(this, mode, first, count);
    };
  }
  const tick = (t) => {
    const hud = document.querySelector(".hud-z")?.textContent ?? null;
    const panel = document.querySelector(".explore-panel .faint.num")?.textContent ?? "";
    const img = document.querySelector(".explore-map img");
    const cv = document.querySelector(".explore-map canvas");
    const pb = window.__playback?.current ?? null;
    log.frames.push({
      t, points: pending, hud, shown: (panel.match(/([\d,]+) shown/) || [])[1] ?? null, loading: panel.includes("loading"),
      img: img ? { src: img.getAttribute("src"), complete: img.complete, w: img.naturalWidth, rect: img.getBoundingClientRect().toJSON() } : null,
      // after the fix the map is drawn on a canvas that records which snapshot it holds
      canvas: cv ? { snapshot: cv.dataset.snapshot ?? null, w: cv.width, visible: cv.style.visibility !== "hidden", rect: cv.getBoundingClientRect().toJSON() } : null,
      pb,
    });
    pending = 0;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
});
const page = await ctx.newPage();
const requests = [];
page.on("requestfinished", async (r) => {
  const u = r.url();
  if (!/\/particles|density|\/field/.test(u)) return;
  const tm = r.timing();
  requests.push({ url: u.replace(USER, ""), start: tm.startTime, end: tm.startTime + tm.responseEnd, ms: tm.responseEnd });
});

if (LATENCY) {
  const net = await ctx.newCDPSession(page);
  await net.send("Network.enable");
  await net.send("Network.emulateNetworkConditions", { offline: false, latency: LATENCY, downloadThroughput: 4 * 1024 * 1024, uploadThroughput: 1024 * 1024 });
}
const q = new URLSearchParams({ sim: SIM, ...(MODE === "smooth" ? { smooth: "1" } : {}) });
await page.goto(`${USER}/explore?${q}`);
await page.waitForSelector(".explore-time .play");
if (VIEW === "map") await page.click("button:has-text('Density map')");
if (MODE === "smooth") await page.click("button:has-text('Smooth')").catch(() => {});
// Rewind to the first snapshot, let it load, then play.
await page.$eval(".explore-time input[type=range]", (el) => {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, "0"); // React-tracked value
  el.dispatchEvent(new Event("input", { bubbles: true }));
});
await page.waitForTimeout(4000);

const cdp = await ctx.newCDPSession(page);
const frames = [];
cdp.on("Page.screencastFrame", async (f) => {
  const name = `${String(frames.length).padStart(5, "0")}.jpg`;
  fs.writeFileSync(path.join(OUT, "frames", name), Buffer.from(f.data, "base64"));
  frames.push({ file: name, ts: f.metadata.timestamp });
  await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
});
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 70, everyNthFrame: 1 });
const t0 = await page.evaluate(() => performance.now());
const wall0 = Date.now() / 1000;
await page.click(".explore-time .play");
const deadline = Date.now() + SECONDS * 1000;
while (Date.now() < deadline) {
  await page.waitForTimeout(1000);
  const playing = await page.$eval(".explore-time .play", (b) => b.getAttribute("aria-label"));
  if (playing === "Play") break; // reached the end
}
await page.waitForTimeout(1500);
await cdp.send("Page.stopScreencast");
const probe = await page.evaluate(() => window.__probe);
const playback = await page.evaluate(() => window.__playback?.log ?? null);
fs.writeFileSync(path.join(OUT, "timeline.json"), JSON.stringify({ sim: SIM, view: VIEW, mode: MODE, latency_ms: LATENCY, t0, frames: probe.frames.filter((f) => f.t >= t0), playback }, null, 0));
fs.writeFileSync(path.join(OUT, "requests.json"), JSON.stringify(requests, null, 1));
fs.writeFileSync(path.join(OUT, "frames.json"), JSON.stringify({ wall0, frames }, null, 0));
console.log(`${VIEW}/${MODE}: ${probe.frames.filter((f) => f.t >= t0).length} animation frames, ${frames.length} screencast frames, ${requests.length} requests -> ${OUT}`);
await browser.close();
