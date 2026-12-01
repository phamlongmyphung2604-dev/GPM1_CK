import numpy as np
import pandas as pd
import pytest

from src.analytics.foreign_flow import LABEL_BUY, LABEL_NA, LABEL_NEUTRAL, LABEL_SELL
from src.app.service import Context, analyze, backtest_summary, d4_summary, validate_holdings
from src.data.loader import build_panels
from src.finance.risk import STATUS_OK

SYMS = ["AAA", "BBB", "CCC", "DDD"]


def make_df(n=320, seed=0):
    dates = list(pd.bdate_range("2025-01-06", periods=n))
    rng = np.random.default_rng(seed)
    rows = []
    for k, sym in enumerate(SYMS):
        close = 20000.0 + 1000 * k
        for d in dates:
            prev = close
            close = max(1000.0, round(prev * (1 + rng.normal(0, 0.012)), -1))
            rows.append(dict(symbol=sym, trading_date=d, close=close, price_change_pct=(close / prev - 1) * 100,
                             total_match=float(rng.integers(5e5, 2e6)), total_match_value=1e6 * close,
                             deal_value=np.nan, foreign_buy_vol=1.0, foreign_buy_value=abs(rng.normal(1e8, 5e7)),
                             foreign_sell_vol=1.0, foreign_sell_value=abs(rng.normal(1e8, 5e7)),
                             remain_foreign_room=1e8, total_foreign_room=3e8))
    return pd.DataFrame(rows)


def make_ctx():
    p = build_panels(make_df())
    mkt = p.ret.mean(axis=1) + np.random.default_rng(1).normal(0, 0.002, len(p.cal))
    sectors = pd.Series({"AAA": "Ngân hàng", "BBB": "Ngân hàng", "CCC": "Bán lẻ", "DDD": "Công nghệ"})
    return Context(panels=p, sectors=sectors, mkt=mkt, mkt_name="test", universe=SYMS, as_of=p.cal[-1])


def test_validate_holdings():
    ctx = make_ctx()
    clean, errors, _ = validate_holdings({"aaa": 100, "AAA": 50, "ZZZ": 10, "BBB": 1.5, "CCC": -3}, ctx)
    assert clean == {"AAA": 150}
    assert len(errors) == 3 and any("ZZZ" in e for e in errors)


def test_full_analysis_runs_and_is_consistent():
    ctx = make_ctx()
    a = analyze({"AAA": 1000, "BBB": 500, "CCC": 300}, 1e7, ctx)
    assert len(a.lights) == 5
    assert a.total == pytest.approx(a.values.sum() + 1e7)
    assert a.risk.status == STATUS_OK and a.var.status == STATUS_OK
    assert a.risk.rc_pct.sum() == pytest.approx(1.0)
    assert a.dd is not None and a.dd.mdd <= 0 and a.path_len == 250
    assert set(a.market_losses) == {0.03, 0.05, 0.10} and a.assumed_beta == []
    assert a.market_losses[0.10] == pytest.approx(a.port_beta * 0.10)
    assert np.isfinite(a.liq.k100) and a.liq_scenarios.shape[0] == 18
    assert a.foreign.label in (LABEL_BUY, LABEL_SELL, LABEL_NEUTRAL, LABEL_NA)
    assert a.sector_losses.index[0] == "Ngân hàng"              # AAA + BBB là nhóm lớn nhất
    assert len(a.quality) == 5


def test_short_history_is_flagged_not_crashing():
    ctx = make_ctx()
    ctx.panels.ret.iloc[:-100, ctx.panels.ret.columns.get_loc("DDD")] = np.nan    # DDD chỉ còn 100 phiên
    a = analyze({"AAA": 1000, "DDD": 500}, 0.0, ctx)
    status = dict((m, s) for m, s, _ in a.quality)
    assert status["VaR/ES (250 phiên)"] != STATUS_OK
    assert a.var.var is None or a.var.status != "Không đủ để tính"


def test_backtest_and_d4_summaries():
    ctx = make_ctx()
    bt = backtest_summary(ctx)
    assert bt["T"] == 320 - 250 and 0 <= bt["rate"] <= 1
    assert d4_summary(ctx).shape[0] == 0


def test_duplicate_rows_are_summed_with_warning():
    ctx = make_ctx()
    clean, errors, warns = validate_holdings([("AAA", 500), ("AAA", 200), ("BBB", 100)], ctx)
    assert clean == {"AAA": 700, "BBB": 100} and not errors
    assert any("cộng dồn" in w for w in warns)


def test_make_sample_roundtrip_loads_in_the_app_layer():
    import tempfile
    from pathlib import Path

    from src.app.service import load_context
    from src.data.make_sample import make_sample
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "store", Path(d) / "sample"
        src.mkdir()
        make_df().to_csv(src / "daily_prices.csv", index=False)
        n = make_sample(src, dst, sessions=100)
        ctx = load_context(dst)
    assert n == 100 and ctx.panels.ret.shape[0] == 100 and ctx.universe == SYMS
    assert ctx.mkt_name.startswith("Proxy")                   # không có chuỗi chỉ số -> dùng proxy, có ghi rõ
