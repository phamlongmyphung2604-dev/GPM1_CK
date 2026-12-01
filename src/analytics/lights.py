"""Năm đèn cảnh báo (docs/dac_ta_chi_so.md, mục 9). Ngưỡng là QUY ƯỚC CỦA SẢN PHẨM, chưa phải chuẩn rủi ro."""
from dataclasses import dataclass

import numpy as np

GREEN, YELLOW, RED, NA = "Xanh", "Vàng", "Đỏ", "Không đủ dữ liệu"

# (vàng, đỏ). Có thể chỉnh trong ứng dụng và phải ghi rõ trong báo cáo.
THRESHOLDS = {
    "top1": (0.25, 0.40), "top_sector": (0.40, 0.60), "n_eff_ratio": (0.8, 0.5),   # n_eff_ratio: nhỏ hơn thì xấu
    "vol_ratio": (1.0, 1.3), "avg_corr": (0.5, 0.7), "es": (0.03, 0.05), "k90": (2, 5),
}


@dataclass
class Light:
    name: str
    color: str
    value: str
    text: str


def _worse(value, yellow, red):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return NA
    if value >= red:
        return RED
    return YELLOW if value >= yellow else GREEN


def _rank(c):
    return {NA: -1, GREEN: 0, YELLOW: 1, RED: 2}[c]


def market_vol(mkt, window=60, trading_days=252):
    return float(mkt.dropna().tail(window).std(ddof=1) * np.sqrt(trading_days))


def concentration_light(c):
    y1, r1 = THRESHOLDS["top1"]; ys, rs = THRESHOLDS["top_sector"]; yn, rn = THRESHOLDS["n_eff_ratio"]
    colors = [_worse(c.top1, y1, r1), _worse(c.top_sector, ys, rs),
              RED if c.n_eff_ratio < rn else (YELLOW if c.n_eff_ratio < yn else GREEN)]
    color = max(colors, key=_rank)
    top_sym = c.w.idxmax()
    return Light("Tập trung", color, f"Top1 {c.top1:.0%}, ngành lớn nhất {c.top_sector:.0%}",
                 f"{top_sym} chiếm {c.top1:.0%} tổng tài sản; ngành {c.top_sector_name} chiếm {c.top_sector:.0%}. "
                 f"Số mã hiệu dụng {c.n_eff:.1f}/{len(c.w)}.")


def volatility_light(r, mkt_vol):
    if r.port_vol_annual is None or mkt_vol is None or mkt_vol <= 0:
        return Light("Biến động", NA, "-", "Chưa đủ dữ liệu để tính biến động.")
    ratio = r.port_vol_annual / mkt_vol
    y, rd = THRESHOLDS["vol_ratio"]
    top = r.rc_pct.idxmax()
    return Light("Biến động", _worse(ratio, y, rd), f"{r.port_vol_annual:.1%}/năm ({ratio:.2f}x thị trường)",
                 f"Biến động danh mục {r.port_vol_annual:.1%}/năm so với VN30 {mkt_vol:.1%}. "
                 f"{top} đóng góp {r.rc_pct[top]:.0%} rủi ro.")


def correlation_light(r):
    if r.avg_corr is None:
        return Light("Tương quan", NA, "-", "Cần ít nhất 2 mã để tính tương quan.")
    y, rd = THRESHOLDS["avg_corr"]
    pairs = "; ".join(f"{a}-{b}: {v:.2f}" for a, b, v in r.high_pairs[:3]) or "không có cặp nào vượt 0,7"
    return Light("Tương quan", _worse(r.avg_corr, y, rd), f"{r.avg_corr:.2f}",
                 f"Tương quan trung bình có trọng số {r.avg_corr:.2f}. Cặp cao: {pairs}.")


def downside_light(v):
    if v.es is None:
        return Light("Rủi ro giảm giá", NA, "-", "Chưa đủ dữ liệu để tính VaR/ES.")
    y, rd = THRESHOLDS["es"]
    return Light("Rủi ro giảm giá", _worse(v.es, y, rd), f"ES {v.es:.1%}",
                 f"Trong 5% số phiên tệ nhất, danh mục mất từ {v.var:.1%} trở lên, trung bình {v.es:.1%} "
                 f"(đây không phải mức lỗ tối đa).")


def liquidity_light(L, phi=0.2):
    y, rd = THRESHOLDS["k90"]
    slowest = L.days.replace(np.inf, np.nan).idxmax() if L.days.notna().any() else None
    inf = np.isinf(L.k90)
    value = "Không thanh lý được" if inf else f"{L.k90:.0f} ngày để bán 90%"
    return Light("Thanh khoản", RED if inf else _worse(L.k90, y, rd), value,
                 f"Với tỷ lệ tham gia {phi:.0%} khối lượng khớp lệnh: bán 50% mất {L.k50:.0f} ngày, "
                 f"90% mất {L.k90:.0f} ngày. Mã chậm nhất: {slowest}.")