"""Committed outputs follow their schemas, and the index matches the records on disk."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def _records():
    return sorted((RES / "experiments").glob("*/result.json"))


@pytest.mark.skipif(not (RES / "index.json").exists(), reason="no results")
def test_records_have_required_fields():
    schema = json.loads((ROOT / "schemas" / "experiment.schema.json").read_text(encoding="utf-8"))
    req = schema["required"]
    kinds = set(schema["properties"]["result_kind"]["enum"])
    for p in _records():
        r = json.loads(p.read_text(encoding="utf-8"))
        missing = [k for k in req if k not in r]
        assert not missing, (p, missing)
        assert r["schema"] == "hmd-result-1.0"
        assert r["result_kind"] in kinds
        assert r["experiment_id"] == p.parent.name
        for t in r["tables"]:
            assert (p.parent / t).exists(), (p, t)
        for d in r["data"]:
            assert "dataset" in d
            # no local absolute paths leak into published records
            assert ":\\" not in json.dumps(d) and "/Users/" not in json.dumps(d)


@pytest.mark.skipif(not (RES / "index.json").exists(), reason="no results")
def test_index_matches_records():
    idx = json.loads((RES / "index.json").read_text(encoding="utf-8"))
    ids = {e["experiment_id"] for e in idx["experiments"]}
    assert ids == {p.parent.name for p in _records()}
    qt = json.loads((RES / "terminal_experiments.json").read_text(encoding="utf-8"))
    assert len(qt) == len(ids)
    for e in qt:
        assert isinstance(e["oos"], bool) and e["verdict"]


def test_project_metadata():
    pj = json.loads((ROOT / "project.json").read_text(encoding="utf-8"))
    assert pj["id"] == "hawkes-market-detective" and pj["claims_tradable_edge"] is False
    for q in pj["research_questions"]:
        for eid in q["experiments"]:
            if (RES / "index.json").exists():
                assert (RES / "experiments" / eid / "result.json").exists(), eid
