"""Checks for shocks.py on synthetic data with known answers. Run: python test_shocks.py"""
import numpy as np
import pandas as pd

import shocks as S


def test_zscore_matches_explicit_window():
    x = pd.Series(np.random.default_rng(0).standard_normal(600))
    z = S.zscore(x)
    for i in (250, 400, 599):
        w = x.iloc[i - 250:i]
        assert abs((x.iloc[i] - w.mean()) / w.std(ddof=1) - z.iloc[i]) < 1e-12


def test_episodes_join_and_sides():
    idx = pd.bdate_range("2020-01-01", periods=40)
    z = pd.Series(0.0, index=idx)
    z.iloc[[3, 6, 20]] = -3          # 3 and 6 join (3 days apart), 20 is separate
    z.iloc[[7]] = 3                  # up shocks are counted separately
    e = S.episodes(z, 2.5)
    assert list(e.side) == ["down", "up", "down"]
    assert list(e.flagged_days) == [2, 1, 1]


def test_ex_ai_recovers_the_other_stocks():
    """Index of 3 stocks; removing the 2 'AI' names must leave the third one's return."""
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2021-01-01", periods=300)
    r = pd.DataFrame(rng.normal(0, .01, (300, 3)), index=idx, columns=["A", "B", "OTHER"])
    caps = 100 * (1 + r).cumprod() * [3, 2, 5]
    total = caps.sum(axis=1)
    spx = pd.DataFrame({"r_spx": total.pct_change(), "SPX_MCAP": total})   # no flows: index return = cap change
    member = pd.DataFrame(True, index=idx, columns=["A", "B"])
    ex, w = S.ex_ai_return(spx, r, caps, member)
    assert np.allclose(ex.iloc[1:], r["OTHER"].iloc[1:], atol=1e-12)
    assert np.allclose(w.iloc[1:], (caps[["A", "B"]].sum(axis=1) / total).shift(1).iloc[1:])


def test_non_members_are_not_removed():
    rng = np.random.default_rng(2)
    idx = pd.bdate_range("2021-01-01", periods=50)
    r = pd.DataFrame(rng.normal(0, .01, (50, 2)), index=idx, columns=["IN", "OUT"])
    caps = 100 * (1 + r).cumprod()
    spx = pd.DataFrame({"r_spx": caps["IN"].pct_change(), "SPX_MCAP": caps["IN"]})   # index holds only IN
    member = pd.DataFrame({"OUT": False}, index=idx)
    ex, w = S.ex_ai_return(spx, r, caps, member)
    assert np.allclose(ex.iloc[1:], r["IN"].iloc[1:]) and (w.iloc[1:] == 0).all()


def test_forbes_rigobon_removes_pure_volatility_effect():
    """y = beta x + e with x four times as volatile in 'shock' days: same link, higher raw rho."""
    import shock_correlation as C
    rng = np.random.default_rng(3)
    n = 400_000
    x_calm, x_shock = rng.normal(0, 1, n), rng.normal(0, 4, n)
    y_calm, y_shock = 0.5 * x_calm + rng.normal(0, 1, n), 0.5 * x_shock + rng.normal(0, 1, n)
    rho_calm = np.corrcoef(x_calm, y_calm)[0, 1]
    rho_shock = np.corrcoef(x_shock, y_shock)[0, 1]
    delta = x_shock.var() / x_calm.var() - 1
    assert rho_shock > rho_calm + 0.3                               # raw correlation jumps
    assert abs(C.forbes_rigobon(rho_shock, delta) - rho_calm) < 0.005   # adjusted recovers the calm value


def test_fisher_interval_known_case():
    import shock_correlation as C
    lo, hi = C.fisher_ci(0.80, 8)                                    # worked example in the calculations doc
    assert abs(lo - 0.21) < 0.01 and abs(hi - 0.96) < 0.01


def test_alphabet_company_cap_counted_once():
    idx = pd.bdate_range("2021-01-01", periods=3)
    m = pd.DataFrame({"GOOGL": [100.0, 110, 120], "GOOG": [100.0, 110, 60]}, index=idx)   # last day: class-level
    out = S.count_share_classes_once(m)
    assert list(out.GOOG) == [0.0, 0.0, 60.0] and list(out.GOOGL) == [100.0, 110, 120]


def test_holiday_rows_do_not_drop_the_next_day(tmp=None):
    import tempfile
    from pathlib import Path
    d = Path(tempfile.mkdtemp())
    idx = pd.to_datetime(["2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"])   # 26th = holiday
    pd.DataFrame({"A": [100, 101, None, 102.01]}, index=idx).rename_axis("date").to_csv(d / "basket_tr_x.csv")
    pd.DataFrame({"A": [1.0, 1, None, 1]}, index=idx).rename_axis("date").to_csv(d / "basket_mcap_x.csv")
    pd.DataFrame({"SPXT": [10, 10.1, None, 10.201], "SPX_MCAP": [5.0, 5, 5, 5]}, index=idx).rename_axis("date").to_csv(d / "spx_x.csv")
    pd.DataFrame({"ticker": ["A"], "start": ["2000-01-01"], "end": [""]}).to_csv(d / "sp500_membership_x.csv", index=False)
    r, mcap, spx, memb, files = S.load(d)
    assert list(r.index.day) == [25, 27] and np.allclose(r["A"], [0.01, 0.01]) and np.allclose(spx.r_spx, [0.01, 0.01])


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
