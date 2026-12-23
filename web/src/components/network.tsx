/* Directed excitation network on a circle, as SVG (the Contagion network tab). */
import * as React from "react";
import { useContext, useMemo } from "react";
import { theme } from "../charts";
import { ThemeRev } from "./plot";

export type LinkKind = "dir" | "mutual" | null;

let seq = 0;

/** matrix[d][e] = excitation of target d by source e; links at or below the threshold are hidden. */
export function Network({ names, matrix, threshold = 0, highlight = null, size = 520 }: {
  names: string[]; matrix: number[][]; threshold?: number; highlight?: ((d: number, e: number) => LinkKind) | null; size?: number;
}) {
  useContext(ThemeRev);                 // redraw with the new colours when the host switches light/dark
  const uid = useMemo(() => "hmd-net" + ++seq, []);
  const t = theme();
  const n = names.length, W = size, R = W / 2 - 60, cx = W / 2, cy = W / 2;
  const ang = (i: number): number => (2 * Math.PI * i) / n - Math.PI / 2;
  const pos = names.map((_, i) => [cx + R * Math.cos(ang(i)), cy + R * Math.sin(ang(i))]);
  let max = 0;
  for (let d = 0; d < n; d++) for (let e = 0; e < n; e++) if (d !== e) max = Math.max(max, matrix[d][e] || 0);
  const edges: { d: number; e: number; v: number }[] = [];
  for (let d = 0; d < n; d++) for (let e = 0; e < n; e++) {
    const v = matrix[d][e] || 0;
    if (d === e || v <= threshold || max === 0) continue;
    edges.push({ d, e, v });
  }
  edges.sort((a, b) => a.v - b.v);
  const markers: [string, string][] = [["a", t.acc], ["b", t.warn], ["c", t.muted]];
  return (
    <svg viewBox={`0 0 ${W} ${W}`} className="hmd-net" role="img"
      aria-label="Excitation network: arrows point from source to target; width shows the branching ratio">
      <defs>{markers.map(([k, col]) => (
        <marker key={k} id={uid + k} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={col} />
        </marker>))}
      </defs>
      {edges.map(({ d, e, v }) => {
        const [x1, y1] = pos[e], [x2, y2] = pos[d];
        const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy);
        const ux = dx / L, uy = dy / L, off = 18;
        const sx = x1 + ux * off, sy = y1 + uy * off, ex = x2 - ux * off, ey = y2 - uy * off;
        const mx = (sx + ex) / 2 - uy * 18, my = (sy + ey) / 2 + ux * 18;      // curve so that a->b and b->a separate
        const kind = highlight ? highlight(d, e) : null;
        const col = kind === "dir" ? t.acc : kind === "mutual" ? t.warn : t.muted;
        return (
          <path key={`${d},${e}`} d={`M${sx},${sy} Q${mx},${my} ${ex},${ey}`} className="edge" stroke={col}
            strokeOpacity={String(0.25 + 0.75 * (v / max))} strokeWidth={String(0.6 + 5 * (v / max))}
            markerEnd={`url(#${uid}${kind === "dir" ? "a" : kind === "mutual" ? "b" : "c"})`}>
            <title>{`${names[e]} → ${names[d]}: ${v.toFixed(4)}`}</title>
          </path>
        );
      })}
      {names.map((nm, i) => {
        const [x, y] = pos[i];
        const lx = cx + (R + 34) * Math.cos(ang(i)), ly = cy + (R + 34) * Math.sin(ang(i));
        return (
          <React.Fragment key={nm + i}>
            <circle cx={String(x)} cy={String(y)} r="15" fill={t.bg} stroke={t.acc} strokeWidth="1.5">
              <title>{`${nm}: self-excitation ${(matrix[i][i] || 0).toFixed(3)}`}</title>
            </circle>
            <text x={String(lx)} y={String(ly + 4)} textAnchor="middle">{nm}</text>
          </React.Fragment>
        );
      })}
    </svg>
  );
}
