
  // ---------------------------------------------------------------- part 2: what the page shows
  const tabs = ["quality", "resources", "deps"];
  let activeRunId = null;
  const runs = () => MEASUREMENTS.runs.filter(r => r && !r.errors);
  const activeRun = () => runs().find(r => r.runId === activeRunId) || null;
  const armOf = (agg, role) => agg && agg.arms.find(a => a.role === role);
  const pctv = v => nf1.format(v * 100) + " %";
  const unitName = { proportion: "доля", pp: "п.п.", brier_points: "пункты Brier" };
  const displayUnit = (criterion, unit) => criterion === "calibration" ? "brier_points" : criterion === "robustness" ? "pp" : unit;
  const dirName = { higher: "больше — лучше", lower: "меньше — лучше" };
  const fmtDelta = d => (d.value >= 0 ? "+" : "") + nf2.format(d.value) + " " + (d.unit === "pp" ? "п.п." : "п. Brier");
  const LEVEL_SHORT = { documented: "описано", author_measured: "измерено авторами", stand_measured: "измерено на стенде",
    hypothesis: "гипотеза", no_data: "нет данных", not_applicable: "не применимо" };

  function whichArm(s, agg) {
    const cand = armOf(agg, "candidate"), base = armOf(agg, "baseline");
    const missC = Q.matchArm(s, agg, cand, TARGET, BASE, isPilot), missA = Q.matchArm(s, agg, base, TARGET, BASE, isPilot);
    const arm = missC.length === 0 ? cand : missA.length === 0 ? base : null;
    return { arm, misses: arm ? [] : (missC.length && missC[0].key === "run" ? missC : missA.length && missA[0].key === "run" ? missA : missC), role: arm === cand ? "candidate" : "baseline" };
  }
  const missText = m => `${esc(m.text)}${m.expected !== undefined && m.key !== "run" ? ` <span class="faint">(профиль: ${esc(String(m.expected))}; замер: ${esc(String(m.actual))})</span>` : ""}`;

  function measureCell(criterion, agg, cur, ref, curState, refState) {
    const none = "Нет сопоставимого замера";
    if (!agg) return { state: "none", html: `<b>${none}</b><small>Замер не выбран.</small>` };
    if (!cur.arm) {
      const first = cur.misses[0], rest = cur.misses.slice(1);
      return { state: "unmatched", html: `<b>${none}</b><small>Первое несовпадение: ${missText(first)}</small>` +
        (rest.length ? `<details class="q-more"><summary>ещё ${rest.length}</summary><ul>${rest.map(m => `<li>${missText(m)}</li>`).join("")}</ul></details>` : "") };
    }
    const m = agg.metrics[cur.arm.id][criterion];
    const scale = displayUnit(criterion, m.unit);
    let html = `<span class="q-arm">плечо ${esc(cur.arm.id)} · ${cur.role === "candidate" ? "кандидат" : "база"} · текущая конфигурация</span>`;
    if (m.value == null) html += `<div><b>Нет данных в этом замере</b> <small>(знаменатель 0: ${esc(criterion === "hallucination" ? "валидные ответы не цитировали идентификаторов" : criterion === "consistency" ? "нет групп с двумя ответами" : "нет ответов с названной уверенностью")})</small></div>`;
    else html += `<div class="q-val">${esc(scale === "proportion" ? pctv(m.value) : nf2.format(m.value * 100))} <small>${esc(unitName[scale])} · ${esc(dirName[m.direction])}</small></div>`;
    const o = m.outcomes || {};
    html += `<small>${esc(fmtNum(m.numerator))} / ${esc(fmtNum(m.denominator))} в знаменателе · попыток ${esc(fmtNum(m.attempted))} · валидных ${esc(fmtNum(m.valid))} · отказов ${esc(fmtNum(m.refusals))} · заданий ${esc(fmtNum(m.cases))}</small>`;
    const extra = Object.entries(m.strata || {}).map(([k, v]) => `${esc(k)}: ${typeof v === "number" && m.unit === "proportion" && v <= 1 && (k.includes("pass") || k.includes("rate") || k === "coverage" || ["early", "middle", "late", "familiar", "novel"].includes(k)) ? esc(pctv(v)) : esc(String(v))}`).join("; ");
    if (extra) html += `<small class="faint">${extra}</small>`;
    if (m.pass_valid != null) html += `<small class="faint">по валидным ответам: ${esc(pctv(m.pass_valid))} — только рядом с покрытием и числом отказов</small>`;
    if (agg.metrics.delta && ref.arm && ref.arm.id !== cur.arm.id) {
      const d = agg.metrics.delta[criterion];
      const base = armOf(agg, "baseline"), cand = armOf(agg, "candidate");
      html += `<div class="q-delta">${d.value == null ? "Парных кластеров нет: дельта не показывается." :
        `Δ B−A = <b>${esc(fmtDelta(d))}</b> <small>(${esc(unitName[d.unit])}; ${esc(dirName[d.direction])})</small><br>` +
        `<small>A — ${esc(base.label)} (${cur.role === "baseline" ? "текущая" : "эталон"}), B — ${esc(cand.label)} (${cur.role === "candidate" ? "текущая" : "эталон"}) · кластеров ${esc(fmtNum(d.cases))}</small><br>` +
        `<small class="${d.verdict === "effect_not_resolved" || d.verdict === "too_few_cases" ? "q-hold" : d.verdict === "interval_excludes_zero" ? "q-resolved" : ""}">${esc(d.verdict === "effect_not_resolved" ? "Интервал содержит нуль: эффект не выделен" : d.verdict === "interval_excludes_zero" ? "95% интервал не содержит нуль" : d.verdict === "too_few_cases" ? "Меньше 10 кластеров: только счётчики, без интервала" : "Нет пар")}` +
        `${d.ci_low != null ? ` · 95% интервал ${esc(fmtDelta({ value: d.ci_low, unit: d.unit }))} … ${esc(fmtDelta({ value: d.ci_high, unit: d.unit }))}` : ""}</small>`}</div>`;
    } else if (agg.metrics.delta && !ref.arm) {
      html += `<small class="faint">Закреплённый эталон не совпадает ни с одним плечом: показано только значение текущей конфигурации.</small>`;
    }
    return { state: "matched", html };
  }

  function renderQuality(d) {
    const agg = activeRun();
    const cur = agg ? whichArm(d.state, agg) : { arm: null, misses: [] };
    const refState = referenceData(d.state).state;
    const ref = agg ? whichArm(refState, agg) : { arm: null, misses: [] };
    const criteria = CATALOG.criteria || [];
    $("#q-rows").innerHTML = criteria.map(c => {
      const cell = measureCell(c.id, agg, cur, ref, d.state, refState);
      const params = (c.parameters || []).filter(k => PARAM[k]);
      const evid = (c.evidence || []).map(e => `<li><span class="chip q-lvl q-${esc(e.level)}">${esc(LEVEL_SHORT[e.level] || e.level)}</span> ${esc(e.note)} <span class="faint">[${esc(e.source)}]</span></li>`).join("");
      return `<tr data-criterion="${esc(c.id)}" data-state="${cell.state}">
        <th scope="row"><b>${esc(c.name)}</b><small>${esc(c.nameEn)} · ${esc(c.id)}</small></th>
        <td><span>${esc(c.definition)}</span><small class="q-check">Проверка: ${esc(c.test)}</small><small class="faint">Ограничения: ${esc(c.limitations)}</small></td>
        <td><code>${esc(c.metric.id)}</code><small>${esc(unitName[displayUnit(c.id, c.metric.unit)])} · ${esc(dirName[c.metric.direction])}</small><small class="faint">${esc(c.metric.denominator)}</small></td>
        <td>${params.length ? params.map(k => `<code class="q-par" title="${esc(PARAM[k].scope)}: ${esc(changedName[PARAM[k].changes])}${PARAM[k].status ? " · " + esc(statusName[PARAM[k].status]) : ""}">${esc(k)}</code>`).join(" ") : "<small>—</small>"}
          <details class="q-more"><summary>доказательства</summary><ul class="q-ev">${evid || "<li>Нет данных</li>"}</ul></details></td>
        <td class="q-measure" role="status">${cell.html}</td></tr>`;
    }).join("");
    bindTips($("#q-rows"));
    const matched = $$("#q-rows tr[data-state=matched]").length;
    const numeric = $$("#q-rows .q-val").length;
    $("#v-q").textContent = agg ? `${numeric}/10` : "—";
    $("#s-q").textContent = !agg ? "Замер не выбран." : matched ? `с числом: ${numeric}; без знаменателя: ${matched - numeric}` : "Конфигурация не совпадает с плечом замера.";
    $("#aria-summary").textContent = `Критериев с сопоставимым замером: ${matched} из 10.`;
    const status = $("#ab-status");
    if (!agg) { status.innerHTML = "Замер не выбран: раздел показывает определения, механизм и источники, без чисел."; return; }
    const f = (agg.factors || []).map(x => `${esc(x.key)}: ${esc(String(x.a))} → ${esc(String(x.b))}`).join("; ");
    status.innerHTML = `<b>${esc(agg.stage)} · ${esc(agg.runId)}</b>${agg.origin === "pasted" ? ' · <span class="chip hot">импортирован из буфера</span>' : ""} · движок ${esc(agg.engine.version)} · пак ${esc(agg.pack.sha256.slice(0, 12))} · сценарий: ${esc(fmtNum(agg.scenario.promptTokens && agg.scenario.promptTokens.min))}–${esc(fmtNum(agg.scenario.promptTokens && agg.scenario.promptTokens.max))} ток., max_tokens ${esc(fmtNum(agg.scenario.maxTokens))}, ${esc(agg.scenario.cache)}, параллелизм ${esc(fmtNum(agg.scenario.parallel))} · фактор: ${f || "плечи не различаются"} · строк ${esc(fmtNum(agg.coverage && agg.coverage.done))}/${esc(fmtNum(agg.coverage && agg.coverage.planned))}` +
      (agg.coverage && agg.coverage.notRun && agg.coverage.notRun.length ? ` · не выполнено: ${esc(agg.coverage.notRun.map(x => x.block + " (" + x.reason + ")").join(", "))}` : "");
  }
  const changedName = { input: "меняет доступный вход", distribution: "меняет распределение выходов", path: "меняет вычислительный путь", resources: "меняет только ресурсы" };
  const statusName = { overridden: "переопределено клиентом или обёрткой", ignored: "не действует в этом профиле", unsupported: "не поддерживается" };

  function renderResources(d) {
    const agg = activeRun(), cur = agg ? whichArm(d.state, agg) : { arm: null };
    $("#v-speed").textContent = d.budget.error ? "—" : print(d.speed.value);
    $("#v-ttft").textContent = d.budget.error ? "—" : print(d.timing.ttft, nf2);
    $("#v-ttfa").textContent = d.budget.error || d.timing.ttfa == null ? "—" : print(d.timing.ttfa, nf2);
    $("#v-done").textContent = d.budget.error ? "—" : print(d.timing.done, nf2);
    $("#v-room").textContent = d.budget.error ? "—" : intf.format(d.budget.room);
    $("#s-speed").textContent = d.unmodeledOutput ? "Базовая модель: эффект флага на decode не оценён." : "Суммарный throughput не оценён.";
    $("#s-ttft").textContent = `${intf.format(d.state.promptTokens)} ток. промпта · ${intf.format(d.timing.fresh)} новых`;
    $("#s-ttfa").textContent = `thinking ${intf.format(d.budget.thinking || 0)} ток. · до видимой части`;
    $("#s-done").textContent = `${intf.format(d.budget.answer || 0)} видимых ток.`;
    $("#s-room").textContent = d.budget.clamped ? "fit-max-tokens уменьшил потолок" : "промпт не обрезан";
    const hit = cur.arm && agg.resources && agg.resources[cur.arm.id];
    $("#stand-note").innerHTML = !agg ? "" : !cur.arm ? "Замер на стенде не показывается: текущая конфигурация не совпадает ни с одним плечом." :
      !hit || !hit.n ? "В активном замере нет строк ресурсов для этого плеча." :
      `<b>Замер на стенде (Basalt ${esc(agg.engine.version)}, плечо ${esc(cur.arm.id)}):</b> decode медиана <b>${esc(print(hit.decodeTps, nf1))} tok/s</b> · TTFT ${esc(print(hit.ttftMs == null ? null : hit.ttftMs / 1000, nf2))} с · TTFA ${esc(print(hit.ttfaMs == null ? null : hit.ttfaMs / 1000, nf2))} с · выход ${esc(print(hit.completionTokens, nf0))} ток. · промпт ${esc(print(hit.promptTokens, nf0))} ток. · n=${esc(fmtNum(hit.n))}.${hit.loadedVramMiB?.length ? " VRAM после загрузки по GPU: " + hit.loadedVramMiB.map(v => esc(fmtNum(v)) + " МиБ").join(" / ") + "." : " VRAM после загрузки не зафиксирована."} Числа слева и таблица ниже — оценка по исторической модели 0.7.0, не этот замер.`;
    $("#memory-resources").textContent = `Оценка ёмкости общего пула KV: ${intf.format(Math.round(d.capacity.ceiling))} ток. (историческая модель 0.7.0). Это не расход VRAM в МиБ; фактическое размещение зависит от пака, драйвера и свободной памяти.`;
    renderTiming(d, $("#timing-resources"));
    renderContext(d);
  }

  function renderTiming(d, host) {
    const t = d.timing, b = d.budget;
    if (b.error) {
      const w = d.warnings.find(w => w.id === b.error);
      host.innerHTML = `<p class="note">Запрос не принят: ${esc(w.text)}</p>`;
      return;
    }
    const rows = [
      ["Окно запроса", `${intf.format(d.state.promptTokens)} промпт + 8 служебных; остаток ${intf.format(b.room)} ток.`],
      ["Потолок генерации", `${intf.format(b.cap)} ток.${b.clamped ? " · уменьшен fit-max-tokens (запрошено " + intf.format(d.state.maxTokens) + ")" : ""}`],
      ["Очередь", `${print(t.queue)} с · ${t.waves - 1} волн перед последним клиентом`],
      ["Prefill", `${print(t.prefill,nf2)} с · ${intf.format(t.fresh)} новых / ${intf.format(t.reused)} из кэша`],
      ["TTFT · первый токен", `${print(t.ttft,nf2)} с`],
      ["Thinking", `${intf.format(b.thinking)} из ${intf.format(b.expectedThinking)} ожидаемых ток. · лимит ${intf.format(b.thinkingCap)} · резерв ответа ${intf.format(b.reserve)} · ${print(t.thinkingTime,nf2)} с`],
      ["TTFA · видимая часть", t.ttfa == null ? "— · нет места для видимого выхода" : `${print(t.ttfa,nf2)} с`],
      ["Видимый выход", `${intf.format(b.answer)} из ${intf.format(d.state.answerTokens)} ожидаемых ток. · ${print(t.answerTime,nf2)} с`],
      ["Завершение", `${print(t.done,nf2)} с от прибытия`]
    ];
    host.innerHTML = `<table class="viz-table"><tbody>${rows.map(([k,v]) => `<tr><th scope="row">${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")}</tbody></table><p class="sub">Оценка по исторической модели (якоря Basalt 0.7.0): не учитывает батчинг, время восстановления кэша, энкодера, буферизации и доставки.</p>`;
  }

  function renderWarnings(d) {
    const host = $("#warnings-list");
    if (!d.warnings.length) { host.innerHTML = '<li class="empty">Предупреждений нет: параметры в рабочей зоне.</li>'; return; }
    const order = { bad: 0, warn: 1, info: 2, good: 3 };
    const list = d.warnings.slice().sort((a, b) => order[a.sev] - order[b.sev]);
    host.innerHTML = list.map(w => `<li class="warn ${w.sev}"><span class="ic" aria-hidden="true">${w.sev === "bad" ? "!" : w.sev === "warn" ? "!" : w.sev === "good" ? "✓" : "i"}</span>
      <span class="txt">${esc(w.text)}</span>
      ${w.control ? `<button class="jump" type="button" data-go="${esc(w.control)}">к параметру</button>` : '<span class="sev">' + (w.sev === "bad" ? "критично" : w.sev === "warn" ? "внимание" : w.sev === "good" ? "ок" : "заметка") + "</span>"}</li>`).join("");
    $$(".jump", host).forEach(b => b.addEventListener("click", () => {
      const el = $("#ctl-" + b.getAttribute("data-go"));
      if (!el) return;
      el.scrollIntoView({ block: "center", behavior: "smooth" });
      const r = $("input,select", el); if (r) r.focus();
    }));
  }

  function clampN(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function renderContext(d) {
    const s = d.state, maxC = s.maxContext, W = 620, H = 300, L = 52, R = 16, T = 18, B = 38;
    const pw = W - L - R, ph = H - T - B;
    const pts = []; const refPts = []; const bandTop = []; const bandBot = [];
    const refState = withScenario(reference, s);
    for (let i = 0; i <= 40; i++) {
      const x = maxC * i / 40;
      const v = speedAt(s, x), rv = speedAt(refState, x);
      pts.push([x, v]); refPts.push([x, rv]); bandTop.push([x, v * 1.08]); bandBot.push([x, v * 0.92]);
    }
    const yMax = Math.max(100, Math.ceil(Math.max(...pts.map(p => p[1]), ...refPts.map(p => p[1])) / 20) * 20);
    const px = x => L + (x / maxC) * pw, py = y => T + ph - (y / yMax) * ph;
    const path = pts.map((p, i) => (i ? "L" : "M") + px(p[0]).toFixed(1) + " " + py(p[1]).toFixed(1)).join(" ");
    const refPath = refPts.map((p, i) => (i ? "L" : "M") + px(p[0]).toFixed(1) + " " + py(p[1]).toFixed(1)).join(" ");
    const band = bandTop.map((p, i) => (i ? "L" : "M") + px(p[0]).toFixed(1) + " " + py(p[1]).toFixed(1)).join(" ") + " " + bandBot.slice().reverse().map(p => "L" + px(p[0]).toFixed(1) + " " + py(p[1]).toFixed(1)).join(" ") + " Z";
    const grid = [0, 20, 40, 60, 80, 100].filter(v => v <= yMax).map(v => `<line x1="${L}" x2="${W - R}" y1="${py(v).toFixed(1)}" y2="${py(v).toFixed(1)}" stroke="var(--grid)"/><text x="${L - 7}" y="${(py(v) + 3.5).toFixed(1)}" text-anchor="end" fill="var(--fg-3)" font-size="10" font-family="ui-monospace,Consolas">${v}</text>`).join("");
    const xAxis = [0, 65536, 131072, 196608, 262144].filter(v => v <= maxC).map(v => `<text x="${px(v).toFixed(1)}" y="${H - 14}" text-anchor="middle" fill="var(--fg-3)" font-size="10" font-family="ui-monospace,Consolas">${v === 0 ? "0" : Math.round(v / 1024) + "k"}</text>`).join("");
    const anchors = (maxC >= 198093 ? `<circle cx="${px(198093).toFixed(1)}" cy="${py(MODEL.anchors.long).toFixed(1)}" r="4.5" fill="var(--surface)" stroke="var(--fg)" stroke-width="1.5" data-tip="<b>исторический замер 0.7.0</b><br>198 093 токена: <b>63.7 tok/s</b><br>prefill 2 194.9 t/s"/>` : "") +
      `<circle cx="${px(0).toFixed(1)}" cy="${py(MODEL.anchors.short).toFixed(1)}" r="4.5" fill="var(--surface)" stroke="var(--fg)" stroke-width="1.5" data-tip="<b>исторический замер 0.7.0</b><br>короткий coding-промпт: <b>83.22 tok/s</b>"/>`;
    const curX = px(Math.min(maxC, s.promptTokens));
    const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="ctx-t ctx-d"><title id="ctx-t">Decode от длины контекста</title><desc id="ctx-d">Линия исторической модели и полоса ±8 процентов; точки — исторические якоря Basalt 0.7.0.</desc>${grid}${xAxis}
      <path d="${band}" fill="var(--series-1)" fill-opacity=".10"/>
      <path d="${refPath}" fill="none" stroke="var(--ref)" stroke-width="1.5" stroke-dasharray="4 3"/>
      <path d="${path}" fill="none" stroke="var(--series-1)" stroke-width="2"/>
      <line x1="${curX.toFixed(1)}" x2="${curX.toFixed(1)}" y1="${T}" y2="${T + ph}" stroke="var(--accent)" stroke-width="1" stroke-dasharray="3 3"/>
      <text x="${Math.min(W - R - 4, curX + 5).toFixed(1)}" y="${T + 12}" fill="var(--accent)" font-size="10" font-family="ui-monospace,Consolas">L=${intf.format(s.promptTokens)}</text>
      ${anchors}<rect x="${L}" y="${T}" width="${pw}" height="${ph}" fill="transparent" id="ctx-hit"/></svg>`;
    const rows = [0, 32768, 65536, 131072, 196608, 262144].filter(v => v <= maxC).map(v => `<tr><th>${intf.format(v)}</th><td>${nf1.format(speedAt(s, v))}</td><td>${nf1.format(speedAt(refState, v))}</td></tr>`).join("");
    $("#chart-context").innerHTML = svg + `<div class="legend"><span><span class="sw" style="background:var(--series-1)"></span>текущая</span><span><span class="sw" style="background:var(--ref)"></span>закреплённый эталон</span><span><span class="sw dot" style="background:var(--fg)"></span>история 0.7.0</span></div>
      <div class="table-wrap"><table class="viz-table"><thead><tr><th>L, ток.</th><th>текущая</th><th>эталон</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    bindTips($("#chart-context"));
    const hit = $("#ctx-hit");
    if (hit) {
      hit.addEventListener("pointermove", ev => {
        const r = hit.getBoundingClientRect();
        const x = clampN((ev.clientX - r.left) / r.width, 0, 1) * maxC;
        showTip("<b>" + intf.format(Math.round(x)) + " ток.</b><br>модель: <b>" + nf1.format(speedAt(s, x)) + " tok/s</b><br>эталон: " + nf1.format(speedAt(refState, x)) + " tok/s", ev);
      });
      hit.addEventListener("pointerleave", hideTip);
    }
  }

  function renderProfiles(d) {
    const agg = activeRun(), ref = referenceData(d.state);
    $("#presets-table tbody").innerHTML = Object.entries(MODEL.presets).map(([id, p]) => {
      const pd = derive(applyProfile(id, d.state));
      const x = pd.speed.value, y = ref.speed.value;
      const error = pd.warnings.find(w => w.id === pd.budget.error);
      let match = "—";
      if (agg) {
        const w = whichArm(pd.state, agg);
        match = w.arm ? `<span class="q-resolved">плечо ${esc(w.arm.id)}</span>` : `<span class="faint">не совпадает: ${esc(w.misses[0] ? w.misses[0].text : "")}</span>`;
      }
      return `<tr data-profile="${esc(id)}"><th scope="row">${esc(p.label)}${error ? `<small> · отказ</small>` : ""}</th><td>${valRes(pd, "speed")}</td><td>${x == null || y == null || !y ? "—" : (x / y - 1 >= 0 ? "+" : "") + nf1.format((x / y - 1) * 100) + "%"}</td><td>${pd.budget.error ? "—" : print(pd.timing.ttft, nf2) + " с"}</td><td>${pd.timing.ttfa == null ? "—" : print(pd.timing.ttfa, nf2) + " с"}</td><td>${pd.budget.error ? "—" : print(pd.timing.done, nf2) + " с"}</td><td>${match}</td></tr>`;
    }).join("");
  }
  const valRes = (pd, key) => pd.budget.error ? "—" : print(pd.speed.value) + " tok/s";
