"""Lấy dữ liệu tham chiếu bằng ssi-sdk:
  - data_store/securities_info.csv : ngành ICB, số cổ phiếu niêm yết của các mã trong symbols.txt
  - data_store/index_daily.csv     : chỉ số VN30 / VNINDEX theo từng ngày giao dịch
Chạy từ thư mục gốc sau khi có data_store/daily_prices.csv:
    python src/data/fetch_reference.py --max-dates 5     # chạy thử 5 ngày
    python src/data/fetch_reference.py                   # chạy đủ (có thể chạy lại, tự bỏ qua ngày đã có)
KHÔNG chạy cùng lúc với stream hoặc fetch_history (mỗi key chỉ có 1 phiên hoạt động).
"""
import argparse
import dataclasses
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from ssi_sdk import Auth, Config, Data


def to_dict(obj):
    if isinstance(obj, dict):
        return obj
    for attr in ("model_dump", "dict"):
        fn = getattr(obj, attr, None)
        if callable(fn):
            try:
                return fn()
            except Exception:
                pass
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    return dict(vars(obj))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="symbols.txt")
    ap.add_argument("--indices", nargs="+", default=["VN30", "VNINDEX"])
    ap.add_argument("--max-dates", type=int, default=None, help="chỉ chạy thử N ngày gần nhất")
    ap.add_argument("--out", default="data_store")
    a = ap.parse_args()

    load_dotenv()
    key = os.getenv("SSI_CONSUMER_ID", "").strip()
    secret = os.getenv("SSI_CONSUMER_SECRET", "").strip()
    if not key or not secret:
        sys.exit("Thiếu SSI_CONSUMER_ID / SSI_CONSUMER_SECRET trong .env")
    out = Path(a.out)
    prices = out / "daily_prices.csv"
    if not prices.exists():
        sys.exit("Chưa có data_store/daily_prices.csv - chạy fetch_history.py trước")

    symbols = [s.strip().upper() for s in Path(a.symbols).read_text(encoding="utf-8").splitlines()
               if s.strip() and not s.startswith("#")]
    df = pd.read_csv(prices, parse_dates=["trading_date"])
    counts = df.groupby("trading_date")["symbol"].nunique()
    dates = sorted(counts[counts >= 0.8 * counts.max()].index)
    if a.max_dates:
        dates = dates[-a.max_dates:]

    cfg = Config(client_id=os.getenv("SSI_CLIENT_ID", "").strip(), api_key=key, api_secret=secret,
                 rate_limit_per_second=5)
    with Auth(cfg) as auth:
        auth.authenticate()
        print("Xác thực OK")
        with Data(auth) as data:
            md = data.market_data

            # 1) Thông tin mã
            info_path = out / "securities_info.csv"
            if not info_path.exists() or a.max_dates is None:
                rows = []
                for sym in symbols:
                    try:
                        d = to_dict(md.get_securities_info(sym))
                        d["symbol"] = sym
                        d["board"] = str(getattr(d.get("board"), "value", d.get("board")))
                        rows.append({k: d.get(k) for k in
                                     ("symbol", "board", "icb_code", "icb_name",
                                      "listed_shares", "symbol_name_vi")})
                    except Exception as e:
                        print(f"  {sym}: lỗi thông tin mã: {e.__class__.__name__}: {e}")
                pd.DataFrame(rows).to_csv(info_path, index=False, encoding="utf-8")
                print(f"Đã ghi {len(rows)} mã -> {info_path}")

            # 2) Chuỗi chỉ số theo ngày
            idx_path = out / "index_daily.csv"
            done = set()
            if idx_path.exists():
                old = pd.read_csv(idx_path)
                done = set(zip(old["index"], old["req_date"]))
            buf, fails = [], 0

            def flush():
                nonlocal buf
                if buf:
                    pd.DataFrame(buf).to_csv(idx_path, mode="a", index=False,
                                             header=not idx_path.exists(), encoding="utf-8")
                    buf = []

            for idx in a.indices:
                todo = [d.strftime("%Y/%m/%d") for d in dates if (idx, d.strftime("%Y/%m/%d")) not in done]
                print(f"{idx}: cần lấy {len(todo)} ngày")
                consecutive_fail = 0
                for i, ds in enumerate(todo, 1):
                    try:
                        s = to_dict(md.get_index_summary_historical(idx, ds))
                        if str(s.get("trading_date")) != ds:   # API trả ngày khác ngày yêu cầu
                            raise ValueError(f"trading_date={s.get('trading_date')}")
                        buf.append({"index": idx, "req_date": ds,
                                    **{k: s.get(k) for k in ("index_value", "index_change",
                                                             "index_change_percent",
                                                             "total_match_value", "total_deal_value")}})
                        consecutive_fail = 0
                    except Exception as e:
                        fails += 1
                        consecutive_fail += 1
                        print(f"  {idx} {ds}: {e.__class__.__name__}: {e}")
                        if consecutive_fail >= 20:
                            flush()
                            sys.exit("Lỗi liên tiếp 20 lần, dừng. Chạy lại sau để tiếp tục.")
                    if i % 50 == 0:
                        flush()
                        print(f"  {idx}: {i}/{len(todo)}")
                flush()
            print(f"Xong. Số ngày lỗi: {fails}. File: {idx_path}")


if __name__ == "__main__":
    main()