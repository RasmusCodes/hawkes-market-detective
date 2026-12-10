"""Re-running the pipeline on unchanged inputs must leave every output byte for byte as it was."""
import importlib.util
import shutil
from pathlib import Path

import pandas as pd

from hawkes_detective import export

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_write_experiment_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "RESULTS", tmp_path)
    args = dict(experiment_id="HMD-T1-TEST", title="t", question="T1", result_kind="synthetic", oos=False, datasets=[],
                parameters={"a": 1}, metrics={"x": 0.5, "n": 3}, verdict="v", tables={"tab": pd.DataFrame({"a": [1.5, 2.25]})},
                synthetic=True)
    export.write_experiment(**args)
    first = _snapshot(tmp_path)
    # a later run with another timestamp and commit but identical results changes nothing
    monkeypatch.setattr(export, "utc_now", lambda: "2099-01-01T00:00:00+00:00")
    monkeypatch.setattr(export, "git_commit", lambda: "fffffff")
    export.write_experiment(**args)
    assert _snapshot(tmp_path) == first
    # a real change is written, with the new timestamp
    export.write_experiment(**{**args, "metrics": {"x": 0.6, "n": 3}})
    rec = (tmp_path / "experiments" / "HMD-T1-TEST" / "result.json").read_text(encoding="utf-8")
    assert '"x": 0.6' in rec and "2099-01-01" in rec
    assert "2099-01-01" in (tmp_path / "index.json").read_text(encoding="utf-8")


def _load_stamp_module():
    spec = importlib.util.spec_from_file_location("stamp_web_version", ROOT / "scripts" / "stamp_web_version.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_stamp_script_is_idempotent(tmp_path):
    mod = _load_stamp_module()
    web = tmp_path / "web"
    shutil.copytree(ROOT / "web" / "app", web / "app")
    (web / "data").mkdir(parents=True)
    for p in (ROOT / "web" / "data").glob("*.json"):
        shutil.copyfile(p, web / "data" / p.name)
    shutil.copyfile(ROOT / "web" / "index.html", web / "index.html")
    state = tmp_path / "state.json"
    v1 = mod.main(web, state)
    before = _snapshot(web)
    assert mod.main(web, state) == v1                    # unchanged content: same stamp, no file touched
    assert _snapshot(web) == before
    assert mod.stamps_in_files(web) == {v1}
    with open(web / "app" / "ui.js", "a", encoding="utf-8") as f:
        f.write("\n// edit\n")
    v2 = mod.main(web, state)                            # a real edit gets a new stamp everywhere
    assert v2 != v1 and mod.stamps_in_files(web) == {v2}


def test_committed_stamp_record_matches_web():
    mod = _load_stamp_module()
    import json
    st = json.loads((ROOT / "scripts" / "web_stamp.json").read_text(encoding="utf-8"))
    assert st["content_sha256"] == mod.content_hash(ROOT / "web")
    assert mod.stamps_in_files(ROOT / "web") == {st["stamp"]}
