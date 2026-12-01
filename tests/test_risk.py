import numpy as np
import pandas as pd
import pytest

from src.finance.risk import STATUS_LIMITED, STATUS_NA, STATUS_OK, portfolio_returns, risk_stats


def make_returns(n=80, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.normal(0, 0.01, n)
    return pd.DataFrame({"A": base + rng.normal(0, 0.005, n),
                         "B": 0.5 * base + rng.normal(0, 0.01, n),
                         "C": rng.normal(0, 0.012, n)})


W = pd.Series({"A": 0.4, "B": 0.3, "C": 0.2})     # còn 10% tiền mặt


def test_rc_sums_to_portfolio_vol_and_matches_series_std():
    R = make_returns()
    r = risk_stats(R, W, window=60)
    assert r.status == STATUS_OK
    assert r.rc.sum() == pytest.approx(r.port_vol_daily)
    assert r.rc_pct.sum() == pytest.approx(1.0)
    series = portfolio_returns(R.tail(60), W)
    assert r.port_vol_daily == pytest.approx(series.std(ddof=1))
    assert r.diversification_ratio >= 1.0
    assert np.allclose(np.diag(r.corr.values), 1.0)


def test_perfectly_correlated_assets_have_no_diversification():
    R = make_returns()
    R["B"] = 2 * R["A"]
    r = risk_stats(R[["A", "B"]], pd.Series({"A": 0.5, "B": 0.5}), window=60)
    assert r.diversification_ratio == pytest.approx(1.0)
    assert r.avg_corr == pytest.approx(1.0)
    assert r.high_pairs and r.high_pairs[0][:2] == ("A", "B")


def test_single_asset():
    r = risk_stats(make_returns()[["A"]], pd.Series({"A": 0.8}), window=60)
    assert r.avg_corr is None
    assert r.diversification_ratio == pytest.approx(1.0)


def test_data_status_thresholds():
    R = make_returns(60)
    assert risk_stats(R, W, window=60).status == STATUS_OK
    R1 = R.copy(); R1.iloc[:20, 1] = np.nan          # còn 40/60 = 67%
    assert risk_stats(R1, W, window=60).status == STATUS_LIMITED
    R2 = R.copy(); R2.iloc[:25, 1] = np.nan          # còn 35/60 = 58%
    r2 = risk_stats(R2, W, window=60)
    assert r2.status == STATUS_NA and r2.port_vol_daily is None


def test_high_pairs_need_meaningful_weights():
    R = make_returns()
    R["B"] = R["A"] * 1.0
    w = pd.Series({"A": 0.9, "B": 0.05})              # B dưới 10% -> không cảnh báo cặp
    assert risk_stats(R[["A", "B"]], w, window=60).high_pairs == []