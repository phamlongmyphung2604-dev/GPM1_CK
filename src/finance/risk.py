"""Biến động, đóng góp rủi ro, tương quan (docs/dac_ta_chi_so.md, mục 4-5; góc nhìn A: trọng số hiện tại)."""
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

STATUS_OK, STATUS_LIMITED, STATUS_NA = "Đủ dữ liệu", "Hạn chế", "Không đủ để tính"


def data_status(n_obs, window, limited_frac=0.6):
    if n_obs >= window:
        return STATUS_OK
    if n_obs >= limited_frac * window:
        return STATUS_LIMITED
    return STATUS_NA


@dataclass
class RiskStats:
    status: str
    n_obs: int
    window: int
    vol_daily: Optional[pd.Series] = None
    vol_annual: Optional[pd.Series] = None
    port_vol_daily: Optional[float] = None
    port_vol_annual: Optional[float] = None
    mctr: Optional[pd.Series] = None            # (Σw)_i / σ_p
    rc: Optional[pd.Series] = None              # w_i * MCTR_i (đơn vị ngày), tổng = σ_p
    rc_pct: Optional[pd.Series] = None          # RC_i / σ_p, có thể âm
    diversification_ratio: Optional[float] = None
    corr: Optional[pd.DataFrame] = None
    avg_corr: Optional[float] = None
    high_pairs: list = field(default_factory=list)


def risk_stats(returns, w, window=60, trading_days=252, min_obs=20,
               high_corr=0.7, min_pair_weight=0.10):
    """returns: lợi suất ngày (phiên x mã). w: tỷ trọng trên tổng tài sản của các mã trong danh mục.
    Chỉ dùng các phiên trong `window` phiên gần nhất mà MỌI mã đều có quan sát hợp lệ."""
    cols = list(w.index)
    R = returns[cols].tail(window).dropna()
    n = len(R)
    status = data_status(n, window)
    if status == STATUS_NA or n < min_obs:
        return RiskStats(status=STATUS_NA, n_obs=n, window=window)

    S = R.cov().values                                  # mẫu, n-1
    wv = w.values.astype(float)
    sig = np.sqrt(np.diag(S))
    sp = float(np.sqrt(wv @ S @ wv))
    if sp <= 0 or np.isnan(sp):
        return RiskStats(status=STATUS_NA, n_obs=n, window=window)
    sw = S @ wv
    mctr = sw / sp
    rc = wv * mctr
    corr = R.corr()
    k = np.sqrt(trading_days)

    avg_corr, pairs = None, []
    if len(cols) >= 2:
        ww = np.outer(wv, wv)
        off = ~np.eye(len(cols), dtype=bool)
        avg_corr = float((ww[off] * corr.values[off]).sum() / ww[off].sum())
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                if corr.values[i, j] > high_corr and wv[i] >= min_pair_weight and wv[j] >= min_pair_weight:
                    pairs.append((cols[i], cols[j], float(corr.values[i, j])))

    return RiskStats(
        status=status, n_obs=n, window=window,
        vol_daily=pd.Series(sig, index=cols), vol_annual=pd.Series(sig * k, index=cols),
        port_vol_daily=sp, port_vol_annual=sp * k,
        mctr=pd.Series(mctr, index=cols), rc=pd.Series(rc, index=cols),
        rc_pct=pd.Series(rc / sp, index=cols),
        diversification_ratio=float((wv * sig).sum() / sp),
        corr=corr, avg_corr=avg_corr, high_pairs=pairs,
    )


def portfolio_returns(returns, w, window=None):
    """Chuỗi lợi suất danh mục theo trọng số hiện tại (góc nhìn A).
    Lấy `window` phiên gần nhất (nếu có), rồi chỉ giữ các phiên mọi mã đều có dữ liệu."""
    R = returns[list(w.index)]
    if window:
        R = R.tail(window)
    return (R.dropna() * w).sum(axis=1)