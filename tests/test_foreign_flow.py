import numpy as np
import pandas as pd
import pytest

from src.analytics.foreign_flow import (LABEL_BUY, LABEL_NA, LABEL_NEUTRAL, LABEL_SELL, foreign_flow,
                                        portfolio_score, rolling_nfr)

IDX = pd.bdate_range("2025-01-01", periods=300)


def panel(values):
    return pd.DataFrame(values, index=IDX)


def test_rolling_nfr_example():
    nf = panel({"A": [10.0, -10.0, 20.0, 0.0, 0.0] * 60})
    mv = panel({"A": [100.0] * 300})
    r = rolling_nfr(nf, mv, 5)["A"]
    assert r.iloc[4] == pytest.approx(20 / 500)             # (10-10+20+0+0)/500


def test_rolling_nfr_ignores_missing_days_in_both_numerator_and_denominator():
    nf = panel({"A": [10.0] * 300}); mv = panel({"A": [100.0] * 300})
    nf.iloc[-3, 0] = np.nan
    assert rolling_nfr(nf, mv, 20)["A"].iloc[-1] == pytest.approx(0.1)


def test_portfolio_score_renormalises_when_a_symbol_is_missing():
    nfr = panel({"A": [0.10] * 300, "B": [np.nan] * 300})
    s = pd.Series({"A": 0.5, "B": 0.5})
    score, cov = portfolio_score(nfr, s)
    assert score.iloc[-1] == pytest.approx(0.10) and cov.iloc[-1] == pytest.approx(0.5)


def _flow(last_nf):
    rng = np.random.default_rng(0)
    nf = panel({"A": rng.normal(0, 10, 300), "B": rng.normal(0, 10, 300)})
    nf.iloc[-20:] = last_nf
    mv = panel({"A": [100.0] * 300, "B": [100.0] * 300})
    room_rem = panel({"A": [50.0] * 300, "B": [2.0] * 300})
    room_tot = panel({"A": [100.0] * 300, "B": [100.0] * 300})
    return foreign_flow(nf, mv, room_rem, room_tot, pd.Series({"A": 0.5, "B": 0.5}))


def test_labels_use_zscore_not_raw_sign():
    assert _flow(40.0).label == LABEL_BUY
    assert _flow(-40.0).label == LABEL_SELL
    assert _flow(0.0).label == LABEL_NEUTRAL


def test_room_flag_and_missing_flag():
    f = _flow(40.0)
    assert f.per_symbol.loc["B", "ghi_chu"].startswith("Gần hết room")
    assert f.per_symbol.loc["A", "ghi_chu"] == ""
    assert f.per_symbol.loc["B", "room_usage"] == pytest.approx(0.98)


def test_not_enough_history_gives_na():
    nf = panel({"A": [1.0] * 300}).tail(100); mv = panel({"A": [100.0] * 300}).tail(100)
    rem = panel({"A": [50.0] * 300}).tail(100); tot = panel({"A": [100.0] * 300}).tail(100)
    assert foreign_flow(nf, mv, rem, tot, pd.Series({"A": 1.0})).label == LABEL_NA