"""Kiểm tra nhanh dữ liệu lịch sử: dòng lỗi, phiên thiếu, mẫu số dòng tiền ngoại,
đối chiếu lợi suất (D4), dòng trùng.  Chạy từ thư mục gốc:
    python src/data/quick_checks.py
Đọc data_store/daily_prices.csv, ghi chi tiết vào data_store/checks/."""
import json
import sys
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)


def main():
    src = Path("data_store/daily_prices.csv")
    if not src.exists():
        sys.exit("Chưa có data_store/daily_prices.csv - chạy fetch_history.py trước")
    out = Path("data_store/checks")
    out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(src, parse_dates=["trading_date"])

    # Lịch phiên thị trường: ngày có >= 80% số mã có dòng dữ liệu
    counts = df.groupby("trading_date")["symbol"].nunique()
    cal = counts[counts >= 0.8 * counts.max()].index
    print(f"Số dòng {len(df)} | số phiên theo lịch thị trường: {len(cal)}")

    print("\n== 1. Dòng giá/khối lượng không hợp lệ (close<=0 hoặc total_match<0)")
    bad = df[(df.close <= 0) | (df.total_match < 0)]
    print("Tổng:", len(bad))
    if len(bad):
        print(bad.groupby("symbol").size().to_string())
        print(bad.head(10)[["symbol", "trading_date", "open", "close", "price_change_pct",
                            "total_match", "total_match_value"]].to_string(index=False))
        bad.to_csv(out / "invalid_rows.csv", index=False)

    print("\n== 2. Phiên không giao dịch / thiếu dòng của từng mã")
    zero = df[df.total_match == 0].groupby("symbol").size()
    print("Số dòng có khối lượng khớp = 0:", dict(zero) or "không")
    rows = []
    for sym, g in df.groupby("symbol"):
        d0, d1 = g.trading_date.min(), g.trading_date.max()
        exp = cal[(cal >= d0) & (cal <= d1)]
        rows.append((sym, d0.date(), d1.date(), len(g), len(set(exp) - set(g.trading_date))))
    print(pd.DataFrame(rows, columns=["mã", "từ", "đến", "số dòng", "phiên thiếu trong khoảng"])
          .to_string(index=False))

    print("\n== 3. Dữ liệu nước ngoài bị thiếu theo mã")
    miss = df[df.foreign_buy_value.isna()]
    if len(miss):
        print(miss.groupby("symbol")["trading_date"].agg(["count", "min", "max"]).to_string())

    print("\n== 4. Mẫu số dòng tiền ngoại: trường nước ngoài có gồm thỏa thuận không?")
    f = df.dropna(subset=["foreign_buy_value", "foreign_sell_value"]).copy()
    f = f[f.total_match_value > 0]
    f["fmax"] = f[["foreign_buy_value", "foreign_sell_value"]].max(axis=1)
    over_match = f[f.fmax > f.total_match_value]
    over_both = f[f.fmax > f.total_match_value + f.deal_value.fillna(0)]
    print(f"Số dòng xét: {len(f)} | nước ngoài > giá trị khớp lệnh: {len(over_match)} "
          f"| nước ngoài > khớp lệnh + thỏa thuận: {len(over_both)}")
    print("Tỷ lệ max(mua, bán nước ngoài) / giá trị khớp lệnh:")
    print((f.fmax / f.total_match_value).describe().to_string())
    if len(over_match):
        print(over_match.groupby("symbol").size().sort_values(ascending=False).head(8).to_string())
        over_match.to_csv(out / "foreign_over_match.csv", index=False)

    print("\n== 5. Đối chiếu lợi suất (D4): priceChangePercentage so với close_t/close_t-1 - 1")
    d = df[df.close > 0].sort_values(["symbol", "trading_date"]).copy()
    pos = {dt: i for i, dt in enumerate(cal)}
    d["idx"] = d.trading_date.map(pos)
    d["prev_close"] = d.groupby("symbol")["close"].shift(1)
    d["prev_idx"] = d.groupby("symbol")["idx"].shift(1)
    d = d[d.idx.notna() & d.prev_idx.notna() & ((d.idx - d.prev_idx) == 1)].copy()
    d["ret_close"] = d.close / d.prev_close - 1
    d["ret_pct"] = d.price_change_pct / 100
    d["diff"] = d.ret_pct - d.ret_close
    d["ref_vs_prev"] = (d.close - d.price_change) / d.prev_close - 1   # giá tham chiếu so với đóng cửa hôm trước
    implied = d.price_change / (d.close - d.price_change)
    print("Sai lệch lớn nhất giữa pct và price_change/(close-price_change):",
          round(float((implied - d.ret_pct).abs().max()), 5))
    flagged = d[d["diff"].abs() > 0.002]
    print(f"Cặp phiên liên tiếp: {len(d)} | lệch > 0,2 điểm %: {len(flagged)}")
    if len(flagged):
        print(flagged.groupby("symbol").size().sort_values(ascending=False).head(10).to_string())
        print(flagged.sort_values("diff", key=abs, ascending=False).head(12)[
            ["symbol", "trading_date", "prev_close", "close", "price_change_pct",
             "ret_close", "diff", "ref_vs_prev"]].to_string(index=False))
        flagged.to_csv(out / "flagged_returns.csv", index=False)

    print("\n== 6. Dòng trùng trong file thô mới nhất")
    raws = sorted(Path("data_store/raw").glob("securitiesSummary_*.jsonl"))
    if raws:
        with open(raws[-1], encoding="utf-8") as fh:
            r = pd.DataFrame([json.loads(line)["row"] for line in fh])
        dup = r[r.duplicated(["symbol", "tradingDate"], keep=False)]
        groups = dup.drop_duplicates().groupby(["symbol", "tradingDate"]).size()
        print(f"File {raws[-1].name}: {len(r)} dòng | dòng thuộc nhóm trùng: {len(dup)} "
              f"| nhóm trùng có giá trị mâu thuẫn: {int((groups > 1).sum())}")
    print(f"\nChi tiết đã ghi trong {out}/")


if __name__ == "__main__":
    main()