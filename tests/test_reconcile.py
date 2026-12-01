import json
import tempfile
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.reconcile_stream import load_stream, reconcile


def make_stream(path):
    def trade(sym, price, qty, total, tt, recv):
        return {"recv_ts": recv, "kind": "data", "type": "TradeMessage",
                "payload": {"symbol": sym, "price": price, "quantity": qty, "total_volume": total,
                            "trading_time": tt}}
    lines = [
        {"recv_ts": "2026-11-26T08:40:00.000+07:00", "kind": "start", "payload": "{}"},
        {"recv_ts": "2026-11-26T09:15:07.323+07:00", "kind": "ack", "type": "dict", "payload": {}},
        trade("AAA", 100, 10, 10, "2026/11/26 09:15:00.016", "2026-11-26T09:15:07.323+07:00"),
        trade("AAA", 101, 5, 15, "2026/11/26 10:00:00.000", "2026-11-26T10:00:00.500+07:00"),
        trade("AAA", 102, 5, 20, "2026/11/26 14:45:00.000", "2026-11-26T14:45:00.100+07:00"),
        trade("BBB", 50, 100, 100, "2026/11/26 09:30:00.000", "2026-11-26T09:30:00.200+07:00"),
    ]
    with open(path, "w", encoding="utf-8") as f:
        for r in lines:
            f.write(json.dumps(r) + "\n")
        f.write('{"recv_ts": "2026-11-26T14:')          # dòng cuối dở dang phải được bỏ qua


def test_reconcile_matches_rest_and_detects_loss():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.jsonl"; make_stream(p)
        t, events, types = load_stream(p)
    assert types == {"TradeMessage": 4} and events["kind"].tolist() == ["start"]
    rest = pd.DataFrame({"symbol": ["AAA", "BBB"], "close": [102, 50], "total_match": [20, 150]})
    rec = reconcile(t, rest)
    assert rec.loc["AAA", "stream_price"] == 102 and rec.loc["AAA", "price_diff_pct"] == pytest.approx(0)
    assert rec.loc["AAA", "volume_diff_pct"] == pytest.approx(0)
    assert rec.loc["AAA", "received_vol_frac"] == pytest.approx(1.0)
    assert rec.loc["BBB", "volume_diff_pct"] == pytest.approx(-33.3333, abs=1e-3)
    latency = (t["recv_ts"] - t["trading_time"]).dt.total_seconds()
    assert latency.iloc[0] == pytest.approx(7.307, abs=1e-3)