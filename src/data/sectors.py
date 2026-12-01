"""Nhóm ngành theo 2 chữ số đầu của mã ICB (siêu ngành) lấy từ API (securities_info.csv)."""
from pathlib import Path

import pandas as pd

# Tên nhóm do nhóm tự đặt theo quy ước ICB; icb_code luôn đọc dạng chuỗi (BSR = "0533").
SECTOR_NAMES = {
    "05": "Dầu khí", "13": "Hóa chất", "17": "Tài nguyên cơ bản", "35": "Thực phẩm & đồ uống",
    "53": "Bán lẻ", "57": "Du lịch & giải trí", "75": "Tiện ích", "83": "Ngân hàng",
    "86": "Bất động sản", "87": "Dịch vụ tài chính", "95": "Công nghệ",
}


def load_sector_map(path="data_store/securities_info.csv") -> pd.Series:
    """Trả về Series: mã cổ phiếu -> tên nhóm ngành."""
    for p in (Path(path), Path("data_sample/securities_info.csv"), Path("data_store/securities_info.csv")):
        if p.exists():
            break
    else:                                   # không có file nào: trả về rỗng, giao diện sẽ cảnh báo
        return pd.Series(dtype=object, name="sector")
    info = pd.read_csv(p, dtype={"icb_code": str})
    code = info["icb_code"].str.zfill(4)
    group = code.str[:2]
    label = [SECTOR_NAMES.get(g, n) for g, n in zip(group, info["icb_name"])]
    return pd.Series(label, index=info["symbol"], name="sector")