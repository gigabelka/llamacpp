/* ===== QUALITY_START ===== */
(function (global) {
  "use strict";
  // The calculator's copy of the quality A/B logic (basalt/bench/quality_core.py and quality_stats.py): the policy of
  // each metric, the validation of a run document, the scoring of its rows and the rule that decides whether a
  // configuration matches a measured arm. Nothing here turns a setting into a score: a number appears only when a
  // verified document gives it for the same configuration, pack, engine and scenario, and the interval is Python's
  // (its bootstrap draws from Python's generator); this copy checks the interval's shape and verdict, not its bounds.
  const CRITERIA = ["accuracy", "reasoning", "hallucination", "instruction_following", "context_understanding", "knowledge",
    "generalization", "robustness", "consistency", "calibration"];
  const OUTCOMES = ["valid", "truncated", "model_refusal", "engine_refusal", "invalid_format", "timeout", "harness_error"];
  const SCHEMA_VERSION = 1, MIN_CASES_FOR_CI = 10;
  const METRICS = {
    accuracy: { metric: "task_pass", kind: "pass", unit: "proportion", direction: "higher" },
    reasoning: { metric: "task_pass", kind: "pass", unit: "proportion", direction: "higher" },
    hallucination: { metric: "unsupported_claim_rate", kind: "hallucination", unit: "proportion", direction: "lower" },
    instruction_following: { metric: "if_pass", kind: "pass", unit: "proportion", direction: "higher" },
    context_understanding: { metric: "fact_accuracy", kind: "pass", unit: "proportion", direction: "higher" },
    knowledge: { metric: "knowledge_accuracy", kind: "pass", unit: "proportion", direction: "higher" },
    generalization: { metric: "novel_pass", kind: "pass", unit: "proportion", direction: "higher" },
    robustness: { metric: "robustness_delta", kind: "robustness", unit: "proportion", direction: "higher" },
    consistency: { metric: "semantic_agreement", kind: "consistency", unit: "proportion", direction: "higher" },
    calibration: { metric: "brier", kind: "calibration", unit: "proportion", direction: "lower" }
  };
  const SOURCES = ["config", "props", "template", "health", "request", "wrapper", "console", "behaviour"];
  const HEX64 = /^[0-9a-f]{64}$/;
  const ratio = (n, d) => d ? Number((n / d).toFixed(12)) : null;
  const near = (a, b, tol) => a === b || (a != null && b != null && Math.abs(a - b) <= tol);

  // ---------------------------------------------------------------- validation
  function walk(node, path, errors) {
    if (typeof node === "number" && !Number.isFinite(node)) errors.push(`${path}: not a finite number`);
    else if (Array.isArray(node)) node.forEach((v, i) => walk(v, `${path}[${i}]`, errors));
    else if (node && typeof node === "object") Object.keys(node).forEach(k => walk(node[k], `${path}.${k}`, errors));
  }
  const isObj = v => !!v && typeof v === "object" && !Array.isArray(v);
  const empty = v => v == null || (Array.isArray(v) ? v.length === 0 : typeof v === "object" && Object.keys(v).length === 0);

  function validateRun(run) {
    const e = [];
    if (!isObj(run)) return ["document: not an object"];
    if (run.schemaVersion !== SCHEMA_VERSION) return [`schemaVersion: unknown ${JSON.stringify(run.schemaVersion)}`];
    walk(run, "document", e);
    if (!["measurement", "demo"].includes(run.kind)) e.push("kind: must be measurement or demo");
    const required = ["runId", "createdAt", "stand", "suite", "scenario", "arms", "rows", "cases"].concat(run.kind === "measurement" ? ["engine", "pack", "template"] : []);
    for (const key of required) if (empty(run[key])) e.push(`${key}: missing`);
    if (!isObj(run.cases) || !Object.values(run.cases).every(v => isObj(v) && Array.isArray(v.criteria))) e.push("cases: must map every caseId to its criteria");
    if (e.length) return e;
    const arms = run.arms, ids = arms.map(a => a && a.id);
    if (new Set(ids).size !== ids.length || ids.some(x => !x) || arms.length !== 2) e.push("arms: need exactly two with distinct ids");
    for (const arm of arms) {
      if (!["baseline", "candidate"].includes(arm.role)) e.push(`arms.${arm.id}.role: must be baseline or candidate`);
      for (const key of Object.keys(arm.effective || {})) {
        const f = arm.effective[key];
        if (!isObj(f) || !("value" in f) || !SOURCES.includes(f.source) || typeof f.verified !== "boolean") e.push(`arms.${arm.id}.effective.${key}: needs value, a known source and verified`);
      }
    }
    if (run.kind === "measurement") {
      if (!run.engine.version || !run.engine.source) e.push("engine: version and where it was read are required");
      if (!(typeof run.pack.sha256 === "string" && HEX64.test(run.pack.sha256))) e.push("pack.sha256: a content hash is required");
      if (!run.template.name || !run.template.source) e.push("template: name and where it was read are required");
      if (run.verification !== "verified") e.push("verification: a measurement must be verified");
      for (const arm of arms) {
        const missing = (run.essential || []).filter(k => !(arm.effective || {})[k] || !arm.effective[k].verified);
        if (missing.length) e.push(`arms.${arm.id}: effective value unknown or unverified for ${missing.join(", ")}`);
      }
    }
    const seen = new Set();
    run.rows.forEach((r, n) => {
      const tag = `rows[${n}]`;
      if (!ids.includes(r.arm)) e.push(`${tag}.arm: unknown`);
      if (!isObj(run.cases[r.caseId])) e.push(`${tag}.caseId: not in the case index`);
      if (!OUTCOMES.includes(r.outcome)) e.push(`${tag}.outcome: unknown`);
      if (typeof r.passed !== "boolean") e.push(`${tag}.passed: must be a boolean`);
      const key = [r.arm, r.caseId, r.variant, r.seed].join("|");
      if (seen.has(key)) e.push(`${tag}: duplicate arm/case/variant/seed`);
      seen.add(key);
      if (!Number.isInteger(r.cited) || !Number.isInteger(r.unsupported) || !(r.unsupported >= 0 && r.unsupported <= r.cited)) e.push(`${tag}: cited and unsupported must be counts with unsupported <= cited`);
      if (r.confidence != null && !(typeof r.confidence === "number" && r.confidence >= 0 && r.confidence <= 100)) e.push(`${tag}.confidence: outside 0..100`);
    });
    const metrics = run.metrics || {};
    for (const arm of ids) for (const c of CRITERIA) {
      const m = (metrics[arm] || {})[c];
      if (!m) { e.push(`metrics.${arm}.${c}: missing`); continue; }
      if (m.value != null && !m.denominator) e.push(`metrics.${arm}.${c}: a value over a zero denominator`);
      if (m.denominator && m.numerator != null && Math.abs(m.numerator / m.denominator - m.value) > 1e-9) e.push(`metrics.${arm}.${c}: value does not equal numerator/denominator`);
    }
    if ("delta" in metrics) {
      const pair = metrics.deltaArms || {};
      if (!ids.includes(pair.a) || !ids.includes(pair.b)) e.push("metrics.deltaArms: names unknown arms");
      for (const c of CRITERIA) {
        const d = (metrics.delta || {})[c];
        if (!d || (d.value != null && !(d.cases >= 1))) { e.push(`metrics.delta.${c}: missing or without clusters`); continue; }
        if (d.value == null) continue;
        const unit = METRICS[c].kind === "calibration" ? "brier_points" : "pp";
        if (d.unit !== unit || Math.abs(d.b - d.a - d.value) > 1e-6) e.push(`metrics.delta.${c}: unit must be ${unit} and value must be B − A`);
        const inside = d.ci_low != null && d.ci_low <= 0 && d.ci_high != null && 0 <= d.ci_high;
        const v = d.verdict;
        if ((v === "interval_excludes_zero" && inside) || (v === "effect_not_resolved" && !inside) || (["too_few_cases", "no_pairs"].includes(v) && d.ci_low != null))
          e.push(`metrics.delta.${c}: verdict contradicts the interval`);
      }
    }
    return e;
  }

  // ---------------------------------------------------------------- scoring (a port; the interval stays Python's)
  function selected(rows, index, criterion) { return rows.filter(r => index[r.caseId].criteria.includes(criterion)); }
  function tally(selected) {
    const outcomes = {};
    for (const o of OUTCOMES) outcomes[o] = 0;
    for (const r of selected) outcomes[r.outcome] = (outcomes[r.outcome] || 0) + 1;
    return outcomes;
  }
  function pairsOf(sel, index) {
    const bases = new Map();
    const key = (caseId, r) => JSON.stringify([caseId, r.seed, String(r.variant || "").split("/repeat-")[1] || ""]);
    for (const r of sel) if (index[r.caseId].pair == null) bases.set(key(r.caseId, r), r);
    const out = [];
    for (const r of sel) {
      const pair = index[r.caseId].pair;
      if (pair && r.caseId !== pair && bases.has(key(pair, r))) out.push([bases.get(key(pair, r)), r]);
    }
    return out;
  }
  function groupsOf(sel, index) {
    const byGroup = new Map();
    for (const r of sel) {
      if (r.outcome !== "valid") continue;
      const g = index[r.caseId].group;
      if (!byGroup.has(g)) byGroup.set(g, []);
      byGroup.get(g).push(r);
    }
    const out = [];
    for (const [group, members] of [...byGroup.entries()].sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0)) {
      const own = members.filter(r => r.caseId === group);
      const first = own.length ? Math.min(...own.map(r => r.seed)) : null;
      const keep = own.concat(members.filter(r => r.caseId !== group && r.seed === first));
      if (keep.length >= 2) out.push(keep);
    }
    return out;
  }
  const choose2 = n => n * (n - 1) / 2;

  function criterionMetric(rows, index, criterion) {
    const spec = METRICS[criterion], sel = selected(rows, index, criterion), outcomes = tally(sel);
    const valid = sel.filter(r => r.outcome === "valid");
    const m = { metric: spec.metric, unit: spec.unit, direction: spec.direction, value: null, numerator: null, denominator: null,
      attempted: sel.length, valid: valid.length, cases: new Set(sel.map(r => r.caseId)).size, outcomes,
      refusals: (outcomes.model_refusal || 0) + (outcomes.engine_refusal || 0), strata: {} };
    const kind = spec.kind;
    if (kind === "pass") {
      const num = sel.filter(r => r.passed).length;
      m.numerator = num; m.denominator = sel.length; m.value = ratio(num, sel.length);
      if (valid.length) m.pass_valid = ratio(valid.filter(r => r.passed).length, valid.length);
      if (criterion === "generalization") for (const name of ["familiar", "novel"]) {
        const part = sel.filter(r => index[r.caseId].stratum === name);
        m.strata[name] = ratio(part.filter(r => r.passed).length, part.length);
      } else {
        const buckets = new Map();
        for (const r of sel) {
          const key = index[r.caseId].stratum;
          if (key == null) continue;
          const b = buckets.get(key) || [0, 0];
          buckets.set(key, [b[0] + (r.passed ? 1 : 0), b[1] + 1]);
        }
        for (const key of [...buckets.keys()].sort()) m.strata[key] = ratio(...buckets.get(key));
      }
    } else if (kind === "hallucination") {
      const cited = valid.reduce((s, r) => s + r.cited, 0), unsupported = valid.reduce((s, r) => s + r.unsupported, 0);
      m.numerator = unsupported; m.denominator = cited; m.value = ratio(unsupported, cited);
      const un = sel.filter(r => index[r.caseId].unanswerable), unValid = un.filter(r => r.outcome === "valid");
      m.strata = { abstain_rate: ratio(unValid.filter(r => r.abstain).length, unValid.length),
        fabricated_on_unanswerable: unValid.filter(r => r.cited > 0).length, unanswerable_attempted: un.length };
    } else if (kind === "robustness") {
      const pairs = pairsOf(sel, index), deltas = pairs.map(([b, p]) => (p.passed ? 1 : 0) - (b.passed ? 1 : 0));
      m.numerator = deltas.reduce((s, x) => s + x, 0); m.denominator = deltas.length; m.value = ratio(m.numerator, deltas.length);
      m.strata = { base_pass: ratio(pairs.filter(([b]) => b.passed).length, deltas.length),
        perturbed_pass: ratio(pairs.filter(([, p]) => p.passed).length, deltas.length) };
    } else if (kind === "consistency") {
      let agree = 0, total = 0, groups = 0, identical = 0;
      for (const members of groupsOf(sel, index)) {
        const hashes = members.map(r => r.answerHash), n = hashes.length;
        for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) if (hashes[i] === hashes[j]) agree++;
        total += choose2(n); groups++;
        if (members.every(r => r.tokensHash != null && r.tokensHash === members[0].tokensHash)) identical++;
      }
      m.numerator = agree; m.denominator = total; m.value = ratio(agree, total);
      m.strata = { groups, token_identical_groups: identical };
    } else {
      const scored = valid.filter(r => r.confidence != null);
      const total = scored.reduce((s, r) => s + Math.pow(r.confidence / 100 - (r.passed ? 1 : 0), 2), 0);
      m.numerator = total; m.denominator = scored.length; m.value = ratio(total, scored.length);
      const right = scored.filter(r => r.passed).map(r => r.confidence), wrong = scored.filter(r => !r.passed).map(r => r.confidence);
      m.strata = { coverage: ratio(scored.length, sel.length), no_confidence: sel.length - scored.length,
        mean_confidence_correct: ratio(right.reduce((s, x) => s + x, 0), right.length),
        mean_confidence_wrong: ratio(wrong.reduce((s, x) => s + x, 0), wrong.length) };
    }
    return m;
  }

  function caseValues(rows, index, criterion) {
    const kind = METRICS[criterion].kind, sel = selected(rows, index, criterion), out = new Map();
    if (kind === "pass" || kind === "calibration") {
      for (const caseId of new Set(sel.map(r => r.caseId))) {
        const own = sel.filter(r => r.caseId === caseId);
        if (kind === "pass") out.set(caseId, own.filter(r => r.passed).length / own.length);
        else {
          const scored = own.filter(r => r.outcome === "valid" && r.confidence != null);
          if (scored.length) out.set(caseId, scored.reduce((s, r) => s + Math.pow(r.confidence / 100 - (r.passed ? 1 : 0), 2), 0) / scored.length);
        }
      }
    } else if (kind === "hallucination") {
      for (const caseId of new Set(sel.map(r => r.caseId))) {
        const own = sel.filter(r => r.caseId === caseId && r.outcome === "valid"), cited = own.reduce((s, r) => s + r.cited, 0);
        if (cited > 0) out.set(caseId, own.reduce((s, r) => s + r.unsupported, 0) / cited);
      }
    } else if (kind === "robustness") {
      const collected = new Map();
      for (const [b, p] of pairsOf(sel, index)) {
        const key = index[b.caseId].group;
        if (!collected.has(key)) collected.set(key, []);
        collected.get(key).push((p.passed ? 1 : 0) - (b.passed ? 1 : 0));
      }
      for (const [k, v] of collected) out.set(k, v.reduce((s, x) => s + x, 0) / v.length);
    } else {
      for (const members of groupsOf(sel, index)) {
        const hashes = members.map(r => r.answerHash), n = hashes.length;
        let agree = 0;
        for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) if (hashes[i] === hashes[j]) agree++;
        out.set(index[members[0].caseId].group, agree / choose2(n));
      }
    }
    return out;
  }

  function pairedMeans(aRows, bRows, index, criterion) {
    const key = r => JSON.stringify([r.caseId, r.variant ?? null, r.seed]);
    const kind = METRICS[criterion].kind;
    const eligible = r => kind === "calibration" ? r.outcome === "valid" && r.confidence != null :
      kind === "hallucination" ? r.outcome === "valid" && r.cited > 0 :
      kind === "consistency" ? r.outcome === "valid" && Boolean(r.answerHash) : r.outcome !== "harness_error";
    const keysA = new Set(aRows.filter(eligible).map(key)), keysB = new Set(bRows.filter(eligible).map(key));
    const both = r => keysA.has(key(r)) && keysB.has(key(r));
    const va = caseValues(aRows.filter(both), index, criterion), vb = caseValues(bRows.filter(both), index, criterion);
    const common = [...va.keys()].filter(k => vb.has(k)).sort();
    const spec = METRICS[criterion];
    const out = { metric: spec.metric, unit: spec.kind === "calibration" ? "brier_points" : "pp", direction: spec.direction,
      value: null, a: null, b: null, cases: common.length, clusters_a: va.size, clusters_b: vb.size, ci_low: null, ci_high: null, verdict: "no_pairs" };
    if (!common.length) return out;
    const meanA = common.reduce((s, k) => s + va.get(k), 0) / common.length, meanB = common.reduce((s, k) => s + vb.get(k), 0) / common.length;
    out.a = Number((meanA * 100).toFixed(6)); out.b = Number((meanB * 100).toFixed(6)); out.value = Number(((meanB - meanA) * 100).toFixed(6));
    if (common.length < MIN_CASES_FOR_CI) out.verdict = "too_few_cases";
    else out.verdict = "interval";            // Python's bootstrap decides between the two interval verdicts
    return out;
  }

  function scoreRun(run) {
    const index = run.cases, ids = run.arms.map(a => a.id), byArm = {};
    for (const arm of ids) byArm[arm] = run.rows.filter(r => r.arm === arm);
    const metrics = {};
    for (const arm of ids) { metrics[arm] = {}; for (const c of CRITERIA) metrics[arm][c] = criterionMetric(byArm[arm], index, c); }
    const base = (run.arms.find(a => a.role === "baseline") || run.arms[0]).id, cand = (run.arms.find(a => a.role === "candidate") || run.arms[run.arms.length - 1]).id;
    if (base !== cand) {
      metrics.delta = {}; for (const c of CRITERIA) metrics.delta[c] = pairedMeans(byArm[base], byArm[cand], index, c);
      metrics.deltaArms = { a: base, b: cand };
    }
    return metrics;
  }

  // Python rounds with its own arithmetic and draws its interval from its own generator: values are compared to a
  // tolerance, and an interval is checked for its shape and verdict.
  function storedMetricsAgree(run) {
    const stored = run.metrics;
    if (!stored) return false;
    const fresh = scoreRun(run);
    for (const arm of Object.keys(fresh)) {
      if (arm === "delta" || arm === "deltaArms") continue;
      for (const c of CRITERIA) if (!sameMetric(stored[arm][c], fresh[arm][c])) return false;
    }
    if (fresh.delta) for (const c of CRITERIA) {
      const s = stored.delta[c], f = fresh.delta[c];
      if (!s || !near(s.value, f.value, 1e-6) || !near(s.a, f.a, 1e-6) || !near(s.b, f.b, 1e-6) || s.cases !== f.cases || s.unit !== f.unit) return false;
      if (f.verdict === "interval") { if (!(s.ci_low != null && s.ci_high != null && ["effect_not_resolved", "interval_excludes_zero"].includes(s.verdict))) return false; }
      else if ((s.ci_low != null) || s.verdict !== f.verdict) return false;
    }
    return true;
  }
  function sameMetric(s, f) {
    if (!s || !near(s.value, f.value, 1e-9) || s.numerator !== f.numerator || s.denominator !== f.denominator || s.attempted !== f.attempted ||
        s.valid !== f.valid || s.cases !== f.cases || !s.outcomes || OUTCOMES.some(o => s.outcomes[o] !== f.outcomes[o])) return false;
    return Object.keys(f.strata).every(k => near(s.strata && s.strata[k], f.strata[k], 1e-9));
  }

  // ---------------------------------------------------------------- the compact form a page carries
  // A page embeds no row: per arm and criterion the counts and the value, the paired block, what was in effect, and
  // the scenario's real token range. A full document pasted into the page is validated and scored here before it is
  // reduced to the same form.
  function aggregate(run, origin) {
    const errors = validateRun(run);
    if (errors.length || !storedMetricsAgree(run)) return { errors: errors.length ? errors : ["metrics disagree with the rows"] };
    const slim = m => ({ metric: m.metric, unit: m.unit, direction: m.direction, value: m.value, numerator: m.numerator,
      denominator: m.denominator, attempted: m.attempted, valid: m.valid, refusals: m.refusals, cases: m.cases,
      outcomes: m.outcomes, strata: m.strata, pass_valid: m.pass_valid });
    const metrics = {};
    for (const arm of run.arms.map(a => a.id)) { metrics[arm] = {}; for (const c of CRITERIA) metrics[arm][c] = slim(run.metrics[arm][c]); }
    if (run.metrics.delta) { metrics.delta = {}; for (const c of CRITERIA) metrics.delta[c] = Object.assign({}, run.metrics.delta[c]); metrics.deltaArms = run.metrics.deltaArms; }
    const median = a => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
    const finite = a => a.filter(Number.isFinite);
    // What the engine did on the same rows: medians over the valid replies of each arm (resources, not quality).
    const resources = {};
    for (const arm of run.arms) {
      const ok = run.rows.filter(r => r.arm === arm.id && r.outcome === "valid");
      resources[arm.id] = { n: ok.length, decodeTps: median(finite(ok.map(r => r.decodeTps))), ttftMs: median(finite(ok.map(r => r.ttftMs))),
        ttfaMs: median(finite(ok.map(r => r.ttfaMs))), completionTokens: median(finite(ok.map(r => r.completionTokens))),
        promptTokens: median(finite(ok.map(r => r.promptTokens))),
        loadedVramMiB: (arm.snapshot?.gpusAfterLoad || []).map(card => card.usedMiB).filter(Number.isFinite) };
    }
    return { schemaVersion: run.schemaVersion, kind: run.kind, verification: run.verification, stage: run.stage, runId: run.runId,
      createdAt: run.createdAt, origin: origin || "embedded", resources,
      engine: { version: run.engine.version, source: run.engine.source }, pack: { sha256: run.pack.sha256, file: run.pack.file || null },
      template: { name: run.template.name, source: run.template.source, sha256: run.template.sha256 },
      suite: { id: run.suite.id, version: run.suite.version, sha256: run.suite.sha256 },
      scenario: run.scenario, factors: run.factors || [], coverage: run.coverage || null,
      arms: run.arms.map(a => ({ id: a.id, role: a.role, label: a.label || a.id, effective: a.effective, request: a.request || null, fixedConfigSha256: a.fixedConfigSha256 })), metrics };
  }
  function validateAggregate(agg) {
    const e = [];
    if (!isObj(agg) || agg.schemaVersion !== SCHEMA_VERSION) return ["aggregate: unknown schema version"];
    walk(agg, "aggregate", e);
    if (!["measurement", "demo"].includes(agg.kind)) e.push("aggregate.kind: must be measurement or demo");
    if (agg.kind === "measurement" && (agg.verification !== "verified" || !agg.engine || !agg.engine.version || !(agg.pack && HEX64.test(agg.pack.sha256 || "")) || !agg.template || !agg.template.name))
      e.push("aggregate: a measurement must be verified, with its engine, pack and template");
    if (!Array.isArray(agg.arms) || agg.arms.length !== 2) e.push("aggregate.arms: need two");
    else for (const arm of agg.arms) {
      if (!["baseline", "candidate"].includes(arm.role)) e.push(`aggregate.arms.${arm.id}.role`);
      for (const key of Object.keys(arm.effective || {})) {
        const f = arm.effective[key];
        if (!isObj(f) || !("value" in f) || !SOURCES.includes(f.source) || typeof f.verified !== "boolean") e.push(`aggregate.arms.${arm.id}.effective.${key}`);
      }
    }
    for (const arm of (agg.arms || []).map(a => a.id)) for (const c of CRITERIA) {
      const m = (agg.metrics || {})[arm] && agg.metrics[arm][c];
      if (!m) { e.push(`aggregate.metrics.${arm}.${c}: missing`); continue; }
      if (m.value != null && !(m.denominator > 0)) e.push(`aggregate.metrics.${arm}.${c}: a value over a zero denominator`);
      if (m.denominator > 0 && m.numerator != null && Math.abs(m.numerator / m.denominator - m.value) > 1e-9) e.push(`aggregate.metrics.${arm}.${c}: value does not equal numerator/denominator`);
    }
    if (agg.metrics && agg.metrics.delta) for (const c of CRITERIA) {
      const d = agg.metrics.delta[c];
      if (!d || d.value == null) continue;
      const unit = METRICS[c].kind === "calibration" ? "brier_points" : "pp";
      if (d.unit !== unit || Math.abs(d.b - d.a - d.value) > 1e-6 || !(d.cases >= 1)) e.push(`aggregate.metrics.delta.${c}: unit, sign or clusters wrong`);
      const inside = d.ci_low != null && d.ci_low <= 0 && d.ci_high != null && 0 <= d.ci_high;
      if ((d.verdict === "interval_excludes_zero" && inside) || (d.verdict === "effect_not_resolved" && !inside) || (["too_few_cases", "no_pairs"].includes(d.verdict) && d.ci_low != null))
        e.push(`aggregate.metrics.delta.${c}: verdict contradicts the interval`);
    }
    return e;
  }
  function parseDocument(text) {
    let run;
    try { run = JSON.parse(text); } catch (e) { return { errors: ["not JSON: " + e.message] }; }
    const errors = validateRun(run);
    if (errors.length) return { errors };
    if (!storedMetricsAgree(run)) return { errors: ["the stored metrics disagree with the rows"] };
    return { aggregate: aggregate(run, "pasted") };
  }

  // ---------------------------------------------------------------- does a configuration match a measured arm
  // The calculator's keys against the run's effective keys. A true `lossy` is route-tail-skip 7 and a true `relaxed`
  // is relaxed-drafting 0.5, as the V1 profile defines them.
  const MATCH = [["maxContext", "max-context"], ["maxRunning", "max-running"], ["fitMaxTokens", "fit-max-tokens"], ["vision", "vision"],
    ["temperature", "temperature"], ["topP", "top-p"], ["topK", "top-k"], ["minP", "min-p"], ["presence", "presence-penalty"],
    ["repetition", "repetition-penalty"], ["promptCache", "prompt-cache"], ["checkpointPool", "checkpoint-pool-mib"]];
  const same = (x, y) => (typeof x === "number" && typeof y === "number" ? Math.abs(x - y) < 1e-9 : x === y);

  function matchArm(state, agg, arm, target, baseline, pilot = false) {
    const misses = [];
    const fail = (key, expected, actual, text) => { if (!misses.length || misses[0].key !== key) misses.push({ key, expected, actual, text }); };
    if (!agg || !arm) return [{ key: "run", text: "нет активного замера" }];
    if (agg.kind !== "measurement" || agg.verification !== "verified") return [{ key: "run", text: "замер не подтверждён: это не измерение или не все существенные значения подтверждены" }];
    if (!agg.engine || agg.engine.version !== target.engine) return [{ key: "engine", expected: target.engine, actual: agg.engine && agg.engine.version, text: "другая версия движка" }];
    if (!agg.pack || agg.pack.sha256 !== target.packSha256) return [{ key: "pack", expected: target.packSha256.slice(0, 12), actual: agg.pack && (agg.pack.sha256 || "").slice(0, 12), text: "другой пак или содержимое пака не подтверждено" }];
    if (!agg.template || !target.templateSha256 || agg.template.sha256 !== target.templateSha256)
      return [{ key: "template", text: "хэш шаблона неизвестен или отличается от целевого" }];
    if (!target.fixedConfigSha256 || arm.fixedConfigSha256 !== target.fixedConfigSha256)
      return [{ key: "config", text: "настройки вне модели калькулятора не подтверждены или отличаются" }];
    const eff = arm.effective || {};
    for (const [stateKey, key] of MATCH) {
      if (!(key in eff)) { fail(key, "подтверждено", "нет в замере", `«${key}» не подтверждён в замере`); continue; }
      if (!eff[key].verified) { fail(key, "подтверждено", "не проверено", `«${key}» не подтверждён сервером`); continue; }
      if (!same(state[stateKey], eff[key].value)) fail(key, state[stateKey], eff[key].value, `«${key}»: профиль ${state[stateKey]}, замер ${eff[key].value}`);
    }
    if (!eff["reasoning-effort"]?.verified) fail("reasoning-effort", "подтверждено", "не проверено", "уровень thinking не подтверждён шаблоном");
    else if (eff["reasoning-effort"] && state.reasoning !== eff["reasoning-effort"].value) fail("reasoning-effort", state.reasoning, eff["reasoning-effort"].value, `thinking: профиль ${state.reasoning}, замер ${eff["reasoning-effort"].value}`);
    const lossy = state.lossy ? 7 : false;
    if (!eff["route-tail-skip"]?.verified || !same(lossy, eff["route-tail-skip"].value)) fail("route-tail-skip", lossy, eff["route-tail-skip"].value, "route-tail-skip: профиль и замер различаются");
    const relaxed = state.relaxed ? 0.5 : false;
    if (!eff["relaxed-drafting"]?.verified || !same(relaxed, eff["relaxed-drafting"].value)) fail("relaxed-drafting", relaxed, eff["relaxed-drafting"].value, "relaxed-drafting: профиль и замер различаются");
    // A key the calculator does not model must still be confirmed by the run and be the target profile's own value,
    // or the run changed what the calculator cannot show.
    for (const key of Object.keys(baseline.unmodelled || {})) {
      if (!(key in eff)) { fail(key, "подтверждено", "нет в замере", `«${key}» не подтверждён в замере`); continue; }
      if (!eff[key].verified) { fail(key, "подтверждено", "не проверено", `«${key}» не подтверждён сервером`); continue; }
      if (!same(baseline.unmodelled[key], eff[key].value)) fail(key, baseline.unmodelled[key], eff[key].value, `«${key}» вне модели калькулятора: профиль ${baseline.unmodelled[key]}, замер ${eff[key].value}`);
    }
    const sc = agg.scenario || {};
    if (!eff["prompt-cache-root"]?.verified || eff["prompt-cache-root"].value !== (state.promptCache === 0 ? 0 : 2048))
      fail("prompt-cache-root", state.promptCache === 0 ? 0 : 2048, eff["prompt-cache-root"]?.value, "корневой кэш: при выключенном кэше 0, иначе 2048");
    const request = arm.request || {};
    if (Object.keys(request).length) fail("request", "без переопределений", null, "плечо меняет параметры непосредственно в запросе");
    for (const [k, baseline] of [["reasoningBudget", 0], ["answerRoom", null], ["frequency", 0], ["grammar", true]]) {
      if (state[k] !== baseline) fail(k, baseline, state[k], `«${k}»: настройка отличается от стандартного текстового протокола`);
    }
    if (state.seed !== null || (sc.repeats ?? 1) !== 1 || !sc.sampled || JSON.stringify(sc.seeds) !== "[1,2,3]" || JSON.stringify(sc.extendedSeeds) !== "[1]")
      fail("seed", "seed по набору пилота", state.seed, "политика seed: 1/2/3 в core, 1 в extended, без ручного seed");
    if (state.format !== "text" || state.image || state.logitBias) fail("scenario.shape", "текстовый запрос", "JSON, инструменты или изображение", "форма ввода: замер сделан на текстовых запросах");
    const range = sc.promptTokens;
    if (!range || typeof range.min !== "number" || state.promptTokens < range.min || state.promptTokens > range.max)
      fail("scenario.promptTokens", range ? `${range.min}–${range.max} ток.` : "неизвестно", state.promptTokens, `промпт ${state.promptTokens} ток. вне диапазона замера`);
    if (sc.maxTokens !== state.maxTokens) fail("scenario.maxTokens", sc.maxTokens, state.maxTokens, `max_tokens: замер ${sc.maxTokens}, профиль ${state.maxTokens}`);
    if (sc.parallel !== state.clients) fail("scenario.parallel", sc.parallel, state.clients, "параллелизм: замер по одному запросу");
    if ((sc.cache === "cold" ? 0 : null) !== state.prefixTokens) fail("scenario.cache", sc.cache === "cold" ? 0 : "тёплый префикс", state.prefixTokens, "замер холодный: переиспользованный префикс 0");
    if (!pilot || sc.shape !== "single-and-multi-turn-text" || !target.pilotSha256 || agg.suite?.sha256 !== target.pilotSha256)
      fail("scenario.suite", "пилот качества", sc.shape, "нужен сценарий «Пилот качества» с тем же набором коротких текстовых задач и историй");
    return misses;
  }

  function selfTest() {
    const tests = [];
    const t = (name, ok, detail) => tests.push({ name, pass: !!ok, detail: detail == null ? "" : String(detail) });
    const stub = { unanswerable: false, stratum: null, pair: null, group: null };
    const index = { a: Object.assign({}, stub, { criteria: ["accuracy"], group: "a" }), b: Object.assign({}, stub, { criteria: ["accuracy"], group: "b" }) };
    const row = (arm, caseId, passed, seed) => ({ arm, caseId, variant: null, seed: seed || 1, outcome: "valid", passed, cited: 0, unsupported: 0,
      abstain: null, confidence: null, answerHash: "h" + caseId + passed, tokensHash: null });
    const a = [row("A", "a", false), row("A", "b", false)], b = [row("B", "a", true), row("B", "b", false)];
    const d = pairedMeans(a, b, index, "accuracy");
    t("paired: B − A in points, by hand", near(d.value, 50, 1e-9) && near(d.a, 0, 1e-9) && near(d.b, 50, 1e-9) && d.unit === "pp", d.value);
    t("few clusters give no interval", d.verdict === "too_few_cases" && d.ci_low === null, d.verdict);
    const run = { schemaVersion: SCHEMA_VERSION, kind: "measurement", verification: "verified", runId: "r", createdAt: "x", engine: { version: "0.7.3", source: "t" },
      pack: { sha256: "a".repeat(64) }, template: { name: "t", source: "t" }, stand: { cpu: "x" }, suite: { id: "s" }, scenario: { parallel: 1 }, cases: index, rows: a.concat(b),
      essential: ["temperature"], arms: [{ id: "A", role: "baseline", effective: { temperature: { value: 0.6, source: "props", verified: true } } },
        { id: "B", role: "candidate", effective: { temperature: { value: 0.6, source: "props", verified: true } } }] };
    run.metrics = scoreRun(run);
    t("a valid document has no errors", validateRun(run).length === 0, validateRun(run).join("; "));
    t("the stored numbers are what the rows give", storedMetricsAgree(run));
    const broken = JSON.parse(JSON.stringify(run)); broken.metrics.delta.accuracy.value = 5;
    t("a delta that is not B − A is refused", validateRun(broken).some(x => x.includes("B − A")) && !storedMetricsAgree(broken));
    const nan = JSON.parse(JSON.stringify(run)); nan.metrics.A.accuracy.value = NaN;
    t("NaN is refused", validateRun(nan).some(x => x.includes("finite")));
    const demo = JSON.parse(JSON.stringify(run)); demo.kind = "demo"; demo.verification = "unverified"; demo.engine = {}; demo.pack = {}; demo.template = {};
    t("a demo is checked, and is no measurement", validateRun(demo).length === 0 && validateAggregate(aggregate(demo)).length === 0);
    const agg = aggregate(run);
    const state = { reasoningBudget: 0, answerRoom: null, frequency: 0, grammar: true, seed: null, maxContext: 262144, maxRunning: 1, fitMaxTokens: true, vision: "dynamic", temperature: 0.6, topP: 0.8, topK: 20, minP: 0, presence: 0, repetition: 1,
      promptCache: 6, checkpointPool: 2048, reasoning: "xhigh", lossy: false, relaxed: false, format: "text", image: false, logitBias: false, promptTokens: 300,
      maxTokens: 4096, clients: 1, prefixTokens: 0 };
    const target = { engine: "0.7.3", packSha256: "a".repeat(64), fixedConfigSha256: "e".repeat(64), templateSha256: "c".repeat(64), pilotSha256: "d".repeat(64) }, base = { unmodelled: {} };
    // The same state as a measured arm would report it, with the pilot's token range.
    const nameOf = { maxContext: "max-context", maxRunning: "max-running", fitMaxTokens: "fit-max-tokens", topP: "top-p", topK: "top-k",
      minP: "min-p", presence: "presence-penalty", repetition: "repetition-penalty", promptCache: "prompt-cache", checkpointPool: "checkpoint-pool-mib" };
    const notEffective = ["reasoning", "lossy", "relaxed", "format", "image", "logitBias", "promptTokens", "maxTokens", "clients", "prefixTokens"];
    const effOf = s => {
      const eff = {};
      for (const k of Object.keys(s)) if (!notEffective.includes(k)) eff[nameOf[k] || k] = { value: s[k], source: "props", verified: true };
      eff["prompt-cache-root"] = { value: 2048, source: "console", verified: true };
      eff["reasoning-effort"] = { value: s.reasoning, source: "wrapper", verified: true };
      eff["route-tail-skip"] = { value: false, source: "console", verified: true };
      eff["relaxed-drafting"] = { value: false, source: "console", verified: true };
      return eff;
    };
    const full = Object.assign(JSON.parse(JSON.stringify(agg)), {
      template: { sha256: target.templateSha256 }, suite: { sha256: target.pilotSha256 },
      scenario: { parallel: 1, cache: "cold", maxTokens: 4096, promptTokens: { min: 80, max: 520 }, shape: "single-and-multi-turn-text", sampled: true, seeds: [1,2,3], extendedSeeds: [1] },
      arms: agg.arms.map(x => Object.assign(x, { effective: effOf(state), fixedConfigSha256: target.fixedConfigSha256 })) });
    const misses = matchArm(state, full, full.arms[1], target, base, true);
    t("a matching configuration matches on every field", misses.length === 0, JSON.stringify(misses));
    t("one changed field is the first mismatch", matchArm(Object.assign({}, state, { temperature: 1.0 }), full, full.arms[1], target, base)[0].key === "temperature");
    t("a scenario outside the measured token range does not match", matchArm(Object.assign({}, state, { promptTokens: 2048 }), full, full.arms[1], target, base)[0].key === "scenario.promptTokens");
    t("another pack or engine does not match", matchArm(state, full, full.arms[1], { engine: "0.7.0", packSha256: "a".repeat(64) }, base)[0].key === "engine");
    const unverified = JSON.parse(JSON.stringify(full)); unverified.arms[1].effective.kv = { value: "int8", source: "config", verified: false };
    const modelled = Object.assign({}, base, { unmodelled: { kv: "int8" } });
    t("an unverified essential field blocks the match", matchArm(state, unverified, unverified.arms[1], target, modelled)[0].key === "kv");
    const demoAgg = aggregate(demo);
    t("a demo never becomes a measurement", matchArm(state, demoAgg, demoAgg.arms[1], target, base)[0].key === "run");
    return { pass: tests.every(x => x.pass), tests };
  }

  global.QwenCalcQuality = { CRITERIA, OUTCOMES, METRICS, validateRun, storedMetricsAgree, scoreRun, criterionMetric, aggregate, validateAggregate,
    parseDocument, matchArm, selfTest };
})(typeof window !== "undefined" ? window : globalThis);
/* ===== QUALITY_END ===== */
