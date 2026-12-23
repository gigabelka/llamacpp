
  // ---------------------------------------------------------------- part 3: dependencies, method, events
  const DEP_LEVELS = ["documented", "author_measured", "stand_measured", "hypothesis", "no_data", "not_applicable"];
  const flagCatalog = M.dependencyCatalog();
  let depPage = 0;
  const DEP_PAGE = 20;
  function buildDeps() {
    for (const c of CATALOG.criteria) $("#dep-criterion").add(new Option(c.name, c.id));
    for (const l of DEP_LEVELS) $("#dep-level").add(new Option(LEVEL_SHORT[l] || l, l));
    const filter = () => { depPage = 0; renderDeps(derive(state)); };
    $("#dep-search").addEventListener("input", filter);
    $("#dep-criterion").addEventListener("change", filter);
    $("#dep-level").addEventListener("change", filter);
    $("#dep-prev").addEventListener("click", () => { depPage--; renderDeps(derive(state)); });
    $("#dep-next").addEventListener("click", () => { depPage++; renderDeps(derive(state)); });
  }
  function paramLevels(p) { return [...new Set((p.evidence || []).map(e => e.level))]; }
  function renderDeps() {
    const query = $("#dep-search").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const criterion = $("#dep-criterion").value, level = $("#dep-level").value;
    const params = (CATALOG.parameters || []).filter(p => {
      const text = [p.key, p.scope, p.changes, p.default && p.default.value, p.appliesTo, ...(p.criteria || []), ...(p.sources || []), ...(p.evidence || []).map(e => e.note)].join(" ").toLowerCase();
      return (!criterion || (p.criteria || []).includes(criterion)) && (!level || paramLevels(p).includes(level)) && query.every(q => text.includes(q));
    });
    depPage = Math.max(0, Math.min(depPage, Math.ceil(params.length / DEP_PAGE) - 1));
    const from = depPage * DEP_PAGE;
    $("#dep-rows").innerHTML = params.slice(from, from + DEP_PAGE).map(p => {
      const evid = (p.evidence || []).map(e => `<li><span class="chip q-lvl q-${esc(e.level)}">${esc(LEVEL_SHORT[e.level] || e.level)}</span> ${esc(e.note)} <span class="faint">[${esc(e.source)}]</span></li>`).join("");
      return `<tr><th scope="row"><code>${esc(p.key)}</code><small>${esc(p.scope)}${p.status ? " · " + esc(statusName[p.status]) : ""}</small></th>
        <td>${esc(changedName[p.changes] || p.changes)}<small>${esc(p.appliesTo)}</small>${(p.interactions || []).length ? `<small class="faint">взаимодействует: ${esc(p.interactions.join(", "))}</small>` : ""}</td>
        <td class="mono">${esc(p.default ? String(p.default.value) : "—")}<small class="faint">${esc(p.default ? p.default.version : "")}</small></td>
        <td>${(p.criteria || []).length ? p.criteria.map(c => `<code class="q-par">${esc(c)}</code>`).join(" ") : '<small>только ресурсы</small>'}</td>
        <td><ul class="q-ev">${evid || "<li>Нет данных</li>"}</ul><small class="faint">источники: ${esc((p.sources || []).join(", "))}</small></td></tr>`;
    }).join("") || '<tr><td colspan="5">Нет совпадений</td></tr>';
    // Flags of the engine's reference that the query names but the catalog does not describe as a parameter.
    const keys = new Set((CATALOG.parameters || []).map(p => p.key.split(".").pop().replace(/_/g, "-")));
    const flags = query.length ? flagCatalog.filter(e => !keys.has(e.name) && query.every(q => [e.name, e.label, e.help, e.detail, M.PHASES[e.phase]].join(" ").toLowerCase().includes(q))) : [];
    $("#dep-flags").innerHTML = flags.length ? `<h3>Флаги Basalt 0.7.3 по запросу <span class="faint">(справка из V1; без модели качества)</span></h3><table class="data-table"><thead><tr><th>Флаг</th><th>Этап</th><th>Что делает</th></tr></thead><tbody>${flags.slice(0, 12).map(e => {
      const detail = (e.help || e.detail || "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/[`*]/g, "");
      return `<tr><th scope="row"><code>${esc(e.name)}</code></th><td>${esc(M.PHASES[e.phase])}</td><td>${esc(detail)}</td></tr>`;
    }).join("")}</tbody></table>` : "";
    $("#dep-count").textContent = params.length ? `${from + 1}–${Math.min(from + DEP_PAGE, params.length)} из ${params.length}` : "0 настроек";
    $("#dep-prev").disabled = from === 0;
    $("#dep-next").disabled = from + DEP_PAGE >= params.length;
  }

  function renderMethod() {
    const anchors = [["83.22 tok/s", "короткий coding-промпт, 1 слот"], ["63.7 tok/s", "198 093 токена, 1 слот"],
      ["71.18 tok/s", "4 слота, T1.0/P0.95, короткий"], ["59.7 tok/s", "4 слота, 198 093 токена"],
      ["2 194.9 / 2 137.9 t/s", "prefill 198k: 1 / 4 слота"], ["262 144 / 580 608", "elastic ceiling: 1 / 4 слота"]];
    const src = (CATALOG.sources || []).map(s => `<tr><th scope="row">${esc(s.id)}</th><td>${esc(s.type)}<small>${esc(s.version)} · ${esc(s.date)}</small></td><td>${esc(s.claim)}<small class="faint">${esc(s.limits)}</small></td><td class="faint">${esc(s.ref)}</td></tr>`).join("");
    $("#method-body").innerHTML = `<p><b>Что здесь число, а что нет.</b> Раздел «Качество ответа» показывает десять критериев с определениями задачи. Число появляется только из подтверждённого A/B-замера (Basalt ${esc(TARGET.engine)}, пак ${esc(TARGET.packSha256.slice(0, 12))}), и только когда текущая конфигурация совпадает с плечом по всем существенным настройкам и сценарий входит в диапазон замера. Ползунок ничего не считает: изменить настройку — значит сменить совпадение, и число уйдёт с пояснением первого несовпадения. Десять критериев не складываются в общий балл; индекс «точности кода» V1 здесь не используется.</p>
      <p><b>Доли и разности.</b> Значение критерия — доля (0–1) или оценка Brier; разность двух плеч — процентные пункты (B − A), у Brier — пункты Brier. Интервал — bootstrap по заданиям в Python (2000 ресэмплов, фиксированный seed); меньше 10 кластеров — только счётчики. Интервал, содержащий нуль, читается как «эффект не выделен», а не как «равно». KLD, PPL и top-1 из документации — прокси близости к референсу, не оценки критериев.</p>
      <p><b>Ресурсы и задержка.</b> Скорость, TTFT/TTFA и бюджет — та же модель, что в V1: Historical anchors, один стенд, ${esc(MODEL.stand)}, замеры 2026-12-06. Замеры Basalt 0.7.3 на этом стенде показаны рядом и подписаны; они не переносятся на другую версию, пак или железо.</p>
      <div class="anchors">${anchors.map(a => `<div><span>${esc(a[1])}</span><b>${esc(a[0])}</b></div>`).join("")}</div>
      <p><b>Что модель не знает.</b></p><ul>${MODEL.limits.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
      <h3 style="margin-top:12px">Источники каталога</h3>
      <div class="table-wrap" id="sources-wrap"><table class="data-table" id="sources-table"><thead><tr><th>id</th><th>Тип</th><th>Тезис</th><th>Ссылка</th></tr></thead><tbody>${src}</tbody></table></div>`;
  }

  function runSelfTest() {
    const base = Object.assign({}, MODEL.defaults);
    const mine = [];
    const t = (name, ok, detail) => mine.push({ name, pass: !!ok, detail: detail == null ? "" : String(detail) });
    const d = f => derive(Object.assign({}, base, f));
    t("ровно у окна: остаток 1 токен", d({ promptTokens: base.maxContext - 9 }).budget.cap === 1, d({ promptTokens: base.maxContext - 9 }).budget.cap);
    t("на токен за окном: запрос не принят", d({ promptTokens: base.maxContext - 8 }).budget.error === "context_no_room", d({ promptTokens: base.maxContext - 8 }).budget.error);
    const fit = d({ promptTokens: 250000 });
    t("fit: запрошенный и эффективный выход расходятся", fit.budget.clamped && fit.state.maxTokens === 32768 && fit.budget.cap === 12136, fit.budget.cap);
    t("выключенный thinking не съедает бюджет ответа", d({ reasoning: "none" }).budget.answer === base.answerTokens && d({ reasoning: "none" }).budget.thinking === 0, d({ reasoning: "none" }).budget.answer);
    t("качество не выводится из настроек: у derive нет индекса в интерфейсе V2", !$("#v-acc") && !$("#v-stab") && !$("#v-rep"), "—");
    const r = Q.selfTest();
    const all = mine.concat(r.tests);
    const pass = all.every(x => x.pass);
    $("#selftest-summary").innerHTML = `<span class="${pass ? "st-pass" : "st-fail"}">${pass ? "Все проверки пройдены" : "Есть провалы"}</span> · ${all.filter(x => x.pass).length} из ${all.length}`;
    $("#selftest-table tbody").innerHTML = all.map(x => `<tr><th>${esc(x.name)}</th><td class="${x.pass ? "st-pass" : "st-fail"}">${x.pass ? "pass" : "fail"}</td><td class="mono">${esc(x.detail)}</td></tr>`).join("");
    document.body.dataset.selftest = pass ? "pass" : "fail";
    const el = $("#diagnostics"); if (el) el.dataset.selftest = pass ? "pass" : "fail";
    return { pass, tests: all };
  }

  function render() {
    hideTip();
    const d = derive(state);
    renderQuality(d);
    renderResources(d);
    renderWarnings(d);
    renderProfiles(d);
    if (activeTab === "deps") renderDeps();
    syncOutputs();
    diag();
  }
  function setTab(name) {
    activeTab = name;
    $$(".tab").forEach(b => {
      const selected = b.dataset.tab === name;
      b.setAttribute("aria-selected", String(selected));
      b.tabIndex = selected ? 0 : -1;
    });
    for (const k of tabs) $("#p-" + k).hidden = k !== name;
    hideTip();
    render();
  }
  function persist() { store.set(KEYS.state, serializeState(state)); }
  function exportState() { return JSON.stringify({ format: FORMAT, state: normalizeState(state), activeRunId, scenario: isPilot ? "pilot" : null }); }
  // A V2 document carries its settings and the chosen measurement; a V1 state (the same keys, no `format`) gives settings only.
  function importState(text) {
    const parsed = JSON.parse(text);
    if (parsed && parsed.format === FORMAT) return { state: deserializeState(JSON.stringify(parsed.state)), runId: parsed.activeRunId || null, pilot: parsed.scenario === "pilot" };
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return { state: deserializeState(text), runId: null };
    throw new Error("not a state");
  }

  buildControls();
  const presets = $("#presets-grid");
  presets.innerHTML = Object.entries(MODEL.presets).map(([id, p]) =>
    `<button class="preset" type="button" data-preset="${esc(id)}"><b>${esc(p.label)}</b><span>${esc(p.status || "кандидат для проверки")}</span><span>${esc(p.desc)}</span></button>`).join("");
  presets.addEventListener("click", e => {
    const button = e.target.closest("[data-preset]");
    if (!button) return;
    state = applyProfile(button.dataset.preset, state);
    syncControls(); render(); persist();
  });
  buildDeps();
  renderMethod();
  syncControls();
  const scenarioSelect = $("#scenario-select");
  scenarioSelect.innerHTML = '<option value="">Свой сценарий</option>' + Object.entries(MODEL.scenarios).map(([id, p]) => `<option value="${id}">${esc(p.label)}</option>`).join("") + `<option value="pilot">${esc(PILOT.label)}</option>`;
  function fillRunPicker() {
    const list = runs();
    $("#ab-select").innerHTML = '<option value="">Нет активного замера</option>' + list.map(r => `<option value="${esc(r.runId)}">${esc(r.stage)} · ${esc(r.runId)}${r.origin === "pasted" ? " · импорт" : ""}</option>`).join("");
    $("#ab-select").value = list.some(r => r.runId === activeRunId) ? activeRunId : "";
    if (!list.some(r => r.runId === activeRunId)) activeRunId = null;
    $("#chip-measurements").textContent = "Замеров: " + list.length;
  }
  fillRunPicker();
  $("#ab-select").addEventListener("change", () => { activeRunId = $("#ab-select").value || null; render(); });
  $("#btn-run-toggle").addEventListener("click", () => {
    const box = $("#run-box"); box.hidden = !box.hidden;
    if (!box.hidden) { box.open = true; $("#run-text").focus(); }
  });
  $("#btn-run-apply").addEventListener("click", () => {
    const msg = $("#run-msg");
    try {
      const out = Q.parseDocument($("#run-text").value);
      if (out.errors) { msg.textContent = "Документ не принят: " + out.errors.slice(0, 3).join("; "); return; }
      const agg = out.aggregate;
      if (agg.kind === "demo" || agg.verification !== "verified") { msg.textContent = "Документ проверен, но это не подтверждённое измерение: в сравнениях он использоваться не будет."; return; }
      MEASUREMENTS.runs = MEASUREMENTS.runs.filter(r => r.runId !== agg.runId || r.origin !== "pasted").concat([agg]);
      activeRunId = agg.runId;
      fillRunPicker();
      render();
      msg.textContent = "Документ проверен и добавлен как импортированный замер.";
    } catch (e) { msg.textContent = "Не JSON или неверные поля."; }
  });
  scenarioSelect.addEventListener("change", () => {
    if (!scenarioSelect.value) { isPilot = false; render(); return; }
    isPilot = scenarioSelect.value === "pilot";
    state = isPilot ? withScenario(state, { ...MODEL.defaults, ...PILOT.state }) : applyScenario(scenarioSelect.value, state);
    syncControls(); render(); persist();
  });
  function updateControl(e) {
    const el = e.target, key = el.id && el.id.slice(2);
    if (!key || !/^[cn]-/.test(el.id) || (e.type === "input" && el.type === "number")) return;
    const next = readControl(el);
    if (Number.isNaN(next)) { syncControls(); return; }
    state = normalizeState({ ...state, [key]: next });
    if (el.closest("#g-scenario")) { isPilot = false; scenarioSelect.value = ""; }
    if (e.type === "change" && el.type === "number") syncControls();
    render();
    if (e.type === "change") persist();
  }
  $("#controls").addEventListener("input", updateControl);
  $("#controls").addEventListener("change", updateControl);
  $$(".tab").forEach(b => {
    b.setAttribute("aria-controls", "p-" + b.dataset.tab);
    b.addEventListener("click", () => setTab(b.dataset.tab));
    b.addEventListener("keydown", e => {
      const i = tabs.indexOf(b.dataset.tab);
      const next = { ArrowRight: tabs[(i + 1) % tabs.length], ArrowLeft: tabs[(i + tabs.length - 1) % tabs.length], Home: tabs[0], End: tabs[tabs.length - 1] }[e.key];
      if (!next) return;
      e.preventDefault(); setTab(next); $(`.tab[data-tab="${next}"]`).focus();
    });
  });
  $("#btn-selftest").addEventListener("click", runSelfTest);
  $("#btn-reset").addEventListener("click", () => { state = normalizeState(MODEL.defaults); isPilot = false; scenarioSelect.value = ""; syncControls(); render(); persist(); });
  $("#btn-pin").addEventListener("click", () => { reference = normalizeState(state); store.set(KEYS.ref, serializeState(reference)); render(); });
  $("#btn-unpin").addEventListener("click", () => { reference = normalizeState(Object.assign({}, MODEL.defaults, MODEL.baseline)); store.set(KEYS.ref, serializeState(reference)); render(); });
  $("#btn-theme").addEventListener("click", () => {
    const next = isDark() ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    store.set(KEYS.theme, next);
    render();
  });
  $("#btn-copy").addEventListener("click", () => {
    const text = exportState();
    const done = () => { $("#paste-msg").textContent = "Состояние скопировано."; };
    const fallback = t => { $("#paste-box").hidden = false; $("#paste-box").open = true; const ta = $("#state-text"); ta.value = t; ta.focus(); ta.select(); $("#paste-msg").textContent = "Скопируйте текст из поля вручную."; };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done).catch(() => fallback(text));
    else fallback(text);
  });
  $("#btn-paste").addEventListener("click", () => {
    const box = $("#paste-box"); box.hidden = !box.hidden; if (!box.hidden) { box.open = true; $("#state-text").value = exportState(); $("#state-text").focus(); }
  });
  $("#btn-apply").addEventListener("click", () => {
    try {
      const imported = importState($("#state-text").value);
      state = imported.state; activeRunId = imported.runId; isPilot = !!imported.pilot; scenarioSelect.value = isPilot ? "pilot" : ""; fillRunPicker(); syncControls(); render(); persist();
      $("#paste-msg").textContent = "Применено.";
    } catch (e) { $("#paste-msg").textContent = "Не JSON или неверные поля."; }
  });
  window.addEventListener("resize", () => { clearTimeout(window.__calcV2); window.__calcV2 = setTimeout(render, 150); });
  const params = new URLSearchParams(location.search);
  const qtheme = params.get("theme");
  if (qtheme === "dark" || qtheme === "light") document.documentElement.setAttribute("data-theme", qtheme);
  const qtab = params.get("tab");
  setTab(tabs.includes(qtab) ? qtab : "quality");
  if (params.get("selftest") === "1" || location.hash === "#selftest") runSelfTest();
  // For the checks outside the page: the pure functions and the current state, without a way to change anything.
  window.QwenCalcV2 = { MODEL, derive, normalizeState, applyProfile, applyScenario, exportState, importState, whichArm,
    get state() { return state; }, get reference() { return reference; }, setTab, runSelfTest, runs, CATALOG, Q };
})();
