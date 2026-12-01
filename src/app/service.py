"""Lớp tính toán cho giao diện: gom các mô-đun thành một lần phân tích danh mục (không phụ thuộc Streamlit)."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.analytics.foreign_flow import ForeignFlow, foreign_flow
from src.analytics.lights import (Light, concentration_light, correlation_light, downside_light,
                                  liquidity_light, market_vol, volatility_light)
from src.data.loader import build_panels, load_index_returns
from src.data.sectors import load_sector_map
from src.finance.concentration import Concentration, concentration
from src.finance.downside import (Drawdown, VarES, drawdown_stats, equal_weight_series, historical_var_es,
                                  kupiec_test, parametric_var, rolling_var_backtest, value_path,
                                  worst_k_session_loss)
from src.finance.liquidity import (Liquidity, liquidity_profile, liquidity_scenarios, status_flags,
                                   volume_profile)
from src.finance.risk import RiskStats, STATUS_LIMITED, STATUS_NA, STATUS_OK, data_status, portfolio_returns, risk_stats
from src.finance.stress import betas, equal_weight_proxy, market_stress, sector_stress


@dataclass
class Params:
    window_vol: int = 60
    window_var: int = 250
    level: float = 0.95
    phi: float = 0.2
    adv_window: int = 20


@dataclass
class Context:
    panels: object
    sectors: pd.Series
    mkt: pd.Series
    mkt_name: str
    universe: list
    as_of: pd.Timestamp


def load_context(data_dir=None):
    """Nạp dữ liệu từ thư mục data_dir (mặc định biến môi trường FOLIOCHECK_DATA, nếu không có thì data_store)."""
    base = Path(data_dir or os.environ.get("FOLIOCHECK_DATA", "data_store"))
    prices_path, info_path, index_path = (base / "daily_prices.csv", base / "securities_info.csv",
                                          base / "index_daily.csv")
    panels = build_panels(pd.read_csv(prices_path, parse_dates=["trading_date"]))
    sectors = load_sector_map(info_path)
    if Path(index_path).exists():
        mkt = load_index_returns(index_path, "VN30").reindex(panels.cal)
        name = "Chỉ số VN30 (API SSI)"
    else:
        full = [c for c in panels.ret.columns if panels.ret[c].notna().mean() >= 0.9]
        mkt = equal_weight_proxy(panels.ret, full)
        name = "Proxy trọng số đều của các mã VN30 hiện tại (không phải chỉ số chính thức)"
    return Context(panels=panels, sectors=sectors, mkt=mkt, mkt_name=name,
                   universe=list(panels.ret.columns), as_of=panels.cal[-1])


def validate_holdings(holdings, ctx):
    """Trả về (danh mục sạch, lỗi, cảnh báo). holdings: dict hoặc danh sách (mã, số cổ phiếu);
    mã xuất hiện nhiều lần được cộng dồn và có cảnh báo."""
    clean, errors, warnings, dup = {}, [], [], set()
    pairs = holdings.items() if hasattr(holdings, "items") else holdings
    for sym, qty in pairs:
        s = str(sym).strip().upper()
        if not s:
            continue
        if s not in ctx.universe:
            errors.append(f"{s}: ngoài phạm vi VN30 hiện tại của hệ thống")
            continue
        try:
            q = float(qty)
        except (TypeError, ValueError):
            q = float("nan")
        if not (q > 0) or q != int(q):
            errors.append(f"{s}: số cổ phiếu phải là số nguyên dương")
            continue
        if s in clean:
            dup.add(s)
        clean[s] = clean.get(s, 0) + int(q)
    for s in sorted(dup):
        warnings.append(f"{s}: xuất hiện nhiều dòng, hệ thống đã cộng dồn số cổ phiếu.")
    p = ctx.panels
    for s in clean:
        if s in p.valid_since:
            warnings.append(f"{s}: lịch sử đến {p.valid_since[s]:%d/%m/%Y} không nhất quán, chỉ dùng dữ liệu sau ngày đó.")
        n = int(p.ret[s].notna().sum())
        if n < 250:
            warnings.append(f"{s}: chỉ có {n} phiên hợp lệ, một số chỉ số ở trạng thái 'Hạn chế'.")
        if p.last_date[s] < ctx.as_of:
            warnings.append(f"{s}: không có dữ liệu phiên {ctx.as_of:%d/%m/%Y} (có thể tạm ngừng giao dịch).")
    return clean, errors, warnings


@dataclass
class Analysis:
    total: float
    values: pd.Series
    prices: pd.Series
    qty: pd.Series
    conc: Concentration
    risk: RiskStats
    var: VarES
    par_var: Optional[float]
    dd: Optional[Drawdown]
    worst5: Optional[float]
    worst10: Optional[float]
    path_len: int
    market_losses: dict
    port_beta: float
    assumed_beta: list
    betas: pd.Series
    sector_losses: pd.Series
    liq: Liquidity
    vol_profile: pd.DataFrame
    liq_scenarios: pd.DataFrame
    flags: dict
    foreign: ForeignFlow
    lights: list
    quality: list = field(default_factory=list)


def analyze(holdings, cash, ctx, params=None):
    p = params or Params()
    ret = ctx.panels.ret
    q = pd.Series(holdings, dtype=float)
    prices = ctx.panels.last_close[list(q.index)]
    values = q * prices
    conc = concentration(values, cash, sector_of=ctx.sectors)
    w = conc.w
    q, prices, values = q[w.index], prices[w.index], values[w.index]
    syms = list(w.index)
    total = float(values.sum() + cash)

    risk = risk_stats(ret, w, window=p.window_vol)
    pr = portfolio_returns(ret, w, window=p.window_var)
    var = historical_var_es(pr, p.level, p.window_var)
    par = parametric_var(pr, p.level, p.window_var) if var.status != STATUS_NA else None

    dd = worst5 = worst10 = None
    path_len = 0
    try:
        V = value_path(ret, q, prices, cash).tail(p.window_var)
        path_len = len(V)
        if path_len >= 2:
            dd = drawdown_stats(V)
            worst5 = worst_k_session_loss(V, 5) if path_len > 5 else None
            worst10 = worst_k_session_loss(V, 10) if path_len > 10 else None
    except ValueError:
        pass

    b = betas(ret, ctx.mkt, syms, p.window_var)
    market_losses, port_beta, assumed = market_stress(w, b)
    sector_losses = sector_stress(w, ctx.sectors)

    vol = ctx.panels.wide("total_match")[syms]
    vp = volume_profile(vol, p.adv_window)
    liq = liquidity_profile(values, q, vp["vol_median"], p.phi)
    scen = liquidity_scenarios(values, q, vp["vol_median"])
    flags = status_flags(ret.iloc[-1][syms].fillna(0.0), vol.iloc[-1].fillna(0.0), vp["vol_median"])

    wide = ctx.panels.wide
    nf = wide("foreign_buy_value") - wide("foreign_sell_value")
    ff = foreign_flow(nf, wide("total_match_value"), wide("remain_foreign_room"),
                      wide("total_foreign_room"), conc.s)

    lights = [concentration_light(conc), volatility_light(risk, market_vol(ctx.mkt, p.window_vol)),
              correlation_light(risk), downside_light(var), liquidity_light(liq, p.phi)]

    cov_status = STATUS_OK if ff.coverage >= 0.8 else (STATUS_LIMITED if ff.coverage >= 0.5 else STATUS_NA)
    quality = [
        (f"Biến động và tương quan ({p.window_vol} phiên)", risk.status, f"{risk.n_obs}/{risk.window} phiên chung"),
        (f"VaR/ES ({p.window_var} phiên)", var.status, f"{var.n_obs}/{p.window_var} phiên"),
        ("Sụt giảm và chuỗi phiên xấu nhất", data_status(path_len, p.window_var), f"đường giá trị {path_len} phiên"),
        ("Beta (stress thị trường)", STATUS_LIMITED if assumed else STATUS_OK,
         f"mã giả định beta = 1: {', '.join(assumed)}" if assumed else "đủ dữ liệu cho mọi mã"),
        ("Dòng tiền nước ngoài", cov_status, f"độ phủ {ff.coverage:.0%} tỷ trọng cổ phiếu"),
    ]
    return Analysis(total=total, values=values, prices=prices, qty=q, conc=conc, risk=risk, var=var,
                    par_var=par, dd=dd, worst5=worst5, worst10=worst10, path_len=path_len,
                    market_losses=market_losses, port_beta=port_beta, assumed_beta=assumed, betas=b,
                    sector_losses=sector_losses, liq=liq, vol_profile=vp, liq_scenarios=scen, flags=flags,
                    foreign=ff, lights=lights, quality=quality)


def backtest_summary(ctx, window=250, level=0.95):
    """Kupiec trên danh mục thử đều trọng số của các mã có lịch sử gần đầy đủ (có thiên lệch sống sót)."""
    cov = ctx.panels.ret.notna().mean()
    syms = list(cov[cov >= 0.9].index)
    bt = rolling_var_backtest(equal_weight_series(ctx.panels.ret, syms), window, level)
    T = len(bt)
    if T == 0:
        return None
    x = int(bt["exceed"].sum())
    lr, pv = kupiec_test(x, T, 1 - level)
    return dict(symbols=syms, T=T, x=x, rate=x / T, expected=1 - level, lr=lr, p_value=pv,
                first=bt.index[0], last=bt.index[-1])


def d4_summary(ctx):
    f = ctx.panels.flagged
    if f.empty:
        return pd.DataFrame(columns=["Mã", "Số ngày lệch", "Ngày đầu", "Ngày cuối", "Xử lý"])
    g = f.groupby("symbol")["trading_date"].agg(["count", "min", "max"]).reset_index()
    g.columns = ["Mã", "Số ngày lệch", "Ngày đầu", "Ngày cuối"]
    g["Xử lý"] = g["Mã"].map(lambda s: "Chỉ dùng dữ liệu sau ngày cuối (D13)" if s in ctx.panels.valid_since
                             else "Coi là ngày giao dịch không hưởng quyền, giữ nguyên")
    return g
