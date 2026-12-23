"""Run the pre-registered studies. Each writes results/experiments/<ID>/result.json + CSV tables.

    python scripts/run_research.py itch          # Q1 trades + mid, Q2, X1, Q3/X3 intraday, X2 direction, Q5 BX
    python scripts/run_research.py itch-network  # Q4 intraday network (slow: placebo refits)
    python scripts/run_research.py m-validate    # addendum 1: validate the fast placebo on 2019-12-30 first
    python scripts/run_research.py itch-days     # addendum 1: M1-M7, X1-X3 on seven days (HMD_JOBS workers)
    python scripts/run_research.py daily         # Q1-Q5 daily, direction and alerts
    python scripts/run_research.py daily-model   # freeze the daily alert model for live use (results/live/)
    python scripts/run_research.py edgar         # news, earnings and credit events
    python scripts/run_research.py synthetic     # validation studies with known answers
    python scripts/run_research.py robustness    # R1-R4, added 2026-12-22 (not pre-registered; build_data crsp-extra)
    python scripts/run_research.py <study> ...   # individual studies, e.g. q1-trades q2 x1
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _write_daily_model(model: dict) -> None:
    import json
    p = ROOT / "results" / "live" / "daily_alert_model.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(model, indent=1) + "\n"
    if not p.exists() or p.read_text(encoding="utf-8") != text:
        p.write_text(text, encoding="utf-8")
    print(f"   daily alert model -> {p.relative_to(ROOT)} (self-check max |diff| {model['self_check_max_abs_diff']:.2e})")


def _summary(v: dict) -> str:
    keep = {k: v[k] for k in v if k != "links"}
    rows = [f"  {r['link']:10s} obs {r['observed']:.5f} (published {r['published_observed']:.5f})  q95 slow "
            f"{r['slow_q95']:.6f} (published {r['published_q95']:.6f}) fast {r['fast_q95']:.6f}  max diff / obs "
            f"{r['max_diff_over_observed']:.4f}  pass {r['passes']}" for r in v["links"]]
    return "\n".join([str(keep)] + rows)


def main():
    from hawkes_detective.research import itch_studies as I

    studies = {
        "q1-trades": lambda: I.run_q1("trades"),
        "q1-mid": lambda: I.run_q1("mid"),
        "q2": I.run_q2,
        "x1": I.run_baseline_misspec,
        "q3-itch": I.run_q3_intraday,
        "x3-itch": I.run_alerts_intraday,
        "x2-itch": I.run_direction_intraday,
        "q5-bx": I.run_q5_bx,
        "q4-itch": I.run_q4_intraday,
    }
    groups = {"itch": ["q1-trades", "q1-mid", "q2", "x1", "q3-itch", "x3-itch", "x2-itch", "q5-bx"],
              "itch-network": ["q4-itch"]}
    from hawkes_detective.research import itch_multiday as Mu   # pre-registration addendum 1 (seven days)
    studies.update({"m-validate": lambda: print(_summary(Mu.validate_fast_placebo())),
                    "m1-trades": lambda: Mu.run_m1("trades"), "m1-mid": lambda: Mu.run_m1("mid"),
                    "m2": Mu.run_m2, "m3": Mu.run_m3, "m4": Mu.run_m4, "m5": Mu.run_m5, "m6": Mu.run_m6,
                    "m7": Mu.run_m7, "x1-days": Mu.run_x1, "x2-days": Mu.run_x2, "x3-days": Mu.run_x3})
    groups["itch-days"] = ["m1-trades", "m1-mid", "m2", "m3", "m5", "m7", "x1-days", "x2-days", "x3-days", "m4", "m6"]
    from hawkes_detective.research import robustness as Rb      # robustness studies (2026-12-22, not pre-registered)
    studies.update({"r1": Rb.run_r1, "r2": Rb.run_r2, "r3-itch": Rb.run_r3_itch, "r3-daily": Rb.run_r3_daily,
                    "r4-itch": Rb.run_r4_itch, "r4-daily": Rb.run_r4_daily})
    groups["robustness"] = ["r1", "r2", "r3-itch", "r3-daily", "r4-itch", "r4-daily"]
    try:
        from hawkes_detective.research import daily_studies as Dd
        studies.update({"q1-daily": Dd.run_q1, "q2-daily": Dd.run_q2, "q3-daily": Dd.run_q3, "q4-daily": Dd.run_q4,
                        "q5-daily": Dd.run_q5, "x2-daily": Dd.run_direction, "x3-daily": Dd.run_alerts,
                        "daily-model": lambda: _write_daily_model(Dd.daily_alert_model())})
        groups["daily"] = ["q1-daily", "q2-daily", "q3-daily", "x3-daily", "x2-daily", "q5-daily", "q4-daily"]
    except ImportError:
        pass
    try:
        from hawkes_detective.research import edgar_studies as Ed
        studies.update({"x4-edgar": Ed.run_all})
        groups["edgar"] = ["x4-edgar"]
    except ImportError:
        pass
    try:
        from hawkes_detective.research import synthetic_studies as Sy
        studies.update({"s-all": Sy.run_all})
        groups["synthetic"] = ["s-all"]
    except ImportError:
        pass
    todo = []
    for a in sys.argv[1:] or ["itch"]:
        todo += groups.get(a, [a])
    for name in todo:
        t0 = time.time()
        print(f"== {name}", flush=True)
        studies[name]()
        print(f"   done {name} in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
