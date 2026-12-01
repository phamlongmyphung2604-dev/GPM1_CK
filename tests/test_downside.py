import math
from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from src.finance.downside import (drawdown_stats, historical_var_es, kupiec_test, parametric_var,
                                  rolling_var_backtest, value_path, worst_k_session_loss)
from src.finance.risk import STATUS_NA, STATUS_OK


def test_var_es_known_sample():
    # 101 điểm cách đều từ -5% đến +5%: phân vị 5% = -4,5%; đuôi gồm 6 điểm trung bình -4,75%
    r = pd.Series(np.linspace(-0.05, 0.05, 101))
    out = historical_var_es(r, 0.95, window=101)
    assert out.status == STATUS_OK
    assert out.var == pytest.approx(0.045)
    assert out.es == pytest.approx(0.0475)
    assert out.es >= out.var


def test_var_insufficient_data():
    assert historical_var_es(pd.Series(np.zeros(50)), window=250).status == STATUS_NA


def test_parametric_var_uses_same_window():
    r = pd.Series([-0.01, 0.01] * 125 + [0.5] * 10)
    expected = NormalDist().inv_cdf(0.95) * r.tail(250).std(ddof=1)
    assert parametric_var(r, 0.95, 250) == pytest.approx(expected)


def test_kupiec():
    lr, p = kupiec_test(50, 1000, 0.05)           # đúng tần suất kỳ vọng
    assert lr == pytest.approx(0.0, abs=1e-9) and p == pytest.approx(1.0)
    lr, p = kupiec_test(100, 1000, 0.05)          # vượt gấp đôi
    assert lr > 3.84 and p < 0.05


def test_rolling_backtest_exceedance_rate_close_to_5pct():
    r = pd.Series(np.random.default_rng(1).normal(0, 0.01, 1500))
    bt = rolling_var_backtest(r, window=250)
    assert len(bt) == 1250
    assert 0.03 < bt["exceed"].mean() < 0.07


def test_drawdown_examples():
    V = pd.Series([100, 120, 90, 120], index=pd.date_range("2026-01-01", periods=4))
    d = drawdown_stats(V)
    assert d.mdd == pytest.approx(-0.25) and d.current == 0 and d.recovery_sessions == 1
    V2 = pd.Series([100, 120, 90, 100], index=pd.date_range("2026-01-01", periods=4))
    d2 = drawdown_stats(V2)
    assert d2.recovery_sessions is None and d2.current == pytest.approx(100 / 120 - 1)


def test_worst_k_session_loss():
    V = pd.Series([100.0, 110.0, 99.0, 121.0])
    assert worst_k_session_loss(V, 1) == pytest.approx(-0.1)
    assert worst_k_session_loss(V, 2) == pytest.approx(-0.01)


def test_value_path_chains_adjusted_prices():
    idx = pd.date_range("2026-01-01", periods=4)
    ret = pd.DataFrame({"A": [0.0, 0.10, -0.10, 0.05], "B": [0.0, 0.0, 0.02, 0.0]}, index=idx)
    q = pd.Series({"A": 100.0, "B": 50.0})
    last = pd.Series({"A": 10_000.0, "B": 20_000.0})
    V = value_path(ret, q, last, cash=1e6)
    assert V.iloc[-1] == pytest.approx(1e6 + 100 * 10_000 + 50 * 20_000)       # ngày cuối khớp giá thật
    one = value_path(ret[["A"]], q[["A"]], last[["A"]])                         # 1 mã, không tiền mặt
    assert (one / one.shift(1) - 1).iloc[-1] == pytest.approx(0.05)
    assert (one / one.shift(1) - 1).iloc[-2] == pytest.approx(-0.10)


def test_value_path_flat_when_halted():
    idx = pd.date_range("2026-01-01", periods=4)
    ret = pd.DataFrame({"A": [0.01, 0.02, np.nan, 0.03]}, index=idx)           # phiên thứ 3 tạm ngừng
    V = value_path(ret, pd.Series({"A": 10.0}), pd.Series({"A": 100.0}))
    assert V.iloc[2] == pytest.approx(V.iloc[1])