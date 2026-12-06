#!/usr/bin/env node
// Verifies the calculator's pure model block: anchors, monotonicities, warnings,
// factor coverage and JSON round-trip. Standard library only.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const htmlPath = resolve(here, "..", "qwen38-flash-next-config-calculator.html");
const html = readFileSync(htmlPath, "utf8");
const START = "/* ===== MODEL_START ===== */";
const END = "/* ===== MODEL_END ===== */";
const a = html.indexOf(START);
const b = html.indexOf(END);
if (a < 0 || b < 0) {
  console.error("FAIL: MODEL_START / MODEL_END markers not found");
  process.exit(1);
}
const code = html.slice(a, b + END.length);
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(code, ctx, { filename: "calculator-model.js" });
const M = ctx.QwenCalcModel;
if (!M) {
  console.error("FAIL: globalThis.QwenCalcModel missing");
  process.exit(1);
}
const { MODEL, derive, selfTest } = M;

let failures = 0;
const rows = [];
function check(name, ok, detail = "") {
  rows.push({ name, ok: !!ok, detail: String(detail) });
  if (!ok) failures++;
}
const near = (x, y, tol) => Math.abs(x - y) <= tol;

// 1. Built-in self-test
const st = selfTest();
for (const t of st.tests) check("self: " + t.name, t.pass, t.detail);
check("self: all pass", st.pass, `${st.tests.filter(t => t.pass).length}/${st.tests.length}`);

// 2. Anchors
const base = MODEL.defaults;
check("anchor short 83.22", near(derive(base).speed.value, 83.22, 0.5), derive(base).speed.value.toFixed(2));
check("anchor 198k 63.7", near(derive({ ...base, promptTokens: 198093 }).speed.value, 63.7, 0.6), derive({ ...base, promptTokens: 198093 }).speed.value.toFixed(2));
check("anchor 4 slots 71.18", near(derive({ ...base, maxRunning: 4 }).speed.value, 71.18, 0.8), derive({ ...base, maxRunning: 4 }).speed.value.toFixed(2));
check("anchor 4 slots 198k 59.7", near(derive({ ...base, maxRunning: 4, promptTokens: 198093 }).speed.value, 59.7, 0.8), derive({ ...base, maxRunning: 4, promptTokens: 198093 }).speed.value.toFixed(2));

// 3. Monotonicities
const r06 = derive({ ...base, temperature: 0.6 }).repeatability.value;
const r10 = derive({ ...base, temperature: 1.0 }).repeatability.value;
check("T up -> repeatability down", r10 <= r06 + 1e-9, `${r10.toFixed(1)} <= ${r06.toFixed(1)}`);
const s262 = derive({ ...base, maxContext: 262144 }).stability.value;
const s131 = derive({ ...base, maxContext: 131072 }).stability.value;
check("context down -> stability up", s131 >= s262, `${s131.toFixed(1)} >= ${s262.toFixed(1)}`);
const d1 = derive({ ...base, maxRunning: 1 }).speed.value;
const d4 = derive({ ...base, maxRunning: 4 }).speed.value;
check("slots up -> speed down", d1 >= d4, `${d1.toFixed(1)} >= ${d4.toFixed(1)}`);
check("K=1 -> width 0", derive({ ...base, topK: 1 }).width.value === 0, derive({ ...base, topK: 1 }).width.value);
check("T=0 -> repeatability 100", derive({ ...base, temperature: 0 }).repeatability.value === 100, derive({ ...base, temperature: 0 }).repeatability.value);
check("seed raises repeatability", derive({ ...base, seed: 1 }).repeatability.value >= derive(base).repeatability.value, `${derive({ ...base, seed: 1 }).repeatability.value} >= ${derive(base).repeatability.value}`);
check("fit=false lowers stability", derive({ ...base, promptTokens: 250000, maxTokens: 32768, fitMaxTokens: false }).stability.value < derive({ ...base, promptTokens: 250000, maxTokens: 32768, fitMaxTokens: true }).stability.value, "fit penalty");

// 4. Warnings
const wr = (s, id) => derive({ ...base, ...s }).warnings.some(w => w.id === id);
check("warning overprune", wr({ minP: 0.2, topP: 0.8 }, "overprune"), "");
check("warning capacity", wr({ maxRunning: 4, clients: 4 }, "capacity"), "");
check("warning room", wr({ reasoning: "xhigh", maxTokens: 1024 }, "room"), "");
check("warning lossy", wr({ lossy: true }, "lossy"), "");
check("warning truncate", wr({ expectedTokens: 8192, maxTokens: 1024 }, "truncate"), "");

// 5. Factor metadata and control coverage
for (const f of MODEL.factors) {
  check("factor meta " + f.id, !!f.confidence && !!f.formula && !!f.anchor, f.confidence || "missing");
}
const factorIds = new Set(MODEL.factors.map(f => f.id));
const coverage = {
  maxContext: ["ctx", "ctxStab", "ctxRep", "cap"],
  maxRunning: ["slots", "slotsStab", "slotsRep", "cap"],
  fitMaxTokens: ["fit"],
  vision: ["vision", "visionStab", "visionAcc", "visionRep"],
  reasoning: ["effort", "effortRep", "budget", "budgetStab"],
  temperature: ["width", "temp"],
  topP: ["width", "widthRep"],
  topK: ["width", "widthRep"],
  minP: ["width", "widthRep"],
  presence: ["penalties"],
  frequency: ["penalties"],
  repetition: ["penalties"],
  lossy: ["lossy", "lossyAcc", "lossyRep"],
  relaxed: ["relaxed", "relaxedAcc", "relaxedRep"],
  promptTokens: ["ctx", "ctxAcc", "ctxStab", "ctxRep"],
  maxTokens: ["budget", "budgetStab"],
  expectedTokens: ["budget"],
  clients: ["cap"],
  image: ["vision", "visionStab", "visionAcc", "visionRep"]
};
for (const g of MODEL.controls) for (const it of g.items) {
  const ids = coverage[it.id];
  if (it.id === "seed") continue;
  check("control covered " + it.id, Array.isArray(ids) && ids.length > 0 && ids.every(id => factorIds.has(id)), ids ? ids.join(",") : "no map");
  if (ids) for (const id of ids) check("mapped factor " + id, factorIds.has(id), "");
}

// 6. Random states: finite, in range, no throw
let seed = 123456789;
const rnd = () => (seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296;
const pick = arr => arr[Math.floor(rnd() * arr.length)];
let randomFails = 0, firstRandom = "";
for (let i = 0; i < 10000; i++) {
  const s = {
    maxContext: Math.round(32768 + rnd() * (262144 - 32768)),
    maxRunning: 1 + Math.floor(rnd() * 8),
    fitMaxTokens: rnd() > 0.5,
    vision: rnd() > 0.5 ? "dynamic" : "off",
    reasoning: pick(["none", "low", "medium", "xhigh"]),
    temperature: rnd() * 2,
    topP: 0.1 + rnd() * 0.9,
    topK: 1 + Math.floor(rnd() * 64),
    minP: rnd() * 0.5,
    presence: rnd(),
    frequency: rnd(),
    repetition: 1 + rnd() * 0.3,
    seed: rnd() > 0.5 ? null : pick([1, 2, 42]),
    lossy: rnd() > 0.5,
    relaxed: rnd() > 0.5,
    promptTokens: Math.floor(rnd() * 262144),
    maxTokens: 256 + Math.floor(rnd() * (65536 - 256)),
    expectedTokens: 256 + Math.floor(rnd() * (8192 - 256)),
    clients: 1 + Math.floor(rnd() * 4),
    image: rnd() > 0.5
  };
  try {
    const d = derive(s);
    const vals = [d.speed.value, d.ttfa.value, d.accuracy.value, d.stability.value, d.repeatability.value, d.width.value];
    if (!vals.every(Number.isFinite)) throw new Error("non-finite outcome");
    if (d.speed.value < 0 || d.ttfa.value < 0) throw new Error("negative speed/ttfa");
    for (const v of [d.accuracy.value, d.stability.value, d.repeatability.value, d.width.value]) {
      if (v < 0 || v > 100) throw new Error("outcome out of 0..100: " + v);
    }
    if (!Number.isFinite(d.capacity.ceiling) || d.capacity.ceiling <= 0) throw new Error("bad ceiling");
  } catch (e) {
    randomFails++;
    if (!firstRandom) firstRandom = String(e) + " state=" + JSON.stringify(s);
  }
}
check("10000 random states", randomFails === 0, randomFails ? `${randomFails} fails; ${firstRandom}` : "all finite");

// 7. JSON round-trip
const s0 = M.normalizeState(base);
check("state JSON round-trip", JSON.stringify(M.deserializeState(M.serializeState(s0))) === JSON.stringify(s0), "ok");

// 8. Static file checks
check("no external script", !/<script\s+src=/i.test(html), "");
check("no external stylesheet", !/<link[^>]+rel=["']stylesheet/i.test(html), "");
check("no fetch/XHR", !/\bfetch\s*\(|XMLHttpRequest/.test(html), "");
check("no http(s) asset refs", !/(?:src|href)=["']https?:/i.test(html), "");
const kb = Buffer.byteLength(html, "utf8") / 1024;
check("file size 40-120 KB", kb >= 40 && kb <= 120, kb.toFixed(1) + " KB");

// Report
const width = Math.max(...rows.map(r => r.name.length), 12);
for (const r of rows) {
  console.log(`${r.ok ? "PASS" : "FAIL"}  ${r.name.padEnd(width)}  ${r.detail}`);
}
console.log(`\n${rows.length - failures}/${rows.length} checks passed; file ${kb.toFixed(1)} KB`);
if (failures) {
  console.error(`\n${failures} FAILED`);
  process.exit(1);
}
