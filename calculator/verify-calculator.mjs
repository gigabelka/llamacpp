#!/usr/bin/env node
// Verifies the calculator's pure model block: anchors, monotonicities, warnings,
// factor coverage and JSON round-trip. Standard library only.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
if (process.argv.includes("--v2")) {
  await import("./verify-calculator-v2.mjs");
  process.exit(process.exitCode ?? 0);
}
const htmlPath = resolve(here, "qwen38-flash-next-config-calculator.html");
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
const d = fields => derive({ ...base, ...fields });
const hasWarning = (fields,id) => d(fields).warnings.some(w => w.id === id);
const val = (fields,key) => M.metricValue(d(fields),key);
check("greedy is not a guarantee", d({ temperature: 0 }).width.greedy && d({ temperature: 0 }).repeatability.value < 100);
check("seed: same history, serial only", d({ seed: 1 }).repeatability.seedEligible && !d({ seed: 1, clients: 4 }).repeatability.seedEligible);
check("fit disabled rejects instead of scoring", d({ promptTokens: 250000, fitMaxTokens: false }).budget.error === "context_overflow" && val({ promptTokens: 250000, fitMaxTokens: false },"speed") === null);
check("fit clamps output, not prompt", d({ promptTokens: 250000 }).budget.cap === 12136 && d({ promptTokens: 250000 }).state.promptTokens === 250000);
check("slack: 0 or 1 token left", d({ promptTokens: 262136 }).budget.error === "context_no_room" && d({ promptTokens: 262135 }).budget.cap === 1);
check("max_tokens 0 / -1 uses all room independently of fit", [0,-1].every(maxTokens => d({ promptTokens: 262135, maxTokens, fitMaxTokens: false }).budget.cap === 1));
check("answer-room auto below 32 / at 32", d({ maxTokens: 31 }).budget.reserve === 0 && d({ maxTokens: 32 }).budget.reserve === 16);
check("answer-room auto / explicit / disabled", d({ maxTokens: 8192 }).budget.reserve === 2048 && d({ maxTokens: 8192, answerRoom: 1024 }).budget.reserve === 1024 && d({ maxTokens: 8192, answerRoom: 0 }).budget.reserve === 0);
check("effective cap drives reserve", d({ promptTokens: 261112, maxTokens: 8192 }).budget.reserve === 512);
check("thinking closes within reserve", d({ maxTokens: 1024 }).budget.thinking === 496 && d({ maxTokens: 1024 }).budget.close === 16 && d({ maxTokens: 1024 }).budget.answer === 512);
check("explicit thinking budget is smaller", d({ reasoningBudget: 32 }).budget.thinking === 32 && d({ reasoningBudget: 32 }).budget.close > 0);
check("TTFT < TTFA < completion when thinking and multi-token output", (() => { const { ttft, ttfa, done } = d({}).timing; return ttft < ttfa && ttfa < done; })());
check("no thinking does not reduce answer", d({ reasoning: "none" }).budget.answer === base.answerTokens && d({ reasoning: "none" }).timing.ttfa === d({ reasoning: "none" }).timing.ttft);
check("all reused still takes context", d({ promptTokens: 8192, prefixTokens: 8192 }).timing.prefill === 0 && d({ promptTokens: 8192, prefixTokens: 8192 }).budget.room === 253944);
check("cold or cache off reads full input", [{}, { prefixTokens: 8192, promptCache: 0 }].every(fields => d({ promptTokens: 8192, ...fields }).timing.fresh === 8192));
check("one / four clients, one / four slots", d({}).timing.queue === 0 && d({ clients: 4 }).timing.waves === 4 && d({ clients: 4, maxRunning: 4 }).timing.queue === 0);
check("KV pressure is not an admission error", hasWarning({ promptTokens: 198093, maxRunning: 4, clients: 4 },"capacity") && !d({ promptTokens: 198093, maxRunning: 4, clients: 4 }).budget.error);
check("no vision / no grammar", d({ image: true, vision: "off" }).budget.error === "noimg" && d({ format: "json", grammar: false }).budget.error === "nojson");
check("not code-accuracy for JSON / tools / image", [{format:"json"},{format:"tools"},{image:true}].every(fields => val(fields,"accuracy") === null));
check("relaxed-drafting conditional", d({ relaxed: true }).relaxed && [{ temperature: 0 },{ topK: 1 },{ format: "json" },{ format: "tools" },{ logitBias: true }].every(fields => !d({ relaxed: true, ...fields }).relaxed));
check("warning overprune", hasWarning({ minP: 0.2, topP: 0.8 }, "overprune"));
check("warning thinking limited", hasWarning({ maxTokens: 1024 }, "room"));
check("warning lossy", hasWarning({ lossy: true }, "lossy"));
check("warning truncated answer", hasWarning({ answerTokens: 8192, maxTokens: 1024 }, "truncate"));

// 5. Factor metadata and dependency catalog coverage
for (const f of MODEL.factors) {
  check("factor meta " + f.id, !!f.confidence && !!f.formula && !!f.anchor, f.confidence || "missing");
}
const catalog = M.dependencyCatalog();
const byName = new Map(catalog.map(e => [e.name,e]));
check("catalog unique and all rows mark five criteria", byName.size === catalog.length && catalog.every(e => e.effects.length === 5 && e.effects.every(x => x in M.EFFECT) && e.phase in M.PHASES));
for (const g of MODEL.controls) for (const it of g.items) {
  check("control covered " + it.id, catalog.some(e => e.control === it.id && e.help && e.confidence));
}
const cfg = JSON.parse(readFileSync(resolve(here,"..","basalt","qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json"),"utf8"));
for (const k of ["version", ...Object.keys(cfg.models[0]), ...Object.keys(cfg.engine), ...Object.keys(cfg.server)]) {
  check("xhigh-opt key documented: " + k, byName.has(k));
}
// Optional comparison to the exact local engine docs rather than a second checked-in flag list.
if (process.argv[2]) for (const file of ["index","sampling"]) {
  const lines = readFileSync(resolve(process.argv[2],"configuration",file+".md"),"utf8").split(/\r?\n/);
  const names = lines.filter(l => l.startsWith("| `")).flatMap(l => [...l.split("|")[1].matchAll(/`([a-z][a-z0-9_-]+)`/g)].map(m=>m[1]));
  const missing = [...new Set(names)].filter(k => !byName.has(k));
  check(`0.7.3 ${file} table coverage`, !missing.length, missing.join(", "));
}
const scenario = M.applyScenario("warm",base), profile = M.applyProfile("quick",scenario);
check("switching profile keeps the whole scenario", profile.prefixTokens === scenario.prefixTokens && profile.promptTokens === scenario.promptTokens && profile.reasoning === "none");
check("switching workload keeps profile fields", M.applyScenario("image",profile).reasoning === "none" && M.applyScenario("image",profile).vision === "off");
check("all profiles and reference use same scenario", Object.keys(MODEL.presets).every(id => M.applyProfile(id,scenario).prefixTokens === scenario.prefixTokens) && M.withScenario(MODEL.baseline,scenario).promptTokens === scenario.promptTokens);
check("legacy state migrates expectedTokens", (() => { const s = M.deserializeState('{"expectedTokens":2048,"maxRunning":4,"image":true}'); return s.answerTokens === 512 && s.thinkingTokens === 1536 && s.maxRunning === 4 && s.image; })());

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
    prefixTokens: Math.floor(rnd() * 262144),
    answerTokens: 1 + Math.floor(rnd() * 8192),
    thinkingTokens: Math.floor(rnd() * 32768),
    format: pick(["text","json","tools"]),
    answerRoom: rnd() > 0.5 ? null : Math.floor(rnd() * 8192),
    reasoningBudget: Math.floor(rnd() * 32768),
    clients: 1 + Math.floor(rnd() * 4),
    image: rnd() > 0.5
  };
  try {
    const d = derive(s);
    const vals = [d.speed.value, d.ttfa.value, d.accuracy.value, d.stability.value, d.repeatability.value, d.width.value];
    if (!vals.every(v => v === null || Number.isFinite(v))) throw new Error("non-finite outcome");
    if (d.budget.error && M.CRITERIA.some(k => M.metricValue(d,k) !== null)) throw new Error("refused score");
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
check("single file < 224 KB (including offline reference)", kb < 224, kb.toFixed(1) + " KB");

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
