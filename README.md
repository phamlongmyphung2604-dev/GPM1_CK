# FolioCheck VN – Kiểm tra sức khỏe danh mục cổ phiếu VN30

Công cụ phân tích **học thuật**, không phải khuyến nghị đầu tư. Người dùng nhập danh mục (mã, số cổ phiếu, tiền mặt)
và nhận về: mức độ tập trung (theo mã và theo ngành), biến động và đóng góp rủi ro, tương quan, VaR/ES, sụt giảm,
stress test, thanh khoản (cần bao nhiêu ngày để bán), dòng tiền khối ngoại và nhãn chất lượng dữ liệu cho từng chỉ số.

**Nguồn dữ liệu:** SSI API v3 (REST và WebSocket). Đề bài nêu NEO API (VPBankS), nhưng NEO API yêu cầu IP cố định
có phí nên không khả thi với sinh viên; giảng viên đã xác nhận trước lớp việc dùng API của SSI.

## Tính năng chính
- 5 đèn cảnh báo (Tập trung, Biến động, Tương quan, Rủi ro giảm giá, Thanh khoản), **không gộp thành một điểm duy nhất**.
- 6 tab chi tiết: Tập trung & rủi ro · Giảm giá & stress · Thanh khoản · Dòng tiền ngoại · Giám sát stream
  (cập nhật giá hiện tại và phát lại một ngày đã ghi) · Kiểm chứng & giới hạn (backtest Kupiec, đối chiếu dữ liệu).
- Lớp kiểm tra chất lượng dữ liệu (quy tắc D1–D13), trạng thái *Đủ dữ liệu / Hạn chế / Không đủ để tính* cho từng chỉ số.
- Công thức, giả định và ngưỡng được mô tả đầy đủ trong [`docs/dac_ta_chi_so.md`](docs/dac_ta_chi_so.md).

## Kiến trúc
```
SSI API v3 ──► Thu thập ──────────► Lưu trữ thô ──► Chuẩn hóa/làm sạch ──► Logic tài chính ──► Phân tích ──► Giao diện
 (REST, WS)   fetch_history.py     data_store/raw    loader.py (D1–D13)     src/finance/        src/analytics/  Streamlit
              fetch_reference.py   data_store/stream sectors.py             concentration,      lights, dòng    src/app/
              record_stream.py     *.jsonl           (mã ngành ICB)         risk, downside,     tiền ngoại,
                                                                            stress, liquidity   replay
```

## Cấu trúc thư mục
```
foliocheck-vn/
├── README.md, requirements.txt, pytest.ini, .env.example, .gitignore, symbols.txt
├── .streamlit/config.toml          bảng màu giao diện
├── src/
│   ├── ssi_api/stream_probe.py     thử kết nối WebSocket v3 (có cần OTP không, nhận được gì)
│   ├── data/                       thu thập, làm sạch, đối chiếu (fetch_*.py, record_stream.py, loader.py, quick_checks.py, make_sample.py)
│   ├── finance/                    concentration, risk, downside, stress, liquidity (không phụ thuộc giao diện)
│   ├── analytics/                  foreign_flow, lights, replay, reconcile_stream
│   └── app/                        app.py (Streamlit), service.py (gom phân tích), theme.py (màu)
├── tests/                          55 bài kiểm thử tự động
├── data_sample/                    thông tin mã (ICB) và nơi đặt bộ dữ liệu mẫu
├── docs/dac_ta_chi_so.md           đặc tả công thức và quy tắc dữ liệu
└── report/                         báo cáo
```

## Cài đặt
Yêu cầu Python 3.10 trở lên (đã chạy với 3.12).
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
```

## Cấu hình khóa API (chỉ cần khi tự tải dữ liệu)
Sao chép `.env.example` thành `.env` rồi điền:
```
SSI_CONSUMER_ID=<API key>
SSI_CONSUMER_SECRET=<API secret>
```
- Tạo khóa ở trang quản lý API của SSI với quyền **chỉ dữ liệu** (`All api data`, `All stream data`).
  **Không bật quyền trading**: sản phẩm không đặt, sửa hay hủy lệnh.
- Không đưa `.env` lên kho mã nguồn (đã có trong `.gitignore`).

## Chạy ứng dụng với dữ liệu mẫu (không cần khóa API)
Bộ dữ liệu mẫu được tạo từ dữ liệu đã tải bằng `py src/data/make_sample.py --sessions 400` (đã có sẵn nếu
người nộp bài kèm theo trong `data_sample/`).
```powershell
$env:FOLIOCHECK_DATA="data_sample"
py -m streamlit run src/app/app.py
```

## Quy trình dữ liệu đầy đủ (cần khóa API)
Chạy ở thư mục gốc. **Mỗi API key chỉ có một phiên hoạt động**: không chạy hai lệnh dưới đây cùng lúc.
| Bước | Lệnh | Kết quả |
|---|---|---|
| 1. Giá và khối lượng lịch sử (khoảng 15–20 phút) | `py src/data/fetch_history.py --days 1500` | `data_store/daily_prices.csv`, `quality_report.txt`, `raw/*.jsonl` |
| 2. Ngành ICB và chỉ số VN30/VNINDEX | `py src/data/fetch_reference.py` | `data_store/securities_info.csv`, `index_daily.csv` |
| 3. Ghi stream trong giờ giao dịch (bắt đầu trước 9h, tự dừng 14h50) | `py src/data/record_stream.py` | `data_store/stream/<ngày>.jsonl` |
| 4. Kiểm tra nhanh dữ liệu | `py src/data/quick_checks.py` | in kết quả, ghi `data_store/checks/` |
| 5. Đối chiếu stream với REST (sau 16h) | `py src/data/fetch_history.py --from 2026-11-30 --to 2026-11-30 --out data_store/recon_1130` rồi `py src/analytics/reconcile_stream.py --stream data_store/stream/2026-11-30.jsonl --rest data_store/recon_1130/daily_prices.csv` | bảng đối chiếu, `data_store/checks/reconcile_<ngày>.csv` |

Lệnh ở bước 5 phải có `--out`, nếu không file `daily_prices.csv` chính sẽ bị ghi đè.

Chạy giao diện với dữ liệu của bạn:
```powershell
py -m streamlit run src/app/app.py
```

## Kiểm thử
```powershell
py -m pytest
```
55 bài kiểm thử cho các hàm tính toán chính (HHI, đóng góp rủi ro, VaR/ES, Kupiec, MDD, stress, đường thanh lý,
dòng tiền ngoại, quy tắc làm sạch dữ liệu, đọc stream và phát lại). Các bài này dùng **dữ liệu mô phỏng nhỏ** và ví dụ
tính tay, được khai báo rõ trong mã.

## Cấu trúc dữ liệu (`data_store/`)
- `daily_prices.csv`: một dòng mỗi (mã, phiên). Cột chính: `symbol`, `trading_date`, `open/high/low/close` (đồng),
  `price_change_pct` (dùng làm lợi suất ngày), `total_match` (khối lượng khớp lệnh), `total_match_value`,
  `foreign_buy/sell_vol/value`, `remain_foreign_room`, `total_foreign_room`, `deal_vol/value` (thỏa thuận).
- `securities_info.csv`: `symbol`, `icb_code` (chuỗi, ví dụ `0533`), `icb_name`, `listed_shares`.
- `index_daily.csv`: chỉ số theo ngày (`index`, `req_date`, `index_value`, `index_change_percent`).
- `raw/*.jsonl`: JSON gốc API trả về kèm thời điểm lấy (giờ Việt Nam).
- `stream/<ngày>.jsonl`: bản tin stream thô, mỗi dòng gồm `recv_ts`, `kind`, `type`, `payload`.
- `checks/`: kết quả kiểm tra và đối chiếu.

## Giới hạn đã biết
- Chỉ phủ 30 mã VN30 hiện tại (hiệu lực từ 03/08/2026); backtest chạy trên tập mã này nên có **thiên lệch sống sót**.
- Lợi suất là lợi suất giá (không gồm cổ tức tiền mặt); chân trời 1 ngày; trọng số giữ cố định theo vị thế hiện tại.
- Biên độ ±7% của HOSE làm lợi suất bị cắt đuôi, có thể làm VaR và biến động thấp hơn thực tế.
- Thanh khoản chỉ dựa trên khối lượng khớp lệnh; không tính tác động giá và độ sâu sổ lệnh.
- Ngành ICB không thấy rủi ro cùng tập đoàn (ví dụ nhóm Vingroup).
- Lịch sử của BSR và MCH trước ngày 06/01/2025 và 17/12/2025 không nhất quán nên không được dùng; TCX và VPL mới niêm yết nên có ít phiên.
- Dữ liệu stream chỉ ghi được 3 phiên (26/11, 27/11, 30/11/2026); kết nối tự ngắt và nối lại khoảng 26 lần mỗi ngày.
- Chưa làm: kiểm định Christoffersen, ước lượng hiệp phương sai Ledoit-Wolf, tương quan khi thị trường căng thẳng, Monte Carlo.
- Đây không phải khuyến nghị đầu tư.
