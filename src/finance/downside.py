"""Rủi ro giảm giá (docs/dac_ta_chi_so.md, mục 6.1-6.5).
VaR/ES/Kupiec dùng góc nhìn A (vị thế hiện tại); MDD và chuỗi phiên xấu nhất dùng góc nhìn B (giữ nguyên số lượng)."""
import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Optional

import numpy as np
import pandas as pd

from src.finance.risk import STATUS_NA, data_status


# ---------- VaR / ES (góc nhìn A) ----------
@dataclass
class VarES:
    var: Optional[float]       # tổn thất dương, dạng tỷ lệ (0,03 = 3%)
    es: Optional[float]
    n_obs: int
    n_tail: int
    status: str


def historical_var_es(port_ret, level=0.95, window=250):
    r = port_ret.dropna().tail(window)
    status = data_status(len(r), window)
    if status == STATUS_NA:
        return VarES(None, None, len(r), 0, status)
    q = float(np.quantile(r.values, 1 - level))
    tail = r[r <= q]
    return VarES(var=-q, es=-float(tail.mean()), n_obs=len(r), n_tail=len(tail), status=status)


def parametric_var(port_ret, level=0.95, window=250):
    """Đối chiếu: z * sigma trên CÙNG cửa sổ với VaR lịch sử (trung bình = 0)."""
    r = port_ret.dropna().tail(window)
    return NormalDist().inv_cdf(level) * float(r.std(ddof=1))


# ---------- Backtest Kupiec ----------
def equal_weight_series(ret, symbols):
    """Danh mục thử: đều trọng số các mã có dữ liệu mỗi ngày."""
    return ret[list(symbols)].mean(axis=1, skipna=True).dropna()


def rolling_var_backtest(port_ret, window=250, level=0.95):
    """Mỗi ngày dùng VaR tính từ `window` phiên TRƯỚC đó (đúng phương pháp ở 6.1)."""
    q = port_ret.rolling(window).quantile(1 - level).shift(1)
    out = pd.DataFrame({"ret": port_ret, "var": -q}).dropna()
    out["exceed"] = out["ret"] < -out["var"]
    return out


def kupiec_test(x, T, p=0.05):
    """LR_uc ~ chi2(1). Trả về (LR, p-value)."""
    def ll(prob):
        a = 0.0 if prob >= 1 else (T - x) * math.log(1 - prob)
        b = 0.0 if x == 0 else x * math.log(prob)
        return a + b
    lr = -2 * ll(p) + 2 * ll(x / T)
    lr = max(lr, 0.0)
    return lr, math.erfc(math.sqrt(lr / 2))          # sf của chi2 bậc 1


# ---------- Đường giá trị và sụt giảm (góc nhìn B) ----------
def value_path(ret, quantities, last_prices, cash=0.0):
    """V_t = cash + sum q_i * P~_i,t với giá điều chỉnh nối chuỗi từ giá mới nhất.
    Phiên không có lợi suất (NaN, ví dụ tạm ngừng) coi là giá không đổi.
    Đường bắt đầu từ ngày mọi mã trong danh mục đều có dữ liệu."""
    cols = list(quantities.index)
    R = ret[cols]
    first = R.apply(lambda s: s.first_valid_index())
    if first.isna().any():
        raise ValueError(f"Không có dữ liệu lợi suất cho: {list(first[first.isna()].index)}")
    R = R.loc[first.max():]
    g = 1 + R.fillna(0.0)
    after = g.iloc[::-1].cumprod().iloc[::-1].shift(-1).fillna(1.0)       # tích (1+r) của các phiên SAU t
    P = last_prices[cols].values / after.values
    return pd.Series(cash + (P * quantities.values).sum(axis=1), index=R.index)


@dataclass
class Drawdown:
    mdd: float                       # âm, ví dụ -0,25
    current: float
    trough_date: object
    recovery_sessions: Optional[int]  # None = chưa phục hồi


def drawdown_stats(V):
    dd = V / V.cummax() - 1
    trough = dd.idxmin()
    peak = V.loc[:trough].max()
    after = V.loc[trough:]
    back = after[after >= peak]
    rec = None if back.empty else int(V.index.get_loc(back.index[0]) - V.index.get_loc(trough))
    return Drawdown(mdd=float(dd.min()), current=float(dd.iloc[-1]), trough_date=trough, recovery_sessions=rec)


def worst_k_session_loss(V, k):
    """Mức thay đổi thấp nhất của giá trị danh mục qua k phiên liên tiếp (âm = lỗ)."""
    return float((V / V.shift(k) - 1).min())