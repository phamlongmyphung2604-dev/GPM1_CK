"""Đọc data_store/daily_prices.csv và áp quy tắc D1-D13 (docs/dac_ta_chi_so.md)."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

RET_TOL = 0.002          # D4: lệch lợi suất quá 0,2 điểm % thì gắn cờ
SYSTEMATIC_FLAGS = 5     # D13: từ 5 ngày lệch trở lên coi là lịch sử không nhất quán
FOREIGN_COLS = ["foreign_buy_vol", "foreign_buy_value", "foreign_sell_vol",
                "foreign_sell_value", "remain_foreign_room", "total_foreign_room"]


def market_calendar(df, min_frac=0.8):
    """Lịch phiên thị trường: ngày có >= 80% số mã có dòng dữ liệu (D2)."""
    counts = df.groupby("trading_date")["symbol"].nunique()
    return counts[counts >= min_frac * counts.max()].index.sort_values()


def clean_prices(df):
    df = df.copy()
    df["trading_date"] = pd.to_datetime(df["trading_date"])
    df = df.sort_values(["symbol", "trading_date"]).drop_duplicates(["symbol", "trading_date"], keep="last")  # D1
    placeholder = (df["close"].fillna(0) <= 0) & (df["total_match"].fillna(0) == 0)                          # D11
    df = df[~placeholder].copy()
    fmax = df[["foreign_buy_value", "foreign_sell_value"]].max(axis=1)                                       # D12
    inconsistent = fmax > (df["total_match_value"].fillna(0) + df["deal_value"].fillna(0))
    df.loc[inconsistent, FOREIGN_COLS] = np.nan
    return df.reset_index(drop=True)


def flag_return_mismatch(df, cal, tol=RET_TOL):
    """D4: các phiên mà priceChangePercentage lệch close_t/close_t-1 - 1 quá tol."""
    d = df[df["close"] > 0].sort_values(["symbol", "trading_date"]).copy()
    d["idx"] = d["trading_date"].map(pd.Series(np.arange(len(cal)), index=cal))
    g = d.groupby("symbol")
    d["prev_close"] = g["close"].shift(1)
    d["prev_idx"] = g["idx"].shift(1)
    d = d[(d["idx"] - d["prev_idx"]) == 1].copy()          # chỉ xét hai phiên liên tiếp
    d["diff"] = d["price_change_pct"] / 100 - (d["close"] / d["prev_close"] - 1)
    return d.loc[d["diff"].abs() > tol, ["symbol", "trading_date", "diff"]].reset_index(drop=True)


def valid_since(flagged, min_flags=SYSTEMATIC_FLAGS):
    """D13: mã có >= min_flags ngày lệch -> chỉ dùng dữ liệu SAU ngày lệch cuối cùng."""
    return {sym: g["trading_date"].max() for sym, g in flagged.groupby("symbol") if len(g) >= min_flags}


@dataclass
class Panels:
    df: pd.DataFrame            # dữ liệu đã làm sạch (dạng dài)
    cal: pd.DatetimeIndex       # lịch phiên thị trường
    ret: pd.DataFrame           # lợi suất ngày (phiên x mã); NaN = không có quan sát hợp lệ
    flagged: pd.DataFrame       # các ngày lệch D4
    valid_since: dict           # D13

    def wide(self, col):
        return self.df.pivot(index="trading_date", columns="symbol", values=col).reindex(self.cal)

    @property
    def last_close(self):
        return self.df.sort_values("trading_date").groupby("symbol")["close"].last()

    @property
    def last_date(self):
        return self.df.groupby("symbol")["trading_date"].max()


def build_panels(df):
    df = clean_prices(df)
    cal = market_calendar(df)
    df = df[df["trading_date"].isin(cal)]
    flagged = flag_return_mismatch(df, cal)
    vs = valid_since(flagged)
    p = Panels(df=df, cal=cal, ret=None, flagged=flagged, valid_since=vs)
    ret = p.wide("price_change_pct") / 100
    for sym, last_bad in vs.items():
        ret.loc[ret.index <= last_bad, sym] = np.nan                   # D13
    p.ret = ret.where(p.wide("total_match").fillna(0) > 0)             # D2: phiên không giao dịch
    return p


def load_panels(path="data_store/daily_prices.csv"):
    return build_panels(pd.read_csv(path, parse_dates=["trading_date"]))


def load_index_returns(path="data_store/index_daily.csv", index="VN30"):
    """Lợi suất ngày của chỉ số (index_change_percent / 100), chỉ mục là ngày giao dịch."""
    d = pd.read_csv(path)
    d = d[d["index"] == index].copy()
    d["date"] = pd.to_datetime(d["req_date"], format="%Y/%m/%d")
    d = d.drop_duplicates("date", keep="last").set_index("date").sort_index()
    return d["index_change_percent"].astype(float) / 100