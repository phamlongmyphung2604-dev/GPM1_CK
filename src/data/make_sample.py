"""Tạo bộ dữ liệu mẫu nhỏ trong data_sample/ từ data_store/, để người chấm chạy được ứng dụng mà không cần khóa API.
    py src/data/make_sample.py --sessions 400
Dùng bộ mẫu (PowerShell):  $env:FOLIOCHECK_DATA="data_sample"; py -m streamlit run src/app/app.py
Dữ liệu thuộc nguồn SSI, chỉ dùng cho mục đích học thuật."""
import argparse
import shutil
from pathlib import Path

import pandas as pd


def make_sample(src="data_store", dst="data_sample", sessions=400):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(src / "daily_prices.csv", parse_dates=["trading_date"])
    dates = sorted(df["trading_date"].unique())[-sessions:]
    df[df["trading_date"].isin(dates)].to_csv(dst / "daily_prices.csv", index=False, encoding="utf-8")
    if (src / "index_daily.csv").exists():
        idx = pd.read_csv(src / "index_daily.csv")
        keep = {pd.Timestamp(d).strftime("%Y/%m/%d") for d in dates}
        idx[idx["req_date"].isin(keep)].to_csv(dst / "index_daily.csv", index=False, encoding="utf-8")
    info = src / "securities_info.csv"
    if info.exists() and info.resolve() != (dst / "securities_info.csv").resolve():
        shutil.copy(info, dst / "securities_info.csv")
    return len(dates)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data_store")
    ap.add_argument("--dst", default="data_sample")
    ap.add_argument("--sessions", type=int, default=400)
    a = ap.parse_args()
    print(f"Đã ghi {make_sample(a.src, a.dst, a.sessions)} phiên vào {a.dst}/")
