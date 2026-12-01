import numpy as np
import pandas as pd
import pytest

from src.finance.liquidity import (liquidity_profile, liquidity_scenarios, status_flags, volume_profile)


def test_worked_example():
    # A: 1000 cp, 500 cp/ngày, phi = 20% -> 10 ngày; B: 100 cp, 1000 cp/ngày -> 0,5 ngày; giá trị bằng nhau
    values = pd.Series({"A": 1e6, "B": 1e6}); q = pd.Series({"A": 1000.0, "B": 100.0})
    vol = pd.Series({"A": 500.0, "B": 1000.0})
    L = liquidity_profile(values, q, vol, phi=0.2)
    assert L.days["A"] == pytest.approx(10) and L.days["B"] == pytest.approx(0.5)
    assert L.curve[1] == pytest.approx(0.55)              # (0,1 + 1) / 2
    assert (L.k50, L.k90, L.k100) == (1.0, 8.0, 10.0)
    assert L.weighted_days == pytest.approx(5.25)


def test_zero_volume_means_cannot_liquidate():
    values = pd.Series({"A": 1e6, "B": 1e6}); q = pd.Series({"A": 1000.0, "B": 100.0})
    L = liquidity_profile(values, q, pd.Series({"A": 500.0, "B": 0.0}))
    assert np.isinf(L.k100) and np.isinf(L.days["B"])
    assert L.k50 < np.inf


def test_scenarios_scale_with_size_and_liquidity():
    values = pd.Series({"A": 1e6}); q = pd.Series({"A": 1000.0}); vol = pd.Series({"A": 500.0})
    t = liquidity_scenarios(values, q, vol, phis=(0.2,), size_mults=(1, 10), vol_mults=(1.0, 0.5))
    k100 = t.set_index(["size_mult", "vol_mult"])["k100"]
    assert k100[(1, 1.0)] == 10 and k100[(10, 1.0)] == 100 and k100[(1, 0.5)] == 20


def test_volume_profile_counts_zeros_after_listing_only():
    idx = pd.bdate_range("2026-01-05", periods=30)
    vol = pd.DataFrame({"A": [100.0] * 30, "NEW": [np.nan] * 20 + [100.0] * 10}, index=idx)
    vol.loc[idx[-12:], "A"] = 0.0                          # 12 phiên không giao dịch
    p = volume_profile(vol, window=20)
    assert p.loc["A", "vol_median"] == 0 and p.loc["A", "non_trading_sessions"] == 12
    assert p.loc["A", "vol_median_trading"] == 100
    assert p.loc["NEW", "n_obs"] == 10 and p.loc["NEW", "non_trading_sessions"] == 0   # chưa niêm yết: không tính 0


def test_status_flags():
    f = status_flags(pd.Series({"A": -0.069, "B": 0.0, "C": 0.01}), pd.Series({"A": 1000, "B": 0, "C": 10}),
                     pd.Series({"A": 1000, "B": 1000, "C": 1000}))
    assert f["A"] == ["Nghi chạm sàn"]
    assert f["B"] == ["Không giao dịch phiên gần nhất"]
    assert f["C"] == ["Khối lượng thấp bất thường"]