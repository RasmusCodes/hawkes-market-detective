/* Live: a recorded live session (static site) or the running session (local API), plus end-of-day alerts. */
import * as React from "react";
import { useEffect, useState } from "react";
import { theme } from "../charts";
import { Plot } from "../components/plot";
import { Badge, Kpi, Panel, Segmented, Table } from "../components/ui";
import type { Data, Json } from "../data";
import { fmt, int, median, pct } from "../format";

const LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const hms = (t: number): string => new Date(t * 1000).toISOString().slice(11, 19);
const iso = (t: number): string => new Date(t * 1000).toISOString();
const shortStream = (s: string): string => s.replace("coinbase:", "Coinbase ").replace("kraken:", "Kraken ");

/** Fetch JSON from the local API, or null when it is not there. */
async function api(path: string): Promise<Json | null> {
  if (!LOCAL) return null;
  try {
    const r = await fetch(path, { cache: "no-store" });
    return r.ok ? r.json() : null;
  } catch (e) { return null; }
}

/** Streams in a fixed order (by name), so KPIs, picker and tables line up. */
function ordered(snap: Json): Json {
  if (snap?.streams) snap.streams = [...snap.streams].sort((a: Json, b: Json) => a.stream.localeCompare(b.stream));
  return snap;
}

function Head({ S, streaming }: { S: Json; streaming: boolean }) {
  if (!S) return <div><p>No live session recorded yet.</p></div>;
  const srcs = (S.sources || []).map((s: Json) => s.description).join("; ");
  return (
    <div>
      <p>{streaming ? <Badge kind="yes">streaming</Badge> : <Badge kind="info">{S.mode === "live" ? "live, recorded" : S.mode}</Badge>}{" "}<b>{S.session}</b>
        {streaming ? " · running now on this machine" : ` · ${String(S.started_utc).replace("T", " ").slice(0, 16)} to ${String(S.ended_utc || "").replace("T", " ").slice(11, 16)} UTC`}</p>
      <p className="hmd-note">{S.label_note}{" Sources: "}{srcs}{"."}</p>
      {!streaming && LOCAL ? <p className="hmd-note">No running session found on this machine; showing the recorded one. Start one with <code>hawkes-detective live run --serve</code>.</p> : null}
    </div>
  );
}

function Strip({ S, live }: { S: Json; live: Json[] | null }) {
  if (live) {
    return (
      <div className="hmd-kpis">{live.map((s, i) => (
        <Kpi key={i} v={`${fmt(s.rate_last_minute, 2)}/s${s.alert_active ? " ⚑" : ""}`}
          l={`${shortStream(s.stream)} · ${int(s.n_events)} trades · ratio ${fmt(s.ratio_now, 2)} · v${s.params_version ?? "–"}`} />))}
      </div>
    );
  }
  if (!S) return <div className="hmd-kpis" />;
  const st: Json[] = S.streams || [];
  const blocks = st.reduce((a, s) => a + (s.prequential?.blocks || 0), 0);
  const better = st.reduce((a, s) => a + Math.round((s.prequential?.share_blocks_positive || 0) * (s.prequential?.blocks || 0)), 0);
  const fits = [...new Set(st.map((s) => s.n_fits))];
  return (
    <div className="hmd-kpis">
      <Kpi v={int(S.n_events)} l="merged trades" />
      <Kpi v={String(st.length)} l="streams" />
      <Kpi v={int(S.data_quality?.n_gap_records ?? 0)} l="data-gap records" />
      <Kpi v={fits.length === 1 ? String(fits[0]) : st.map((s) => s.n_fits).join(" / ")} l="refits per stream" />
      <Kpi v={`${better}/${blocks}`} l="blocks where Hawkes beat Poisson" />
      <Kpi v={int(st.reduce((a, s) => a + (s.n_alerts || 0), 0))} l="alerts, all streams" />
    </div>
  );
}

function Daily({ d }: { d: Json }) {
  if (!d) return <div><p className="hmd-note">No end-of-day run yet (hawkes-detective live daily).</p></div>;
  const tr = d.track_record || {};
  return (
    <div>
      <p><Badge kind="info">live</Badge> Forecast for the session after <b>{d.as_of}</b>: probability of a burst day (|return| above the stock's training 97.5% quantile).</p>
      <div className="hmd-kpis">
        <Kpi v={String(d.n_alerts_hawkes)} l="Hawkes alerts" /><Kpi v={String(d.n_alerts_ewma_t)} l="EWMA-t alerts" />
        <Kpi v={int(tr.rows)} l="track-record rows" /><Kpi v={int(tr.rows_with_outcome)} l="with known outcome" />
        <Kpi v={tr.hawkes_alerts_scored ? `${tr.hawkes_alert_hits}/${tr.hawkes_alerts_scored}` : "–"} l="Hawkes alert hits" />
        <Kpi v={tr.ewma_alerts_scored ? `${tr.ewma_alert_hits}/${tr.ewma_alerts_scored}` : "–"} l="EWMA-t alert hits" />
      </div>
      <Table rows={d.stocks} sortKey="p_hawkes" dir={-1} columns={[
        { key: "stock", label: "stock" },
        { key: "p_hawkes", label: "P(burst), Hawkes", num: true, fmt: (v) => pct(v, 1) },
        { key: "threshold_hawkes", label: "alert above", num: true, fmt: (v) => pct(v, 1) },
        { key: "alert_hawkes", label: "alert", render: (r) => (r.alert_hawkes ? <Badge kind="mixed">alert</Badge> : "–") },
        { key: "p_ewma_t", label: "P(burst), EWMA-t", num: true, fmt: (v) => pct(v, 1) },
        { key: "threshold_ewma_t", label: "alert above", num: true, fmt: (v) => pct(v, 1) },
        { key: "alert_ewma_t", label: "alert", render: (r) => (r.alert_ewma_t ? <Badge kind="mixed">alert</Badge> : "–") }]} />
      <p className="hmd-note">{`Model frozen on 2000-2012 (${d.source_experiment}); thresholds are the training 90th percentiles. ${d.data_source}. The research found the Hawkes alert no more precise than the EWMA-t alert, so this board is a running out-of-sample check, not a signal. Each run appends to results/live/daily_track.csv and fills in outcomes once the next session is known.`}</p>
    </div>
  );
}

function RunHelp() {
  return (
    <div>
      <p>The site is static, so this tab shows a recorded session. On your own machine the same engine runs on the live feeds (public WebSockets, no API key) and this tab updates every second:</p>
      <pre className="hmd-eq">{'pip install -e ".[live,api]"\nhawkes-detective live run --serve            # Coinbase BTC-USD, ETH-USD; open http://127.0.0.1:8823/#live\nhawkes-detective live run --kraken BTC/USD --duration 7200\nhawkes-detective live replay --day 20191230 --speed 60   # recorded ITCH day through the live engine (historical)\nhawkes-detective live synthetic --alpha 0.6 --beta 2     # known parameters (synthetic)\nhawkes-detective live daily                                # end-of-day burst alerts after the close'}</pre>
      <p className="hmd-note">Every event is stored in SQLite (WAL); parameters are refitted in a worker thread and adopted only at the next 5-minute block, so every score is out of sample. Raw trades never leave your machine; the snapshot and the records carry aggregates only. Architecture: docs/LIVE.md.</p>
    </div>
  );
}

export function Live({ D }: { D: Data }) {
  const L: Json = D.live || {};
  const [S, setS] = useState<Json>(() => ordered(L.session || null));     // snapshot, schema hmd-live-1.0
  const [streaming, setStreaming] = useState(false);
  const [sel, setSel] = useState<string | null>(null);
  const [liveKpis, setLiveKpis] = useState<Json[] | null>(null);
  const [daily, setDaily] = useState<Json>(L.daily);

  // A session running on this machine (hawkes-detective live run --serve): stream status, refresh charts every 15 s.
  useEffect(() => {
    let alive = true;
    let es: EventSource | null = null;
    void (async () => {
      const st = await api("/api/live/status");
      if (!st || !st.running || !alive) return;
      const snap = await api("/api/live/snapshot");
      if (!alive) return;
      if (snap) { setS(ordered(snap)); setStreaming(true); }
      const d = await api("/api/live/daily");
      if (!alive) return;
      if (d) { L.daily = d; setDaily(d); }
      es = new EventSource("/api/live/stream");
      let last = Date.now();
      es.onmessage = async (ev) => {
        if (!alive) { es?.close(); return; }
        const msg = JSON.parse(ev.data);
        setLiveKpis(msg.streams);
        if (Date.now() - last > 15000) {
          last = Date.now();
          const fresh = await api("/api/live/snapshot");
          if (fresh && alive) setS(ordered(fresh));
        }
      };
      es.onerror = () => { if (!alive) es?.close(); };
    })();
    return () => { alive = false; es?.close(); };
  }, []);

  const streams: Json[] = S?.streams || [];
  const cur = streams.some((s) => s.stream === sel) ? sel : streams[0]?.stream ?? null;
  const s: Json = streams.find((x) => x.stream === cur);
  const tr = s ? s.trace || { t: [] } : { t: [] };
  const x: string[] = tr.t.map(iso);
  const rows: Json[] = s ? [...(s.alerts || [])].reverse().slice(0, 100) : [];
  const l1 = L.l1?.by_stream || [];

  return (
    <div className="hmd-grid">
      <Panel span={12} title="Live event-intensity monitor"><Head S={S} streaming={streaming} /><Strip S={S} live={liveKpis} /></Panel>
      <Panel span={12}>
        <div className="hmd-controls"><div>{streams.length ? (
          <div className="hmd-ctl"><label><span>stream</span></label>
            <Segmented options={streams.map((x2) => [x2.stream as string, shortStream(x2.stream)])} value={cur || ""} onChange={setSel} /></div>
        ) : null}</div></div>
      </Panel>
      <Panel span={12} title="Trades per 5 s and the model's expectation (last hour of the session)">
        <Plot tall deps={[S, cur]} fig={() => {
          if (!s) return null;
          const t = theme(), step = tr.step_s || 5, hz = tr.horizon_s || 60;
          const al: Json[] = (s.alerts || []).filter((a: Json) => tr.t.length && a.start >= tr.t[0]);
          return {
            traces: [
              { x, y: tr.count, type: "bar", name: `trades per ${step} s`, marker: { color: t.muted }, opacity: 0.55 },
              { x, y: tr.expected_next.map((v: number) => (v * step) / hz), mode: "lines", name: "expected (model)", line: { color: t.acc, width: 1.6 } },
              { x: al.map((a) => iso(a.start)), y: al.map(() => Math.max(...tr.count, 1) * 1.05), mode: "markers", name: "alert onset",
                marker: { symbol: "triangle-down", size: 9, color: t.warn }, hovertext: al.map((a) => `peak ratio ${fmt(a.peak_ratio, 1)}, ${a.duration} s`), hoverinfo: "x+text" },
            ],
            layout: { bargap: 0, xaxis: { type: "date" }, yaxis: { title: { text: "trades" } } },
          };
        }} />
        <p className="hmd-note">Bars: merged trades per 5 seconds. Line: the expected count from the parameters in force at that moment, computed from past trades only. Markers: alert onsets. The fitted kernels forget within milliseconds, so the expectation is almost flat at the 5-second scale: the clustering is real but very short-lived.</p>
      </Panel>
      <Panel span={6} title="Intensity / mean rate at the sampling instants (log scale)">
        <Plot deps={[S, cur]} fig={() => {
          if (!s) return null;
          const t = theme();
          return {
            traces: [
              { x, y: tr.ratio, mode: "lines", name: "λ / mean rate", line: { color: t.acc, width: 1 } },
              { x: [x[0], x[x.length - 1]], y: [s.alert_rule?.enter ?? 3, s.alert_rule?.enter ?? 3], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
            ],
            layout: { xaxis: { type: "date" }, yaxis: { type: "log", dtick: 1, title: { text: "ratio" } } },
          };
        }} />
        <p className="hmd-note">The alert rule watches this ratio on a 1-second grid: an alert opens at 3 and closes at 1.5, with a 60-second cooldown.</p>
      </Panel>
      <Panel span={6} title="Out-of-sample score per 5-minute block">
        <Plot deps={[S, cur]} fig={() => {
          if (!s) return null;
          const t = theme(), sc: Json[] = s.scores || [];
          return {
            traces: [{ x: sc.map((b) => iso(b.block_start)), y: sc.map((b) => b.ll_hawkes - b.ll_poisson), type: "bar",
              marker: { color: sc.map((b) => (b.ll_hawkes - b.ll_poisson > 0 ? t.acc : t.bad)) }, name: "gain",
              hovertext: sc.map((b) => `${b.n_events} trades, params v${b.params_version}`), hoverinfo: "x+y+text" }],
            layout: { xaxis: { type: "date" }, yaxis: { title: { text: "log-likelihood gain (nats)" } }, showlegend: false,
              title: `Newey-West t = ${fmt(s.prequential?.nw_t, 1)} over ${s.prequential?.blocks} blocks` },
          };
        }} />
        <p className="hmd-note">Log-likelihood of the refitted Hawkes model minus the Poisson model on each block, scored with the parameters adopted before the block began.</p>
      </Panel>
      <Panel span={6} title="Refitted parameters (every 15 min on the trailing hour)">
        <Plot deps={[S, cur]} fig={() => {
          if (!s) return null;
          const t = theme(), ph: Json[] = s.params_history || [];
          return {
            traces: [
              { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => p.alpha), mode: "lines+markers", name: "branching ratio",
                error_y: { type: "data", array: ph.map((p) => 2 * (p.se_alpha || 0)), visible: true, color: t.acc }, line: { color: t.acc } },
              { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => 1000 * p.mean_lag_s), mode: "lines+markers", name: "mean lag (ms)", yaxis: "y2", line: { color: t.series[1], dash: "dot" } },
            ],
            layout: { xaxis: { type: "date" }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" },
              yaxis2: { title: { text: "mean lag (ms)" }, overlaying: "y", side: "right", rangemode: "tozero" } },
          };
        }} />
        <p className="hmd-note">Branching ratio with ±2 standard errors, and the mean lag 1/β of the exponential kernel.</p>
      </Panel>
      <Panel span={6} title="Alerts (selected stream)">
        <div>{s ? (
          <>
            <p className="hmd-note">{`${int(s.n_alerts)} alerts; median duration ${fmt(median(rows.map((a) => a.duration)), 0)} s. Latest first.`}</p>
            <Table key={cur || ""} rows={rows} columns={[
              { key: "start", label: "onset (UTC)", fmt: (v) => hms(v) }, { key: "duration", label: "duration (s)", num: true, fmt: (v) => fmt(v, 0) },
              { key: "peak_ratio", label: "peak ratio", num: true, fmt: (v) => fmt(v, 1) }, { key: "n_events", label: "trades", num: true },
              { key: "params_version", label: "params", num: true, fmt: (v) => `v${v}` }]} />
          </>
        ) : null}</div>
      </Panel>
      <Panel span={12} title="Do alerts precede busier minutes?">
        <div>{!l1.length ? <p className="hmd-note">No session report yet (scripts/live_report.py).</p> : (
          <>
            <Table rows={l1} columns={[
              { key: "stream", label: "stream", fmt: (v) => shortStream(v) }, { key: "alerts", label: "alerts", num: true },
              { key: "alert_onsets_scored", label: "scored", num: true },
              { key: "alert_onset_lift_300s", label: "trades in next 5 min / mean", num: true, fmt: (v) => fmt(v, 3) },
              { key: "alert_lift_null_q95", label: "random-time 95%", num: true, fmt: (v) => fmt(v, 3) },
              { key: "alert_lift_p_shift", label: "p", num: true, fmt: (v) => fmt(v, 3) },
              { key: "nw_t", label: "Hawkes vs Poisson t", num: true, fmt: (v) => fmt(v, 1) }]} />
            <p className="hmd-note">No. In the 5 minutes after an alert onset, trading is at its session average (ratios 1.00 to 1.03, no p-value below 0.05; the reference shifts all onsets together by random offsets, 2,000 times). Alerts last about a second because the kernel forgets within ~5 ms. The model is clearly better than Poisson at describing the next trades, but that does not make its alerts informative about the next minutes. One exploratory session, not pre-registered.</p>
            <p className="hmd-note">{L.l1.notes}</p>
          </>
        )}</div>
      </Panel>
      <Panel span={12} title="End-of-day burst alerts (daily job)"><Daily d={daily} /></Panel>
      <Panel span={12} title="Run it yourself"><RunHelp /></Panel>
    </div>
  );
}
