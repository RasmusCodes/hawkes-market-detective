"""Run the pre-registered studies. Each writes results/experiments/<ID>/result.json + CSV tables.

    python scripts/run_research.py itch          # Q1 trades + mid, Q2, X1, Q3/X3 intraday, X2 direction, Q5 BX
    python scripts/run_research.py itch-network  # Q4 intraday network (slow: placebo refits)
    python scripts/run_research.py daily         # Q1-Q5 daily, direction and alerts
    python scripts/run_research.py edgar         # news, earnings and credit events
    python scripts/run_research.py synthetic     # validation studies with known answers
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
    try:
        from hawkes_detective.research import daily_studies as Dd
        studies.update({"q1-daily": Dd.run_q1, "q2-daily": Dd.run_q2, "q3-daily": Dd.run_q3, "q4-daily": Dd.run_q4,
                        "q5-daily": Dd.run_q5, "x2-daily": Dd.run_direction, "x3-daily": Dd.run_alerts})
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
