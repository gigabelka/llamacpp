// Loads a calculator's model block and (for V2) its quality block into a fresh context, for the checks that run
// without a browser. Standard library only.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
export const repo = resolve(here, "..", "..");
export const between = (text, start, end) => {
  const a = text.indexOf(start), b = text.indexOf(end);
  if (a < 0 || b < 0) throw new Error(`markers not found: ${start} / ${end}`);
  return text.slice(a, b + end.length);
};

/** The two exported objects of a calculator file: `{ M, Q, html }` (Q is null for V1). */
export function load(name = "qwen38-flash-next-config-calculator-v2.html") {
  const html = readFileSync(resolve(repo, "basalt", name), "utf8");
  const ctx = { console };
  vm.createContext(ctx);
  vm.runInContext(between(html, "/* ===== MODEL_START ===== */", "/* ===== MODEL_END ===== */"), ctx, { filename: "calculator-model.js" });
  const quality = html.indexOf("/* ===== QUALITY_START ===== */") < 0 ? "" : between(html, "/* ===== QUALITY_START ===== */", "/* ===== QUALITY_END ===== */");
  if (quality) vm.runInContext(quality, ctx, { filename: "calculator-quality.js" });
  return { M: ctx.QwenCalcModel, Q: quality ? ctx.QwenCalcQuality : null, html };
}

/** The JSON a page embeds under an id, or null. */
export function embedded(html, id) {
  const m = html.match(new RegExp(`<script type="application/json" id="${id}">([\\s\\S]*?)</script>`));
  return m ? JSON.parse(m[1]) : null;
}
