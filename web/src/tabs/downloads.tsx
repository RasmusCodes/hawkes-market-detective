/* Downloads: machine-readable outputs, every experiment record and every per-experiment table. */
import * as React from "react";
import { Dl, Ext, Panel, Table } from "../components/ui";
import { type Data, type Json, dataUrl } from "../data";
import { GH } from "./overview";

/** Table names of an experiment (overview.json experiments[i].tables), as CSV file names. */
function csvNames(e: Json): string[] | null {
  if (!Array.isArray(e.tables)) return null;
  return e.tables.filter((n: unknown) => typeof n === "string" && n).map((n: string) => n.replace(/\.csv$/i, "") + ".csv");
}

export function Downloads({ D }: { D: Data }) {
  const O = D.overview;
  const rows: Json[] = O.experiments.map((e: Json) => ({ ...e }));
  const listed = O.experiments.some((e: Json) => Array.isArray(e.tables));
  const groups = [...O.experiments].sort((a: Json, b: Json) => String(a.experiment_id).localeCompare(String(b.experiment_id)))
    .map((e: Json) => ({ e, files: csvNames(e) || [] }))
    .filter((g) => g.files.length);
  return (
    <div className="hmd-grid">
      <Panel span={12} title="Machine-readable outputs">
        <p>Every experiment record carries its protocol, data provenance (dataset hashes and licence classes), model version, git commit and timestamps. Schemas: <Ext href={GH + "docs/SCHEMAS.md"}>docs/SCHEMAS.md</Ext>.</p>
        <p><Dl href={dataUrl("results/index.json")}>index.json</Dl>{" · "}<Dl href={dataUrl("results/terminal_experiments.json")}>terminal_experiments.json</Dl>
          {" · "}<Ext href={GH + "project.json"}>project.json</Ext></p>
        <p>Live outputs: <Dl href={dataUrl("results/live/session_snapshot.json")}>session_snapshot.json</Dl>
          {" (the recorded session, aggregates only) · "}<Dl href={dataUrl("results/live/daily_alerts.json")}>daily_alerts.json</Dl>
          {" · "}<Dl href={dataUrl("results/live/daily_track.csv")}>daily_track.csv</Dl>
          {" · "}<Dl href={dataUrl("results/live/daily_alert_model.json")}>daily_alert_model.json</Dl>{" (frozen daily model)"}</p>
        <Table rows={rows} sortKey="experiment_id" dir={1} columns={[
          { key: "experiment_id", label: "experiment" }, { key: "title", label: "title", render: (r) => <span style={{ whiteSpace: "normal", display: "block", minWidth: "280px" }}>{r.title}</span> },
          { key: "result_kind", label: "kind" }, { key: "created_utc", label: "created (UTC)", fmt: (v) => String(v).replace("T", " ").slice(0, 16) },
          { key: "git_commit", label: "commit" },
          { key: "path", label: "record", render: (r) => <Dl href={dataUrl(`results/${r.path}`)}>result.json</Dl> }]} />
      </Panel>
      <Panel span={12} title="Tables of each experiment (CSV)">
        {!listed ? <p className="hmd-note">The list of tables is not in this export yet.</p> : (
          <>
            <p className="hmd-note">The tables behind every experiment record, grouped by experiment.</p>
            <div className="hmd-files">{groups.map(({ e, files }) => (
              <div key={e.experiment_id} className="hmd-filegroup">
                <h4>{e.experiment_id} <span>{e.title}</span></h4>
                <p>{files.map((f, i) => (
                  <React.Fragment key={f}>{i ? " · " : null}<Dl href={dataUrl(`results/experiments/${encodeURIComponent(e.experiment_id)}/${encodeURIComponent(f)}`)}>{f}</Dl></React.Fragment>
                ))}</p>
              </div>
            ))}</div>
          </>
        )}
      </Panel>
    </div>
  );
}
