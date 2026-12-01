# FolioCheck VN – Đặc tả chỉ số (v2.2)

Tài liệu này là **nguồn chuẩn duy nhất** cho công thức, giả định và điều kiện tính toán. Code (`src/finance/`, `src/analytics/`) và báo cáo đều bám theo file này. Muốn đổi logic thì sửa file này trước.

---

## 0. Phạm vi và kiến trúc

- **Tên cách tiếp cận:** *Historical Risk Analysis + Real-time Portfolio Monitoring*.
- **Tỷ lệ 80/20** chỉ là phân bổ phạm vi/công sức dự kiến (80% phân tích trên dữ liệu lịch sử, 20% giám sát stream). Đây **không** phải trọng số trộn dữ liệu trong công thức.
- **Đối tượng:** nhà đầu tư cá nhân giữ khoảng 3–10 mã trong rổ VN30 (30 mã áp dụng từ 03/08/2026).
- **Đầu vào người dùng:** số cổ phiếu `q_i` (nguyên dương) và tiền mặt `C ≥ 0`. Không dùng dữ liệu tài khoản thật.
- **Giả định chung:** không bán khống, không margin, tiền mặt không sinh lãi, bỏ qua phí/thuế, giá theo đồng (đã kiểm chứng: `totalMatchValue ≈ totalMatch × average`).
- **Phân tầng dữ liệu:** lớp lịch sử (đã đóng phiên) tính **mọi** chỉ số rủi ro; lớp stream chỉ cập nhật giá hiện tại và giám sát (mục 10).

## 1. Dữ liệu và kiểm tra chất lượng (bắt buộc)

Nguồn chính: SSI API v3, endpoint `securitiesSummary`, mỗi mã mỗi phiên một dòng. Các trường dùng: `close`, `priceChangePercentage`, `totalMatch`, `totalMatchValue`, `totalForeignBuy/SellValue`, `remainForeignRoom`, `totalForeignRoom`, `totalDeal(Value)`.

| Mã | Quy tắc |
|---|---|
| D1 | Sắp xếp theo ngày, khử trùng lặp theo (mã, ngày). API trả về không theo thứ tự ngày. |
| D2 | **Lịch phiên thị trường** = các ngày mà ít nhất 80% trong 30 mã có dòng dữ liệu. Với một mã, phiên không giao dịch (không có dòng, hoặc `totalMatch` bằng 0, trong ngày thuộc lịch phiên) bị **loại khỏi cửa sổ** tính σ, ρ, VaR và không coi là lợi suất 0. Riêng thanh khoản (mục 7) thì các phiên này được tính là khối lượng 0. |
| D3 | Dữ liệu thiếu giữ là NaN. **Không điền 0.** |
| D4 | **Đối chiếu lợi suất:** so `priceChangePercentage/100` với `close_t / close_{t-1} − 1`. Lệch quá 0,2 điểm % thì gắn cờ "nghi ngày giao dịch không hưởng quyền" và liệt kê ra báo cáo. |
| D5 | Lợi suất ngày vượt ±7,5% (biên độ HOSE ±7%) gắn cờ nghi lỗi hoặc sự kiện đặc biệt. |
| D6 | **Trạng thái chất lượng mỗi chỉ số:** *Đủ dữ liệu* (đủ 100% cửa sổ), *Hạn chế* (từ 60%), *Không đủ để tính* (dưới 60%). Với VaR/ES (250 phiên): hạn chế khi từ 150 phiên. |
| D7 | Mã ngoài VN30 bị từ chối kèm thông báo rõ phạm vi. |
| D8 | Mọi dấu thời gian lưu và hiển thị theo `Asia/Ho_Chi_Minh`. |
| D9 | Mã có ít phiên (mới niêm yết) cho trạng thái *Hạn chế*, tính trên số phiên thực có. |
| D10 | Trường dòng tiền nước ngoài bị thiếu (hiện thấy ở GVR) giữ NaN, hiển thị "không có dữ liệu", loại khỏi điểm dòng tiền ngoại. |
| D11 | Dòng có `close = 0` và `totalMatch = 0` (ví dụ VPL trước khi niêm yết, 177 dòng) là dòng giữ chỗ: loại bỏ, không dùng để tính lợi suất. |
| D12 | Dòng có `max(foreignBuyValue, foreignSellValue) > totalMatchValue + totalDealValue` (thiếu thỏa thuận coi là 0) gắn cờ "nước ngoài không nhất quán": đặt NaN cho các trường nước ngoài của dòng đó (khoảng 2,4% số dòng, tập trung ở MCH và BSR). |
| D13 | Mã có từ 5 ngày trở lên bị D4 gắn cờ (BSR, MCH) được coi là có lịch sử không nhất quán: chỉ dùng dữ liệu **sau ngày bị gắn cờ cuối cùng**; nếu chưa đủ cửa sổ thì trạng thái *Hạn chế* hoặc *Không đủ*. Ngày bị gắn cờ lẻ tẻ (1–4 ngày mỗi mã) được coi là ngày giao dịch không hưởng quyền: giữ nguyên `priceChangePercentage`. |

## 2. Lợi suất và hai góc nhìn về danh mục

**Lợi suất ngày:** `r_i,t = priceChangePercentage / 100`. Đây là **lợi suất giá** (không gồm cổ tức tiền mặt). Giả định rằng giá tham chiếu đã điều chỉnh theo sự kiện quyền **cần được kiểm chứng bằng D4**.

**Giá điều chỉnh nối chuỗi:** `P̃_i,T = P_i,T` (giá mới nhất), `P̃_i,t−1 = P̃_i,t / (1 + r_i,t)`.

**Góc nhìn A – Vị thế hiện tại (trọng số cố định):**
`V_i = q_i · P_i,T`, `V = Σ V_i + C`, `w_i = V_i / V`, `r_p,t = Σ w_i · r_i,t`.
Cho chân trời 1 ngày, đây chính là lãi/lỗ của vị thế hiện tại nếu một ngày trong lịch sử lặp lại, nên **không cần giả định cân bằng lại**. Dùng cho: σ_p, RC, MCTR, DR, tương quan, VaR, ES, stress.

**Góc nhìn B – Giữ nguyên số lượng (mua và nắm giữ):**
`V_t^path = C + Σ q_i · P̃_i,t`, `r_t^path = V_t / V_{t−1} − 1`.
Dùng cho: MDD, mức sụt giảm hiện tại, tổn thất 5/10 phiên xấu nhất, đường giá trị. Đường này bắt đầu từ ngày mọi mã trong danh mục đều có dữ liệu. Ý nghĩa: "nếu giữ nguyên số lượng hiện tại thì giá trị đã diễn biến thế nào", không phải lịch sử mua bán thật của người dùng.

> Không dùng lẫn hai góc nhìn mà không ghi rõ trên giao diện và báo cáo.

## 3. Mức độ tập trung

**Hai loại tỷ trọng (phải ghi rõ trên giao diện):**
- `w_i` = tỷ trọng trên **tổng tài sản** (gồm tiền mặt).
- `s_i = V_i / Σ V_j` = tỷ trọng trong **phần cổ phiếu**.

**3.1 Theo mã:**
- `HHI = Σ s_i²`, `N_eff = 1 / HHI`, và **`N_eff / N`** (tỷ lệ chuẩn hóa, tránh lỗi danh mục 3 mã luôn bị cảnh báo).
- `Top1 = max w_i`, `Top3 = tổng 3 tỷ trọng w lớn nhất`, `Tỷ trọng tiền mặt = C / V`.
- Ví dụ: 40 triệu A, 40 triệu B, 20 triệu tiền mặt → `HHI = 0,5`, `N_eff = 2`, mỗi mã 40% tổng tài sản.

**3.2 Theo ngành (chỉ số lõi):**
- `W_k = Σ_{i∈k} w_i`, `s_k` = tỷ trọng ngành k trong phần cổ phiếu.
- `HHI_ngành = Σ s_k²`, `N_eff,ngành = 1 / HHI_ngành`, `Top sector = max W_k`.
- **Nguồn ngành:** mã ICB từ API nếu lấy được; nếu không thì bảng thủ công `data_sample/sector_map.csv`, ghi rõ nguồn và cách phân loại.
- Đèn "Tập trung" lấy mức xấu hơn giữa chỉ số theo mã và theo ngành.

## 4. Biến động và đóng góp rủi ro (góc nhìn A, cửa sổ W = 60)

- `σ_i` = độ lệch chuẩn mẫu (n−1) của `r_i,t`; quy năm: `σ × √252`.
- `Σ` = ma trận hiệp phương sai mẫu; `σ_p = √(wᵀ Σ w)` (tiền mặt có biến động 0).
- **MCTR_i** `= (Σw)_i / σ_p` (đóng góp biên: σ_p thay đổi bao nhiêu nếu tăng tỷ trọng mã i).
- **RC_i** `= w_i · MCTR_i`; `Σ RC_i = σ_p`; `%RC_i = RC_i / σ_p`. RC có thể **âm** nếu mã đó có tác dụng phòng vệ.
- **Tỷ số đa dạng hóa** `DR = Σ w_i σ_i / σ_p ≥ 1`.
- **Độ nhạy:** lặp lại với W ∈ {40, 60, 90, 120}.

## 5. Tương quan

- `ρ_ij` mẫu trên các ngày giao dịch **chung** của hai mã (cửa sổ 60). Không tính nếu có dưới 40 ngày chung.
- **Tương quan trung bình có trọng số:** `ρ̄ = Σ_{i≠j} w_i w_j ρ_ij / Σ_{i≠j} w_i w_j`.
- **Cặp tương quan cao:** `ρ > 0,7` và cả hai mã có `w ≥ 10%`.
- **Diễn giải:** tương quan cao không tự có nghĩa là rủi ro cao; luôn đọc cùng `σ_p` và `%RC`.
- **Giới hạn:** khoảng tin cậy Fisher (`atanh ρ ± 1,96/√(T−3)`) giả định quan sát độc lập, nên thực tế còn rộng hơn.

## 6. Rủi ro giảm giá

**6.1 VaR và ES lịch sử (góc nhìn A, 250 phiên, tin cậy 95%):**
- `VaR = −Q_5%(r_p,t)`, `ES = −trung bình(r_p,t | r_p,t ≤ −VaR)`; quy tiền: nhân với V.
- **Cách diễn đạt trên giao diện:** *"Trong 5% số phiên tệ nhất của giai đoạn quan sát, danh mục hiện tại mất từ X trở lên, trung bình Y."* **VaR không phải mức lỗ tối đa.**
- ES chỉ dựa trên khoảng 12 quan sát đuôi, ghi rõ là ước lượng thô.

**6.2 VaR tham số (đối chiếu):** `VaR_tham số = 1,645 · σ_p^(250)`, tính **trên cùng cửa sổ 250 phiên** với VaR lịch sử. Chênh lệch lớn (quy ước 25%) gợi ý phân phối có đuôi dày.

**6.3 Backtest Kupiec:**
- Danh mục thử: VN30 trọng số đều và K danh mục ngẫu nhiên (seed cố định), chỉ dùng các mã có lịch sử nhất quán đủ dài (loại BSR, MCH, TCX, VPL).
- Mỗi ngày dùng **cửa sổ trượt 250 phiên trước đó** (đúng phương pháp ở 6.1); đếm số lần lỗ vượt VaR, x trên T ngày kiểm tra.
- `LR_uc = −2 ln[(1−p)^(T−x) · p^x] + 2 ln[(1−x/T)^(T−x) · (x/T)^x]`, với p = 5%; so với χ²(1) = 3,84.
- Cần dữ liệu từ 3 đến 4 năm để T đủ lớn. **Chỉ triển khai khi dữ liệu đủ dài** (khoảng 500 ngày kiểm tra trở lên); nếu không thì ghi vào phần giới hạn.
- **Thiên lệch sống sót:** backtest chạy trên 30 mã của rổ VN30 hiện tại, không phải thành phần VN30 trong quá khứ, nên không đại diện hoàn toàn cho lịch sử VN30. Báo cáo ghi rõ đây là backtest trên tập mã được chọn hiện tại.

**6.4 Sụt giảm (góc nhìn B):** `DD_t = V_t / max_{s≤t} V_s − 1`; **MDD** `= min DD_t`; **mức sụt giảm hiện tại** `= DD_T`; **thời gian phục hồi** = số phiên từ đáy đến khi lấy lại đỉnh cũ (hoặc "chưa phục hồi"). Cửa sổ 250 phiên.

**6.5 Chuỗi phiên xấu nhất (góc nhìn B):** `min_t (V_t / V_{t−k} − 1)` với k = 5 và 10 phiên.

**6.6 Stress test (kịch bản giả định, không phải dự báo):**
- **S1 – Lịch sử:** 6.4 và 6.5.
- **S2 – Thị trường:** thị trường giảm x%, x ∈ {3, 5, 10}: `Tổn thất = Σ w_i β_i · x`; `β_i = Cov(r_i, r_m) / Var(r_m)` trên 250 phiên. `r_m` là chỉ số VN30 nếu lấy được, nếu không dùng **proxy trọng số đều của 30 mã VN30 hiện tại** (ghi rõ đây không phải chỉ số VN30 lịch sử chính thức). Hiển thị riêng beta danh mục.
- **S3 – Ngành:** mỗi ngành đang nắm giảm 15%, các mã khác giữ nguyên: `Tổn thất = 15% × W_k`; ngành lớn nhất hiển thị đầu tiên.
- Ví dụ kiểm thử: tỷ trọng 40/30/30, sốc −10/−8/−5% → 7,9%.

## 7. Thanh khoản

- **Khối lượng cơ sở** `Vol_i` = **trung vị** `totalMatch` của 20 phiên gần nhất theo lịch phiên thị trường, trong đó **phiên không giao dịch tính là 0** (không coi là bán được trong ngày đó). Hiển thị thêm: trung vị của riêng các phiên có giao dịch, **số phiên không giao dịch trong 20 phiên**, và ADV trung bình 20 phiên để tham chiếu. Chỉ dùng khớp lệnh, không dùng thỏa thuận. Nếu `Vol_i = 0` thì báo "không ước lượng được số ngày thanh lý".
- **Tỷ lệ tham gia** `φ ∈ {10%, 20%, 30%}` (cơ sở 20%) là giả định mô hình, không phải quy luật.
- `Ngày_i = q_i / (φ · Vol_i)`.
- **Đường thanh lý:** `F(k) = Σ V_i · min(1, k · φ · Vol_i / q_i) / Σ V_i`. Báo `k50`, `k90`, `k100` (số ngày nguyên nhỏ nhất để `F(k)` đạt 50%, 90%, 100%). `k100 = ⌈max Ngày_i⌉`. Thêm số ngày trung bình theo giá trị: `Σ s_i · Ngày_i`.
- **Kịch bản:** (a) quy mô danh mục ×m, m ∈ {1, 5, 10} (giữ Vol và giá không đổi); (b) thanh khoản giảm 50%.
- **Cờ trạng thái:** nghi chạm sàn khi `priceChangePercentage ≤ −6,8%` (xấp xỉ, biên HOSE ±7%); hoặc khối lượng phiên gần nhất bằng 0 hoặc dưới 20% trung vị.
- **Giới hạn:** không tính tác động giá, không có độ sâu sổ lệnh; mã giảm sàn thực tế không bán được.

## 8. Dòng tiền nước ngoài (bối cảnh, không phải tín hiệu)

- `NF_i,t = foreignBuyValue − foreignSellValue`; `NFR_i,t = NF_i,t / totalMatchValue_i,t`.
- **Mẫu số là `totalMatchValue`.** Kiểm tra trên 29.132 dòng: trung vị của `max(mua, bán nước ngoài) / giá trị khớp` là 0,19, nên trường nước ngoài phần lớn không gồm thỏa thuận. Khoảng 2,4% số dòng (692) vẫn vượt cả khớp lệnh cộng thỏa thuận (dữ liệu mâu thuẫn) và bị loại theo D12.
- **Tích lũy 5 và 20 phiên:** `NFR20_i,t = Σ NF / Σ totalMatchValue` trong 20 phiên.
- **Điểm của danh mục:** `S_t = Σ s_i · NFR20_i,t` (bỏ mã NaN, chuẩn hóa lại `s_i`).
- **Z-score:** `z = (S_t − mean(S)) / std(S)` trên 250 phiên.
- **Phân loại:** `z > +1` → "Áp lực mua ròng từ khối ngoại"; `z < −1` → "Áp lực bán ròng từ khối ngoại"; còn lại → "Trung tính".
- **NFR tương đối:** `S_t − NFR20 của toàn bộ 30 mã VN30`, để tách dòng vốn riêng của danh mục khỏi dòng vốn chung.
- **Room ngoại:** `Mức dùng = 1 − remainForeignRoom / totalForeignRoom`; gắn cờ khi vượt 95% (dòng tiền bị chặn cơ học).
- **Cách gọi tên:** không dùng "tín hiệu mua/bán"; không khẳng định quan hệ nhân quả với giá.

## 9. Đèn cảnh báo và giải thích

Năm đèn: **Tập trung**, **Biến động**, **Tương quan**, **Rủi ro giảm giá**, **Thanh khoản**; cộng thêm nhãn **chất lượng dữ liệu** và khung **dòng tiền ngoại** (không thành đèn). Không gộp thành một điểm duy nhất.

| Đèn | Vàng | Đỏ |
|---|---|---|
| Tập trung | `N_eff/N < 0,8` hoặc Top1 > 25% hoặc Top sector > 40% | `N_eff/N < 0,5` hoặc Top1 > 40% hoặc Top sector > 60% |
| Biến động | `σ_p` ≥ 1,0 × σ proxy VN30 | ≥ 1,3 × |
| Tương quan | `ρ̄ ≥ 0,5` | `ρ̄ ≥ 0,7` |
| Rủi ro giảm giá | ES ≥ 3% | ES ≥ 5% |
| Thanh khoản | `k90 ≥ 2` ngày | `k90 ≥ 5` ngày |

- Đây là **ngưỡng cảnh báo của sản phẩm (quy ước ban đầu)**, khác với ngưỡng rủi ro đo từ dữ liệu. Báo cáo không trình bày chúng như chuẩn tài chính phổ quát.
- **Nếu còn thời gian:** hiệu chỉnh bằng mô phỏng vài nghìn danh mục ngẫu nhiên 3–10 mã từ VN30, đặt vàng và đỏ theo phân vị (ví dụ 60 và 85).
- Mỗi đèn kèm một câu giải thích tự động nêu mã hoặc ngành đóng góp lớn nhất (ví dụ "VCB chiếm 38% rủi ro").

## 10. Lớp stream (Real-time Monitoring)

- **Cập nhật:** giá gần nhất `P_i^live` → `V_i`, `w_i`, `V`, HHI, Top1; lãi/lỗ trong ngày so với giá đóng cửa hôm trước.
- **Giám sát:** độ trễ `now − recv_ts` (cờ *stale* nếu quá 60 giây trong giờ giao dịch), trạng thái phiên, khối lượng tích lũy trong ngày.
- **Không làm:** đưa lợi suất trong phiên chưa kết thúc vào cửa sổ σ, ρ, VaR; so khối lượng tích lũy nửa phiên với khối lượng cả ngày.
- **Đối chiếu cuối ngày** (26/11, 27/11, 30/11, và 1/12 nếu có): giá cuối và khối lượng tích lũy của stream so với `securitiesSummary` cùng ngày. Chạy đối chiếu sau 16h vì dữ liệu "hôm nay" của REST có thể bị cache tới 1 giờ.

## 11. Kiểm chứng (cho báo cáo)

- **Kiểm thử tự động bằng ví dụ tay:** HHI trọng số đều = 1/N; `Σ RC = σ_p`; đường chéo ma trận tương quan bằng 1; MDD của chuỗi 100 → 120 → 90 là −25%; stress 40/30/30 → 7,9%; Kupiec bằng 0 khi x đúng kỳ vọng; đường thanh lý với ví dụ nhỏ.
- **Đối chiếu:** lợi suất (D4), backtest Kupiec (6.3), stream so với REST (mục 10).
- **Độ nhạy:** cửa sổ W, tham số φ, mức tin cậy 90/95/99%.

## 12. Giới hạn đã biết (nháp cho mục 9 của báo cáo)

**Chưa làm do thời gian (hướng phát triển):** kiểm định Christoffersen (tính độc lập của các lần vượt VaR); ước lượng hiệp phương sai Ledoit-Wolf; tương quan trong giai đoạn thị trường căng thẳng; khoảng tin cậy bootstrap cho ES; Monte Carlo; mô hình nhân tố đầy đủ.

**Giới hạn của mô hình và dữ liệu:** biên độ ±7% của HOSE làm lợi suất bị cắt đuôi và có thể làm VaR/σ thấp hơn thực tế; chỉ phủ VN30 hiện tại và backtest có thiên lệch sống sót; lợi suất không gồm cổ tức tiền mặt; chân trời 1 ngày; vị thế giữ nguyên trong lịch sử; không tính tác động giá khi bán; phân ngành có thể do nhóm phân loại; chỉ có 3–4 phiên stream; không phải khuyến nghị đầu tư.

---

## Phụ lục A – Việc cần xác minh trước khi code

1. **Lịch sử dài:** chạy `python src/data/fetch_history.py --days 1500` để xem API trả được bao xa (cần cho 6.3). Không chạy cùng lúc với stream (mỗi key chỉ có một phiên).
2. **Chỉ số VN30/VNINDEX:** thử `securitiesSummary` với `symbol` = `VN30`; nếu không được, dùng `get_index_summary_historical` của `ssi-sdk` (mỗi ngày một lệnh gọi); nếu vẫn không, dùng proxy trọng số đều.
3. **Mã ngành:** thử `get_securities_info("SSI")` trong `ssi-sdk` xem có `icb_code`/`icb_name`; nếu không, làm bảng ngành thủ công.
4. **Mẫu số dòng tiền ngoại:** kiểm tra cột `foreign_buy_value` có từng lớn hơn `total_match_value` không (mục 8).
5. **Lợi suất:** chạy D4 trên dữ liệu hiện có để xem các ngày lệch.

```python
# Đoạn thử mục 2 và 3 (chạy khi không có tiến trình nào khác dùng key)
import os
from dotenv import load_dotenv
from ssi_sdk import Auth, Data, Config

load_dotenv()
cfg = Config(api_key=os.getenv("SSI_CONSUMER_ID"), api_secret=os.getenv("SSI_CONSUMER_SECRET"))
with Auth(cfg) as auth:
    auth.authenticate()
    with Data(auth) as data:
        print(data.market_data.get_securities_info("SSI"))
        print(data.market_data.get_index_summary_historical("VN30", "2026/11/25"))
```
