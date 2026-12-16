// @ts-check
/** Small DOM helpers for the research terminal (no framework, no build step). */

/** Absolute URL of a file under web/data, valid both on the standalone page and when embedded elsewhere. */
export const dataUrl = (path) => new URL(path, new URL("../data/", import.meta.url)).href;

/**
 * h("div.cls#id", {attr: value, onclick: fn}, child1, "text", ...)
 * @param {string} tag @param {any} [attrs] @param {...any} children
 * @returns {HTMLElement}
 */
export function h(tag, attrs, ...children) {
  const m = tag.match(/^([a-z0-9]+)((?:[.#][\w-]+)*)$/i);
  const el = document.createElement(m ? m[1] : "div");
  if (m && m[2]) for (const part of m[2].match(/[.#][\w-]+/g) || []) {
    if (part[0] === ".") el.classList.add(part.slice(1)); else el.id = part.slice(1);
  }
  // a first argument that is not a plain attribute object is a child (including 0, which must render as "0")
  if (attrs != null && (typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs))) { children.unshift(attrs); attrs = null; }
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

/** Number formatting: fixed decimals, NaN as an en dash. */
export function fmt(x, d = 2) {
  if (x == null || typeof x !== "number" || !isFinite(x)) return "–";
  return x.toFixed(d);
}
export const pct = (x, d = 0) => (x == null || !isFinite(x) ? "–" : (100 * x).toFixed(d) + "%");
export const int = (x) => (x == null || !isFinite(x) ? "–" : Math.round(x).toLocaleString("en-US"));

export function panel(span, title, ...children) {
  return h(`div.hmd-panel.hmd-s${span}`, title ? h("h3", title) : null, ...children);
}

export function kpi(value, label) {
  return h("div.hmd-kpi", h("div.v", value), h("div.l", label));
}

export function badge(kind, text) {
  return h(`span.hmd-badge.${kind}`, text);
}

/**
 * Sortable table. columns: [{key, label, fmt?, num?, cls?(row)}].
 * @param {any[]} rows @param {any[]} columns
 */
export function table(rows, columns, opts = {}) {
  let sortKey = opts.sortKey || null, dir = opts.dir || -1;
  const wrap = h("div.hmd-tablewrap");
  function render() {
    const data = [...rows];
    if (sortKey) data.sort((a, b) => {
      const x = a[sortKey], y = b[sortKey];
      if (typeof x === "number" && typeof y === "number") return dir * (x - y);
      return dir * String(x).localeCompare(String(y));
    });
    const thead = h("thead", h("tr", columns.map((c) => h("th.sortable", {
      title: "Sort", scope: "col", onclick: () => { dir = sortKey === c.key ? -dir : -1; sortKey = c.key; render(); },
    }, c.label + (sortKey === c.key ? (dir > 0 ? " ▲" : " ▼") : "")))));
    const tbody = h("tbody", data.map((r) => h("tr", columns.map((c) => {
      const v = r[c.key];
      const cls = (c.num ? "n " : "") + (c.cls ? c.cls(r) || "" : "");
      return h(`td${cls.trim() ? "." + cls.trim().split(" ").join(".") : ""}`, c.render ? c.render(r) : c.fmt ? c.fmt(v, r) : v ?? "–");
    }))));
    wrap.replaceChildren(h("table", thead, tbody));
  }
  render();
  return wrap;
}

/** Range control with live value. @returns {{el: HTMLElement, input: HTMLInputElement, value: () => number}} */
export function slider(label, min, max, step, value, onInput, digits = 2) {
  const out = h("b", fmt(value, digits));
  const id = "hmd-" + label.replace(/\W+/g, "-").toLowerCase() + "-" + Math.floor(Math.random() * 1e6);
  const input = /** @type {HTMLInputElement} */ (h("input", { type: "range", min, max, step, value, id }));
  input.addEventListener("input", () => { out.textContent = fmt(+input.value, digits); onInput && onInput(+input.value); });
  const el = h("div.hmd-ctl", h("label", { for: id }, h("span", label), out), input);
  return { el, input, value: () => +input.value };
}

export function select(label, options, value, onChange) {
  const id = "hmd-sel-" + Math.floor(Math.random() * 1e6);
  const s = /** @type {HTMLSelectElement} */ (h("select", { id }, options.map(([v, t]) => h("option", { value: v, selected: v === value }, t))));
  s.addEventListener("change", () => onChange(s.value));
  return h("div.hmd-ctl", h("label", { for: id }, h("span", label)), s);
}

export function segmented(options, value, onChange) {
  const wrap = h("div.hmd-seg", { role: "group" });
  const btns = options.map(([v, t]) => {
    const b = h("button", { type: "button", "aria-pressed": String(v === value) }, t);
    b.addEventListener("click", () => { btns.forEach((x) => x.setAttribute("aria-pressed", "false")); b.setAttribute("aria-pressed", "true"); onChange(v); });
    return b;
  });
  wrap.append(...btns);
  return wrap;
}
