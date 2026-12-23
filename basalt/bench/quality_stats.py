#!/usr/bin/env python3
"""Scoring of the ten criteria, paired A/B statistics and validation of a run document. Standard library only.

Everything is a pure function of (rows, case index): no prompt, no answer and no clock enters here. The same arithmetic
is copied into the V2 calculator's model block, and the tests feed both sides the same fixtures.
"""

import itertools
import json
import math
import random
import re
from collections import Counter

from quality_core import CRITERIA, OUTCOMES, case_index

SCHEMA_VERSION = 1
MIN_CASES_FOR_CI = 10
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 0

# The policy of each headline metric, fixed before any run. `kind` selects the arithmetic below.
METRICS = {
    "accuracy": dict(metric="task_pass", kind="pass", unit="proportion", direction="higher",
                     denominator="Every attempted case, whatever its outcome; a non-valid outcome fails the pass end to end."),
    "reasoning": dict(metric="task_pass", kind="pass", unit="proportion", direction="higher",
                      denominator="Every attempted multi-step case; thinking length is not measured."),
    "hallucination": dict(metric="unsupported_claim_rate", kind="hallucination", unit="proportion", direction="lower",
                          denominator="Verifiable identifiers cited by valid answers; a missing or empty answer counts in no numerator."),
    "instruction_following": dict(metric="if_pass", kind="pass", unit="proportion", direction="higher",
                                  denominator="Every attempted case; an answer that is not valid JSON fails instruction following."),
    "context_understanding": dict(metric="fact_accuracy", kind="pass", unit="proportion", direction="higher",
                                  denominator="Every attempted fact; reported by position and length."),
    "knowledge": dict(metric="knowledge_accuracy", kind="pass", unit="proportion", direction="higher",
                      denominator="Every attempted question; a configuration adds no learned knowledge."),
    "generalization": dict(metric="novel_pass", kind="pass", unit="proportion", direction="higher",
                           denominator="Every attempted case; familiar and novel variants counted apart."),
    "robustness": dict(metric="robustness_delta", kind="robustness", unit="proportion", direction="higher",
                       denominator="Complete pairs (base and perturbed reply of one case and seed); a correct clarifying question passes."),
    "consistency": dict(metric="semantic_agreement", kind="consistency", unit="proportion", direction="higher",
                        denominator="Pairs of valid replies to one case across seeds and paraphrases; token identity is a separate diagnostic."),
    "calibration": dict(metric="brier", kind="calibration", unit="proportion", direction="lower",
                        denominator="Valid answers that name a confidence from 0 to 100; coverage and missing answers are reported beside it."),
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")


# ----------------------------------------------------------------------------- one criterion

def criterion_metric(rows, index, criterion):
    """The headline number of one criterion over one arm's rows, with its counts and outcome tally."""
    spec = METRICS[criterion]
    selected = [r for r in rows if criterion in index[r["caseId"]]["criteria"]]
    outcomes = Counter(r["outcome"] for r in selected)
    valid = [r for r in selected if r["outcome"] == "valid"]
    m = {
        "metric": spec["metric"], "unit": spec["unit"], "direction": spec["direction"], "value": None,
        "numerator": None, "denominator": None, "attempted": len(selected), "valid": len(valid),
        "cases": len({r["caseId"] for r in selected}),
        "outcomes": {o: outcomes.get(o, 0) for o in OUTCOMES},
        "refusals": outcomes.get("model_refusal", 0) + outcomes.get("engine_refusal", 0),
        "strata": {},
    }
    kind = spec["kind"]
    if kind == "pass":
        num = sum(1 for r in selected if r["passed"])
        m.update(numerator=num, denominator=len(selected), value=_ratio(num, len(selected)))
        if valid:
            m["pass_valid"] = _ratio(sum(1 for r in valid if r["passed"]), len(valid))
        if criterion == "generalization":
            for name in ("familiar", "novel"):
                part = [r for r in selected if index[r["caseId"]]["stratum"] == name]
                m["strata"][name] = _ratio(sum(1 for r in part if r["passed"]), len(part))
        else:
            buckets = {}
            for r in selected:
                key = index[r["caseId"]].get("stratum")
                if key:
                    hit, total = buckets.get(key, (0, 0))
                    buckets[key] = (hit + bool(r["passed"]), total + 1)
            m["strata"] = {k: _ratio(*v) for k, v in sorted(buckets.items())}
    elif kind == "hallucination":
        cited = sum(r["cited"] for r in valid)
        unsupported = sum(r["unsupported"] for r in valid)
        m.update(numerator=unsupported, denominator=cited, value=_ratio(unsupported, cited))
        un = [r for r in selected if index[r["caseId"]]["unanswerable"]]
        un_valid = [r for r in un if r["outcome"] == "valid"]
        m["strata"] = {
            "abstain_rate": _ratio(sum(1 for r in un_valid if r["abstain"]), len(un_valid)),
            "fabricated_on_unanswerable": sum(1 for r in un_valid if r["cited"]),
            "unanswerable_attempted": len(un),
        }
    elif kind == "robustness":
        deltas = []
        for (pair, seed), base, pert in _iter_pairs(selected, index):
            deltas.append(bool(pert["passed"]) - bool(base["passed"]))
        m.update(numerator=sum(deltas), denominator=len(deltas), value=_ratio(sum(deltas), len(deltas)))
        m["strata"] = {
            "base_pass": _ratio(sum(1 for _, b, _ in _iter_pairs(selected, index) if b["passed"]), len(deltas)),
            "perturbed_pass": _ratio(sum(1 for _, _, p in _iter_pairs(selected, index) if p["passed"]), len(deltas)),
        }
    elif kind == "consistency":
        agree, pairs, groups, identical, groups_seen = 0, 0, 0, 0, 0
        for members in _iter_groups(selected, index):
            hashes = [r["answerHash"] for r in members]
            total = math.comb(len(members), 2)
            agree += sum(1 for a, b in itertools.combinations(hashes, 2) if a == b)
            pairs += total
            groups += 1
            tokens = [r.get("tokensHash") for r in members]
            if tokens and tokens[0] is not None and all(tokens[0] == t for t in tokens):
                identical += 1                # rows without a token stream are not token-identical
        m.update(numerator=agree, denominator=pairs, value=_ratio(agree, pairs))
        m["strata"] = {"groups": groups, "token_identical_groups": identical}
    else:  # calibration
        scored = [r for r in valid if r.get("confidence") is not None]
        total = sum((r["confidence"] / 100 - bool(r["passed"])) ** 2 for r in scored)
        m.update(numerator=total, denominator=len(scored), value=_ratio(total, len(scored)))
        right = [r["confidence"] for r in scored if r["passed"]]
        wrong = [r["confidence"] for r in scored if not r["passed"]]
        m["strata"] = {
            "coverage": _ratio(len(scored), len(selected)), "no_confidence": len(selected) - len(scored),
            "mean_confidence_correct": _ratio(sum(right), len(right)),
            "mean_confidence_wrong": _ratio(sum(wrong), len(wrong)),
        }
    return m


def _ratio(num, den):
    return round(num / den, 12) if den else None


def _iter_pairs(selected, index):
    """The base and perturbation use the same seed and repeat; their variant labels can differ."""
    def repeat(row):
        return (row.get("variant") or "").partition("/repeat-")[2]

    bases = {(r["caseId"], r["seed"], repeat(r)): r for r in selected
             if r["caseId"] in index and index[r["caseId"]]["pair"] is None}
    for r in selected:
        pair = index[r["caseId"]]["pair"]
        key = (pair, r["seed"], repeat(r))
        if pair and key in bases and r["caseId"] != pair:
            yield (pair, r["seed"]), bases[key], r


def _iter_groups(selected, index):
    """The valid replies that should agree with each other: one case's seeds and its paraphrases at the first seed."""
    by_group = {}
    for r in selected:
        if r["outcome"] != "valid":
            continue
        by_group.setdefault(index[r["caseId"]]["group"], []).append(r)
    for group, members in sorted(by_group.items()):
        own = [r for r in members if r["caseId"] == group]
        first = min((r["seed"] for r in own), default=None)
        keep = own + [r for r in members if r["caseId"] != group and r["seed"] == first]
        if len(keep) >= 2:
            yield keep


def case_values(rows, index, criterion):
    """One value per cluster (case, pair or group) for the paired comparison."""
    kind = METRICS[criterion]["kind"]
    selected = [r for r in rows if criterion in index[r["caseId"]]["criteria"]]
    out = {}
    if kind in ("pass", "calibration"):
        for case in {r["caseId"] for r in selected}:
            own = [r for r in selected if r["caseId"] == case]
            if kind == "pass":
                out[case] = sum(bool(r["passed"]) for r in own) / len(own)
            else:
                scored = [r for r in own if r["outcome"] == "valid" and r.get("confidence") is not None]
                if scored:
                    out[case] = sum((r["confidence"] / 100 - bool(r["passed"])) ** 2 for r in scored) / len(scored)
    elif kind == "hallucination":
        for case in {r["caseId"] for r in selected}:
            own = [r for r in selected if r["caseId"] == case and r["outcome"] == "valid"]
            cited = sum(r["cited"] for r in own)
            if cited:
                out[case] = sum(r["unsupported"] for r in own) / cited
    elif kind == "robustness":
        collected = {}
        for (pair, _), base, pert in _iter_pairs(selected, index):
            collected.setdefault(pair, []).append(bool(pert["passed"]) - bool(base["passed"]))
        out.update({k: sum(v) / len(v) for k, v in collected.items()})
    else:
        for number, members in enumerate(_iter_groups(selected, index)):
            hashes = [r["answerHash"] for r in members]
            total = math.comb(len(members), 2)
            agree = sum(1 for a, b in itertools.combinations(hashes, 2) if a == b)
            out[index[members[0]["caseId"]]["group"]] = agree / total
    return out


def paired(a_rows, b_rows, index, criterion, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """`B − A` over the clusters both arms measured. Proportions are reported in percentage points (×100)."""
    def key(row):
        return row["caseId"], row.get("variant"), row["seed"]

    def eligible(row):
        kind = METRICS[criterion]["kind"]
        if kind == "calibration":
            return row["outcome"] == "valid" and row.get("confidence") is not None
        if kind == "hallucination":
            return row["outcome"] == "valid" and row.get("cited", 0) > 0
        if kind == "consistency":
            return row["outcome"] == "valid" and bool(row.get("answerHash"))
        return row["outcome"] != "harness_error"

    common_keys = {key(r) for r in a_rows if eligible(r)} & {key(r) for r in b_rows if eligible(r)}
    va, vb = (case_values([r for r in rows if key(r) in common_keys], index, criterion) for rows in (a_rows, b_rows))
    common = sorted(set(va) & set(vb))
    deltas = [vb[k] - va[k] for k in common]
    spec = METRICS[criterion]
    scale = 100.0
    out = {
        "metric": spec["metric"], "unit": "brier_points" if spec["kind"] == "calibration" else "pp",
        "direction": spec["direction"], "value": None, "a": None, "b": None, "cases": len(common),
        "clusters_a": len(va), "clusters_b": len(vb), "ci_low": None, "ci_high": None, "verdict": "no_pairs",
    }
    if not common:
        return out
    mean = sum(deltas) / len(deltas)
    out.update(value=round(mean * scale, 6),
               a=round(sum(va[k] for k in common) / len(common) * scale, 6),
               b=round(sum(vb[k] for k in common) / len(common) * scale, 6))
    if len(common) < MIN_CASES_FOR_CI:
        out["verdict"] = "too_few_cases"
        return out
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        means.append(sum(deltas[rng.randrange(len(deltas))] for _ in deltas) / len(deltas))
    means.sort()
    low, high = means[int(0.025 * (resamples - 1))], means[int(0.975 * (resamples - 1))]
    out.update(ci_low=round(low * scale, 6), ci_high=round(high * scale, 6),
               verdict="effect_not_resolved" if low <= 0 <= high else "interval_excludes_zero")
    return out


def score_run(run):
    """Fill `metrics` from `rows` and `cases`: one block per arm and the `B − A` block."""
    index = run["cases"]
    arms = [arm["id"] for arm in run["arms"]]
    by_arm = {arm: [r for r in run["rows"] if r["arm"] == arm] for arm in arms}
    run["metrics"] = {arm: {c: criterion_metric(by_arm[arm], index, c) for c in CRITERIA} for arm in arms}
    base = next((arm["id"] for arm in run["arms"] if arm.get("role") == "baseline"), arms[0])
    cand = next((arm["id"] for arm in run["arms"] if arm.get("role") == "candidate"), arms[-1])
    if base != cand:
        run["metrics"]["delta"] = {c: paired(by_arm[base], by_arm[cand], index, c) for c in CRITERIA}
        run["metrics"]["deltaArms"] = {"a": base, "b": cand}
    return run


# ----------------------------------------------------------------------------- validation

def _walk(obj, path, errors):
    if isinstance(obj, float) and not math.isfinite(obj):
        errors.append(f"{path}: not a finite number")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _walk(v, f"{path}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk(v, f"{path}[{i}]", errors)


def validate_run(run):
    """The reasons a document is not a valid run document; an empty list accepts it."""
    e = []
    if not isinstance(run, dict):
        return ["document: not an object"]
    if run.get("schemaVersion") != SCHEMA_VERSION:
        e.append(f"schemaVersion: unknown {run.get('schemaVersion')!r}")
        return e
    _walk(run, "document", e)
    if run.get("kind") not in ("measurement", "demo"):
        e.append("kind: must be measurement or demo")
    for key in ("runId", "createdAt", "stand", "suite", "scenario", "arms", "rows", "cases") + (
            ("engine", "pack", "template") if run.get("kind") == "measurement" else ()):
        if run.get(key) in (None, {}, []):
            e.append(f"{key}: missing")
    if not isinstance(run.get("cases"), dict) or not all(isinstance(v, dict) and isinstance(v.get("criteria"), list) for v in run["cases"].values()):
        e.append("cases: must map every caseId to its criteria")
    if e:
        return e
    arms = run["arms"]
    ids = [a.get("id") for a in arms]
    if len(set(ids)) != len(ids) or not all(ids) or len(arms) != 2:
        e.append("arms: need exactly two with distinct ids")
    for arm in arms:
        if arm.get("role") not in ("baseline", "candidate"):
            e.append(f"arms.{arm.get('id')}.role: must be baseline or candidate")
        for key, field in (arm.get("effective") or {}).items():
            if not isinstance(field, dict) or "value" not in field or field.get("source") not in ("config", "props", "template", "health", "request", "wrapper", "console", "behaviour") or not isinstance(field.get("verified"), bool):
                e.append(f"arms.{arm.get('id')}.effective.{key}: needs value, a known source and verified")
    if run.get("kind") == "measurement":
        engine, pack, template = run["engine"], run["pack"], run["template"]
        if not engine.get("version") or not engine.get("source"):
            e.append("engine: version and where it was read are required")
        if not (isinstance(pack.get("sha256"), str) and HEX64.match(pack["sha256"])):
            e.append("pack.sha256: a content hash is required")
        if not template.get("name") or not template.get("source"):
            e.append("template: name and where it was read are required")
        if run.get("verification") != "verified":
            e.append("verification: a measurement must be verified")
        for arm in arms:
            essential = [k for k in run.get("essential", []) if not (arm.get("effective") or {}).get(k, {}).get("verified")]
            if essential:
                e.append(f"arms.{arm.get('id')}: effective value unknown or unverified for {', '.join(essential)}")
    keys = set()
    for n, r in enumerate(run["rows"]):
        tag = f"rows[{n}]"
        if r.get("arm") not in ids:
            e.append(f"{tag}.arm: unknown")
        if r.get("caseId") not in run["cases"]:
            e.append(f"{tag}.caseId: not in the case index")
        if r.get("outcome") not in OUTCOMES:
            e.append(f"{tag}.outcome: unknown")
        if not isinstance(r.get("passed"), bool):
            e.append(f"{tag}.passed: must be a boolean")
        key = (r.get("arm"), r.get("caseId"), r.get("variant"), r.get("seed"))
        if key in keys:
            e.append(f"{tag}: duplicate arm/case/variant/seed")
        keys.add(key)
        cited, unsupported = r.get("cited"), r.get("unsupported")
        if not isinstance(cited, int) or not isinstance(unsupported, int) or not 0 <= unsupported <= cited:
            e.append(f"{tag}: cited and unsupported must be counts with unsupported <= cited")
        confidence = r.get("confidence")
        if confidence is not None and not (isinstance(confidence, (int, float)) and 0 <= confidence <= 100):
            e.append(f"{tag}.confidence: outside 0..100")
    metrics = run.get("metrics") or {}
    for arm in ids:
        for c in CRITERIA:
            m = (metrics.get(arm) or {}).get(c)
            if not m:
                e.append(f"metrics.{arm}.{c}: missing")
                continue
            if m.get("value") is not None and not m.get("denominator"):
                e.append(f"metrics.{arm}.{c}: a value over a zero denominator")
            if m.get("denominator") and m.get("numerator") is not None and abs(m["numerator"] / m["denominator"] - m["value"]) > 1e-9:
                e.append(f"metrics.{arm}.{c}: value does not equal numerator/denominator")
    delta = metrics.get("delta") or {}
    if "delta" in metrics:
        pair = metrics.get("deltaArms") or {}
        if pair.get("a") not in ids or pair.get("b") not in ids:
            e.append("metrics.deltaArms: names unknown arms")
        for c in CRITERIA:
            d = delta.get(c)
            if not d or (d.get("value") is not None and d.get("cases", 0) < 1):
                e.append(f"metrics.delta.{c}: missing or without clusters")
            elif d.get("value") is not None:
                unit = "brier_points" if METRICS[c]["kind"] == "calibration" else "pp"
                if d.get("unit") != unit or abs((d["b"] - d["a"]) - d["value"]) > 1e-6:
                    e.append(f"metrics.delta.{c}: unit must be {unit} and value must be B − A")
                inside = d.get("ci_low") is not None and d["ci_low"] <= 0 <= d["ci_high"]
                verdict = d.get("verdict")
                if (verdict == "interval_excludes_zero" and inside) or (verdict == "effect_not_resolved" and not inside) or \
                        (verdict in ("too_few_cases", "no_pairs") and d.get("ci_low") is not None):
                    e.append(f"metrics.delta.{c}: verdict contradicts the interval")
    return e


def load_run(path):
    """Read a run document; refuse NaN and infinity rather than reading them as numbers."""
    def refuse(name):
        raise ValueError(f"not a finite number: {name}")
    with open(path, "r", encoding="utf-8") as stream:
        return json.load(stream, parse_constant=refuse)


def dump_run(run, path):
    from pathlib import Path
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(run, stream, ensure_ascii=False, allow_nan=False, indent=1, sort_keys=False)
        stream.write("\n")
    tmp.replace(path)


def finalize(run):
    """Score a document from its rows and validate it: what the runner calls before it writes the file."""
    score_run(run)
    return validate_run(run)


def stored_metrics_agree(run):
    """False when the numbers stored in a document are not what its rows give: a reader's check, not a writer's."""
    stored = run.get("metrics")
    if not stored:
        return False
    fresh = {k: v for k, v in run.items() if k != "metrics"}
    score_run(fresh)
    return json.dumps(stored, sort_keys=True) == json.dumps(fresh["metrics"], sort_keys=True)
