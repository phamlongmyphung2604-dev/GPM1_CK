"""Stress test: kịch bản giả định, KHÔNG phải dự báo (docs/dac_ta_chi_so.md, mục 6.6)."""
import numpy as np
import pandas as pd


def betas(ret, mkt, symbols, window=250, min_obs=150):
    """beta_i = Cov(r_i, r_m) / Var(r_m) trên `window` phiên gần nhất có đủ dữ liệu; NaN nếu quá ít quan sát."""
    m = mkt.reindex(ret.index).rename("mkt")
    out = {}
    for s in symbols:
        d = pd.concat([ret[s], m], axis=1).tail(window).dropna()
        out[s] = np.nan if len(d) < min_obs else float(d.cov().iloc[0, 1] / d["mkt"].var())
    return pd.Series(out)


def equal_weight_proxy(ret, symbols):
    """Proxy trọng số đều của các mã (KHÔNG phải chỉ số VN30 lịch sử chính thức)."""
    return ret[list(symbols)].mean(axis=1, skipna=True)


def scenario_loss(w, shocks):
    """shocks: lợi suất giả định của từng mã (âm = giảm). Trả về tổn thất dương trên tổng tài sản."""
    return float(-(w * shocks.reindex(w.index).fillna(0.0)).sum())


def market_stress(w, beta, drops=(0.03, 0.05, 0.10)):
    """Thị trường giảm x%: sốc mỗi mã = -beta_i * x. Mã thiếu beta được giả định beta = 1 và liệt kê rõ."""
    b = beta.reindex(w.index)
    assumed = list(b[b.isna()].index)
    b = b.fillna(1.0)
    return {x: scenario_loss(w, -b * x) for x in drops}, float((w * b).sum()), assumed


def sector_stress(w, sector_of, drop=0.15):
    """Mỗi ngành đang nắm giảm `drop`, các mã khác giữ nguyên. Trả về Series (ngành -> tổn thất), lớn nhất trước."""
    sec = pd.Series({s: sector_of.get(s, "Không rõ") for s in w.index})
    res = {k: scenario_loss(w, pd.Series(-drop, index=g.index)) for k, g in sec.groupby(sec)}
    return pd.Series(res).sort_values(ascending=False)