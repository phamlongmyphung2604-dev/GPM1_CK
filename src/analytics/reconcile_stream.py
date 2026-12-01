"""Đối chiếu stream cuối ngày với securitiesSummary (REST) cùng ngày và thống kê chất lượng stream.

Bước 1 (sau 16h, không chạy cùng lúc với stream): lấy REST của đúng ngày đó vào thư mục riêng
    python src/data/fetch_history.py --from 2026-11-26 --to 2026-11-26 --out data_store/recon
Bước 2:
    python src/analytics/reconcile_stream.py --stream data_store/stream/2026-11-26.jsonl
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

TZ = "Asia/Ho_Chi_Minh"


def load_stream(path):
    trades, events, types = [], [], {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue                                   # dòng cuối có thể dở dang
            kind = rec.get("kind")
            if kind == "data":
                types[rec.get("type")] = types.get(rec.get("type"), 0) + 1
                p = rec.get("payload")
                if rec.get("type") == "TradeMessage" and isinstance(p, dict) and "symbol" in p:
                    trades.append((rec["recv_ts"], p.get("trading_time"), p["symbol"],
                                   p.get("price"), p.get("quantity"), p.get("total_volume")))
            elif kind in ("connection", "start", "stop", "subscribe_error"):
                events.append((rec.get("recv_ts"), kind, rec.get("payload")))
    t = pd.DataFrame(trades, columns=["recv_ts", "trading_time", "symbol", "price", "quantity", "total_volume"])
    t["recv_ts"] = pd.to_datetime(t["recv_ts"], utc=True).dt.tz_convert(TZ)
    t["trading_time"] = pd.to_datetime(t["trading_time"], format="%Y/%m/%d %H:%M:%S.%f",
                                       errors="coerce").dt.tz_localize(TZ)
    return t, pd.DataFrame(events, columns=["recv_ts", "kind", "info"]), types


def reconcile(t, rest):
    """So giá cuối và khối lượng tích lũy cuối của stream với REST (rest có cột symbol, close, total_match)."""
    last = t.sort_values(["trading_time", "total_volume"]).groupby("symbol").tail(1).set_index("symbol")
    out = pd.DataFrame({
        "n_msgs": t.groupby("symbol").size(),
        "stream_price": last["price"], "stream_volume": last["total_volume"],
        "qty_sum": t.groupby("symbol")["quantity"].sum(),
    })
    r = rest.set_index("symbol")
    out["rest_close"], out["rest_match"] = r["close"], r["total_match"]
    out["price_diff_pct"] = (out["stream_price"] / out["rest_close"] - 1) * 100
    out["volume_diff_pct"] = (out["stream_volume"] / out["rest_match"] - 1) * 100
    out["received_vol_frac"] = out["qty_sum"] / out["stream_volume"]       # <1: nghi mất bản tin
    return out.sort_index()


def segment(ts):
    hm = ts.dt.hour * 60 + ts.dt.minute
    seg = pd.Series(0, index=ts.index)
    seg[(hm >= 9 * 60 + 15) & (hm < 11 * 60 + 30)] = 1
    seg[(hm >= 13 * 60) & (hm < 14 * 60 + 30)] = 2
    return seg


def stream_quality(t):
    lat = (t["recv_ts"] - t["trading_time"]).dt.total_seconds()
    ts = t.sort_values("recv_ts")[["recv_ts"]].copy()
    ts["seg"] = segment(ts["recv_ts"])
    ts = ts[ts["seg"] > 0]
    ts["gap"] = ts.groupby("seg")["recv_ts"].diff().dt.total_seconds()
    return lat.describe(percentiles=[0.5, 0.95, 0.99]), ts.nlargest(5, "gap")[["recv_ts", "gap"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stream", required=True)
    ap.add_argument("--rest", default="data_store/recon/daily_prices.csv")
    ap.add_argument("--out", default="data_store/checks")
    a = ap.parse_args()
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)

    t, events, types = load_stream(a.stream)
    print("Số bản tin theo loại:", types)
    print("Sự kiện:", events["kind"].value_counts().to_dict())
    day = t["trading_time"].dropna().dt.date.max()
    print(f"Ngày giao dịch trong stream: {day} | số bản tin giao dịch: {len(t)}")

    lat, gaps = stream_quality(t)
    print("\nĐộ trễ recv_ts - trading_time (giây):")
    print(lat.round(2).to_string())
    print("\n5 khoảng trống dài nhất giữa hai bản tin trong giờ khớp liên tục (giây):")
    print(gaps.to_string())

    rest_path = Path(a.rest)
    if not rest_path.exists():
        sys.exit(f"\nChưa có {rest_path}. Chạy bước 1 ở đầu file này trước.")
    rest = pd.read_csv(rest_path, parse_dates=["trading_date"])
    rest = rest[rest["trading_date"].dt.date == day]
    rec = reconcile(t, rest)
    print("\nĐối chiếu stream và REST (30 mã):")
    print(rec.round(3).to_string())
    print(f"\nGiá lệch > 0,1%: {(rec['price_diff_pct'].abs() > 0.1).sum()} mã | "
          f"khối lượng lệch > 1%: {(rec['volume_diff_pct'].abs() > 1).sum()} mã | "
          f"mã thiếu trong REST: {int(rec['rest_close'].isna().sum())}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rec.to_csv(out / f"reconcile_{day}.csv", encoding="utf-8")
    print(f"Đã ghi {out / f'reconcile_{day}.csv'}")


if __name__ == "__main__":
    main()