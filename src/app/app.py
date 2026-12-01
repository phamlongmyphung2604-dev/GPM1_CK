"""FolioCheck VN - giao diện Streamlit.   Chạy từ thư mục gốc:  streamlit run src/app/app.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))      # để import được `src.*`

import altair as alt
import pandas as pd
import streamlit as st

from src.analytics.replay import index_change_since_open, latest_state, load_day, portfolio_intraday
from src.app import theme
from src.app.service import Params, analyze, backtest_summary, d4_summary, load_context, validate_holdings

TZ = "Asia/Ho_Chi_Minh"
st.set_page_config(page_title="FolioCheck VN", page_icon="📊", layout="wide")
st.markdown(f"<style>{theme.css()}</style>", unsafe_allow_html=True)


def vnd(x):
    return f"{x:,.0f}".replace(",", ".") + " đ"


def pct(x, d=1):
    return "-" if x is None or pd.isna(x) else f"{x * 100:.{d}f}%"


def num(x):
    return "-" if pd.isna(x) else f"{x:,.0f}".replace(",", ".")


def numsign(x):
    return "-" if pd.isna(x) else f"{x:+,.0f}".replace(",", ".")


@st.cache_resource(show_spinner="Đang nạp dữ liệu...")
def get_context():
    return load_context()


@st.cache_data(ttl=20, show_spinner=False)
def read_day(path, mtime):
    return load_day(path)


@st.cache_data(show_spinner=False)
def get_backtest(_ctx_key):
    return backtest_summary(get_context())


def corr_heatmap(corr):
    d = corr.rename_axis(index="a", columns="b").stack().rename("rho").reset_index()
    base = alt.Chart(d).encode(x=alt.X("a:O", title=None), y=alt.Y("b:O", title=None))
    rect = base.mark_rect().encode(
        color=alt.Color("rho:Q", title="ρ", scale=alt.Scale(
            domain=[-1, 0, 1], range=[theme.PALETTE["blue"], "#FFFFFF", theme.PALETTE["vermillion"]])),
        tooltip=["a", "b", alt.Tooltip("rho:Q", format=".2f")])
    return rect + base.mark_text().encode(text=alt.Text("rho:Q", format=".2f"))


def rc_chart(rc_pct):
    """Thanh ngang đóng góp rủi ro, có nhãn % và miền trục đặt rõ để không bị cắt."""
    d = rc_pct.rename("v").rename_axis("s").reset_index()
    d["label"] = d["v"].map(lambda x: f"{x:.0%}")
    hi = max(float(d["v"].max()) * 1.2, 0.1)
    lo = min(0.0, float(d["v"].min()) * 1.2)
    base = alt.Chart(d).encode(
        y=alt.Y("s:N", sort="-x", title=None),
        x=alt.X("v:Q", title="Đóng góp vào rủi ro danh mục", axis=alt.Axis(format="%"),
                scale=alt.Scale(domain=[lo, hi])))
    return base.mark_bar(color=theme.PALETTE["secondary"]) + base.mark_text(align="left", dx=4).encode(text="label:N")


def donut(weights):
    """Vòng tròn phân bổ: 5 nhóm lớn nhất, phần còn lại gộp thành 'Khác'."""
    top = weights.head(5)
    if len(weights) > 5:
        top = pd.concat([top, pd.Series({"Khác": weights.iloc[5:].sum()})])
    d = top.rename("w").rename_axis("n").reset_index()
    return alt.Chart(d).mark_arc(innerRadius=55).encode(
        theta="w:Q", color=alt.Color("n:N", title=None, scale=alt.Scale(range=theme.CATEGORICAL)),
        tooltip=["n", alt.Tooltip("w:Q", format=".1%")])


# ---------------------------------------------------------------- dữ liệu và đầu vào
try:
    ctx = get_context()
except FileNotFoundError as e:
    st.error(f"Chưa có dữ liệu ({e}). Chạy src/data/fetch_history.py và src/data/fetch_reference.py trước.")
    st.stop()

if ctx.sectors.empty:
    st.warning("Chưa có thông tin ngành (securities_info.csv): chỉ số tập trung theo ngành sẽ không chính xác. "
               "Chạy src/data/fetch_reference.py để tải.")

st.title("FolioCheck VN")
_sf = sorted(Path("data_store/stream").glob("*.jsonl"))
_stream_note = (f"stream gần nhất: {_sf[-1].stem} (ghi lúc "
                f"{pd.Timestamp(_sf[-1].stat().st_mtime, unit='s', tz='UTC').tz_convert(TZ):%H:%M})"
                if _sf else "chưa có dữ liệu stream")
st.caption(f"Kiểm tra sức khỏe danh mục cổ phiếu trong rổ VN30 · dữ liệu giá đến phiên {ctx.as_of:%d/%m/%Y} · "
           f"{_stream_note} · công cụ phân tích rủi ro, không phải khuyến nghị đầu tư.")
if os.environ.get("FOLIOCHECK_DATA"):
    st.info(f"Đang dùng bộ dữ liệu: {os.environ['FOLIOCHECK_DATA']} (không phải data_store).")
with st.expander("Về công cụ này"):
    st.markdown(
        "**Mục tiêu:** giúp nhà đầu tư cá nhân thấy danh mục của mình đang tập trung ở đâu, rủi ro đến từ đâu, "
        "có thể mất bao nhiêu trong điều kiện bất lợi và bán ra khó hay dễ.\n\n"
        "**Đối tượng:** nhà đầu tư cá nhân giữ khoảng 3-10 mã trong rổ VN30.\n\n"
        "**Dữ liệu:** SSI API v3 (REST và WebSocket). Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.")

with st.sidebar:
    st.header("Danh mục của bạn")
    default = pd.DataFrame({"Mã": ["VCB", "ACB", "FPT"], "Số cổ phiếu": [1000, 1500, 500]})
    table = st.data_editor(
        default, num_rows="dynamic", hide_index=True, key="holdings",
        column_config={"Mã": st.column_config.SelectboxColumn(options=ctx.universe, required=True),
                       "Số cổ phiếu": st.column_config.NumberColumn(min_value=1, step=100, format="%d")})
    cash = st.number_input("Tiền mặt (đồng)", min_value=0.0, value=10_000_000.0, step=1_000_000.0, format="%.0f")
    with st.expander("Tham số mô hình"):
        window_vol = st.selectbox("Cửa sổ biến động/tương quan (phiên)", [40, 60, 90, 120], index=1)
        phi = st.selectbox("Tỷ lệ tham gia thanh lý", [0.1, 0.2, 0.3], index=1, format_func=lambda x: f"{x:.0%}")
    st.caption("Giả định: không bán khống, không margin, tiền mặt không sinh lãi. "
               "Danh mục do bạn nhập, hệ thống không đọc tài khoản thật.")

raw = [(str(r["Mã"]), r["Số cổ phiếu"]) for _, r in table.dropna().iterrows()] if table is not None else []
holdings, errors, warns = validate_holdings(raw, ctx)
for e in errors:
    st.error(e)
if not holdings:
    st.info("Nhập ít nhất một mã trong VN30 và số cổ phiếu ở thanh bên trái.")
    st.stop()
for w_ in warns:
    st.warning(w_)

a = analyze(holdings, float(cash), ctx, Params(window_vol=window_vol, phi=phi))

st.subheader("Tổng quan danh mục")
kpi = st.columns(3)
kpi[0].metric("Tổng tài sản", vnd(a.total))
kpi[1].metric("Tiền mặt", pct(a.conc.cash_weight), help="Tỷ trọng tiền mặt trên tổng tài sản")
kpi[2].metric("VaR 95% (1 ngày)", "-" if a.var.var is None else pct(a.var.var, 2),
              help="Ngưỡng mà 5% số phiên tệ nhất vượt qua. Không phải mức lỗ tối đa.")
st.markdown(f"**Tình trạng:** {theme.summary_line(a.lights)}")
st.caption(f"Thị trường tham chiếu cho biến động và stress: {ctx.mkt_name}")
for col, light in zip(st.columns(5), a.lights):
    col.markdown(theme.light_card(light), unsafe_allow_html=True)
st.caption("Ngưỡng đèn là quy ước của sản phẩm, chưa phải chuẩn rủi ro tài chính. Đèn không được gộp thành một điểm duy nhất.")
with st.expander("Chất lượng dữ liệu của từng chỉ số"):
    st.table(pd.DataFrame([(m, theme.quality_badge(s), n) for m, s, n in a.quality],
                          columns=["Chỉ số", "Trạng thái", "Chi tiết"]))

tabs = st.tabs(["Tập trung & rủi ro", "Giảm giá & stress", "Thanh khoản", "Dòng tiền ngoại",
                "Giám sát stream", "Kiểm chứng & giới hạn"])

# ---------------------------------------------------------------- tab 1
with tabs[0]:
    c = a.conc
    m = st.columns(6)
    m[0].metric("HHI (theo mã)", f"{c.hhi:.3f}")
    m[1].metric("Số mã hiệu dụng", f"{c.n_eff:.2f} / {len(c.w)}")
    m[2].metric("Top 1", pct(c.top1, 0))
    m[3].metric("Top 3", pct(c.top3, 0))
    m[4].metric("HHI theo ngành", f"{c.sector_hhi:.3f}")
    m[5].metric("Ngành lớn nhất", pct(c.top_sector, 0), help=c.top_sector_name)
    st.caption(f"Ngành lớn nhất: {c.top_sector_name}. Tỷ trọng w tính trên tổng tài sản (gồm tiền mặt); "
               "HHI tính trên phần cổ phiếu.")
    rows = pd.DataFrame({
        "Ngành": [ctx.sectors.get(s, "Không rõ") for s in c.w.index], "Số cổ phiếu": a.qty.astype(int),
        "Giá đóng cửa": a.prices, "Giá trị (đ)": a.values.round(0), "Tỷ trọng": c.w})
    if a.risk.rc_pct is not None:
        rows["% rủi ro"] = a.risk.rc_pct
        rows["Biến động năm"] = a.risk.vol_annual
    st.dataframe(rows.style.format({"Tỷ trọng": "{:.1%}", "% rủi ro": "{:.1%}", "Biến động năm": "{:.1%}",
                                    "Giá đóng cửa": num, "Giá trị (đ)": num}), use_container_width=True)
    left, right = st.columns(2)
    left.markdown("**Tỷ trọng theo ngành (trên tổng tài sản)**")
    left.altair_chart(donut(c.sector_weights), use_container_width=True)
    if a.risk.status == "Không đủ để tính":
        right.warning("Chưa đủ dữ liệu chung để tính biến động và tương quan.")
    else:
        right.markdown(f"**Đóng góp rủi ro** · biến động danh mục {pct(a.risk.port_vol_annual)}/năm · "
                       f"tỷ số đa dạng hóa {a.risk.diversification_ratio:.2f}")
        right.altair_chart(rc_chart(a.risk.rc_pct), use_container_width=True)
        if a.risk.corr is not None and len(c.w) >= 2:
            st.markdown(f"**Ma trận tương quan ({a.risk.n_obs} phiên)** · trung bình có trọng số "
                        f"{a.risk.avg_corr:.2f}")
            st.altair_chart(corr_heatmap(a.risk.corr), use_container_width=True)
            st.caption("Tương quan cao chưa chắc là rủi ro cao; hãy đọc cùng biến động và % rủi ro. "
                       "Khoảng tin cậy của tương quan trên vài chục quan sát khá rộng.")

# ---------------------------------------------------------------- tab 2
with tabs[1]:
    v = a.var
    if v.var is None:
        st.warning("Chưa đủ dữ liệu để tính VaR/ES.")
    else:
        st.markdown(f"Trong **5% số phiên tệ nhất** của {v.n_obs} phiên gần đây, danh mục **hiện tại** sẽ mất từ "
                    f"**{pct(v.var, 2)}** ({vnd(v.var * a.total)}) trở lên, trung bình **{pct(v.es, 2)}** "
                    f"({vnd(v.es * a.total)}). *Đây không phải mức lỗ tối đa.*")
        st.caption(f"ES dựa trên khoảng {v.n_tail} quan sát đuôi nên là ước lượng thô.")
        if a.par_var:
            gap = a.par_var / v.var - 1
            st.caption(f"VaR tham số (đối chiếu, cùng cửa sổ): {pct(a.par_var, 2)} · lệch {gap:+.0%} so với VaR lịch sử"
                       + (" → có dấu hiệu đuôi dày." if gap < -0.25 else "."))
    if a.dd is not None:
        d = st.columns(4)
        d[0].metric("Sụt giảm lớn nhất (MDD)", pct(a.dd.mdd))
        d[1].metric("Sụt giảm hiện tại", pct(a.dd.current))
        d[2].metric("5 phiên xấu nhất", pct(a.worst5))
        d[3].metric("10 phiên xấu nhất", pct(a.worst10))
        rec = "chưa phục hồi" if a.dd.recovery_sessions is None else f"{a.dd.recovery_sessions} phiên"
        st.caption(f"Đường giá trị giữ nguyên số lượng cổ phiếu hiện tại ({a.path_len} phiên). "
                   f"Đáy: {a.dd.trough_date:%d/%m/%Y}; thời gian phục hồi về đỉnh cũ: {rec}.")
    st.markdown("**Stress test (kịch bản giả định, không phải dự báo)**")
    ms = pd.DataFrame({"Thị trường giảm": [f"{x:.0%}" for x in a.market_losses],
                       "Tổn thất danh mục": [pct(l, 2) for l in a.market_losses.values()],
                       "Số tiền": [vnd(l * a.total) for l in a.market_losses.values()]})
    st.table(ms)
    st.caption(f"Beta danh mục so với thị trường tham chiếu: {a.port_beta:.2f}."
               + (f" Mã thiếu dữ liệu beta (giả định bằng 1): {', '.join(a.assumed_beta)}." if a.assumed_beta else ""))
    sec = pd.DataFrame({"Ngành giảm 15%": a.sector_losses.index, "Tổn thất danh mục": [pct(x, 2) for x in a.sector_losses],
                        "Số tiền": [vnd(x * a.total) for x in a.sector_losses]})
    st.table(sec)

# ---------------------------------------------------------------- tab 3
with tabs[2]:
    L = a.liq
    k = st.columns(3)
    for col, name, val in zip(k, ["Bán 50%", "Bán 90%", "Bán 100%"], [L.k50, L.k90, L.k100]):
        col.metric(name, "Không ước lượng được" if val == float("inf") else f"{val:.0f} ngày")
    st.caption(f"Với tỷ lệ tham gia {phi:.0%} khối lượng khớp lệnh (trung vị {20} phiên, phiên không giao dịch tính là 0). "
               "Không tính tác động giá; mã giảm sàn thực tế có thể không bán được.")
    tb = pd.DataFrame({"Số cổ phiếu": a.qty.astype(int), "KL khớp trung vị": a.vol_profile["vol_median"],
                       "Số phiên không giao dịch/20": a.vol_profile["non_trading_sessions"], "Số ngày bán hết": L.days,
                       "Cảnh báo": [", ".join(a.flags.get(s, [])) for s in a.qty.index]})
    st.dataframe(tb.style.format({"KL khớp trung vị": num, "Số ngày bán hết": "{:.2f}"}), use_container_width=True)
    st.markdown("**Đường thanh lý: tỷ lệ giá trị bán được sau k ngày**")
    st.line_chart(L.curve.loc[:max(5, int(min(L.k100, 60)) + 2)], color=theme.PALETTE["primary"])
    st.markdown("**Kịch bản (quy mô danh mục ×m giữ nguyên khối lượng và giá; thanh khoản giảm 50%)**")
    sc = a.liq_scenarios.copy()
    sc = sc.rename(columns={"phi": "Tỷ lệ tham gia", "size_mult": "Quy mô ×", "vol_mult": "Thanh khoản ×",
                            "k50": "Bán 50% (ngày)", "k90": "Bán 90% (ngày)", "k100": "Bán 100% (ngày)"})
    st.dataframe(sc, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------- tab 4
with tabs[3]:
    f = a.foreign
    st.markdown(f"**{f.label}**")
    cols = st.columns(3)
    cols[0].metric("NFR 20 phiên của danh mục", pct(f.score, 2))
    cols[1].metric("Z-score (so với 250 phiên)", "-" if f.z is None else f"{f.z:+.2f}")
    cols[2].metric("Chênh so với cả rổ VN30", pct(f.relative, 2))
    st.caption("Đây là bối cảnh, không phải tín hiệu mua/bán và không khẳng định quan hệ nhân quả với giá. "
               f"Độ phủ dữ liệu: {f.coverage:.0%} tỷ trọng cổ phiếu.")
    st.dataframe(f.per_symbol.rename(columns={"nf_5d": "Ròng 5 phiên (đ)", "nf_20d": "Ròng 20 phiên (đ)",
                                              "nfr_20d": "NFR 20 phiên", "room_usage": "Dùng room ngoại",
                                              "ghi_chu": "Ghi chú"}).style.format(
        {"Ròng 5 phiên (đ)": num, "Ròng 20 phiên (đ)": num, "NFR 20 phiên": "{:.2%}",
         "Dùng room ngoại": "{:.1%}"}), use_container_width=True)

# ---------------------------------------------------------------- tab 5
with tabs[4]:
    files = sorted(Path("data_store/stream").glob("*.jsonl"), reverse=True)
    if not files:
        st.info("Chưa có file stream trong data_store/stream/. Chạy src/data/record_stream.py trong giờ giao dịch.")
    else:
        pick = st.selectbox("Ngày dữ liệu stream", files, format_func=lambda p: p.stem)
        day = read_day(str(pick), pick.stat().st_mtime)
        t = day["trades"]
        if t.empty:
            st.info("File này chưa có bản tin giao dịch.")
        else:
            now = pd.Timestamp.now(tz=TZ)
            last_recv = t["recv_ts"].max()
            age = (now - last_recv).total_seconds()
            trade_day = t["trading_time"].dropna().max().normalize().tz_localize(None)
            hm = now.hour * 60 + now.minute
            in_session = pick.stem == f"{now:%Y-%m-%d}" and ((9 * 60 + 15 <= hm < 11 * 60 + 30) or (13 * 60 <= hm < 14 * 60 + 30))
            m = st.columns(4)
            m[0].metric("Bản tin cuối nhận lúc", f"{last_recv:%H:%M:%S}")
            m[1].metric("Số bản tin giao dịch", f"{len(t):,}".replace(",", "."))
            m[2].metric("Số lần ngắt/nối kết nối", int((day["events"]["kind"] == "connection").sum()))
            m[3].metric("Độ trễ so với hiện tại", f"{age:.0f} giây")
            if in_session and age > 60:
                st.warning("Quá 60 giây chưa có bản tin trong giờ khớp liên tục: dữ liệu có thể đã cũ.")
            elif pick.stem != f"{now:%Y-%m-%d}":
                st.info("Đang xem dữ liệu đã ghi của một ngày trước (chế độ phát lại).")
            closes = ctx.panels.wide("close")
            prev = closes.loc[closes.index < trade_day].ffill().iloc[-1] if (closes.index < trade_day).any() else None
            if prev is None:
                st.warning("Không có giá đóng cửa trước đó để tính lãi/lỗ trong ngày.")
            else:
                last = latest_state(t, list(a.qty.index))
                live = pd.DataFrame({"Giá mới nhất": last["price"], "Đóng cửa trước": prev[a.qty.index],
                                     "Số cổ phiếu": a.qty.astype(int)})
                live["Thay đổi"] = live["Giá mới nhất"] / live["Đóng cửa trước"] - 1
                live["Lãi/lỗ (đ)"] = (live["Giá mới nhất"] - live["Đóng cửa trước"]) * live["Số cổ phiếu"]
                st.dataframe(live.style.format({"Giá mới nhất": num, "Đóng cửa trước": num,
                                                "Thay đổi": "{:+.2%}", "Lãi/lỗ (đ)": numsign}), use_container_width=True)
                intraday = portfolio_intraday(t, a.qty, prev, float(cash))
                if intraday is not None:
                    st.markdown(f"**Lãi/lỗ danh mục trong ngày (%)** · cuối: {vnd(intraday['pnl'].iloc[-1])} "
                                f"({pct(intraday['pnl_pct'].iloc[-1], 2)})")
                    st.line_chart(intraday["pnl_pct"] * 100, color=theme.PALETTE["primary"])
                chg = index_change_since_open(day["index"])
                if not chg.empty:
                    st.markdown("**Chỉ số trong ngày (% so với tick đầu tiên)**")
                    st.line_chart(chg)
            st.caption("Stream chỉ dùng để cập nhật giá hiện tại và giám sát. Biến động, tương quan, VaR luôn tính từ dữ liệu "
                       "đã đóng phiên. Giá trị lãi/lỗ ở đây chưa gồm phí thuế.")
        if st.button("Làm mới"):
            st.rerun()

# ---------------------------------------------------------------- tab 6
with tabs[5]:
    st.markdown("**Backtest VaR 95% (Kupiec)**")
    bt = get_backtest(str(ctx.as_of))
    if bt is None:
        st.info("Chưa đủ lịch sử để backtest.")
    else:
        st.markdown(f"Danh mục thử: {len(bt['symbols'])} mã có lịch sử gần đầy đủ, đều trọng số · {bt['T']} ngày kiểm tra "
                    f"({bt['first']:%d/%m/%Y} - {bt['last']:%d/%m/%Y}) · số lần vượt VaR {bt['x']} "
                    f"({bt['rate']:.1%}, kỳ vọng {bt['expected']:.0%}) · LR = {bt['lr']:.2f}, p = {bt['p_value']:.3f}.")
        st.caption("Chạy trên tập mã VN30 hiện tại nên có thiên lệch sống sót; không đại diện hoàn toàn cho lịch sử VN30.")
    st.markdown("**Đối chiếu lợi suất (D4)**")
    st.dataframe(d4_summary(ctx), use_container_width=True, hide_index=True)
    rec_files = sorted(Path("data_store/checks").glob("reconcile_*.csv"))
    if rec_files:
        st.markdown("**Đối chiếu stream và REST**")
        for rf in rec_files:
            r = pd.read_csv(rf)
            st.write(f"{rf.stem.replace('reconcile_', '')}: giá lệch > 0,1%: {(r['price_diff_pct'].abs() > 0.1).sum()} mã · "
                     f"khối lượng lệch > 1%: {(r['volume_diff_pct'].abs() > 1).sum()} mã · "
                     f"tỷ lệ khối lượng nhận được thấp nhất: {r['received_vol_frac'].min():.3f}")
    st.markdown("**Giới hạn đã biết**")
    st.markdown(
        "- Chỉ phủ 30 mã VN30 hiện tại; backtest có thiên lệch sống sót.\n"
        "- Lợi suất là lợi suất giá, không gồm cổ tức tiền mặt; chân trời 1 ngày.\n"
        "- Biên độ ±7% của HOSE làm lợi suất bị cắt đuôi, có thể làm VaR và biến động thấp hơn thực tế.\n"
        "- Thanh khoản không tính tác động giá và độ sâu sổ lệnh.\n"
        "- Ngành ICB không thấy rủi ro cùng tập đoàn (ví dụ nhóm Vingroup).\n"
        "- Chưa làm: kiểm định Christoffersen, Ledoit-Wolf, tương quan khi thị trường căng thẳng, Monte Carlo.\n"
        "- Đây không phải khuyến nghị đầu tư.")