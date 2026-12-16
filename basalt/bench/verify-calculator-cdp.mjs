#!/usr/bin/env node
// Drives headless Chrome/Edge over CDP with a real 360px and 1440px viewport,
// captures screenshots, and checks layout/selftest/diagnostics. Node 24.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
if (process.argv.includes("--v2")) {
  await import("./verify-calculator-v2-cdp.mjs");
  process.exit(process.exitCode ?? 0);
}
const repo = resolve(here, "..", "..");
const html = resolve(repo, "basalt", "qwen38-flash-next-config-calculator.html");
const out = resolve(repo, "logs", "calc-verify");
mkdirSync(out, { recursive: true });

const candidates = [
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe"
];
const exe = candidates.find(p => existsSync(p));
if (!exe) {
  console.error("No Chrome or Edge found");
  process.exit(1);
}
const profile = mkdtempSync(resolve(out,"cdp-profile-"));
const child = spawn(exe, [
  "--headless=new", "--disable-gpu", "--no-sandbox", "--allow-file-access-from-files",
  "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"
], { stdio: "ignore" });

async function devtools() {
  for (let i = 0; i < 80; i++) {
    try {
      const [port] = readFileSync(resolve(profile,"DevToolsActivePort"),"utf8").split(/\r?\n/);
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
await new Promise((res, rej) => {
  ws.addEventListener("open", res, { once: true });
  ws.addEventListener("error", rej, { once: true });
});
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
async function capture(name, width, height, query) {
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  await send("Page.navigate", { url: base + "?" + query });
  await new Promise(r => setTimeout(r, 2600));
  const ev = await send("Runtime.evaluate", {
    expression: `JSON.stringify({vw:document.documentElement.clientWidth,sw:document.documentElement.scrollWidth,
      selftest:document.body.dataset.selftest||"", errors:document.getElementById("diagnostics").dataset.errors,
      overflow:document.getElementById("diagnostics").dataset.overflow, nan:document.getElementById("diagnostics").dataset.nan,
      title:document.title, cards:document.querySelectorAll(".metric").length, deps:document.querySelectorAll("#dep-rows tr").length})`,
    returnByValue: true
  });
  const data = JSON.parse(ev.result.value);
  if (query.includes("tab=deps") || query.includes("tab=radar")) {
    await send("Runtime.evaluate", { expression: `document.querySelector(".analysis").scrollIntoView({block:"start"})` });
  }
  const png = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  writeFileSync(resolve(out, name), Buffer.from(png.data, "base64"));
  return data;
}

const runs = [
  ["desktop-light-radar.png", 1440, 1000, "theme=light&tab=radar&selftest=1"],
  ["desktop-dark-bars.png", 1440, 1000, "theme=dark&tab=bars"],
  ["desktop-light-context.png", 1440, 1000, "theme=light&tab=context"],
  ["desktop-dark-map.png", 1440, 1000, "theme=dark&tab=map"],
  ["mobile-light-radar.png", 360, 800, "theme=light&tab=radar&selftest=1"],
  ["mobile-dark-map.png", 360, 800, "theme=dark&tab=map"],
  ["desktop-dark-deps.png", 1440, 1000, "theme=dark&tab=deps"],
  ["mobile-light-deps.png", 360, 800, "theme=light&tab=deps"],
  ["mobile-dark-radar.png", 360, 800, "theme=dark&tab=radar"],
  ["desktop-light-deps.png", 1440, 1000, "theme=light&tab=deps"]
];
let fails = 0;
for (const [name, w, h, q] of runs) {
  const d = await capture(name, w, h, q);
  const ok = d.vw >= w - 16 && d.sw <= d.vw + 1 && d.errors === "0" && d.nan === "0" && d.cards === 6 && (!q.includes("selftest=1") || d.selftest === "pass") && (!q.includes("tab=deps") || d.deps >= 10);
  if (!ok) fails++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name.padEnd(26)} vw=${d.vw} sw=${d.sw} selftest=${d.selftest} errors=${d.errors} overflow=${d.overflow} nan=${d.nan} cards=${d.cards}`);
}

// Desktop workspace: both panes stay on screen, the controls scroll inside.
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: base + "?theme=light" });
await new Promise(r => setTimeout(r, 2600));
await send("Runtime.evaluate", { expression: "document.querySelector('.workspace').scrollIntoView({block:'start'})" });
await new Promise(r => setTimeout(r, 400));
const lay = await send("Runtime.evaluate", {
  expression: `JSON.stringify({ctop:Math.round(document.querySelector('.controls').getBoundingClientRect().top),
    atop:Math.round(document.querySelector('.analysis').getBoundingClientRect().top),
    ch:document.querySelector('.controls').clientHeight,sh:document.querySelector('.controls').scrollHeight,ih:innerHeight})`,
  returnByValue: true
});
const L = JSON.parse(lay.result.value);
const layOk = L.ctop <= 40 && L.atop <= 40 && L.ch <= L.ih && L.sh > L.ch;
if (!layOk) fails++;
console.log(`${layOk ? "PASS" : "FAIL"}  desktop workspace           ctop=${L.ctop} atop=${L.atop} clientH=${L.ch} scrollH=${L.sh} innerH=${L.ih}`);
const png = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
writeFileSync(resolve(out, "desktop-light-workspace.png"), Buffer.from(png.data, "base64"));
await send("Runtime.evaluate", { expression: "document.querySelector('.controls').scrollTop = 500" });
await new Promise(r => setTimeout(r, 250));
const lay2 = await send("Runtime.evaluate", {
  expression: `JSON.stringify({atop:Math.round(document.querySelector('.analysis').getBoundingClientRect().top),cscroll:document.querySelector('.controls').scrollTop})`,
  returnByValue: true
});
const L2 = JSON.parse(lay2.result.value);
const lay2Ok = L2.atop <= 40 && L2.cscroll >= 400;
if (!lay2Ok) fails++;
console.log(`${lay2Ok ? "PASS" : "FAIL"}  controls scroll keeps chart  chart_top=${L2.atop} controls_scroll=${L2.cscroll}`);

const interaction = await send("Runtime.evaluate", {
  expression: `(() => {
    const q = s => document.querySelector(s);
    const values = () => JSON.parse(localStorage.getItem('qwen-calc-state'));
    function change(sel,value,event='change') { const el=q(sel); el.value=value; el.dispatchEvent(new Event(event,{bubbles:true})); }
    q('#btn-reset').click();
    change('#scenario-select','warm');
    const warm = values();
    q('[data-preset=quick]').click();
    const quick = values();
    const keptWorkload = quick.promptTokens === warm.promptTokens && quick.prefixTokens === warm.prefixTokens && quick.reasoning === 'none';
    change('#scenario-select','image');
    const rejection = values().vision === 'off' && q('#v-ttfa').textContent === '—' && q('#timing-radar').textContent.includes('не принят');
    q('[data-preset=current]').click();
    const imageAccepted = values().image && values().vision === 'dynamic' && q('#v-ttfa').textContent !== '—';
    const radar = q('[data-tab=radar]');
    radar.focus();
    radar.dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}));
    const keyboard = !q('#p-deps').hidden && document.activeElement.matches('[data-tab=deps]');
    const paged = (() => { const before=q('#dep-count').textContent; q('#dep-next').click(); return q('#dep-count').textContent !== before; })();
    change('#dep-search','answer-room','input');
    const searched = q('#dep-rows').textContent.includes('answer-room') && q('#dep-rows').querySelectorAll('tr').length < 18;
    change('#dep-phase','load');
    const filtered = q('#dep-rows').textContent.includes('Нет совпадений');
    radar.click();
    const mark=q('#chart-radar [data-tip]');
    mark.focus();
    const tooltip = !q('#tooltip').hidden && q('#tooltip').textContent.includes('текущая');
    const tooltipDebug = { hasFocus: document.hasFocus(), activeTag: document.activeElement.tagName, markAttr: mark.getAttribute('data-tip'), hidden: q('#tooltip').hidden, text: q('#tooltip').textContent, errors:q('#diagnostics').dataset.errors };
    mark.dispatchEvent(new MouseEvent('mouseenter',{clientX:150,clientY:100}));
    const hover = !q('#tooltip').hidden && q('#tooltip').textContent.includes('текущая');
    mark.dispatchEvent(new MouseEvent('mouseleave'));
    q('#btn-reset').click();
    return { keptWorkload, rejection, imageAccepted, keyboard, paged, searched, filtered, tooltip, hover, tooltipDebug };
  })()`, returnByValue: true
});
const interactions = interaction.result.value || { browserException: false };
if (interactions.tooltip === false) console.log("Tooltip diagnostics:", interactions.tooltipDebug);
for (const [k,v] of Object.entries(interactions).filter(([k]) => k !== "tooltipDebug")) {
  if (!v) fails++;
  console.log(`${v ? "PASS" : "FAIL"}  interaction: ${k}`);
}
if (externalRequests.length) fails++;
console.log(`${externalRequests.length ? "FAIL" : "PASS"}  no external page requests (${externalRequests.length})`);
ws.close();
stopBrowser();
console.log(fails ? `\n${fails} FAILED` : "\nAll viewport and interaction checks passed");
process.exit(fails ? 1 : 0);
