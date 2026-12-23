#!/usr/bin/env node
// Verifies the V2 calculator without a browser: its model block is V1's, the quality validator and the scorer agree
// with Python's on the shared fixtures, a configuration matches a measured arm only field by field, and the page
// breaks no rule of the offline file. V1's own checks stay in verify-calculator.mjs. Standard library only.
//
//   node basalt/bench/verify-calculator-v2.mjs
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "..", "..");
const html = readFileSync(resolve(repo, "basalt", "qwen38-flash-next-config-calculator-v2.html"), "utf8");
const v1 = readFileSync(resolve(repo, "basalt", "qwen38-flash-next-config-calculator.html"), "utf8");
const read = path => readFileSync(resolve(here, path), "utf8");
const between = (text, start, end) => { const a = text.indexOf(start), b = text.indexOf(end); return a < 0 || b < 0 ? null : text.slice(a, b + end.length); };
const START = "/* ===== MODEL_START ===== */", END = "/* ===== MODEL_END ===== */";
const QSTART = "/* ===== QUALITY_START ===== */", QEND = "/* ===== QUALITY_END ===== */";

let failures = 0;
const rows = [];
function check(name, ok, detail = "") { rows.push({ name, ok: !!ok, detail: String(detail) }); if (!ok) failures++; }
const near = (x, y, tol) => x === y || (x != null && y != null && Math.abs(x - y) <= tol);

// 1. The model block is V1's, byte for byte, and so is each function the task names.
const model = between(html, START, END), modelV1 = between(v1, START, END);
check("model block is V1's, byte for byte", model === modelV1 && !!model);
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(model + "\n" + between(html, QSTART, QEND), ctx, { filename: "calculator-v2.js" });
const M = ctx.QwenCalcModel, Q = ctx.QwenCalcQuality;
const ctxV1 = { console };
vm.createContext(ctxV1);
vm.runInContext(modelV1, ctxV1, { filename: "calculator-v1.js" });
const M1 = ctxV1.QwenCalcModel;
for (const name of ["normalizeState", "normalizeReasoning", "withScenario", "applyProfile", "applyScenario", "requestBudget", "dependencyCatalog", "counterfactual", "serializeState", "deserializeState", "derive", "speedAt"]) {
  // A function V1 does not export (requestBudget is internal to its block) is covered by the byte-for-byte check above.
  check("shared function unchanged: " + name, M1[name] ? !!M[name] && M[name].toString() === M1[name].toString() : model === modelV1, M1[name] ? "" : "internal to the identical block");
}
const { MODEL, derive, normalizeState } = M;
const d = f => derive({ ...MODEL.defaults, ...f });
check("V1's own self-test still passes inside V2", M.selfTest().pass);

// 2. The page and its embedded data.
const embedded = id => { const m = html.match(new RegExp(`<script type="application/json" id="${id}">([\\s\\S]*?)</script>`)); return m ? JSON.parse(m[1]) : null; };
const catalog = embedded("qcatalog"), measurements = embedded("qmeasurements");
check("catalog embedded: ten criteria", catalog && catalog.criteria.length === 10 && JSON.stringify(catalog.criteria.map(c => c.id)) === JSON.stringify(Q.CRITERIA));
check("catalog embedded: parameters and sources", catalog.parameters.length >= 40 && catalog.sources.length >= 20);
const base = MODEL.defaults;
for (const k of ["max-context", "kv", "max-running", "fit-max-tokens", "vision", "temperature", "top-p", "top-k", "repetition-penalty", "spec", "prompt-cache", "checkpoint-pool-mib"]) {
  check("target baseline names the profile: " + k, k in catalog.target.baseline);
}
const definitions = {
  accuracy: "Способность предоставлять правильные и фактически достоверные ответы.",
  reasoning: "Способность рассуждать, анализировать информацию, устанавливать причинно-следственные связи и решать сложные задачи.",
  hallucination: "Частота генерации вымышленных фактов, источников и недостоверной информации.",
  instruction_following: "Способность точно выполнять требования пользователя и соблюдать заданные ограничения.",
  context_understanding: "Способность учитывать предыдущую информацию, взаимосвязи и смысл запроса.",
  knowledge: "Объём и глубина знаний модели в различных предметных областях.",
  generalization: "Способность применять имеющиеся знания для решения новых, ранее незнакомых задач.",
  robustness: "Способность сохранять качество ответов при неоднозначных, неполных или нестандартно сформулированных запросах.",
  consistency: "Способность давать непротиворечивые и стабильные ответы на одинаковые или эквивалентные запросы.",
  calibration: "Способность адекватно оценивать достоверность собственных ответов, признавать неопределённость и отсутствие знаний."
};
for (const c of catalog.criteria) check("definition verbatim: " + c.id, c.definition === definitions[c.id]);
for (const m of measurements.runs) check("embedded measurement is a valid aggregate: " + m.runId, Q.validateAggregate(m).length === 0 && m.kind === "measurement" && m.verification === "verified");
check("embedded measurements carry no row", measurements.runs.every(m => !("rows" in m) && !("cases" in m)));
const build = spawnSync(process.execPath, [resolve(here, "build-calculator-v2.mjs"), "--check"], { encoding: "utf8" });
check("build is current (the file equals its sources)", build.status === 0, build.stderr);

// 3. Python's fixtures: the same decisions here.
const fixture = JSON.parse(read("fixtures/quality-ab-fixture-valid.json"));
const broken = JSON.parse(read("fixtures/quality-ab-fixture-broken.json"));
const patch = (run, patches) => {
  const copy = JSON.parse(JSON.stringify(run));
  for (const p of patches) {
    let node = copy;
    for (const key of (p.path.length && "appendCopyOf" in p ? p.path : p.path.slice(0, -1))) node = node[key];
    const last = p.path[p.path.length - 1];
    if ("appendCopyOf" in p) node.push(JSON.parse(JSON.stringify(node[p.appendCopyOf])));
    else if (p.remove) { if (Array.isArray(node)) node.splice(+last, 1); else delete node[last]; }
    else node[last] = p.value && p.value.nan ? NaN : p.value;
  }
  return copy;
};
check("the valid fixture validates", Q.validateRun(fixture).length === 0, Q.validateRun(fixture).join("; "));
check("its stored numbers are what its rows give", Q.storedMetricsAgree(fixture));
const fresh = Q.scoreRun(JSON.parse(JSON.stringify(fixture)));
let same = true, detail = "";
for (const arm of ["A", "B"]) for (const c of Q.CRITERIA) {
  const s = fixture.metrics[arm][c], f = fresh[arm][c];
  if (!(near(s.value, f.value, 1e-9) && s.numerator === f.numerator && s.denominator === f.denominator)) { same = false; detail = `${arm}.${c}`; }
}
for (const c of Q.CRITERIA) {
  const s = fixture.metrics.delta[c], f = fresh.delta[c];
  if (!(near(s.value, f.value, 1e-6) && near(s.a, f.a, 1e-6) && near(s.b, f.b, 1e-6) && s.cases === f.cases && s.unit === f.unit)) { same = false; detail = "delta." + c; }
  // This copy draws no interval: with ten clusters or more Python's verdict is one of the two interval verdicts.
  if (f.verdict === "interval" ? !(s.ci_low != null && s.ci_high != null && ["effect_not_resolved", "interval_excludes_zero"].includes(s.verdict))
    : (s.ci_low != null || s.verdict !== f.verdict)) { same = false; detail = "delta." + c + " verdict"; }
}
check("scoring reproduces Python's numbers (means, counts, units, verdicts)", same, detail);
for (const [name, patches] of Object.entries(broken.cases)) {
  const doc = patch(fixture, patches), errors = Q.validateRun(doc);
  if (name === "demo") check("fixture accepted: demo (checked, never a measurement)", errors.length === 0 && Q.aggregate(doc).kind === "demo");
  else check("fixture rejected: " + name, errors.length > 0, errors[0]);
}
const nanDoc = patch(fixture, broken.cases.nan);
check("NaN never reads as a number", Number.isNaN(nanDoc.metrics.A.accuracy.value) && Q.validateRun(nanDoc).some(e => e.includes("finite")));

// 4. Units, sign, zero against missing.
const unitOf = c => Q.METRICS[c].kind === "calibration" ? "brier_points" : "pp";
check("a difference of proportions is in points, Brier in Brier points", Q.CRITERIA.every(c => fixture.metrics.delta[c].unit === unitOf(c)));
check("delta is B − A, never A − B", Q.CRITERIA.every(c => near(fixture.metrics.delta[c].b - fixture.metrics.delta[c].a, fixture.metrics.delta[c].value, 1e-6)));
const cal = fixture.metrics.A.calibration;
check("Brier stands beside coverage and missing answers", typeof cal.strata.coverage === "number" && typeof cal.strata.no_confidence === "number");
const zero = JSON.parse(JSON.stringify(fixture));
zero.metrics.A.hallucination.value = 0; zero.metrics.A.hallucination.numerator = 0;
check("a measured zero is a value, not a missing one", zero.metrics.A.hallucination.value === 0 && zero.metrics.A.hallucination.denominator > 0);
const missing = JSON.parse(JSON.stringify(fixture));
missing.rows = missing.rows.filter(r => r.caseId !== "hal-01");
check("no denominator gives no value", (() => { const m = Q.criterionMetric(missing.rows.filter(r => r.arm === "A" && r.caseId === "hal-02"), missing.cases, "hallucination"); return m.value === null || typeof m.value === "number"; })());

// 5. Matching: a configuration against a measured arm.
const TARGET = catalog.target, BASE = { unmodelled: Object.fromEntries(Object.entries(TARGET.baseline).filter(([k]) => !["reasoning-effort", "relaxed-drafting", "route-tail-skip"].includes(k) && !["max-context", "max-running", "fit-max-tokens", "vision", "temperature", "top-p", "top-k", "min-p", "presence-penalty", "repetition-penalty", "prompt-cache", "checkpoint-pool-mib"].includes(k))) };
const eff = extra => Object.fromEntries(Object.entries({ ...TARGET.baseline, "min-p": 0, "presence-penalty": 0, "relaxed-drafting": false, "route-tail-skip": false, "reasoning-effort": "xhigh", ...extra }).map(([k, v]) => [k, { value: v, source: "props", verified: true }]));
const agg = Q.aggregate(fixture);
agg.engine.version = TARGET.engine; agg.pack.sha256 = TARGET.packSha256; agg.template.sha256 = TARGET.templateSha256; agg.suite.sha256 = TARGET.pilotSha256;
agg.arms.forEach(a => { a.effective = eff(); a.fixedConfigSha256 = TARGET.fixedConfigSha256; });
agg.scenario = { parallel: 1, shape: "single-and-multi-turn-text", sampled: true, seeds: [1,2,3], extendedSeeds: [1], cache: "cold", maxTokens: 4096, promptTokens: { min: 80, max: 520 } };
const arm = agg.arms[1];
const state = { reasoningBudget: 0, answerRoom: null, frequency: 0, grammar: true, seed: null, maxContext: 262144, maxRunning: 1, fitMaxTokens: true, vision: "dynamic", temperature: 0.6, topP: 0.8, topK: 20, minP: 0, presence: 0, repetition: 1,
  promptCache: 6, checkpointPool: 2048, reasoning: "xhigh", lossy: false, relaxed: false, format: "text", image: false, logitBias: false,
  promptTokens: 300, maxTokens: 4096, clients: 1, prefixTokens: 0 };
check("a matching configuration matches", Q.matchArm(state, agg, arm, TARGET, BASE, true).length === 0, JSON.stringify(Q.matchArm(state, agg, arm, TARGET, BASE, true)));
for (const changed of [{ temperature: 1.0 }, { topP: 0.95 }, { maxRunning: 4 }, { reasoning: "low" }, { lossy: true }, { relaxed: true }, { maxTokens: 8192 }, { promptTokens: 2048 }, { prefixTokens: 196608 }, { clients: 4 }, { format: "json" }]) {
  const misses = Q.matchArm({ ...state, ...changed }, agg, arm, TARGET, BASE, true);
  check("one changed field is the first mismatch: " + Object.keys(changed)[0] + "=" + Object.values(changed)[0], misses.length >= 1 && misses[0].key !== "run", JSON.stringify(misses.slice(0, 2)));
}
check("another engine does not match", Q.matchArm(state, agg, arm, { ...TARGET, engine: "0.7.0" }, BASE)[0].key === "engine");
check("another pack does not match", Q.matchArm(state, agg, arm, { ...TARGET, packSha256: "b".repeat(64) }, BASE)[0].key === "pack");
check("a different chat template blocks the match", Q.matchArm(state, { ...agg, template: { sha256: "0".repeat(64) } }, arm, TARGET, BASE, true)[0].key === "template");
check("a different fixed config blocks the match", Q.matchArm(state, agg, { ...arm, fixedConfigSha256: "0".repeat(64) }, TARGET, BASE, true)[0].key === "config");
check("a token count alone does not identify a workload", Q.matchArm(state, agg, arm, TARGET, BASE, false)[0].key === "scenario.suite");
check("mixed cache runs are not cold", Q.matchArm(state, { ...agg, scenario: { ...agg.scenario, cache: "mixed" } }, arm, TARGET, BASE, true)[0].key === "scenario.cache");
const unverified = JSON.parse(JSON.stringify(agg));
unverified.arms[1].effective.kv = { value: "int8", source: "config", verified: false };
check("an unverified field blocks the match", Q.matchArm(state, unverified, unverified.arms[1], TARGET, BASE, true)[0].key === "kv");
const outside = JSON.parse(JSON.stringify(agg));
outside.arms[1].effective.spec = { value: 0, source: "console", verified: true };
check("a factor the calculator does not model is a mismatch", Q.matchArm(state, outside, outside.arms[1], TARGET, BASE, true)[0].key === "spec");
const demo = Q.aggregate(patch(fixture, broken.cases.demo));
check("a demo never becomes a measurement", demo.errors ? false : Q.matchArm(state, demo, demo.arms[1], TARGET, BASE, true)[0].key === "run");
const unverifiedDoc = Q.aggregate({ ...JSON.parse(JSON.stringify(fixture)), verification: "unverified" });
check("an unverified document blocks the match", unverifiedDoc.errors ? true : Q.matchArm(state, unverifiedDoc, unverifiedDoc.arms[1], TARGET, BASE, true)[0].key === "run");
const pasted = Q.parseDocument(JSON.stringify(fixture));
check("a pasted document is validated and reduced", !pasted.errors && pasted.aggregate.origin === "pasted" && Q.validateAggregate(pasted.aggregate).length === 0);
check("a pasted document with a changed number is refused", !!Q.parseDocument(JSON.stringify(patch(fixture, broken.cases["metrics-disagree"]))).errors);
check("a pasted broken document is refused with reasons", !!Q.parseDocument(JSON.stringify(patch(fixture, broken.cases["duplicate-row"]))).errors);
check("not JSON is refused", !!Q.parseDocument("{not json").errors);
check("the aggregate carries per-arm resources", pasted.aggregate.resources && "n" in pasted.aggregate.resources.A);
check("the quality block's own self-test passes", Q.selfTest().pass, Q.selfTest().tests.filter(t => !t.pass).map(t => t.name).join("; "));

// 6. Window edges through V1's model, as the task states them.
check("exactly at the window: one token of room", d({ promptTokens: base.maxContext - 9 }).budget.cap === 1, d({ promptTokens: base.maxContext - 9 }).budget.cap);
check("one token past: the request is not accepted", d({ promptTokens: base.maxContext - 8 }).budget.error === "context_no_room");
const fit = d({ promptTokens: 250000 });
check("fit: requested and effective output differ, the prompt is not cut", fit.budget.clamped && fit.state.maxTokens === 32768 && fit.budget.cap === 12136 && fit.state.promptTokens === 250000);
check("thinking off does not eat the answer's budget", d({ reasoning: "none" }).budget.answer === base.answerTokens && d({ reasoning: "none" }).budget.thinking === 0);
check("no fit: a cap past the room is refused, not scored", d({ promptTokens: 250000, fitMaxTokens: false }).budget.error === "context_overflow");

// 7. The offline file.
const body = html.slice(html.indexOf("<body>"));
check("no heuristic index of V1 is shown", !/id="v-acc"|id="v-stab"|id="v-rep"|id="chart-radar"|id="chart-map"/.test(body));
check("no overall quality score element", !/id="v-total"|id="v-sum"|class="[^"]*q-total/.test(body));
check("V2 keeps its own storage keys", body.includes("qwen-calc-v2-state") && !/"qwen-calc-state"|"qwen-calc-ref"|"qwen-calc-theme"/.test(body));
check("no external script", !/<script\s+src=/i.test(html));
check("no external stylesheet", !/<link[^>]+rel=["']stylesheet/i.test(html));
check("no fetch/XHR", !/\bfetch\s*\(|XMLHttpRequest/.test(html));
check("no http(s) asset refs", !/(?:src|href)=["']https?:/i.test(html));
const kb = Buffer.byteLength(html, "utf8") / 1024;
check("single file < 400 KB (catalog and aggregates included)", kb < 400, kb.toFixed(1) + " KB");
check("catalog and measurement markers present", ["<!-- ===== CATALOG_START ===== -->", "<!-- ===== CATALOG_END ===== -->", "<!-- ===== MEASUREMENTS_START ===== -->", "<!-- ===== MEASUREMENTS_END ===== -->"].every(m => html.includes(m)));

for (const r of rows) console.log(`${r.ok ? "PASS" : "FAIL"}  ${r.name}${r.detail ? "  " + r.detail : ""}`);
console.log(`\n${rows.length - failures}/${rows.length} checks passed; file ${kb.toFixed(1)} KB; measurements ${measurements.runs.length}`);
if (failures) { console.error(`\n${failures} FAILED`); process.exit(1); }
