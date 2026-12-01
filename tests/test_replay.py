import json
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.replay import index_change_since_open, latest_state, load_day, portfolio_intraday


def build(path):
    def trade(sym, price, qty, total, tt, recv):
        return {"recv_ts": recv, "kind": "data", "type": "TradeMessage",
                "payload": {"symbol": sym, "price": price, "quantity": qty, "total_volume": total, "trading_time": tt}}

    def tick(sym, p, tt, recv):
        return {"recv_ts": recv, "kind": "data", "type": "IndexTickMessage",
                "payload": {"symbol": sym, "value": 691586402, "raw": {"s": sym, "p": p, "v": "691586402"}, "trading_time": tt}}
    rows = [
        trade("AAA", 100, 10, 10, "2026/11/26 09:15:00.016", "2026-11-26T09:15:07.000+07:00"),
        trade("AAA", 110, 5, 15, "2026/11/26 09:17:30.000", "2026-11-26T09:17:30.100+07:00"),
        trade("BBB", 50, 100, 100, "2026/11/26 09:16:10.000", "2026-11-26T09:16:10.100+07:00"),
        tick("VNINDEX", "1687.45", "2026/11/26 09:15:00.000", "2026-11-26T09:15:01.000+07:00"),
        tick("VNINDEX", "1629.68", "2026/11/26 14:45:10.000", "2026-11-26T14:45:10.400+07:00"),
        {"recv_ts": "2026-11-26T08:40:00.000+07:00", "kind": "start", "payload": "{}"},
    ]
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
        f.write('{"recv_ts": "2026-11-26T14:')                  # dòng dở dang


def load():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.jsonl"
        build(p)
        return load_day(p)


def test_load_day_reads_index_level_from_raw_p():
    day = load()
    assert len(day["trades"]) == 3 and len(day["events"]) == 1
    last = day["index"].sort_values("trading_time").iloc[-1]
    assert last["symbol"] == "VNINDEX" and last["level"] == pytest.approx(1629.68)   # không dùng trường "value"


def test_latest_state():
    st = latest_state(load()["trades"], ["AAA", "BBB"])
    assert st.loc["AAA", "price"] == 110 and st.loc["BBB", "total_volume"] == 100


def test_portfolio_intraday_uses_prev_close_before_first_trade():
    t = load()["trades"]
    qty = pd.Series({"AAA": 10.0, "BBB": 20.0})
    prev = pd.Series({"AAA": 90.0, "BBB": 60.0})
    out = portfolio_intraday(t, qty, prev, cash=1000.0)
    base = 1000 + 10 * 90 + 20 * 60
    first = out.iloc[0]                                           # 09:15: AAA 100, BBB chưa có giao dịch -> 60
    assert first["value"] == pytest.approx(1000 + 10 * 100 + 20 * 60)
    last = out.iloc[-1]                                           # AAA 110, BBB 50
    assert last["value"] == pytest.approx(1000 + 10 * 110 + 20 * 50)
    assert last["pnl_pct"] == pytest.approx(last["value"] / base - 1)


def test_index_change_since_open():
    chg = index_change_since_open(load()["index"])
    assert chg["VNINDEX"].iloc[-1] == pytest.approx((1629.68 / 1687.45 - 1) * 100)
