import numpy as np
import pandas as pd
import pytest

from src.finance.stress import betas, market_stress, scenario_loss, sector_stress


def test_reference_example_7_9_percent():
    w = pd.Series({"A": 0.4, "B": 0.3, "C": 0.3})
    shocks = pd.Series({"A": -0.10, "B": -0.08, "C": -0.05})
    assert scenario_loss(w, shocks) == pytest.approx(0.079)


def test_beta_of_scaled_series_is_scale():
    rng = np.random.default_rng(0)
    m = pd.Series(rng.normal(0, 0.01, 300), index=pd.date_range("2025-01-01", periods=300))
    ret = pd.DataFrame({"A": 2 * m, "B": 0.5 * m})
    b = betas(ret, m, ["A", "B"], window=250, min_obs=150)
    assert b["A"] == pytest.approx(2.0) and b["B"] == pytest.approx(0.5)


def test_beta_missing_when_too_few_observations():
    m = pd.Series(np.random.default_rng(1).normal(0, 0.01, 300), index=pd.date_range("2025-01-01", periods=300))
    ret = pd.DataFrame({"A": m}); ret.iloc[:200] = np.nan
    assert np.isnan(betas(ret, m, ["A"], window=250, min_obs=150)["A"])


def test_market_stress_flags_assumed_beta():
    w = pd.Series({"A": 0.5, "B": 0.3})
    losses, pbeta, assumed = market_stress(w, pd.Series({"A": 2.0, "B": np.nan}), drops=(0.10,))
    assert losses[0.10] == pytest.approx(0.5 * 2.0 * 0.10 + 0.3 * 1.0 * 0.10)
    assert assumed == ["B"] and pbeta == pytest.approx(1.3)


def test_sector_stress_hits_the_concentrated_sector():
    w = pd.Series({"A": 0.5, "B": 0.3, "C": 0.2})
    res = sector_stress(w, {"A": "Ngân hàng", "B": "Ngân hàng", "C": "Công nghệ"}, drop=0.15)
    assert res.index[0] == "Ngân hàng" and res.iloc[0] == pytest.approx(0.12)
    assert res["Công nghệ"] == pytest.approx(0.03)