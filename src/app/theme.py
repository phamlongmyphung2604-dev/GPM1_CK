"""Bảng màu "Institutional Teal" và giao diện thẻ đèn. ĐỔI MÀU Ở ĐÂY (một chỗ duy nhất);
màu nền/chữ chung của Streamlit nằm trong .streamlit/config.toml.
Ba màu trạng thái (xanh dương, vàng cam, đỏ cam) cùng bộ màu thân thiện với người mù màu; mỗi đèn luôn có
chữ và biểu tượng đi kèm. Màu chữ trạng thái được làm đậm hơn màu viền để đủ độ tương phản trên nền trắng."""
import html

PALETTE = {
    "bg": "#F2F5F4", "sidebar": "#E5EFEC", "card": "#FFFFFF", "text": "#263238",
    "primary": "#176B68", "secondary": "#58A6A0",
    "blue": "#0072B2", "amber": "#E69F00", "vermillion": "#D55E00", "grey": "#7A8790",
    "muted": "#55646D", "border": "#D5E0DD",
}

# tên đèn -> (biểu tượng, màu viền/biểu tượng theo bảng màu, màu chữ đã làm đậm)
# "Xanh" là xanh dương (#0072B2) để phân biệt được với vàng và đỏ ở người mù màu đỏ/xanh lá.
LIGHT_STYLE = {
    "Xanh": ("✔", "#0072B2", "#005A8C"),
    "Vàng": ("▲", "#E69F00", "#8A5A00"),
    "Đỏ": ("✖", "#D55E00", "#9C4300"),
    "Không đủ dữ liệu": ("?", "#7A8790", "#56626B"),
}

# màu cho biểu đồ phân bổ (tông teal + xám, tránh dùng màu trạng thái để khỏi gây nhầm)
CATEGORICAL = ["#176B68", "#58A6A0", "#8CC5BF", "#B9DAD6", "#7A8790", "#C5CDD2"]


def light_card(light):
    icon, accent, text = LIGHT_STYLE.get(light.color, LIGHT_STYLE["Không đủ dữ liệu"])
    e, P = html.escape, PALETTE
    return (
        f'<div style="background:{P["card"]};border:1px solid {P["border"]};border-left:6px solid {accent};'
        f'padding:10px 12px;border-radius:8px;min-height:225px;margin-bottom:12px;box-shadow:0 1px 2px rgba(0,0,0,0.04)">'
        f'<div style="font-weight:600;color:{P["text"]}">{e(light.name)}</div>'
        f'<div style="font-size:1.25rem;font-weight:700;color:{text}">{icon} {e(light.color)}</div>'
        f'<div style="font-weight:600;color:{P["text"]};margin:4px 0">{e(light.value)}</div>'
        f'<div style="font-size:0.85rem;color:{P["muted"]}">{e(light.text)}</div></div>'
    )


def summary_line(lights):
    n = {c: sum(1 for x in lights if x.color == c) for c in LIGHT_STYLE}
    return (f"{n['Đỏ']} đèn Đỏ · {n['Vàng']} Vàng · {n['Xanh']} Xanh · "
            f"{n['Không đủ dữ liệu']} chưa đủ dữ liệu")


def quality_badge(status):
    return {"Đủ dữ liệu": "✔ Đủ dữ liệu", "Hạn chế": "▲ Hạn chế"}.get(status, "✖ Không đủ để tính")


def css():
    P = PALETTE
    return (
        ".block-container{padding-top:1.5rem;}"
        f'[data-testid="stMetric"]{{background:{P["card"]};border:1px solid {P["border"]};'
        "border-radius:10px;padding:10px 14px;}"
        f'h1,h2,h3{{color:{P["primary"]};}}'
        'button[role="tab"]{font-weight:600;}'
    )
