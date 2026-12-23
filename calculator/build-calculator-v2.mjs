#!/usr/bin/env node
// Builds the V2 calculator: one offline HTML file out of V1's style and model block (copied verbatim, so the budget,
// the timing and the speed model are the same code in both versions), the V2 parts under calculator-v2/, the catalog
// and the published measurements. Every measurement is validated with the same JavaScript that the page carries, and
// reduced to a compact aggregate: no row, no prompt and no answer is embedded. Standard library only.
//
//   node calculator/build-calculator-v2.mjs            write calculator/qwen38-flash-next-config-calculator-v2.html
//   node calculator/build-calculator-v2.mjs --check    fail when the written file differs from its sources
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "..");
const bench = resolve(repo, "basalt", "bench");
const parts = resolve(here, "calculator-v2");
const read = path => readFileSync(path, "utf8");
const between = (text, start, end) => {
  const a = text.indexOf(start), b = text.indexOf(end);
  if (a < 0 || b < 0) throw new Error(`markers not found: ${start} / ${end}`);
  return text.slice(a, b + end.length);
};
const fail = message => { console.error("FAIL: " + message); process.exit(1); };

// ---------------------------------------------------------------- V1, copied not retyped
const v1 = read(resolve(here, "qwen38-flash-next-config-calculator.html"));
const css = between(v1, "<style>", "</style>").slice(7, -8);
const model = between(v1, "/* ===== MODEL_START ===== */", "/* ===== MODEL_END ===== */");
const quality = between(read(resolve(parts, "quality-model.js")), "/* ===== QUALITY_START ===== */", "/* ===== QUALITY_END ===== */");

// ---------------------------------------------------------------- the page's validator, run here
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(model + "\n" + quality, ctx, { filename: "calculator-v2-model.js" });
const Q = ctx.QwenCalcQuality, M = ctx.QwenCalcModel;
if (!Q || !M) fail("model or quality block did not export");

// ---------------------------------------------------------------- catalog
const sources = JSON.parse(read(resolve(bench, "catalog", "sources.json")));
const catalog = {
  schemaVersion: 1, target: sources.target, levels: sources.levels, sources: sources.sources,
  criteria: JSON.parse(read(resolve(bench, "catalog", "criteria.json"))).criteria,
  parameters: JSON.parse(read(resolve(bench, "catalog", "parameters.json"))).parameters
};
{
  const ids = catalog.criteria.map(c => c.id);
  if (JSON.stringify(ids) !== JSON.stringify(Q.CRITERIA)) fail("catalog criteria are not the ten stable ids in order");
  const paramIds = catalog.parameters.map(p => p.key), sourceIds = catalog.sources.map(s => s.id);
  if (new Set(paramIds).size !== paramIds.length || new Set(sourceIds).size !== sourceIds.length) fail("duplicate catalog ids");
  const bad = [];
  for (const c of catalog.criteria) {
    if (c.metric.id !== Q.METRICS[c.id].metric) bad.push(`${c.id}: metric id differs from the scoring code`);
    for (const p of c.parameters) if (!paramIds.includes(p)) bad.push(`${c.id} names unknown parameter ${p}`);
    for (const e of c.evidence) if (!(e.level in catalog.levels) || !sourceIds.includes(e.source)) bad.push(`${c.id}: evidence ${e.level}/${e.source}`);
  }
  for (const p of catalog.parameters) {
    if (!["pack", "template", "request", "frontend", "engine", "hardware"].includes(p.scope)) bad.push(`${p.key}: scope`);
    if (!["input", "distribution", "path", "resources"].includes(p.changes)) bad.push(`${p.key}: changes`);
    for (const c of p.criteria) if (!ids.includes(c)) bad.push(`${p.key}: unknown criterion ${c}`);
    for (const e of p.evidence || []) if (!(e.level in catalog.levels) || !sourceIds.includes(e.source)) bad.push(`${p.key}: evidence ${e.level}/${e.source}`);
    if (!(p.evidence || []).length) bad.push(`${p.key}: no evidence`);
  }
  // Every key of the launch configuration the calculator targets is described by one parameter.
  const config = JSON.parse(read(resolve(repo, "basalt", "qwen38-flash-next-nvfp4-dq6k-256k-reason-xhigh-opt.json")));
  const norm = key => key.replace(/-/g, "_");
  const covered = new Set(catalog.parameters.map(p => p.key.split(".").pop()));
  const alias = catalog.target.covers || {};
  for (const key of [...Object.keys(config.models[0]), ...Object.keys(config.engine)]) {
    if (!covered.has(norm(key)) && !covered.has(norm(alias[key] || "").split(".").pop())) bad.push(`configuration key not in the catalog: ${key}`);
  }
  if (bad.length) fail("catalog:\n  " + bad.join("\n  "));
}

// ---------------------------------------------------------------- measurements
const indexFile = resolve(bench, "results", "quality-ab-index.json");
const runs = [];
if (existsSync(indexFile)) {
  for (const entry of JSON.parse(read(indexFile)).runs || []) {
    const path = resolve(bench, "results", entry.file);
    if (!existsSync(path)) fail(`index names a missing file: ${entry.file}`);
    const run = JSON.parse(read(path));
    const errors = Q.validateRun(run);
    if (errors.length) fail(`${entry.file} is not a valid run document: ${errors.slice(0, 3).join("; ")}`);
    if (run.kind !== "measurement" || run.verification !== "verified") fail(`${entry.file} is not a verified measurement`);
    if (!Q.storedMetricsAgree(run)) fail(`${entry.file}: stored metrics disagree with its rows`);
    const agg = Q.aggregate(run, "embedded");
    const aggErrors = Q.validateAggregate(agg);
    if (agg.errors || aggErrors.length) fail(`${entry.file}: aggregate rejected: ${JSON.stringify(agg.errors || aggErrors)}`);
    runs.push(agg);
  }
}
const measurements = { schemaVersion: 1, runs };

// ---------------------------------------------------------------- assemble
const jsonScript = (id, value) => `<script type="application/json" id="${id}">${JSON.stringify(value).replace(/</g, "\\u003c")}</script>`;
const app = ["app-1.js", "app-2.js", "app-3.js"].map(name => read(resolve(parts, name))).join("\n");
const html = [
  "<!doctype html>",
  '<html lang="ru"><head><meta charset="utf-8">',
  '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
  "<title>Калькулятор Flash-Next V2</title>",
  `<style>${css}\n${read(resolve(parts, "extra.css"))}</style></head>`,
  "<body>",
  "<!-- ===== CATALOG_START ===== -->" + jsonScript("qcatalog", catalog) + "<!-- ===== CATALOG_END ===== -->",
  "<!-- ===== MEASUREMENTS_START ===== -->" + jsonScript("qmeasurements", measurements) + "<!-- ===== MEASUREMENTS_END ===== -->",
  read(resolve(parts, "page.html")),
  '<div class="tooltip" id="tooltip" hidden></div>',
  '<div id="diagnostics" hidden data-errors="0" data-overflow="none" data-nan="0" data-selftest=""></div>',
  `<script>${model}</script>`,
  `<script>${quality}\n${app}</script>`,
  "</body></html>"
].join("\n") + "\n";

new vm.Script(quality + "\n" + app, { filename: "calculator-v2-app.js" });
const out = resolve(here, "qwen38-flash-next-config-calculator-v2.html");
if (process.argv.includes("--check")) {
  if (!existsSync(out) || read(out) !== html) fail("the written calculator differs from its sources; run the build");
  console.log(`OK: ${out} is up to date`);
} else {
  writeFileSync(out, html);
}
console.log(`catalog: ${catalog.criteria.length} criteria, ${catalog.parameters.length} parameters, ${catalog.sources.length} sources; ` +
  `measurements: ${runs.length} (${runs.map(r => r.runId).join(", ") || "none"}); file ${(Buffer.byteLength(html, "utf8") / 1024).toFixed(1)} KB`);
