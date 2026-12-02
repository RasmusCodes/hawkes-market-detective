"""Command line: simulate, fit, list results, serve the API and terminal.

    hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 1000 --seed 1 --out events.csv
    hawkes-detective fit events.csv --T 1000 [--family exponential|power_law|poisson] [--bins 1]
    hawkes-detective results
    hawkes-detective serve [--port 8823]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hawkes-detective")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate")
    s.add_argument("--mu", type=float, default=0.5)
    s.add_argument("--alpha", type=float, default=0.6)
    s.add_argument("--beta", type=float, default=2.0)
    s.add_argument("--T", type=float, default=1000.0)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--out", default="-")
    f = sub.add_parser("fit")
    f.add_argument("events")
    f.add_argument("--T", type=float, required=True)
    f.add_argument("--family", default="exponential", choices=["exponential", "power_law", "poisson"])
    f.add_argument("--bins", type=int, default=1)
    sub.add_parser("results")
    v = sub.add_parser("serve")
    v.add_argument("--port", type=int, default=8823)
    v.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)

    if a.cmd == "simulate":
        from .kernels import ExpKernel
        from .simulate import simulate_hawkes_branching
        t = simulate_hawkes_branching(a.mu, ExpKernel(a.alpha, a.beta), a.T, np.random.default_rng(a.seed), burn_in=100).times
        text = "t\n" + "\n".join(f"{x:.9f}" for x in t) + "\n"
        if a.out == "-":
            sys.stdout.write(text)
        else:
            Path(a.out).write_text(text, encoding="utf-8")
            print(f"{t.size} events -> {a.out}")
    elif a.cmd == "fit":
        from . import univariate as U
        from .baseline import ConstantBaseline, PiecewiseBaseline
        t = np.loadtxt(a.events, delimiter=",", skiprows=1, ndmin=1)
        base = ConstantBaseline() if a.bins == 1 else PiecewiseBaseline(np.linspace(0, a.T, a.bins + 1))
        fit = U.fit_poisson(t, a.T, baseline=base) if a.family == "poisson" else U.fit_hawkes(t, a.T, family=a.family, baseline=base)
        print(json.dumps(fit.summary(), indent=1, default=float))
    elif a.cmd == "results":
        idx = Path(__file__).resolve().parents[2] / "results" / "index.json"
        for e in json.loads(idx.read_text(encoding="utf-8"))["experiments"]:
            print(f"{e['experiment_id']:24s} {e['verdict']}")
    elif a.cmd == "serve":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
