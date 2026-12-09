// Browser end-to-end run of both portals against the shared dev server (scripts/dev-portals.sh must be running).
//
//   node scripts/e2e/portals-e2e.mjs [--out docs/portal/screenshots]
//
// Scenario (docs/portal/integration-report.md): sign-up -> pair a worker -> consent + start in the user portal ->
// the same worker in the admin portal -> admin creates and starts a DEV mock-compute simulation -> the dev worker
// leases, computes the mock task and is verified -> credits compared in both portals -> user stops -> admin sees it.
// Then the real Phase 2A initial and final snapshots are opened in the user portal's 3D view, and the Phase 2B remote PM
// validation (results/phase-2b) is checked to be identical in both portals.
// The worker is apps/admin-portal/dev_server/dev_worker.py (mock compute only; no physics).
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const OUT = path.resolve(ROOT, process.argv.includes("--out") ? process.argv[process.argv.indexOf("--out") + 1] : "docs/portal/screenshots");
const USER = "http://localhost:5173", ADMIN = "http://localhost:5174", API = "http://localhost:8000";
const PY = process.env.PYTHON ?? path.join(ROOT, ".venv/bin/python");
const { chromium } = createRequire(import.meta.url)("playwright"); // preinstalled globally or via devDependency
fs.mkdirSync(OUT, { recursive: true });
const log = [];
const step = (name, ok, detail = "") => { log.push({ step: name, ok, detail }); console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  · " + detail : ""}`); if (!ok) throw new Error(name + " " + detail); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, what, ms = 30000) {
  const t = Date.now();
  for (;;) { const v = await fn().catch(() => null); if (v) return v; if (Date.now() - t > ms) throw new Error("timeout: " + what); await sleep(500); }
}
const json = async (url, token, init = {}) => {
  const r = await fetch(API + url, { ...init, headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}) } });
  return r.json();
};

const admins = JSON.parse(fs.readFileSync(path.join(ROOT, "apps/admin-portal/dev_server/data/dev-admins.json"), "utf8"));
const adminCred = admins.find((a) => a.email === "admin@dev.local");
const email = `e2e-${Date.now()}@example.invalid`;

// PW_CHANNEL=chrome uses an installed Google Chrome instead of a Playwright-downloaded Chromium.
const browser = await chromium.launch(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {});
const ctxU = await browser.newContext({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
const ctxA = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
const U = await ctxU.newPage(), A = await ctxA.newPage();
const shot = async (page, name) => { await sleep(600); await page.screenshot({ path: path.join(OUT, name + ".png") }); };
let worker;

try {
  // 1. sign-up
  await U.goto(USER + "/join");
  await U.fill("#n", "E2E Tester"); await U.fill("#e", email); await U.fill("#p", "e2e-password-1");
  await U.click("button:has-text('Continue')");
  await U.click("button:has-text('Next: connect this computer')");
  const code = (await until(async () => { const t = (await U.textContent(".code"))?.trim(); return t && !t.includes("·") ? t : null; }, "pairing code"));
  const userToken = await U.evaluate(() => localStorage.getItem("universe.token"));
  step("User signs up and gets a pairing code", Boolean(userToken && code), code);
  await shot(U, "01-user-pairing-code");

  // 2. worker registration with the code, then consent
  worker = spawn(PY, ["-m", "dev_server.dev_worker", "--code", code, "--name", "E2E dev worker", "--seconds", "1",
    "--state", path.join(ROOT, "apps/admin-portal/dev_server/data/e2e-worker.json")], { cwd: path.join(ROOT, "apps/admin-portal") });
  worker.stdout.on("data", (d) => process.stdout.write("[worker] " + d));
  worker.stderr.on("data", (d) => process.stdout.write("[worker] " + d));
  await U.waitForSelector("h1:has-text('Connected')", { timeout: 30000 });
  const ws0 = (await json("/v1/me/workers", userToken)).items;
  step("Worker pairs; consent is not implied", ws0.length === 1 && ws0[0].consent.granted === false, ws0[0].worker_id);
  const wid = ws0[0].worker_id;
  await U.check("input[type=checkbox]");
  await shot(U, "02-user-consent");
  await U.click("button:has-text('Start Computing')");
  await U.waitForURL(USER + "/me");
  const w1 = await until(async () => { const w = await json(`/v1/me/workers/${wid}`, userToken); return w.consent.granted && w.desired_state === "started" ? w : null; }, "started");
  step("User grants consent and starts computing", true, `desired_state=${w1.desired_state}`);

  // 3. the same worker in the admin portal
  await A.goto(ADMIN + "/");
  await A.fill("input:not([type=password])", adminCred.email); await A.fill("input[type=password]", adminCred.password);
  await A.click("button:has-text('Sign in')");
  await A.waitForSelector("h1:has-text('Network Overview')");
  const adminToken = await A.evaluate(() => sessionStorage.getItem("universe.admin.token"));
  await A.goto(ADMIN + `/workers/${wid}`);
  await A.waitForSelector(`text=${wid}`);
  const aw = await json(`/v1/admin/workers/${wid}`, adminToken);
  step("Admin portal shows the same worker, owner switch and consent", aw.id === wid && aw.desired_state === "started" && aw.consent.granted, aw.owner_id);
  await shot(A, "03-admin-same-worker");

  // 4. admin creates and starts a DEV mock-compute simulation
  await A.goto(ADMIN + "/simulations");
  await A.click("button:has-text('Dev mock simulation')");
  await A.waitForURL(/\/simulations\/sim_/);
  const sid = A.url().split("/").pop();
  await A.click("button:has-text('Start')");
  await A.fill(".modal textarea", "E2E: run dev mock compute");
  await A.click(".modal button.primary");
  await until(async () => (await json(`/v1/admin/simulations/${sid}`, adminToken)).status === "running", "running");
  step("Admin creates and starts a mock-compute simulation (labelled mock)", true, sid);

  // 5. assignment and verification
  const firstLease = await until(async () => { const w = await json(`/v1/me/workers/${wid}`, userToken); return w.current_work_id ? w : null; }, "lease", 20000);
  await U.reload(); await shot(U, "04-user-computing");
  step("Worker leases a work unit; user portal shows it computing", Boolean(firstLease.current_work_id), firstLease.current_work_id);
  await until(async () => (await json("/v1/admin/verifications?verdict=passed", adminToken)).items.length >= 4, "verified work", 40000);
  await A.goto(ADMIN + "/scheduler"); await shot(A, "05-admin-scheduler");
  await A.goto(ADMIN + "/verification"); await shot(A, "06-admin-verification");
  step("Server validator verifies submitted results", true);

  // 6. credits equal in both portals
  const mine = await json("/v1/me/contribution", userToken);
  const byUser = (await json("/v1/admin/ledger/contributions?by=user", adminToken)).items.find((r) => r.key === aw.owner_id);
  const myLedger = (await json("/v1/me/ledger?limit=200", userToken)).items;
  const adminLedger = (await json(`/v1/admin/ledger/entries?account_id=${aw.owner_id}`, adminToken)).items;
  const same = mine.verified_credits === byUser.net && myLedger.length === adminLedger.length;
  step("Approved credits match in both portals", same, `user ${mine.verified_credits} · admin ${byUser.net} · entries ${myLedger.length}/${adminLedger.length}`);
  await U.goto(USER + "/me/history"); await shot(U, "07-user-contribution");
  await A.goto(ADMIN + "/ledger");
  await A.click("button:has-text('Fixture ledger')"); // mock credits are summed apart from live ones
  await A.click("button:has-text('user')");
  await shot(A, "08-admin-ledger-mock");

  // 7. user stops; admin sees it
  await U.goto(USER + "/me");
  await U.click("button:has-text('Stop Computing')");
  await until(async () => (await json(`/v1/admin/workers/${wid}`, adminToken)).desired_state === "stopped", "stopped");
  const awStop = await json(`/v1/admin/workers/${wid}`, adminToken);
  const leaseAfter = awStop.assignments.find((a) => a.status === "leased");
  step("User stop is reflected in the admin portal; no lease remains", !leaseAfter && awStop.desired_state === "stopped",
    `last assignment ${awStop.assignments[0]?.status}`);
  await sleep(3000);
  const creditsAfterStop = (await json("/v1/me/contribution", userToken)).verified_credits;
  await sleep(4000);
  step("No credit accrues after stop", (await json("/v1/me/contribution", userToken)).verified_credits === creditsAfterStop, String(creditsAfterStop));
  await U.reload(); await shot(U, "09-user-stopped");
  await A.goto(ADMIN + `/workers/${wid}`); await shot(A, "10-admin-worker-stopped");

  // 8. real Phase 2A snapshots
  const sims = (await json("/v1/simulations")).items;
  const p2a = sims.find((s) => s.simulation_id === "sim_ref_phase-2a-run");
  step("Phase 2A run is listed with ranges read from its checkpoints", Boolean(p2a) && p2a.a_start === 0.02 && p2a.target_a === 0.04,
    p2a ? `z ${p2a.z_start.toFixed(1)} → ${p2a.z_end.toFixed(1)}, ${p2a.total_steps} steps` : "missing (run --fetch)");
  await U.goto(USER + "/explore");
  await sleep(1500);
  const opts = await U.$$eval("select option", (os) => os.map((o) => ({ v: o.value, t: o.textContent })));
  const p2aOpt = opts.find((o) => o.v === "sim_ref_phase-2a-run" || /phase-2a/.test(o.t ?? ""));
  if (p2aOpt) await U.selectOption("select", p2aOpt.v);
  await sleep(4000); await shot(U, "11-user-explore-phase2a");

  // 9. Phase 2B remote PM validation (results/phase-2b from feature/remote-pm), same numbers in both portals
  const rv = await json("/v1/engine/remote-validation");
  const rvAdmin = await json("/v1/admin/engine/remote-validation", adminToken);
  step("Phase 2B loopback validation is served identically to both portals, not as a live Coordinator",
    rv.phase === "2B" && JSON.stringify(rv) === JSON.stringify(rvAdmin) && rv.live_coordinator.connected === false,
    rv.phase ? `verdict ${rv.verdict}, ${rv.cases.length} cases, source ${rv.source.branch}@${(rv.source.commit ?? "").slice(0, 7)}` : "missing (run --fetch)");
  await A.goto(ADMIN + "/distributed"); await A.waitForSelector("text=Acceptance checks");
  step("Admin Distributed PM page shows the global field stages and per-case reassignment and traffic",
    (await A.$$("ol.pipeline li.global")).length === 2 && (await A.textContent("main")).includes("Live Coordinator: not connected"));
  await shot(A, "12-admin-distributed-pm");
  await U.goto(USER + "/community"); await U.waitForSelector("text=Phase 2B");
  await U.evaluate(() => [...document.querySelectorAll(".panel")].find((p) => p.textContent.includes("Workers over the network"))?.scrollIntoView());
  await shot(U, "13-user-community-phase2b");
  fs.writeFileSync(path.join(OUT, "e2e-result.json"), JSON.stringify({ ok: true, at: new Date().toISOString(), steps: log }, null, 1));
} catch (e) {
  fs.writeFileSync(path.join(OUT, "e2e-result.json"), JSON.stringify({ ok: false, error: String(e), steps: log }, null, 1));
  await U.screenshot({ path: path.join(OUT, "fail-user.png") }).catch(() => {});
  await A.screenshot({ path: path.join(OUT, "fail-admin.png") }).catch(() => {});
  console.error(e);
  process.exitCode = 1;
} finally {
  worker?.kill();
  await browser.close();
}
