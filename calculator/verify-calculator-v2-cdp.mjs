#!/usr/bin/env node
// Drives headless Chrome or Edge over CDP through the V2 calculator: the three tabs at 1440 and 360 px in both themes,
// keyboard navigation, import of a V1 state and of a run document, storage isolation, safe rendering, a page whose
// localStorage throws, and the rule that a changed setting replaces a number by its reason. Screenshots and the browser
// profile stay under logs/calc-verify/. Standard library and Node 24's WebSocket; no Basalt server.
//
//   node calculator/verify-calculator-v2-cdp.mjs
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { load, embedded } from "./load-models.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "..");
const html = resolve(here, "qwen38-flash-next-config-calculator-v2.html");
const out = resolve(repo, "logs", "calc-verify");
mkdirSync(out, { recursive: true });

const candidates = [
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe"
];
const exe = candidates.find(p => existsSync(p));
if (!exe) { console.error("No Chrome or Edge found"); process.exit(1); }
const profile = mkdtempSync(resolve(out, "cdp-v2-profile-"));
const child = spawn(exe, [
  "--headless=new", "--disable-gpu", "--no-sandbox", "--allow-file-access-from-files",
  "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"
], { stdio: "ignore" });

async function devtools() {
  for (let i = 0; i < 80; i++) {
    try {
      const [port] = readFileSync(resolve(profile, "DevToolsActivePort"), "utf8").split(/\r?\n/);
      const r = await fetch("http://127.0.0.1:" + port + "/json/list");
      if (r.ok) return r.json();
    } catch (e) {}
    await new Promise(r => setTimeout(r, 250));
  }
  throw new Error("DevTools did not start");
}
function stopBrowser() {
  if (child.pid && child.exitCode === null) spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
}
const list = await devtools().catch(e => { stopBrowser(); throw e; });
const page = list.find(p => p.type === "page") || list[0];
const ws = new WebSocket(page.webSocketDebuggerUrl);
let seq = 0;
const pending = new Map();
const externalRequests = [];
ws.addEventListener("message", ev => {
  const m = JSON.parse(ev.data);
  if (m.method === "Network.requestWillBeSent" && /^https?:/.test(m.params.request.url)) externalRequests.push(m.params.request.url);
  if (m.id && pending.has(m.id)) {
    const { resolve: res, reject } = pending.get(m.id);
    pending.delete(m.id);
    if (m.error) reject(new Error(m.error.message)); else res(m.result);
  }
});
await new Promise((res, rej) => { ws.addEventListener("open", res, { once: true }); ws.addEventListener("error", rej, { once: true }); });
const send = (method, params = {}) => new Promise((res, rej) => {
  const id = ++seq;
  pending.set(id, { resolve: res, reject: rej });
  ws.send(JSON.stringify({ id, method, params }));
});
await send("Page.enable");
await send("Runtime.enable");
await send("Network.enable");
await send("Page.bringToFront");
await send("Emulation.setFocusEmulationEnabled", { enabled: true });

const base = "file:///" + html.replace(/\\/g, "/");
const wait = ms => new Promise(r => setTimeout(r, ms));
async function open(query, width = 1440, height = 1000) {
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  await send("Page.navigate", { url: base + "?" + query });
  await wait(2600);
}
async function evaluate(expression) {
  const ev = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (ev.exceptionDetails) throw new Error(ev.exceptionDetails.exception ? ev.exceptionDetails.exception.description : JSON.stringify(ev.exceptionDetails));
  return ev.result.value;
}
async function shot(name) {
  const png = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  writeFileSync(resolve(out, name), Buffer.from(png.data, "base64"));
}
const state = () => `JSON.stringify({vw:document.documentElement.clientWidth,sw:document.documentElement.scrollWidth,
  errors:document.getElementById("diagnostics").dataset.errors,overflow:document.getElementById("diagnostics").dataset.overflow,
  nan:document.getElementById("diagnostics").dataset.nan,selftest:document.body.dataset.selftest||"",
  rows:document.querySelectorAll("#q-rows tr").length,deps:document.querySelectorAll("#dep-rows tr").length,cards:document.querySelectorAll(".metric").length,
  matched:document.getElementById("diagnostics").dataset.matches})`;

let fails = 0;
const runs = [
  ["v2-desktop-light-quality.png", 1440, 1000, "theme=light&tab=quality&selftest=1"],
  ["v2-desktop-dark-resources.png", 1440, 1000, "theme=dark&tab=resources"],
  ["v2-desktop-light-deps.png", 1440, 1000, "theme=light&tab=deps"],
  ["v2-mobile-light-quality.png", 360, 800, "theme=light&tab=quality&selftest=1"],
  ["v2-mobile-dark-resources.png", 360, 800, "theme=dark&tab=resources"],
  ["v2-mobile-light-deps.png", 360, 800, "theme=light&tab=deps"]
];
for (const [name, w, h, q] of runs) {
  await open(q, w, h);
  const d = JSON.parse(await evaluate(state()));
  const ok = d.vw >= w - 16 && d.sw <= d.vw + 1 && d.errors === "0" && d.nan === "0" && d.cards === 6 && d.rows === 10 && (!q.includes("selftest=1") || d.selftest === "pass") && (!q.includes("tab=deps") || d.deps >= 10);
  if (!ok) fails++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name.padEnd(34)} vw=${d.vw} sw=${d.sw} selftest=${d.selftest} errors=${d.errors} nan=${d.nan} rows=${d.rows} deps=${d.deps}`);
  await shot(name);
}

// The desktop workspace: both panes stay on screen and the controls scroll inside.
await open("theme=light", 1440, 900);
await evaluate(`document.querySelector('.workspace').scrollIntoView({block:'start'})`);
await wait(400);
const lay = JSON.parse(await evaluate(`JSON.stringify({ctop:Math.round(document.querySelector('.controls').getBoundingClientRect().top),
  atop:Math.round(document.querySelector('.analysis').getBoundingClientRect().top),
  ch:document.querySelector('.controls').clientHeight,sh:document.querySelector('.controls').scrollHeight,ih:innerHeight})`));
const layOk = lay.ctop <= 40 && lay.atop <= 40 && lay.ch <= lay.ih && lay.sh > lay.ch;
if (!layOk) fails++;
console.log(`${layOk ? "PASS" : "FAIL"}  desktop workspace                 ctop=${lay.ctop} atop=${lay.atop} clientH=${lay.ch} scrollH=${lay.sh} innerH=${lay.ih}`);
await shot("v2-desktop-light-workspace.png");

// A run document for the import test: the shared fixture, with the arms reporting the target profile's values.
const { M, Q, html: pageHtml } = load();
const catalog = embedded(pageHtml, "qcatalog");
const fixture = JSON.parse(readFileSync(resolve(repo, "basalt", "bench", "fixtures", "quality-ab-fixture-valid.json"), "utf8"));
const T = catalog.target;
const effective = Object.fromEntries(Object.entries({ ...T.baseline, "min-p": 0, "presence-penalty": 0, "relaxed-drafting": false, "route-tail-skip": false })
  .map(([k, v]) => [k, { value: v, source: "props", verified: true }]));
effective["reasoning-effort"] = { value: "xhigh", source: "wrapper", verified: true };
for (const arm of fixture.arms) {
  arm.effective = { ...arm.effective, ...JSON.parse(JSON.stringify(effective)) };
  arm.fixedConfigSha256 = T.fixedConfigSha256;
}
Object.assign(fixture.engine, { version: T.engine }); fixture.pack.sha256 = T.packSha256; fixture.template = { name: "test template", sha256: T.templateSha256, source: "test" }; fixture.suite.sha256 = T.pilotSha256;
fixture.arms[1].effective.temperature.value = 1;
fixture.scenario = { parallel: 1, shape: "single-and-multi-turn-text", sampled: true, seeds: [1,2,3], extendedSeeds: [1], cache: "cold", maxTokens: 4096, promptTokens: { min: 80, max: 520 } };
fixture.runId = "cdp-import";
for (const row of fixture.rows) if (row.arm === "B") row.confidence = null;
const metrics = Q.scoreRun(fixture);
fixture.metrics.B.calibration = metrics.B.calibration;
fixture.metrics.delta.calibration = metrics.delta.calibration;
const hostile = JSON.parse(JSON.stringify(fixture)); hostile.runId = "cdp-hostile"; hostile.arms[0].label = '<img src=x onerror="window.__xss=1">';
const v1State = JSON.stringify({ ...M.normalizeState(M.MODEL.defaults), maxRunning: 4 });

await open("theme=light&tab=quality", 1440, 900);
const result = await evaluate(`(async () => {
  const q = s => document.querySelector(s), out = {};
  const V = window.QwenCalcV2;
  const ls = k => localStorage.getItem(k);
  const change = (sel, value, event = "change") => { const el = q(sel); el.value = value; el.dispatchEvent(new Event(event, { bubbles: true })); };
  q("#btn-reset").click();
  change("#scenario-select", "warm");
  const warm = JSON.parse(JSON.stringify(V.state));
  q("[data-preset=quick]").click();
  const quick = JSON.parse(JSON.stringify(V.state));
  out.keptWorkload = quick.promptTokens === warm.promptTokens && quick.prefixTokens === warm.prefixTokens && quick.reasoning === "none";
  out.isolatedStorage = ls("qwen-calc-v2-state") != null && ls("qwen-calc-state") == null && ls("qwen-calc-ref") == null;
  out.exportFormat = JSON.parse(V.exportState()).format === "qwen-calc-v2";
  q("#btn-reset").click();
  q("#btn-paste").click();
  q("#state-text").value = ${JSON.stringify(v1State)};
  q("#btn-apply").click();
  out.importV1 = V.state.maxRunning === 4 && q("#paste-msg").textContent === "Применено." && JSON.parse(V.exportState()).activeRunId === null;
  q("#state-text").value = "{not json";
  q("#btn-apply").click();
  out.corruptImport = q("#paste-msg").textContent.includes("Не JSON") && V.state.maxRunning === 4;
  q("#btn-reset").click();
  out.noneWithoutRun = document.querySelectorAll("#q-rows tr[data-state=none]").length === 10 && q("#v-q").textContent === "—";
  q("#btn-run-toggle").click();
  q("#run-text").value = ${JSON.stringify(JSON.stringify(fixture))};
  q("#btn-run-apply").click();
  out.importRun = q("#run-msg").textContent.includes("добавлен") && V.runs().some(r => r.runId === "cdp-import");
  if (!out.importRun) throw new Error(q("#run-msg").textContent);
  change("#scenario-select", "pilot");
  out.matchedAtProfile = document.querySelectorAll("#q-rows tr[data-state=matched]").length === 10 && q("#v-q").textContent === "10/10";
  q("#btn-pin").click();
  change("#c-temperature", "1");
  out.deltaShown = q("#q-rows").textContent.includes("Δ B−A");
  change("#c-temperature", "0.7");
  const after = document.querySelectorAll("#q-rows tr[data-state=unmatched]").length;
  out.changedSettingRemovesNumber = after === 10 && q("#q-rows tr[data-criterion=accuracy] .q-measure").textContent.includes("temperature") && q("#v-q").textContent === "0/10";
  change("#c-temperature", "0.6");
  out.revertRestoresNumber = document.querySelectorAll("#q-rows tr[data-state=matched]").length === 10;
  change("#scenario-select", "long");
  out.scenarioOutsideRange = document.querySelectorAll("#q-rows tr[data-state=unmatched]").length === 10 && q("#q-rows tr[data-criterion=accuracy] .q-measure").textContent.includes("вне диапазона замера");
  change("#scenario-select", "pilot");
  out.blockedProfile = /не совпадает/.test(q('#presets-table tr[data-profile=checkpoint]').textContent) && /плечо/.test(q('#presets-table tr[data-profile=current]').textContent);
  change("#c-temperature", "1");
  q("#run-text").value = ${JSON.stringify(JSON.stringify(hostile))};
  q("#btn-run-apply").click();
  out.safeStrings = q("#p-quality").querySelectorAll("img,script:not([type]),[onerror]").length === 0 && window.__xss === undefined && q("#q-rows").textContent.includes("<img src=x");
  out.brokenRunRefused = (() => { const broken = ${JSON.stringify(JSON.stringify(fixture))}; const doc = JSON.parse(broken); doc.metrics.A.accuracy.value = 0.99;
    q("#run-text").value = JSON.stringify(doc); q("#btn-run-apply").click(); return q("#run-msg").textContent.includes("не принят"); })();
  out.zeroVersusMissing = q("#v-q").textContent === "9/10" && q("#q-rows").textContent.includes("Нет данных в этом замере") && [...document.querySelectorAll("#q-rows .q-val")].some(el => /^0 %/.test(el.textContent));
  V.setTab("deps");
  change("#dep-search", "kv", "input");
  out.depsSearch = document.querySelectorAll("#dep-rows tr").length >= 1 && document.querySelectorAll("#dep-rows tr").length < 20;
  change("#dep-criterion", "calibration");
  out.depsCriterion = [...document.querySelectorAll("#dep-rows tr code.q-par")].every(n => n.textContent === "calibration") && document.querySelectorAll("#dep-rows tr").length >= 1;
  change("#dep-criterion", ""); change("#dep-level", "no_data");
  out.depsLevel = document.querySelectorAll("#dep-rows tr").length >= 1 && [...document.querySelectorAll("#dep-rows tr .q-no_data")].length >= 1;
  change("#dep-level", ""); change("#dep-search", "adapt-decay", "input");
  out.flagsFromV1 = q("#dep-flags").textContent.includes("adapt-decay");
  change("#dep-search", "zzzz-no-such-setting", "input");
  out.depsEmpty = q("#dep-rows").textContent.includes("Нет совпадений");
  const tab = q('[data-tab=quality]'); tab.focus(); tab.dispatchEvent(new KeyboardEvent("keydown", { key: "End", bubbles: true }));
  out.keyboard = !q("#p-deps").hidden && document.activeElement.matches("[data-tab=deps]");
  out.embedded = document.getElementById("chip-measurements").textContent;
  return out;
})()`).catch(e => ({ error: String(e) }));
if (result.error) console.log("Interaction error:", result.error);
for (const [k, v] of Object.entries(result)) {
  if (!v) fails++;
  if (k !== "embedded") console.log(`${v ? "PASS" : "FAIL"}  interaction: ${k}`);
}
console.log(`INFO  measurements in the page after imports: ${result.embedded}`);
if (externalRequests.length) fails++;
console.log(`${externalRequests.length ? "FAIL" : "PASS"}  no external page requests (${externalRequests.length})`);

// A page whose localStorage throws: the state is optional, the page still works and nothing of V2 reaches V1's keys.
const blocker = await send("Page.addScriptToEvaluateOnNewDocument", { source: `
  Object.defineProperty(window, "localStorage", { configurable: true, get() { throw new DOMException("blocked", "SecurityError"); } });` });
await open("theme=dark&tab=quality", 1440, 900);
const blocked = JSON.parse(await evaluate(state()));
const blockedOk = blocked.errors === "0" && blocked.rows === 10 && blocked.nan === "0";
if (!blockedOk) fails++;
console.log(`${blockedOk ? "PASS" : "FAIL"}  localStorage throwing                errors=${blocked.errors} rows=${blocked.rows}`);
await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: blocker.identifier });

ws.close();
stopBrowser();
console.log(fails ? `\n${fails} FAILED` : "\nAll V2 viewport and interaction checks passed");
process.exit(fails ? 1 : 0);
