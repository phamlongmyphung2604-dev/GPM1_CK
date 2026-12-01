"""Kéo lịch sử securitiesSummary (SSI API v3) cho một rổ mã.

Đầu ra:
  data_store/raw/securitiesSummary_<thời điểm>.jsonl  -> JSON gốc + thời điểm lấy (giờ VN)
  data_store/daily_prices.csv                         -> bảng chuẩn hóa (số, ngày, đã khử trùng lặp, đã sắp xếp)
  data_store/quality_report.txt                       -> báo cáo chất lượng dữ liệu
Nên chạy SAU 15:00 để dòng của ngày hôm nay là số liệu cuối phiên.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from dotenv import load_dotenv

BASE = "https://api.ssi.com.vn"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
SLEEP = 0.35        # ~3 request/giây, thận trọng dưới giới hạn
CHUNK_DAYS = 30     # chia nhỏ khoảng ngày mỗi lần gọi

RENAME = {
    "priceChange": "price_change",
    "priceChangePercentage": "price_change_pct",
    "totalMatch": "total_match",
    "totalMatchValue": "total_match_value",
    "totalForeignBuy": "foreign_buy_vol",
    "totalForeignBuyValue": "foreign_buy_value",
    "totalForeignSell": "foreign_sell_vol",
    "totalForeignSellValue": "foreign_sell_value",
    "remainForeignRoom": "remain_foreign_room",
    "totalForeignRoom": "total_foreign_room",
    "totalDeal": "deal_vol",
    "totalDealValue": "deal_value",
}
NUM_COLS = ["price_change", "price_change_pct", "open", "high", "low", "close",
            "average", "total_match", "total_match_value", "foreign_buy_vol",
            "foreign_buy_value", "foreign_sell_vol", "foreign_sell_value",
            "remain_foreign_room", "total_foreign_room", "deal_vol", "deal_value"]


class Client:
    def __init__(self):
        load_dotenv()
        self.key = (os.getenv("SSI_CONSUMER_ID") or "").strip()
        self.secret = (os.getenv("SSI_CONSUMER_SECRET") or "").strip()
        if not self.key or not self.secret:
            sys.exit("Thiếu SSI_CONSUMER_ID / SSI_CONSUMER_SECRET trong .env")
        self.s = requests.Session()
        self.token = None

    def auth(self):
        r = self.s.post(f"{BASE}/api/v3/auth/token",
                        json={"apiKey": self.key, "apiSecret": self.secret}, timeout=30)
        if r.status_code != 200:
            sys.exit(f"Lỗi xác thực HTTP {r.status_code}: {r.text[:200]}")
        self.token = r.json()["accessToken"]

    def get(self, path, params, retries=4):
        for attempt in range(retries):
            if not self.token:
                self.auth()
            try:
                r = self.s.get(f"{BASE}{path}", params=params, timeout=60,
                               headers={"Authorization": f"Bearer {self.token}"})
            except requests.RequestException as e:
                print(f"  lỗi mạng ({e.__class__.__name__}), thử lại...")
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                time.sleep(SLEEP)
                return r.json()
            if r.status_code == 401:      # token hết hạn -> xin token mới
                self.token = None
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        raise RuntimeError("Hết số lần thử")


def fetch_symbol(client, symbol, start, end, raw_fh):
    rows, cur = [], start
    while cur <= end:
        win_end = min(cur + timedelta(days=CHUNK_DAYS - 1), end)
        page, got = 1, 0
        while True:
            data = client.get("/api/v3/data/securitiesSummary", {
                "symbol": symbol,
                "from": cur.strftime("%Y/%m/%d"),
                "to": win_end.strftime("%Y/%m/%d"),
                "pageIndex": page,
                "pageSize": 1000,
            })
            chunk = data.get("data") or []
            stamp = datetime.now(TZ).isoformat(timespec="seconds")
            for row in chunk:
                raw_fh.write(json.dumps({"fetched_at": stamp, "row": row},
                                        ensure_ascii=False) + "\n")
            rows.extend(chunk)
            got += len(chunk)
            total = data.get("itemsCount")
            if not chunk or total is None or got >= int(total):
                break
            page += 1
        cur = win_end + timedelta(days=1)
    return rows


def normalize(rows):
    df = pd.DataFrame(rows).rename(columns=RENAME)
    df["trading_date"] = pd.to_datetime(df["tradingDate"], format="%Y/%m/%d",
                                        errors="coerce").dt.date
    for c in NUM_COLS:
        df[c] = pd.to_numeric(df.get(c), errors="coerce")   # API trả toàn chuỗi
    df = df.dropna(subset=["trading_date", "close"])
    df = (df.drop_duplicates(["symbol", "trading_date"], keep="last")
            .sort_values(["symbol", "trading_date"]))          # API trả KHÔNG theo thứ tự ngày
    return df[["symbol", "trading_date"] + NUM_COLS].reset_index(drop=True)


def quality_report(df, symbols, failed):
    lines = [f"Số dòng: {len(df)} | số mã có dữ liệu: {df['symbol'].nunique()}/{len(symbols)}",
             f"Khoảng ngày: {df['trading_date'].min()} -> {df['trading_date'].max()}"]
    if failed:
        lines.append(f"Mã lỗi/không có dữ liệu: {', '.join(failed)}")
    per_day = df.groupby("trading_date")["symbol"].nunique()
    full = per_day.max()
    thin = per_day[per_day < 0.8 * full]
    lines.append(f"Số phiên: {len(per_day)} | phiên có ít mã bất thường (<80%): "
                 f"{[str(d) for d in thin.index] or 'không'}")
    short = df.groupby("symbol").size()
    short = short[short < short.max()]
    lines.append(f"Mã thiếu phiên so với mã đầy đủ nhất: {dict(short) or 'không'}")
    bad = df[(df["close"] <= 0) | (df["total_match"].fillna(0) < 0)]
    lines.append(f"Dòng giá/khối lượng không hợp lệ: {len(bad)}")
    nulls = df[NUM_COLS].isna().sum()
    lines.append(f"Ô thiếu theo cột (chỉ cột có thiếu): {dict(nulls[nulls > 0]) or 'không'}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="symbols.txt")
    ap.add_argument("--days", type=int, default=100, help="số ngày lịch lùi lại (~60 phiên)")
    ap.add_argument("--from", dest="date_from", help="YYYY-MM-DD")
    ap.add_argument("--to", dest="date_to", help="YYYY-MM-DD")
    ap.add_argument("--out", default="data_store")
    a = ap.parse_args()

    symbols = [s.strip().upper() for s in Path(a.symbols).read_text(encoding="utf-8").splitlines()
               if s.strip() and not s.startswith("#")]
    end = (datetime.strptime(a.date_to, "%Y-%m-%d") if a.date_to
           else datetime.now(TZ).replace(tzinfo=None)).replace(hour=0, minute=0, second=0, microsecond=0)
    start = (datetime.strptime(a.date_from, "%Y-%m-%d") if a.date_from
             else end - timedelta(days=a.days))

    out = Path(a.out)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    raw_path = out / "raw" / f"securitiesSummary_{datetime.now(TZ):%Y%m%d_%H%M%S}.jsonl"
    client, all_rows, failed = Client(), [], []

    print(f"{len(symbols)} mã, từ {start:%Y/%m/%d} đến {end:%Y/%m/%d}")
    with open(raw_path, "w", encoding="utf-8") as raw_fh:
        for i, sym in enumerate(symbols, 1):
            try:
                rows = fetch_symbol(client, sym, start, end, raw_fh)
                all_rows.extend(rows)
                print(f"[{i}/{len(symbols)}] {sym}: {len(rows)} phiên")
                if not rows:
                    failed.append(sym)
            except Exception as e:
                print(f"[{i}/{len(symbols)}] {sym}: LỖI {e}")
                failed.append(sym)

    if not all_rows:
        sys.exit("Không lấy được dòng nào.")
    df = normalize(all_rows)
    df.to_csv(out / "daily_prices.csv", index=False, encoding="utf-8")
    report = quality_report(df, symbols, failed)
    (out / "quality_report.txt").write_text(report, encoding="utf-8")
    print("\n" + report)


if __name__ == "__main__":
    main()