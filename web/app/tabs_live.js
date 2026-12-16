// @ts-check
/** Live tab: a recorded live session (static site) or the running session (local API), plus end-of-day alerts. */
import { plot, plotDiv, theme } from "./charts.js?v=111529ed64";
import { badge, fmt, h, int, kpi, panel, pct, segmented, table } from "./ui.js?v=111529ed64";

const LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const hms = (t) => new Date(t * 1000).toISOString().slice(11, 19);
const iso = (t) => new Date(t * 1000).toISOString();
const shortStream = (s) => s.replace("coinbase:", "Coinbase ").replace("kraken:", "Kraken ");

/** Fetch JSON from the local API, or null when it is not there. */
async function api(path) {
  if (!LOCAL) return null;
  try {
    const r = await fetch(path, { cache: "no-store" });
    return r.ok ? r.json() : null;
  } catch (e) { return null; }
}

/** Streams in a fixed order (by name), so KPIs, picker and tables line up. */
function ordered(snap) {
  if (snap?.streams) snap.streams = [...snap.streams].sort((a, b) => a.stream.localeCompare(b.stream));
  return snap;
}

export function live(root, D) {
  const L = D.live || {};
  let S = ordered(L.session || null);     // snapshot, schema hmd-live-1.0
  let streaming = false, es = /** @type {EventSource|null} */ (null);
  let sel = S?.streams?.[0]?.stream || null;

  const head = h("div");
  const strip = h("div.hmd-kpis");
  const pickBox = h("div");
  const pCount = plotDiv("tall"), pRatio = plotDiv(), pBlocks = plotDiv(), pPar = plotDiv();
  const alertBox = h("div"), liftBox = h("div"), dailyBox = h("div");

  root.append(h("div.hmd-grid",
    panel(12, "Live event-intensity monitor", head, strip),
    panel(12, null, h("div.hmd-controls", pickBox)),
    panel(12, "Trades per 5 s and the model's expectation (last hour of the session)", pCount,
      h("p.hmd-note", "Bars: merged trades per 5 seconds. Line: the expected count from the parameters in force at that moment, computed from past trades only. Markers: alert onsets. The fitted kernels forget within milliseconds, so the expectation is almost flat at the 5-second scale: the clustering is real but very short-lived.")),
    panel(6, "Intensity / mean rate at the sampling instants (log scale)", pRatio,
      h("p.hmd-note", "The alert rule watches this ratio on a 1-second grid: an alert opens at 3 and closes at 1.5, with a 60-second cooldown.")),
    panel(6, "Out-of-sample score per 5-minute block", pBlocks,
      h("p.hmd-note", "Log-likelihood of the refitted Hawkes model minus the Poisson model on each block, scored with the parameters adopted before the block began.")),
    panel(6, "Refitted parameters (every 15 min on the trailing hour)", pPar,
      h("p.hmd-note", "Branching ratio with ±2 standard errors, and the mean lag 1/β of the exponential kernel.")),
    panel(6, "Alerts (selected stream)", alertBox),
    panel(12, "Do alerts precede busier minutes?", liftBox),
    panel(12, "End-of-day burst alerts (daily job)", dailyBox),
    panel(12, "Run it yourself", runHelp())));

  function drawHead() {
    if (!S) { head.replaceChildren(h("p", "No live session recorded yet.")); return; }
    const srcs = (S.sources || []).map((s) => s.description).join("; ");
    const mode = streaming ? badge("yes", "streaming") : badge("info", S.mode === "live" ? "live, recorded" : S.mode);
    head.replaceChildren(
      h("p", mode, " ", h("b", S.session), streaming ? " · running now on this machine" :
        ` · ${String(S.started_utc).replace("T", " ").slice(0, 16)} to ${String(S.ended_utc || "").replace("T", " ").slice(11, 16)} UTC`),
      h("p.hmd-note", S.label_note, " Sources: ", srcs, "."),
      !streaming && LOCAL ? h("p.hmd-note", "No running session found on this machine; showing the recorded one. Start one with ",
        h("code", "hawkes-detective live run --serve"), ".") : null);
    const st = S.streams || [];
    const blocks = st.reduce((a, s) => a + (s.prequential?.blocks || 0), 0);
    const better = st.reduce((a, s) => a + Math.round((s.prequential?.share_blocks_positive || 0) * (s.prequential?.blocks || 0)), 0);
    const fits = [...new Set(st.map((s) => s.n_fits))];
    strip.replaceChildren(
      kpi(int(S.n_events), "merged trades"), kpi(String(st.length), "streams"),
      kpi(int(S.data_quality?.n_gap_records ?? 0), "data-gap records"),
      kpi(fits.length === 1 ? String(fits[0]) : st.map((s) => s.n_fits).join(" / "), "refits per stream"),
      kpi(`${better}/${blocks}`, "blocks where Hawkes beat Poisson"),
      kpi(int(st.reduce((a, s) => a + (s.n_alerts || 0), 0)), "alerts, all streams"));
  }

  function drawPicker() {
    const st = S?.streams || [];
    if (!st.length) { pickBox.replaceChildren(); return; }
    if (!st.some((s) => s.stream === sel)) sel = st[0].stream;
    pickBox.replaceChildren(h("div.hmd-ctl", h("label", h("span", "stream")),
      segmented(st.map((s) => [s.stream, shortStream(s.stream)]), sel, (v) => { sel = v; drawStream(); })));
  }

  async function drawStream() {
    const s = (S?.streams || []).find((x) => x.stream === sel);
    if (!s) return;
    const t = theme(root.closest(".hmd"));
    const tr = s.trace || { t: [] };
    const x = tr.t.map(iso);
    const step = tr.step_s || 5, hz = tr.horizon_s || 60;
    const al = (s.alerts || []).filter((a) => tr.t.length && a.start >= tr.t[0]);
    await plot(pCount, [
      { x, y: tr.count, type: "bar", name: `trades per ${step} s`, marker: { color: t.muted }, opacity: 0.55 },
      { x, y: tr.expected_next.map((v) => (v * step) / hz), mode: "lines", name: "expected (model)", line: { color: t.acc, width: 1.6 } },
      { x: al.map((a) => iso(a.start)), y: al.map(() => Math.max(...tr.count, 1) * 1.05), mode: "markers", name: "alert onset",
        marker: { symbol: "triangle-down", size: 9, color: t.warn }, hovertext: al.map((a) => `peak ratio ${fmt(a.peak_ratio, 1)}, ${a.duration} s`), hoverinfo: "x+text" },
    ], { bargap: 0, xaxis: { type: "date" }, yaxis: { title: { text: "trades" } } });
    await plot(pRatio, [
      { x, y: tr.ratio, mode: "lines", name: "λ / mean rate", line: { color: t.acc, width: 1 } },
      { x: [x[0], x[x.length - 1]], y: [s.alert_rule?.enter ?? 3, s.alert_rule?.enter ?? 3], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
    ], { xaxis: { type: "date" }, yaxis: { type: "log", dtick: 1, title: { text: "ratio" } } });
    const sc = s.scores || [];
    await plot(pBlocks, [{ x: sc.map((b) => iso(b.block_start)), y: sc.map((b) => b.ll_hawkes - b.ll_poisson), type: "bar",
      marker: { color: sc.map((b) => (b.ll_hawkes - b.ll_poisson > 0 ? t.acc : t.bad)) }, name: "gain",
      hovertext: sc.map((b) => `${b.n_events} trades, params v${b.params_version}`), hoverinfo: "x+y+text" }],
    { xaxis: { type: "date" }, yaxis: { title: { text: "log-likelihood gain (nats)" } }, showlegend: false,
      title: `Newey-West t = ${fmt(s.prequential?.nw_t, 1)} over ${s.prequential?.blocks} blocks` });
    const ph = s.params_history || [];
    await plot(pPar, [
      { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => p.alpha), mode: "lines+markers", name: "branching ratio",
        error_y: { type: "data", array: ph.map((p) => 2 * (p.se_alpha || 0)), visible: true, color: t.acc }, line: { color: t.acc } },
      { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => 1000 * p.mean_lag_s), mode: "lines+markers", name: "mean lag (ms)", yaxis: "y2", line: { color: t.series[1], dash: "dot" } },
    ], { xaxis: { type: "date" }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" },
      yaxis2: { title: { text: "mean lag (ms)" }, overlaying: "y", side: "right", rangemode: "tozero" } });
    const rows = [...(s.alerts || [])].reverse().slice(0, 100);
    alertBox.replaceChildren(
      h("p.hmd-note", `${int(s.n_alerts)} alerts; median duration ${fmt(median(rows.map((a) => a.duration)), 0)} s. Latest first.`),
      table(rows, [
        { key: "start", label: "onset (UTC)", fmt: (v) => hms(v) }, { key: "duration", label: "duration (s)", num: true, fmt: (v) => fmt(v, 0) },
        { key: "peak_ratio", label: "peak ratio", num: true, fmt: (v) => fmt(v, 1) }, { key: "n_events", label: "trades", num: true },
        { key: "params_version", label: "params", num: true, fmt: (v) => `v${v}` }]));
  }

  function drawLift() {
    const r = L.l1?.by_stream || [];
    if (!r.length) { liftBox.replaceChildren(h("p.hmd-note", "No session report yet (scripts/live_report.py).")); return; }
    liftBox.replaceChildren(
      table(r, [
        { key: "stream", label: "stream", fmt: (v) => shortStream(v) }, { key: "alerts", label: "alerts", num: true },
        { key: "alert_onsets_scored", label: "scored", num: true },
        { key: "alert_onset_lift_300s", label: "trades in next 5 min / mean", num: true, fmt: (v) => fmt(v, 3) },
        { key: "alert_lift_null_q95", label: "random-time 95%", num: true, fmt: (v) => fmt(v, 3) },
        { key: "alert_lift_p_shift", label: "p", num: true, fmt: (v) => fmt(v, 3) },
        { key: "nw_t", label: "Hawkes vs Poisson t", num: true, fmt: (v) => fmt(v, 1) }]),
      h("p.hmd-note", "No. In the 5 minutes after an alert onset, trading is at its session average (ratios 1.00 to 1.03, no p-value below 0.05; the reference shifts all onsets together by random offsets, 2,000 times). Alerts last about a second because the kernel forgets within ~5 ms. The model is clearly better than Poisson at describing the next trades, but that does not make its alerts informative about the next minutes. One exploratory session, not pre-registered."),
      h("p.hmd-note", L.l1.notes));
  }

  function drawDaily() {
    const d = L.daily;
    if (!d) { dailyBox.replaceChildren(h("p.hmd-note", "No end-of-day run yet (hawkes-detective live daily).")); return; }
    const tr = d.track_record || {};
    dailyBox.replaceChildren(
      h("p", badge("info", "live"), " Forecast for the session after ", h("b", d.as_of), ": probability of a burst day (|return| above the stock's training 97.5% quantile)."),
      h("div.hmd-kpis",
        kpi(String(d.n_alerts_hawkes), "Hawkes alerts"), kpi(String(d.n_alerts_ewma_t), "EWMA-t alerts"),
        kpi(int(tr.rows), "track-record rows"), kpi(int(tr.rows_with_outcome), "with known outcome"),
        kpi(tr.hawkes_alerts_scored ? `${tr.hawkes_alert_hits}/${tr.hawkes_alerts_scored}` : "–", "Hawkes alert hits"),
        kpi(tr.ewma_alerts_scored ? `${tr.ewma_alert_hits}/${tr.ewma_alerts_scored}` : "–", "EWMA-t alert hits")),
      table(d.stocks, [
        { key: "stock", label: "stock" },
        { key: "p_hawkes", label: "P(burst), Hawkes", num: true, fmt: (v) => pct(v, 1) },
        { key: "threshold_hawkes", label: "alert above", num: true, fmt: (v) => pct(v, 1) },
        { key: "alert_hawkes", label: "alert", render: (r) => (r.alert_hawkes ? badge("mixed", "alert") : "–") },
        { key: "p_ewma_t", label: "P(burst), EWMA-t", num: true, fmt: (v) => pct(v, 1) },
        { key: "threshold_ewma_t", label: "alert above", num: true, fmt: (v) => pct(v, 1) },
        { key: "alert_ewma_t", label: "alert", render: (r) => (r.alert_ewma_t ? badge("mixed", "alert") : "–") }], { sortKey: "p_hawkes", dir: -1 }),
      h("p.hmd-note", `Model frozen on 2000-2012 (${d.source_experiment}); thresholds are the training 90th percentiles. ${d.data_source}. The research found the Hawkes alert no more precise than the EWMA-t alert, so this board is a running out-of-sample check, not a signal. Each run appends to results/live/daily_track.csv and fills in outcomes once the next session is known.`));
  }

  function drawAll() { drawHead(); drawPicker(); drawStream(); drawLift(); drawDaily(); }
  drawAll();

  // A session running on this machine (hawkes-detective live run --serve): stream status, refresh charts every 15 s.
  (async () => {
    const st = await api("/api/live/status");
    if (!st || !st.running || !root.isConnected) return;
    const snap = await api("/api/live/snapshot");
    if (snap) { S = ordered(snap); streaming = true; drawAll(); }
    const daily = await api("/api/live/daily");
    if (daily) { L.daily = daily; drawDaily(); }
    es = new EventSource("/api/live/stream");
    let last = Date.now();
    es.onmessage = async (ev) => {
      if (!root.isConnected) { es?.close(); return; }
      const msg = JSON.parse(ev.data);
      strip.replaceChildren(...msg.streams.map((s) => kpi(
        `${fmt(s.rate_last_minute, 2)}/s${s.alert_active ? " ⚑" : ""}`,
        `${shortStream(s.stream)} · ${int(s.n_events)} trades · ratio ${fmt(s.ratio_now, 2)} · v${s.params_version ?? "–"}`)));
      if (Date.now() - last > 15000) {
        last = Date.now();
        const fresh = await api("/api/live/snapshot");
        if (fresh && root.isConnected) { S = ordered(fresh); drawPicker(); drawStream(); }
      }
    };
    es.onerror = () => { if (!root.isConnected) es?.close(); };
  })();
}

function median(v) {
  const a = v.filter((x) => typeof x === "number" && isFinite(x)).sort((x, y) => x - y);
  if (!a.length) return NaN;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

function runHelp() {
  const cmd = (s) => h("pre.hmd-eq", s);
  return h("div",
    h("p", "The site is static, so this tab shows a recorded session. On your own machine the same engine runs on the live feeds (public WebSockets, no API key) and this tab updates every second:"),
    cmd('pip install -e ".[live,api]"\nhawkes-detective live run --serve            # Coinbase BTC-USD, ETH-USD; open http://127.0.0.1:8823/#live\nhawkes-detective live run --kraken BTC/USD --duration 7200\nhawkes-detective live replay --day 20191230 --speed 60   # recorded ITCH day through the live engine (historical)\nhawkes-detective live synthetic --alpha 0.6 --beta 2     # known parameters (synthetic)\nhawkes-detective live daily                                # end-of-day burst alerts after the close'),
    h("p.hmd-note", "Every event is stored in SQLite (WAL); parameters are refitted in a worker thread and adopted only at the next 5-minute block, so every score is out of sample. Raw trades never leave your machine; the snapshot and the records carry aggregates only. Architecture: docs/LIVE.md."));
}
