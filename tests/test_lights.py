import numpy as np
import pandas as pd
import pytest

from src.analytics.lights import (GREEN, NA, RED, YELLOW, concentration_light, correlation_light,
                                  downside_light, liquidity_light, market_vol, volatility_light)
from src.finance.concentration import concentration
from src.finance.downside import VarES
from src.finance.liquidity import liquidity_profile
from src.finance.risk import RiskStats, STATUS_OK


def test_diversified_portfolio_is_green_and_bank_only_is_red():
    vals = pd.Series({k: 20.0 for k in "ABCDE"})
    mixed = dict(zip("ABCDE", ["Ngân hàng", "Bán lẻ", "Công nghệ", "Dầu khí", "Bất động sản"]))
    assert concentration_light(concentration(vals, sector_of=mixed)).color == GREEN    # mỗi mã 20% và mỗi ngành 20%
    five = pd.Series({k: 10.0 for k in range(10)})
    sec = {k: f"N{k}" for k in range(10)}
    assert concentration_light(concentration(five, sector_of=sec)).color == GREEN
    banks = {k: "Ngân hàng" for k in "ABCDE"}
    assert concentration_light(concentration(vals, sector_of=banks)).color == RED      # 100% một ngành


def test_three_equal_stocks_do_not_trip_neff_alarm():
    vals = pd.Series({"A": 1.0, "B": 1.0, "C": 1.0})
    sec = {"A": "X", "B": "Y", "C": "Z"}
    c = concentration(vals, sector_of=sec)
    assert c.n_eff_ratio == pytest.approx(1.0)
    assert concentration_light(c).color == YELLOW     # Top1 33% > 25%, nhưng không bị đỏ vì N_eff


def test_correlation_thresholds_and_single_asset():
    def r(avg):
        return RiskStats(status=STATUS_OK, n_obs=60, window=60, avg_corr=avg, high_pairs=[("A", "B", 0.8)])
    assert correlation_light(r(0.3)).color == GREEN
    assert correlation_light(r(0.55)).color == YELLOW
    assert correlation_light(r(0.75)).color == RED
    assert correlation_light(r(None)).color == NA


def test_downside_and_na():
    assert downside_light(VarES(0.02, 0.025, 250, 12, STATUS_OK)).color == GREEN
    assert downside_light(VarES(0.03, 0.04, 250, 12, STATUS_OK)).color == YELLOW
    assert downside_light(VarES(0.05, 0.06, 250, 12, STATUS_OK)).color == RED
    assert downside_light(VarES(None, None, 10, 0, "Không đủ để tính")).color == NA


def test_volatility_light_relative_to_market():
    mkt = pd.Series(np.random.default_rng(0).normal(0, 0.01, 100))
    mv = market_vol(mkt)
    s = pd.Series({"A": 0.6, "B": 0.4})
    r = RiskStats(status=STATUS_OK, n_obs=60, window=60, port_vol_annual=mv * 1.5, rc_pct=s)
    assert volatility_light(r, mv).color == RED
    r.port_vol_annual = mv * 0.5
    assert volatility_light(r, mv).color == GREEN


def test_liquidity_light():
    values = pd.Series({"A": 1e6, "B": 1e6}); q = pd.Series({"A": 1000.0, "B": 100.0})
    assert liquidity_light(liquidity_profile(values, q, pd.Series({"A": 500.0, "B": 1000.0}))).color == RED    # k90 = 8
    assert liquidity_light(liquidity_profile(values, q, pd.Series({"A": 5000.0, "B": 1000.0}))).color == GREEN
    assert liquidity_light(liquidity_profile(values, q, pd.Series({"A": 500.0, "B": 0.0}))).value == "Không thanh lý được"