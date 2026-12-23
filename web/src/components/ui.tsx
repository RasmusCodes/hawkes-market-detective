/* Building blocks of the terminal: panels, KPI tiles, badges, a sortable table and the controls. */
import * as React from "react";
import { useId, useState } from "react";
import { fmt } from "../format";

type Kids = { children?: React.ReactNode };

export function Panel({ span, title, children }: { span: 12 | 8 | 7 | 6 | 5 | 4 | 3; title?: React.ReactNode } & Kids) {
  return <div className={`hmd-panel hmd-s${span}`}>{title ? <h3>{title}</h3> : null}{children}</div>;
}

export function Kpi({ v, l }: { v: React.ReactNode; l: React.ReactNode }) {
  return <div className="hmd-kpi"><div className="v">{v}</div><div className="l">{l}</div></div>;
}

export type BadgeKind = "yes" | "no" | "mixed" | "info";
export function Badge({ kind, children }: { kind: BadgeKind } & Kids) {
  return <span className={`hmd-badge ${kind}`}>{children}</span>;
}

/** An external link that opens in a new tab. */
export function Ext({ href, children }: { href: string } & Kids) {
  return <a href={href} target="_blank" rel="noopener">{children}</a>;
}

/** A download link to a file under web/data. */
export function Dl({ href, children }: { href: string } & Kids) {
  return <a href={href} download="">{children}</a>;
}

// ------------------------------------------------------------------------------------------------ table
/** Rows are records from the exported JSON. */
export type Row = Record<string, any>;
export interface Col<R extends Row = Row> {
  key: string;
  label: string;
  num?: boolean;
  fmt?: (v: any, r: R) => React.ReactNode;
  render?: (r: R) => React.ReactNode;
  cls?: (r: R) => string | null | undefined;
}

/** A raw cell value as text: missing values as an en dash, false as an empty cell. */
function cellText(v: unknown): React.ReactNode {
  if (v == null) return "–";
  if (v === false) return null;
  if (typeof v === "string" || typeof v === "number") return v;
  if (Array.isArray(v)) return v.map(String).join("");
  return String(v);
}

/** Sortable table: a header click sorts by that column, descending first, and a second click reverses. */
export function Table<R extends Row>({ rows, columns, sortKey, dir }: { rows: R[]; columns: Col<R>[]; sortKey?: string; dir?: 1 | -1 }) {
  const [sort, setSort] = useState<{ key: string | null; dir: number }>({ key: sortKey || null, dir: dir || -1 });
  const data = [...rows];
  const k = sort.key;
  if (k) data.sort((a, b) => {
    const x = a[k], y = b[k];
    if (typeof x === "number" && typeof y === "number") return sort.dir * (x - y);
    return sort.dir * String(x).localeCompare(String(y));
  });
  return (
    <div className="hmd-tablewrap">
      <table>
        <thead><tr>{columns.map((c, j) => (
          <th key={j} className="sortable" title="Sort" scope="col"
            onClick={() => setSort((s) => ({ key: c.key, dir: s.key === c.key ? -s.dir : -1 }))}>
            {c.label + (sort.key === c.key ? (sort.dir > 0 ? " ▲" : " ▼") : "")}
          </th>))}</tr></thead>
        <tbody>{data.map((r, i) => (
          <tr key={i}>{columns.map((c, j) => {
            const cls = ((c.num ? "n " : "") + (c.cls ? c.cls(r) || "" : "")).trim();
            return <td key={j} className={cls || undefined}>{c.render ? c.render(r) : c.fmt ? c.fmt(r[c.key], r) : cellText(r[c.key])}</td>;
          })}</tr>))}</tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ controls
const idOf = (prefix: string, uid: string): string => prefix + uid.replace(/[^\w-]/g, "");

/** Range control with its live value. */
export function Slider({ label, min, max, step, value, onInput, digits = 2 }: {
  label: string; min: number; max: number; step: number; value: number; onInput: (v: number) => void; digits?: number;
}) {
  const id = idOf("hmd-" + label.replace(/\W+/g, "-").toLowerCase() + "-", useId());
  return (
    <div className="hmd-ctl">
      <label htmlFor={id}><span>{label}</span><b>{fmt(value, digits)}</b></label>
      <input type="range" min={min} max={max} step={step} value={value} id={id} onChange={(e) => onInput(+e.target.value)} />
    </div>
  );
}

export function Select({ label, options, value, onChange }: { label: string; options: [string, string][]; value: string; onChange: (v: string) => void }) {
  const id = idOf("hmd-sel-", useId());
  return (
    <div className="hmd-ctl">
      <label htmlFor={id}><span>{label}</span></label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </div>
  );
}

export function Segmented<T extends string>({ options, value, onChange }: { options: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="hmd-seg" role="group">
      {options.map(([v, t]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{t}</button>)}
    </div>
  );
}
