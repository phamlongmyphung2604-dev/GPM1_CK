"""Mức độ tập trung theo mã và theo ngành (docs/dac_ta_chi_so.md, mục 3)."""
from dataclasses import dataclass

import pandas as pd


@dataclass
class Concentration:
    w: pd.Series                 # tỷ trọng trên TỔNG TÀI SẢN (gồm tiền mặt)
    s: pd.Series                 # tỷ trọng trong PHẦN CỔ PHIẾU
    cash_weight: float
    hhi: float
    n_eff: float
    n_eff_ratio: float           # N_eff / N
    top1: float
    top3: float
    sector_weights: pd.Series    # tỷ trọng ngành trên tổng tài sản
    sector_hhi: float
    n_eff_sector: float
    top_sector: float
    top_sector_name: str


def portfolio_weights(values, cash=0.0):
    """values: Series giá trị từng mã (đồng). Trả về (w, s, tỷ trọng tiền mặt)."""
    values = pd.Series(values, dtype=float)
    values = values[values != 0]
    if (values < 0).any() or cash < 0:
        raise ValueError("Giá trị cổ phiếu và tiền mặt không được âm (không bán khống)")
    equity = values.sum()
    if equity <= 0:
        raise ValueError("Danh mục không có cổ phiếu")
    total = equity + cash
    return values / total, values / equity, cash / total


def concentration(values, cash=0.0, sector_of=None):
    w, s, cash_w = portfolio_weights(values, cash)
    hhi = float((s ** 2).sum())
    n_eff = 1.0 / hhi
    sectors = pd.Series({sym: (sector_of.get(sym, "Không rõ") if sector_of is not None else "Không rõ")
                         for sym in w.index})
    sector_w = w.groupby(sectors).sum().sort_values(ascending=False)
    sector_s = s.groupby(sectors).sum()
    sector_hhi = float((sector_s ** 2).sum())
    ordered = w.sort_values(ascending=False)
    return Concentration(
        w=w, s=s, cash_weight=float(cash_w), hhi=hhi, n_eff=n_eff, n_eff_ratio=n_eff / len(w),
        top1=float(ordered.iloc[0]), top3=float(ordered.iloc[:3].sum()),
        sector_weights=sector_w, sector_hhi=sector_hhi, n_eff_sector=1.0 / sector_hhi,
        top_sector=float(sector_w.iloc[0]), top_sector_name=str(sector_w.index[0]),
    )