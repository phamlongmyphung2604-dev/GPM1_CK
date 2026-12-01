"""Dòng tiền nước ngoài: bối cảnh, KHÔNG phải tín hiệu mua/bán (docs/dac_ta_chi_so.md, mục 8)."""
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

LABEL_BUY = "Áp lực mua ròng từ khối ngoại"
LABEL_SELL = "Áp lực bán ròng từ khối ngoại"
LABEL_NEUTRAL = "Trung tính"
LABEL_NA = "Không đủ dữ liệu"
ROOM_FLAG = 0.95


def rolling_nfr(nf, mv, k):
    """NFR_k = tổng NF / tổng giá trị khớp lệnh trong k phiên (chỉ cộng các phiên có dữ liệu nước ngoài).
    Cần ít nhất 80% số phiên của cửa sổ."""
    minp = max(1, int(np.ceil(0.8 * k)))
    num = nf.rolling(k, min_periods=minp).sum()
    den = mv.where(nf.notna()).rolling(k, min_periods=minp).sum()
    return num / den.where(den > 0)


def portfolio_score(nfr, s):
    """S_t = sum s_i * NFR_i,t, bỏ mã thiếu dữ liệu và chuẩn hóa lại tỷ trọng. Trả về (S, độ phủ tỷ trọng)."""
    X = nfr[list(s.index)]
    wsum = X.notna().mul(s, axis=1).sum(axis=1)
    score = X.fillna(0.0).mul(s, axis=1).sum(axis=1) / wsum.where(wsum > 0)
    return score, wsum


@dataclass
class ForeignFlow:
    score: Optional[float]             # NFR 20 phiên của danh mục
    z: Optional[float]
    label: str
    coverage: float                    # tỷ trọng cổ phiếu có dữ liệu nước ngoài
    relative: Optional[float]          # chênh so với NFR 20 phiên của cả rổ
    per_symbol: pd.DataFrame = field(default_factory=pd.DataFrame)


def foreign_flow(nf, mv, remain_room, total_room, s, k=20, k_short=5, z_window=250, z_min_obs=150, z_cut=1.0,
                 min_coverage=0.5):
    """nf, mv, remain_room, total_room: bảng rộng (phiên x mã) của cả rổ; s: tỷ trọng trong phần cổ phiếu của danh mục."""
    nfr = rolling_nfr(nf, mv, k)
    score, wsum = portfolio_score(nfr, s)
    last_score, coverage = score.iloc[-1], float(wsum.iloc[-1])

    hist = score.dropna().tail(z_window)
    z = None
    if pd.notna(last_score) and len(hist) >= z_min_obs and hist.std(ddof=1) > 0:
        z = float((last_score - hist.mean()) / hist.std(ddof=1))

    if pd.isna(last_score) or coverage < min_coverage or z is None:
        label = LABEL_NA
    elif z > z_cut:
        label = LABEL_BUY
    elif z < -z_cut:
        label = LABEL_SELL
    else:
        label = LABEL_NEUTRAL

    nf_u = nf.sum(axis=1, min_count=1).to_frame("u")
    mv_u = mv.where(nf.notna()).sum(axis=1, min_count=1).to_frame("u")
    u = rolling_nfr(nf_u, mv_u, k)["u"].iloc[-1]
    relative = None if (pd.isna(last_score) or pd.isna(u)) else float(last_score - u)

    cols = list(s.index)
    usage = 1 - remain_room[cols].iloc[-1] / total_room[cols].iloc[-1]
    table = pd.DataFrame({
        "nf_5d": nf[cols].tail(k_short).sum(min_count=1),
        "nf_20d": nf[cols].tail(k).sum(min_count=1),
        "nfr_20d": nfr[cols].iloc[-1],
        "room_usage": usage,
    })
    table["ghi_chu"] = ""
    table.loc[table["nfr_20d"].isna(), "ghi_chu"] = "Không có dữ liệu nước ngoài"
    table.loc[table["room_usage"] > ROOM_FLAG, "ghi_chu"] = "Gần hết room ngoại: dòng tiền bị chặn cơ học"
    return ForeignFlow(score=None if pd.isna(last_score) else float(last_score), z=z, label=label,
                       coverage=coverage, relative=relative, per_symbol=table)