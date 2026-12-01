"""Đọc file stream của một ngày: trạng thái mới nhất, chuỗi giá trị danh mục theo phút (phát lại), chuỗi chỉ số."""
import json

import pandas as pd

TZ = "Asia/Ho_Chi_Minh"
FMT = "%Y/%m/%d %H:%M:%S.%f"


def load_day(path):
    trades, idx, events = [], [], []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue                                       # dòng cuối có thể dở dang
            kind, p = rec.get("kind"), rec.get("payload")
            if kind == "data" and isinstance(p, dict):
                typ = rec.get("type")
                if typ == "TradeMessage" and "symbol" in p:
                    trades.append((rec["recv_ts"], p.get("trading_time"), p["symbol"], p.get("price"),
                                   p.get("quantity"), p.get("total_volume")))
                elif typ == "IndexTickMessage":
                    try:
                        level = float((p.get("raw") or {}).get("p"))     # mức chỉ số nằm ở raw["p"], không phải "value"
                    except (TypeError, ValueError):
                        continue
                    if level > 0:
                        idx.append((rec["recv_ts"], p.get("trading_time"), p.get("symbol"), level))
            elif kind in ("connection", "start", "stop"):
                events.append((rec.get("recv_ts"), kind))

    def times(df):
        df["recv_ts"] = pd.to_datetime(df["recv_ts"], utc=True).dt.tz_convert(TZ)
        df["trading_time"] = pd.to_datetime(df["trading_time"], format=FMT, errors="coerce").dt.tz_localize(TZ)
        return df

    t = times(pd.DataFrame(trades, columns=["recv_ts", "trading_time", "symbol", "price", "quantity", "total_volume"]))
    i = times(pd.DataFrame(idx, columns=["recv_ts", "trading_time", "symbol", "level"]))
    e = pd.DataFrame(events, columns=["recv_ts", "kind"])
    return {"trades": t, "index": i, "events": e}


def latest_state(trades, symbols):
    """Giá và khối lượng tích lũy mới nhất của từng mã."""
    d = trades[trades["symbol"].isin(symbols)].sort_values(["trading_time", "total_volume"])
    return d.groupby("symbol").tail(1).set_index("symbol")[["price", "total_volume", "trading_time", "recv_ts"]]


def portfolio_intraday(trades, qty, prev_close, cash=0.0, freq="1min"):
    """Giá trị danh mục theo phút trong ngày; trước giao dịch đầu tiên của mã dùng giá đóng cửa hôm trước."""
    syms = list(qty.index)
    d = trades[trades["symbol"].isin(syms)]
    if d.empty:
        return None
    px = (d.sort_values("trading_time").set_index("trading_time")
          .groupby("symbol")["price"].resample(freq).last().unstack(0))
    px = px.reindex(columns=syms).ffill().fillna(prev_close[syms])
    value = cash + (px * qty).sum(axis=1)
    base = cash + float((prev_close[syms] * qty).sum())
    return pd.DataFrame({"value": value, "pnl": value - base, "pnl_pct": value / base - 1})


def index_change_since_open(index_ticks):
    """Mỗi chỉ số: % thay đổi so với tick đầu tiên của ngày (không phải so với đóng cửa hôm trước)."""
    if index_ticks.empty:
        return pd.DataFrame()
    piv = (index_ticks.sort_values("trading_time").pivot_table(index="trading_time", columns="symbol",
                                                               values="level", aggfunc="last").ffill())
    return (piv / piv.iloc[0] - 1) * 100
