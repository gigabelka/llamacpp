// V2 of the calculator: the interface. Part 1 of 3: helpers, storage and the controls.
// The model block above (MODEL_START..MODEL_END) is V1's, copied verbatim by the build script, so the budget, the
// timing and the speed model are the same code in both calculators. What V2 adds is the quality block
// (QUALITY_START..QUALITY_END) and this interface, which never shows V1's heuristic quality indices.
(function () {
  "use strict";
  const M = window.QwenCalcModel, Q = window.QwenCalcQuality;
  if (!M || !Q) return;
  document.documentElement.lang = "ru";
  const { MODEL, derive, speedAt, normalizeState, serializeState, deserializeState, withScenario, applyProfile, applyScenario } = M;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.prototype.slice.call((r || document).querySelectorAll(s));
  const nf1 = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });
  const nf0 = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
  const nf2 = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const intf = new Intl.NumberFormat("ru-RU");
  const KEYS = { state: "qwen-calc-v2-state", ref: "qwen-calc-v2-ref", theme: "qwen-calc-v2-theme" };
  const FORMAT = "qwen-calc-v2";

  function embedded(id) {
    const node = document.getElementById(id);
    try { return node ? JSON.parse(node.textContent) : null; } catch (e) { return null; }
  }
  const CATALOG = embedded("qcatalog"), MEASUREMENTS = embedded("qmeasurements") || { runs: [] };
  const TARGET = CATALOG.target;
  const MATCH_KEYS = new Set(["max-context", "max-running", "fit-max-tokens", "vision", "temperature", "top-p", "top-k", "min-p", "presence-penalty",
    "repetition-penalty", "prompt-cache", "checkpoint-pool-mib"]);
  // What the run holds fixed and the calculator does not model: it must be the target profile's own value.
  const UNMODELLED = Object.fromEntries(Object.entries(TARGET.baseline).filter(([k]) => !MATCH_KEYS.has(k) && !["reasoning-effort", "relaxed-drafting", "route-tail-skip", "prompt-cache-root"].includes(k)));
  const BASE = { unmodelled: UNMODELLED };
  const PARAM = Object.fromEntries((CATALOG.parameters || []).map(p => [p.key, p]));
  const SOURCES = Object.fromEntries((CATALOG.sources || []).map(s => [s.id, s]));
  const LEVEL = CATALOG.levels || {};
  // V2's own scenario: the token range of the quality pilot (short tasks), on top of V1's six.
  const PILOT = { label: "Пилот качества (короткие задачи)", state: { promptTokens: 300, answerTokens: 200, thinkingTokens: 1200, maxTokens: 4096 } };

  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  const savedState = (() => { const raw = store.get(KEYS.state); if (!raw) return null; try { return deserializeState(raw); } catch (e) { return null; } })();
  const savedRef = (() => { const raw = store.get(KEYS.ref); if (!raw) return null; try { return deserializeState(raw); } catch (e) { return null; } })();
  const savedTheme = store.get(KEYS.theme);
  if (savedTheme === "dark" || savedTheme === "light") document.documentElement.setAttribute("data-theme", savedTheme);

  let state = savedState || normalizeState(MODEL.defaults);
  let reference = savedRef || normalizeState(Object.assign({}, MODEL.defaults, MODEL.baseline));
  let activeTab = "quality";
  let isPilot = false;
  const referenceData = (s = state) => derive(withScenario(reference, s));
  const print = (n, formatter = nf1) => n == null ? "—" : formatter.format(n);
  const signed = n => (n >= 0 ? "+" : "") + nf2.format(n);
  let errors = 0;

  window.addEventListener("error", () => { errors++; diag(); });
  window.addEventListener("unhandledrejection", () => { errors++; diag(); });
  function diag() {
    const el = $("#diagnostics");
    if (!el) return;
    el.dataset.errors = String(errors);
    el.dataset.overflow = document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 ? "some" : "none";
    const txt = [$("#warnings-list").textContent, $("#p-" + activeTab).textContent].join(" ");
    el.dataset.nan = /NaN|undefined|Infinity/.test(txt) ? "1" : "0";
    el.dataset.cur = String(state.maxRunning) + "/" + derive(state).speed.value.toFixed(1);
    el.dataset.vw = String(document.documentElement.clientWidth);
    el.dataset.sw = String(document.documentElement.scrollWidth);
    el.dataset.matches = String($$("#q-rows tr[data-state=matched]").length);
    el.dataset.unmatched = String($$("#q-rows tr[data-state=unmatched]").length);
  }
  function esc(s) { return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function showTip(html, ev) {
    const t = $("#tooltip");
    t.innerHTML = html;
    t.hidden = false;
    const pad = 12, w = t.offsetWidth, h = t.offsetHeight;
    const cx = ev.clientX ?? 0, cy = ev.clientY ?? 0;
    let x = cx + pad, y = cy + pad;
    if (x + w > window.innerWidth - 8) x = cx - w - pad;
    if (y + h > window.innerHeight - 8) y = cy - h - pad;
    t.style.left = Math.max(8, x) + "px"; t.style.top = Math.max(8, y) + "px";
  }
  function hideTip() { $("#tooltip").hidden = true; }
  function bindTips(root) {
    $$("[data-tip]", root).forEach(n => {
      n.addEventListener("mouseenter", e => showTip(n.getAttribute("data-tip"), e));
      n.addEventListener("mousemove", e => showTip(n.getAttribute("data-tip"), e));
      n.addEventListener("mouseleave", hideTip);
      n.addEventListener("focus", e => showTip(n.getAttribute("data-tip"), e));
      n.addEventListener("blur", hideTip);
    });
  }

  function buildControls() {
    const host = $("#controls");
    host.innerHTML = MODEL.controls.map(g => {
      const items = g.items.map(it => {
        const id = it.id;
        if (it.type === "autoNumber") return `<div class="ctl" id="ctl-${id}"><div class="ctl-head"><label for="n-${id}">${esc(it.label)}</label><output id="o-${id}"></output></div><input id="n-${id}" type="number" min="${it.min}" max="${it.max}" step="1" placeholder="auto"><p class="help">${esc(it.help)}</p><span class="conf">${esc(it.conf)}</span></div>`;
        if (it.type === "range") {
          return `<div class="ctl" id="ctl-${id}"><div class="ctl-head"><label for="c-${id}">${esc(it.label)}</label><output id="o-${id}"></output></div>
            <div class="ctl-row"><input type="range" id="c-${id}" min="${it.min}" max="${it.max}" step="${it.step}"><input type="number" id="n-${id}" min="${it.min}" max="${it.max}" step="${it.step}" inputmode="decimal" aria-label="${esc(it.label)} точно"></div>
            <p class="help">${esc(it.help)}</p><span class="conf">${esc(it.conf)}</span></div>`;
        }
        if (it.type === "select") {
          return `<div class="ctl" id="ctl-${id}"><div class="ctl-head"><label for="c-${id}">${esc(it.label)}</label><output id="o-${id}"></output></div>
            <select id="c-${id}">${it.options.map(o => `<option value="${esc(o[0])}">${esc(o[1])}</option>`).join("")}</select>
            <p class="help">${esc(it.help)}</p><span class="conf">${esc(it.conf)}</span></div>`;
        }
        return `<div class="ctl" id="ctl-${id}"><div class="ctl-head"><label for="c-${id}">${esc(it.label)}</label><output id="o-${id}"></output></div>
          <label class="switch"><input type="checkbox" id="c-${id}"><span>${esc(it.label)}</span></label>
          <p class="help">${esc(it.help)}</p><span class="conf">${esc(it.conf)}</span></div>`;
      }).join("");
      if (g.collapsed) return `<details class="adv" id="g-${g.id}"><summary>${esc(g.title)}</summary>${items}</details>`;
      return `<fieldset class="group" id="g-${g.id}"><legend>${esc(g.title)}</legend>${items}</fieldset>`;
    }).join("");
  }
  function outText(it, v) {
    if (it.type === "autoNumber" && v == null) return "auto";
    if (it.type === "toggle") return v ? "вкл" : "выкл";
    if (it.type === "select") return v == null ? "нет" : String(v);
    return v == null ? "—" : String(v);
  }
  function syncControls() {
    for (const g of MODEL.controls) for (const it of g.items) {
      const r = $("#c-" + it.id), n = $("#n-" + it.id), o = $("#o-" + it.id);
      const v = state[it.id];
      if (r) {
        if (it.type === "toggle") r.checked = !!v;
        else if (it.type === "select") r.value = v == null ? "none" : String(v);
        else r.value = v;
      }
      if (n) n.value = v;
      if (o) o.textContent = outText(it, v);
    }
  }
  function syncOutputs() {
    for (const g of MODEL.controls) for (const it of g.items) {
      const o = $("#o-" + it.id); if (o) o.textContent = outText(it, state[it.id]);
      if (it.type === "range") {
        const r = $("#c-" + it.id), n = $("#n-" + it.id);
        if (r && document.activeElement !== r) r.value = state[it.id];
        if (n && document.activeElement !== n) n.value = state[it.id];
      }
    }
  }
  function readControl(el) {
    const id = el.id.slice(2);
    if (el.type === "checkbox") return el.checked;
    if (el.tagName === "SELECT") return id === "seed" ? (el.value === "none" ? null : el.value) : el.value;
    return id === "answerRoom" && el.value === "" ? null : parseFloat(el.value);
  }
  function isDark() { const t = document.documentElement.getAttribute("data-theme"); if (t === "dark") return true; if (t === "light") return false; return matchMedia("(prefers-color-scheme: dark)").matches; }
  const fmtNum = v => typeof v === "number" ? intf.format(v) : String(v);
