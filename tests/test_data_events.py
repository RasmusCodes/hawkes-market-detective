"""Event construction: no look-ahead, listing dates respected, ITCH merging rules."""
import numpy as np
import pandas as pd

from hawkes_detective.data import events as E


def test_ewma_starts_at_listing_and_has_no_lookahead():
    idx = pd.bdate_range("2000-01-03", periods=400)
    rng = np.random.default_rng(0)
    r = pd.Series(rng.normal(0, 0.02, 400), index=idx)
    r.iloc[:150] = np.nan                      # not listed yet
    s = E.ewma_sigma(r, burn=60)
    assert s.iloc[:209].isna().all()           # 150 missing days + 59 burn-in returns
    assert s.iloc[209:].notna().all()
    # changing a future return never changes sigma on earlier days
    r2 = r.copy()
    r2.iloc[300] = 0.5
    s2 = E.ewma_sigma(r2, burn=60)
    pd.testing.assert_series_equal(s.iloc[:300], s2.iloc[:300])
    ev = E.large_move_events(pd.DataFrame({"x": r2}), k=2.5)
    assert ev["x"].iloc[300]                   # the shock is an event
    assert not ev["x"].iloc[:209].any()        # nothing before sigma exists


def test_events_use_previous_day_sigma():
    idx = pd.bdate_range("2001-01-01", periods=200)
    r = pd.Series(0.01, index=idx)
    r.iloc[150] = 0.2
    ev = E.large_move_events(pd.DataFrame({"x": r}), k=3.0)
    # the shock day is an event even though its own return inflates sigma_t (sigma_{t-1} is used)
    assert ev["x"].iloc[150] and ev["x"].sum() == 1
