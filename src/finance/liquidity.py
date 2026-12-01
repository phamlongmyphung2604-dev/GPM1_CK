"""Thanh khoản và đường thanh lý (docs/dac_ta_chi_so.md, mục 7). Chỉ dùng khối lượng khớp lệnh."""
from dataclasses import dataclass

import numpy as np
import pandas as pd


def volume_profile(vol, window=20):
    """vol: phiên x mã (total_match), NaN = chưa niêm yết / không có dòng.
    Sau ngày niêm yết, phiên thiếu dòng được tính là 0 (không bán được trong ngày đó)."""
    w = vol.tail(window)
    rows = {}
    for sym in vol.columns:
        listed = vol[sym].first_valid_index()
        if listed is None:
            rows[sym] = dict(vol_median=np.nan, vol_median_trading=np.nan, adv_mean=np.nan,
                             non_trading_sessions=0, n_obs=0)
            continue
        s = w.loc[w.index >= listed, sym].fillna(0.0)
        pos = s[s > 0]
        rows[sym] = dict(vol_median=float(s.median()) if len(s) else np.nan,
                         vol_median_trading=float(pos.median()) if len(pos) else np.nan,
                         adv_mean=float(s.mean()) if len(s) else np.nan,
                         non_trading_sessions=int((s == 0).sum()), n_obs=len(s))
    return pd.DataFrame(rows).T


def liquidation_days(q, vol, phi=0.2):
    """Số ngày bán hết từng mã: q / (phi * khối lượng). Khối lượng 0 cho vô cực; NaN giữ NaN."""
    return q / (phi * vol.astype(float))


@dataclass
class Liquidity:
    days: pd.Series
    k50: float
    k90: float
    k100: float
    weighted_days: float
    curve: pd.Series          # F(k): tỷ lệ giá trị bán được sau k ngày


def _first_k(F, level):
    ok = np.nonzero(F >= level - 1e-12)[0]
    return float(ok[0]) if len(ok) else float("inf")


def liquidity_profile(values, q, vol, phi=0.2, k_max=500):
    """values: giá trị từng mã (đồng); q: số cổ phiếu; vol: khối lượng khớp cơ sở (cổ phiếu/ngày)."""
    idx = list(values.index)
    v, qq = values[idx].astype(float), q[idx].astype(float)
    vol = vol.reindex(idx).astype(float)
    days = liquidation_days(qq, vol, phi)
    k = np.arange(0, k_max + 1)
    cap = np.nan_to_num(phi * vol.values, nan=0.0)                 # thiếu dữ liệu: coi như không bán được
    frac = np.minimum(1.0, np.outer(k, cap) / qq.values)
    F = frac @ v.values / v.sum()
    s = v / v.sum()
    return Liquidity(days=days, k50=_first_k(F, 0.5), k90=_first_k(F, 0.9), k100=_first_k(F, 1.0),
                     weighted_days=float((s * days).sum()), curve=pd.Series(F, index=k))


def liquidity_scenarios(values, q, vol, phis=(0.1, 0.2, 0.3), size_mults=(1, 5, 10), vol_mults=(1.0, 0.5)):
    """Bảng k50/k90/k100 theo giả định: tỷ lệ tham gia, quy mô danh mục x m (giữ khối lượng và giá),
    và thanh khoản giảm (khối lượng x vol_mult)."""
    rows = []
    for phi in phis:
        for m in size_mults:
            for vm in vol_mults:
                L = liquidity_profile(values * m, q * m, vol * vm, phi)
                rows.append(dict(phi=phi, size_mult=m, vol_mult=vm, k50=L.k50, k90=L.k90, k100=L.k100))
    return pd.DataFrame(rows)


def status_flags(last_ret, last_vol, vol_median, floor_ret=-0.068, low_frac=0.2):
    """Cờ trạng thái giao dịch theo mã (xấp xỉ, vì biên độ HOSE là ±7%)."""
    flags = {}
    for s in last_ret.index:
        f = []
        if last_ret[s] <= floor_ret:
            f.append("Nghi chạm sàn")
        if last_vol.get(s, 0) == 0:
            f.append("Không giao dịch phiên gần nhất")
        elif vol_median.get(s, 0) > 0 and last_vol[s] < low_frac * vol_median[s]:
            f.append("Khối lượng thấp bất thường")
        flags[s] = f
    return flags