import numpy as np
import pandas as pd
import pytest

from src.data.loader import build_panels, clean_prices

FOREIGN = ["foreign_buy_vol", "foreign_buy_value", "foreign_sell_vol",
           "foreign_sell_value", "remain_foreign_room", "total_foreign_room"]


def make_symbol(sym, dates, bad_until=None, seed=0):
    rng = np.random.default_rng(seed)
    close, rows = 20000.0, []
    for i, d in enumerate(dates):
        prev, ret = close, rng.normal(0, 0.01)
        close = round(prev * (1 + ret), -1)
        true_pct = (close / prev - 1) * 100
        pct = rng.normal(0, 3) if (bad_until is not None and d <= bad_until) else true_pct
        rows.append(dict(symbol=sym, trading_date=d, close=close, price_change_pct=pct, total_match=1e6,
                         total_match_value=1e6 * close, deal_value=np.nan, foreign_buy_vol=1.0,
                         foreign_buy_value=1e5, foreign_sell_vol=1.0, foreign_sell_value=1e5,
                         remain_foreign_room=1e8, total_foreign_room=3e8))
    return rows


DATES = list(pd.bdate_range("2026-01-05", periods=40))


def frame(*parts):
    return pd.DataFrame([r for p in parts for r in p])


def test_placeholder_duplicates_and_inconsistent_foreign():
    rows = make_symbol("AAA", DATES)
    df = frame(rows)
    # D11: dòng giữ chỗ (close = 0, khối lượng = 0)
    ph = df.iloc[[0]].copy(); ph["trading_date"] = pd.Timestamp("2025-12-01"); ph["close"] = 0.0; ph["total_match"] = 0
    # D1: dòng trùng
    dup = df.iloc[[5]].copy()
    # D12: nước ngoài lớn hơn giá trị khớp
    df.loc[10, "foreign_buy_value"] = df.loc[10, "total_match_value"] * 3
    out = clean_prices(pd.concat([df, ph, dup], ignore_index=True))
    assert len(out) == 40
    assert pd.Timestamp("2025-12-01") not in set(out["trading_date"])
    bad_day = out[out["trading_date"] == df.loc[10, "trading_date"]].iloc[0]
    assert bad_day[FOREIGN].isna().all()
    assert out[out["trading_date"] == df.loc[11, "trading_date"]].iloc[0][FOREIGN].notna().all()


def test_systematic_mismatch_is_cut_but_isolated_flag_is_kept():
    bad_until = DATES[11]
    df = frame(make_symbol("OK1", DATES, seed=1), make_symbol("OK2", DATES, seed=2),
               make_symbol("BAD", DATES, bad_until=bad_until, seed=3))
    # một ngày lệch lẻ tẻ ở OK1 (giả lập ngày giao dịch không hưởng quyền)
    df.loc[(df.symbol == "OK1") & (df.trading_date == DATES[20]), "price_change_pct"] += 3
    p = build_panels(df)
    assert p.valid_since["BAD"] == max(d for d in DATES if d <= bad_until) or p.valid_since["BAD"] <= bad_until
    assert "OK1" not in p.valid_since
    assert p.ret.loc[:bad_until, "BAD"].isna().all()                # D13
    assert p.ret.loc[DATES[20], "OK1"] == pytest.approx(df[(df.symbol == "OK1") & (df.trading_date == DATES[20])]
                                                       .price_change_pct.iloc[0] / 100)
    assert p.ret["OK2"].notna().all()


def test_halted_session_has_no_return():
    df = frame(make_symbol("A", DATES, seed=1), make_symbol("B", DATES, seed=2), make_symbol("C", DATES, seed=3))
    df.loc[(df.symbol == "B") & (df.trading_date == DATES[15]), ["total_match", "price_change_pct"]] = 0
    p = build_panels(df)
    assert np.isnan(p.ret.loc[DATES[15], "B"])                      # D2
    assert not np.isnan(p.ret.loc[DATES[15], "A"])