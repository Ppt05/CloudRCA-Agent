# CHƯƠNG 5. THỰC NGHIỆM VÀ ĐÁNH GIÁ

## 5.1. Thiết kế thực nghiệm

### 5.1.1. Nguyên tắc

Vì số ca có thể thu được bị giới hạn bởi thời gian chạy cụm và quota LLM, đề tài đặt trọng tâm vào việc **không để kết quả bị thổi phồng**. Năm nguyên tắc được áp dụng xuyên suốt:

1. **Tách dữ liệu phát triển và kiểm thử.** Prompt, luật và ngưỡng chỉ được chỉnh trên tập phát triển (dev).
2. **Chốt tiêu chí hợp lệ trước khi thu.** Mỗi ca có một điều kiện "lỗi thực sự xuất hiện trong dữ liệu", được commit vào Git trước khi gây lỗi. Ca không đạt thì bị loại; ngưỡng không được nới sau khi xem dữ liệu.
3. **Đóng băng cấu hình bằng tag Git** trước khi thu và chạy tập kiểm thử: `experiment-a-freeze` (phương pháp gốc), `experiment-b-freeze` (luật v2, trước test2), `experiment-c-freeze` (v3, trước test3), `experiment-d-freeze` (ca và tiêu chí test4, v3 giữ nguyên, trước test4).
4. **Mỗi tập kiểm thử chỉ chạy một lần** với cấu hình đã chốt.
5. **Báo cáo mọi kết quả**, kể cả kết quả thua và các ca bị loại.

Hình 5.1 tóm tắt thứ tự mười mốc của thực nghiệm: mỗi lần đóng băng (cam) luôn đứng trước tập kiểm thử dùng nó (xanh lá).

![Hình 5.1: Dòng thời gian thực nghiệm, từ hiệu chỉnh v1 trên dev tới test4](hinh/dong-thoi-gian.png)

### 5.1.2. Gây lỗi

Lỗi được gây theo hai cách:

- **Cờ tính năng (flagd):** OpenTelemetry Demo có sẵn các cờ làm một service trả lỗi, chậm, tốn CPU hay rò bộ nhớ. Script `scripts/experiment/inject.py` bật cờ, ghi thời điểm bật/tắt vào thư mục nhãn (ngoài Git), rồi tắt cờ.
- **Hạ tầng (kubectl):** script `scripts/experiment/infra.py` thu nhỏ một deployment về 0 bản sao, hoặc đặt giới hạn CPU/bộ nhớ rất thấp. Cấu hình gốc được lưu trước khi đổi và khôi phục đúng sau ca, rồi chờ rollout hoàn tất.

Quy trình cho mỗi ca:

1. Bật lỗi trong 11 phút.
2. Tắt lỗi, xuất snapshot ngay (W là 10 phút đầu).
3. Kiểm hợp lệ theo tiêu chí đã chốt.
4. Khởi động lại service gốc nếu là ca cờ, rồi chờ 30 phút để baseline của ca sau không bị lỗi của ca trước làm bẩn.

Toàn bộ chuỗi được chạy tự động bằng một script điều phối; script luôn thu cụm về 0 node khi kết thúc, kể cả khi gặp lỗi.

### 5.1.3. Các ca và tiêu chí hợp lệ

Bảng 5.1 liệt kê toàn bộ ca đã thu, tiêu chí hợp lệ và trạng thái.

| Ca | Tập | Service gốc | Loại lỗi | Tiêu chí hợp lệ (chốt trước) | Trạng thái |
|---|---|---|---|---|---|
| paymentFailure | dev | payment | lỗi trả về | ≥ 3 span lỗi ở gốc, nhiều hơn B | hợp lệ |
| adHighCpu | dev | ad | CPU | CPU gốc ≥ 1,5 × B | hợp lệ |
| cartFailure | test | cart | kết nối | span lỗi ở gốc | hợp lệ |
| paymentUnreachable | test | checkout | kết nối | span lỗi ở gốc | hợp lệ |
| adFailure | test | ad | lỗi trả về | span lỗi ở gốc | loại (2 span lỗi < 3) |
| productCatalogFailure | test | product-catalog | lỗi trả về | span lỗi ở gốc | loại (0 span lỗi, 2 lần thu) |
| emailMemoryLeak | test2 | email | bộ nhớ | RAM gốc ≥ 1,5 × B | hợp lệ (RAM 1,63×, email crash) |
| productCatalogLockContention | test2 | product-catalog | độ trễ | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (15 ms → 28 s) |
| recommendationCacheFailure | test2 | recommendation | bộ nhớ | span lỗi hoặc RAM ≥ 1,5 × B | loại ở bước thử nhanh |
| adScaleZero | test2 | ad | service biến mất | span gốc trong W ≤ 10% B (B ≥ 20) | hợp lệ (82 → 1 span) |
| cartCpuThrottle | test2 | cart | CPU | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (11 ms → 10,9 s) |
| recommendationOOM | test2 | recommendation | bộ nhớ | ≥ 1 sự kiện Warning ở gốc hoặc vắng mặt | loại (không xảy ra OOMKill) |
| failedReadinessProbe | test3 | cart | service biến mất | ≥ 1 sự kiện Warning ở gốc hoặc vắng mặt | loại (cờ không gây hiệu ứng) |
| adManualGc | test3 | ad | độ trễ | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (11,5 ms → 4,06 s) |
| recommendationScaleZero | test3 | recommendation | service biến mất | span gốc trong W ≤ 10% B (B ≥ 20) | hợp lệ (khoảng 28 → 0 span) |
| productCatalogCpuThrottle | test3 | product-catalog | CPU | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (14 ms → 793 ms) |
| checkoutCpuThrottle | test4 | checkout | CPU | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (65 ms → 1,41 s) |
| cartScaleZero | test4 | cart | service biến mất | span gốc trong W ≤ 10% B (B ≥ 20) | hợp lệ (khoảng 305 → 0 span) |
| adNetworkDeny | test4 | ad | kết nối | span gốc trong W ≤ 10% B (B ≥ 20) | hợp lệ (khoảng 89 → 1 span) |
| frontendCpuThrottle | test4 | frontend | CPU | p95 gốc ≥ 2 × B, ≥ 20 span | hợp lệ (83 ms → 43,2 s) |

: Bảng 5.1: Các ca thực nghiệm

Tổng cộng có 15 ca hợp lệ: 2 dev, 2 test, 4 test2, 3 test3, 4 test4. Năm ca bị loại theo tiêu chí đã chốt; không ca nào được "cứu" bằng cách nới ngưỡng.

Tập test2 được thêm *sau* lần chạy test đầu, vì 2/4 ca test bị loại khiến tập test quá nhỏ. Cấu hình phương pháp không đổi, tiêu chí, nhãn loại lỗi và bảng từ khoá chấm loại lỗi được commit trước khi thu. Tập test3 được thêm sau khi thiết kế v3, để có dữ liệu chưa từng thấy cho v3.

Tập test4 được thêm ngày 12/12/2026 vì test3 chỉ có 3 ca. Bốn lỗi hạ tầng được chọn trên các service có ít nhất 20 span mỗi 10 phút trong baseline cũ; payment, shipping, quote và currency bị bỏ vì quá ít span để kiểm tiêu chí. Ca, tiêu chí và cách gây lỗi được commit và gắn tag `experiment-d-freeze` (commit 8d2b8f5) trước khi bật cụm; mã của v3 không đổi so với `experiment-c-freeze`. adNetworkDeny là cách gây lỗi mới: một NetworkPolicy chặn mọi kết nối tới các pod của ad, kèm khởi động lại ad để không còn kết nối cũ. Trong lúc thu, phiên đăng nhập gcloud hết hạn nên script dừng trước khi bật lỗi adNetworkDeny (không lỗi nào đang bật); hai ca còn lại được thu sau khi đăng nhập lại, trên cùng cụm đang chạy, cách lần gây lỗi trước hơn 30 phút.

### 5.1.4. Cấu hình so sánh

| Cấu hình | Mô tả | Gọi LLM |
|---|---|---|
| B0 | Đếm span lỗi | không |
| B1 | Heuristic đồ thị (mục 3.5.2) | không |
| B2 | LLM một lượt trên bản tóm tắt (mục 3.5.3) | 1 lượt |
| Full-Routed | Agent có router (mục 3.6) | ≤ 12 lượt |
| Full-Routed-v2 | Luật neo B1 trên báo cáo đã lưu của Full-Routed (mục 3.8.1) | 0 lượt thêm |
| Full-Routed-v3 | Agent với nghi phạm bất thường (mục 3.8.2) | ≤ 12 lượt |

: Bảng 5.2: Các cấu hình so sánh

B2, Full-Routed và v3 dùng cùng mô hình `openai/gpt-oss-120b` qua Groq (hồ sơ `single_groq`), cùng snapshot và cùng validator.

Do giới hạn quota, v1/v2 không được chạy trên test3 (chúng đã thua B1 và B2 trên test và test2), còn v3 được chạy hai lần trên test3 để đo độ dao động.

### 5.1.5. Chỉ số

- **Định vị:** AC@1, AC@3, Avg@5 theo RCAEval (mục 2.6). Với agent còn có *AC@1 self*: chỉ tính các ca agent tự kết luận, không dựa vào Fallback B1.
- **Bằng chứng:**
  - *Citation*: tỉ lệ evidence ID trong báo cáo cuối tồn tại và nằm trong W/B;
  - *tỉ lệ phát biểu bị gỡ*: phần phát biểu của bản nháp bị validator gỡ;
  - *propagation validity*: tỉ lệ bước lan truyền khớp cạnh gọi thật và có span lỗi trong W.
- **Đúng loại lỗi (tự động):** văn bản cơ chế của nguyên nhân gốc được ánh xạ vào 1 trong 6 loại (bộ nhớ, CPU, service biến mất, kết nối, độ trễ, lỗi trả về) bằng một bảng từ khoá cố định (`eval/fault_type.py`), rồi so với nhãn loại lỗi của ca. Chỉ số này thô: nó cho biết báo cáo có gọi đúng *loại* lỗi không, không chấm toàn bộ lời giải thích.
- **Chi phí:** token trung bình mỗi ca, thời gian, AC@1 trên 1.000 token.

### 5.1.6. Hiệu chỉnh trên tập dev

Chỉ 2 ca dev được dùng để hiệu chỉnh. Lịch sử, tính theo số ca Full-Routed tự kết luận đúng:

| Vòng | Kết quả | Thay đổi sau vòng |
|---|---|---|
| Lần đầu | 1/2 | |
| Vòng 1 | 0/2 | Quy tắc bác bỏ quá mạnh; lỗi lược đồ báo cáo |
| Vòng 2 | 2/2 | Giả thuyết phải nói về lỗi *của chính một service*; kết luận chỉ xét lỗi đó; điền danh sách rỗng còn thiếu trước khi kiểm lược đồ |

: Bảng 5.3: Lịch sử hiệu chỉnh trên tập dev

Sau vòng 2, cấu hình được đóng băng bằng tag `experiment-a-freeze`. Vì đã hiệu chỉnh trên chính 2 ca dev, kết quả dev không dùng để kết luận.

## 5.2. Kết quả trên tập dev

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca |
|---|---|---|---|---|---|
| B0 | 0,00 | 1,00 | 0,60 | 0 | 18 |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 18 |
| B2 | 0,00 | 0,50 | 0,40 | 6.343 | 31 |
| Full-Routed | 1,00 | 1,00 | 1,00 | 24.328 | 156 |

: Bảng 5.4: Kết quả trên tập dev (2 ca, cấu hình cuối)

- **paymentFailure:** Full-Routed kết luận *payment, lỗi xác thực token gián đoạn* (độ tin cậy thấp) sau 11 lượt LLM. B2 đoán *kafka* và xếp payment hạng 3.
- **adHighCpu:** Trace agent chấm *inconclusive* (trace không thể hiện CPU), Logs/Context agent chấm *supports* dựa trên metric CPU, và router dừng vì giả thuyết đã xác nhận. Kết luận là *ad, bão hoà CPU làm tăng thời gian xử lý*. B2 lại đoán *kafka*.

## 5.3. Kết quả trên tập test

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Fallback B1 |
|---|---|---|---|---|---|---|---|
| B0 | 0,50 | 1,00 | 0,90 | 0 | 14 | – | – |
| B1 | **1,00** | 1,00 | **1,00** | 0 | 14 | – | – |
| B2 | 0,50 | 1,00 | 0,90 | 5.494 | 22 | 0,94 | – |
| Full-Routed | 0,50 | 1,00 | 0,90 | 21.930 | 175 | 1,00 | 0% |

: Bảng 5.5: Kết quả trên tập test (2 ca hợp lệ, chạy 1 lần)

- **cartFailure** (đáp án: cart). Full-Routed kiểm cart bằng trace rồi log/metric, cả hai *supports*, router dừng vì giả thuyết đã xác nhận: kết luận *cart, lỗi kết nối Redis* (7 lượt LLM, 16.374 token). B2 cũng đúng. B0, B1 cùng xếp cart hạng 1.
- **paymentUnreachable** (đáp án: checkout). B1 xếp checkout hạng 1 (Bảng 3.4). Full-Routed kiểm checkout (trace *supports*, log *inconclusive*) rồi frontend-proxy, hết ngân sách (11 lượt LLM, 27.485 token), và kết luận *payment, phân giải tên trả về danh sách địa chỉ rỗng*; checkout bị đẩy xuống hạng 2. B2 sai theo cùng kiểu (*payment, timeout khi gọi Charge*). B0 xếp frontend hạng 1.

## 5.4. Kết quả trên tập test2

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Đúng loại lỗi |
|---|---|---|---|---|---|---|---|
| B0 | 0,00 | 0,00 | 0,10 | 0 | 5 | – | – |
| B1 | 0,25 | 0,50 | 0,45 | 0 | 5 | – | – |
| B2 | **0,75** | **1,00** | **0,90** | 6.208 | 39 | 1,00 | 0,25 |
| Full-Routed | 0,25 | 0,50 | 0,45 | 18.349 | 149 | 1,00 | 0,00 |
| Full-Routed-v2 | 0,25 | 0,50 | 0,45 | 18.349 | 149 | 1,00 | 0,00 |

: Bảng 5.6: Kết quả trên tập test2 (4 ca hợp lệ, chạy 1 lần)

| Ca (đáp án) | B0 | B1 | B2 | Full-Routed / v2 |
|---|---|---|---|---|
| productCatalogLockContention (product-catalog) | – | 2 | 1 | 2 |
| emailMemoryLeak (email) | – | – | 1 | – |
| adScaleZero (ad) | – | – | 3 | – |
| cartCpuThrottle (cart) | 4 | 1 | 1 | 1 |

: Bảng 5.7: Hạng của đáp án theo từng ca test2 ("–": không có trong Top-5)

- **emailMemoryLeak.** email rò bộ nhớ tới mức crash (sự kiện BackOff), nên trong W email *không có span nào*. B1 không thấy email và xếp checkout, bên gọi email, hạng 1. Full-Routed kiểm checkout, kết luận *checkout tự lỗi*. B2 kết luận *email, timeout do quá tải*: đúng service, sai loại lỗi.
- **productCatalogLockContention.** Độ trễ của product-catalog tăng hơn 1.800 lần nhưng không có span lỗi; lỗi lộ ra ở frontend-proxy dưới dạng mã 504. B1 và Full-Routed chọn frontend-proxy. B2 chọn product-catalog với cơ chế *khoá ACCESS EXCLUSIVE trên bảng sản phẩm*, khớp đúng lỗi được gây.
- **adScaleZero.** ad biến mất (0 bản sao); lỗi chỉ hiện ở frontend. B1 và Full-Routed chọn frontend; B2 chọn frontend nhưng xếp ad hạng 3.
- **cartCpuThrottle.** Mọi cấu hình trừ B0 chọn cart, nhưng không cấu hình nào nhận ra cơ chế bóp CPU.
- **Full-Routed-v2.** Ở cả 4 ca, service agent kết luận trùng hạng 1 của B1, nên luật v2 không đổi kết quả nào.

## 5.5. Gộp tập test và test2

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Citation | Đúng loại lỗi |
|---|---|---|---|---|---|---|
| B0 | 0,17 | 0,33 | 0,37 | 0 | – | – |
| B1 | 0,50 | 0,67 | 0,63 | 0 | – | – |
| B2 | **0,67** | **1,00** | **0,90** | 5.970 | 0,98 | 0,33 |
| Full-Routed | 0,33 | 0,67 | 0,60 | 19.542 | 1,00 | 0,33 |

: Bảng 5.8: Gộp 6 ca kiểm thử (2 test + 4 test2)

Full-Routed tốn khoảng 3,3 lần token và khoảng 4–5 lần thời gian so với B2, nhưng AC@1 thấp hơn một nửa.

## 5.6. Phân tích lỗi

*Phân tích dưới đây được làm sau khi xem kết quả kiểm thử, nên là giải thích các ca, không phải giả thuyết đã kiểm định.*

### 5.6.1. Nhầm bên gọi và bên bị gọi

Ở paymentUnreachable, checkout được cấu hình sai địa chỉ payment nên mọi lời gọi tới payment thất bại *ngay tại checkout*. Trong dữ liệu, span lỗi nằm ở checkout, không có span con nào của payment (yêu cầu không bao giờ tới payment), và thông điệp lỗi nói "không kết nối được payment".

B1 dựa vào *cấu trúc*: lỗi tự sinh ở checkout, không có con lỗi, nên checkout đứng đầu. Cả hai cấu hình LLM lại dựa vào *ngữ nghĩa thông điệp* và quy lỗi cho payment. Full-Routed thậm chí đã có giả thuyết checkout được Trace agent *supports*, nhưng synthesizer vẫn kết luận payment. Đây là một lỗi suy luận có hệ thống của LLM ("không gọi được X" bị hiểu là "X hỏng"), và nó xảy ra vì thiết kế cho phép synthesizer ghi đè thứ hạng của B1 mà không cần bằng chứng mạnh hơn. Luật v2 ra đời từ ca này.

### 5.6.2. Agent bị neo vào B1

Trên test2, vấn đề ngược lại: B1 sai ở 3/4 ca vì service gốc không tự sinh span lỗi (crash, biến mất, khoá cơ sở dữ liệu), và agent đồng ý với B1 ở cả 4 ca. Nguyên nhân là coordinator đặt giả thuyết từ Top-5 của B1. Khi đáp án không nằm trong Top-5 (emailMemoryLeak, adScaleZero), agent không bao giờ kiểm service gốc. B2 không bị neo như vậy: nó đọc thẳng bản tóm tắt và nhận ra email, product-catalog nhờ thông điệp log và độ trễ.

Hai nhóm lỗi cho hai bức tranh ngược nhau (Hình 5.2):

- **Lỗi trả về / kết nối** (dev, test): B1 đúng 4/4; LLM có lúc nhầm bên gọi với bên bị gọi.
- **Lỗi tài nguyên / service biến mất / độ trễ** (test2): B1 đúng 1/4; B2 đúng 3/4.

Full-Routed được thiết kế để LLM *kiểm* giả thuyết đến từ B1, nên nó mạnh đúng chỗ B1 mạnh và yếu đúng chỗ B1 yếu. Luật v2 ("tin B1") không chữa được điểm mù này.

![Hình 5.2: AC@1 và AC@3 theo cấu hình: gộp 6 ca test + test2, test3 (v3 là trung bình 2 lần chạy) và test4](hinh/ket-qua.png)

## 5.7. Full-Routed-v3

### 5.7.1. Kiểm tra trên dữ liệu phát triển

v3 được xây dựng từ phân tích ở mục 5.6, nên 8 ca dev/test/test2 cũ là dữ liệu phát triển của nó (`v3-dev`). Hai kiểm tra đã được làm trước khi đóng băng:

- **Kiểm tra tất định, không tốn token:** trên cả 8 ca, đáp án đúng nằm trong tập {hạng 1 của B1} ∪ {tối đa 2 ứng viên bất thường}. Ví dụ, ở emailMemoryLeak, email là ứng viên với ba tín hiệu (im lặng, Warning, bộ nhớ); ở adScaleZero, ad là ứng viên im lặng; ở productCatalogLockContention, product-catalog có độ trễ tự thân tăng khoảng 2.100 lần. Ở paymentUnreachable, payment *không* thành ứng viên im lặng nhờ điều kiện "chính service có thay đổi".
- **Chạy thử trực tiếp trên 2 ca B1 sai:** emailMemoryLeak (19.008 token, 11 lượt LLM) và adScaleZero (26.883 token). Cả hai đều có đáp án ở hạng 1 của v3 nhờ luật "ứng viên phía dưới hạng 1 của B1" (quyết định `downstream_candidate`).

Một hạn chế lộ ra ngay ở bước này: ở cả hai ca, *văn bản* của synthesizer vẫn nêu nguyên nhân gốc là bên gọi (checkout ở ca email, frontend ở ca ad); chỉ *thứ hạng* của v3 là đúng. Nghĩa là phần lời giải thích chưa theo kịp phần xếp hạng.

Sau hai kiểm tra trên, v3 được đóng băng bằng tag `experiment-c-freeze` (commit b8f77b5) cùng với định nghĩa và tiêu chí của 4 ca test3, trước khi bật cụm để thu.

### 5.7.2. Kết quả trên tập test3

Trên test3, B0, B1 và B2 được chạy một lần ngày 10/12/2026; v3 được chạy hai lần ngày 11/12/2026 sau khi quota được làm mới.

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Đúng loại lỗi |
|---|---|---|---|---|---|
| B0 | 0,00 | 0,00 | 0,00 | 0 | – |
| B1 | 0,33 | 0,67 | 0,60 | 0 | – |
| B2 | 0,67 | 1,00 | 0,87 | 6.569 | 0,67 |
| Full-Routed-v3 (TB 2 lần ± độ lệch) | 0,67 ± 0,00 | 1,00 ± 0,00 | 0,93 ± 0,00 | 18.365 | 0,17 |

: Bảng 5.9: Kết quả trên tập test3 (3 ca hợp lệ)

| Ca (đáp án) | B0 | B1 | B2 | v3 lần 1 | v3 lần 2 |
|---|---|---|---|---|---|
| adManualGc (ad) | – | 1 | 1 | 1 | 1 |
| recommendationScaleZero (recommendation) | – | – | 1 | 1 | 1 |
| productCatalogCpuThrottle (product-catalog) | – | 2 | 3 | 2 | 2* |

: Bảng 5.10: Hạng của đáp án theo từng ca test3

Nhận xét về baseline trên test3:

- recommendationScaleZero lặp lại đúng kiểu "service im lặng" mà B1 không thấy; đây là ca v3 được thiết kế để bắt.
- Ở productCatalogCpuThrottle, cả B1 lẫn B2 đều không xếp product-catalog hạng 1.

\* Ở lần 2 của ca này, coordinator nhận lỗi JSON từ Groq ba lần liên tiếp (mã `groq_http_400_json_validate_failed`). Phiên chạy không có lượt LLM nào thành công và giữ thứ hạng của B1 (product-catalog hạng 2). Lần chạy không được lặp lại, đúng quy tắc mỗi tập kiểm thử chạy một lần. Token trung bình 18.365 tính cả lần này; bỏ lần này thì khoảng 22.038 token/ca.

Nhận xét về v3 trên test3:

- **Tìm được service im lặng.** v3 xếp recommendation hạng 1 ở cả hai lần chạy, trong khi B1 không đưa service này vào Top-5. Danh sách ứng viên bất thường làm đúng việc nó được thiết kế: đưa service không có span lỗi vào tầm xét của agent.
- **Ngang B2, chưa vượt rõ.** AC@1 (0,67) và AC@3 (1,00) bằng B2. Avg@5 nhỉnh hơn (0,93 so với 0,87) chỉ vì product-catalog đứng hạng 2 thay vì 3 ở một ca. Với 3 ca, khác biệt này là một bậc hạng, không có ý nghĩa thống kê.
- **Ổn định giữa hai lần chạy.** Thứ hạng hai lần giống hệt nhau, độ lệch chuẩn bằng 0.
- **Chi phí cao hơn.** v3 dùng khoảng 2,8 lần token và 5 lần thời gian của B2 (170 giây so với 32 giây mỗi ca).
- **Lời giải thích chưa theo kịp thứ hạng.** Tỉ lệ đúng loại lỗi của v3 chỉ 0,17 (1/6), thấp hơn B2 (0,67).
- Ở productCatalogCpuThrottle, frontend vẫn đứng hạng 1 ở cả hai lần: bão hoà CPU ở callee làm caller chậm theo, và v3 chưa tách được hai hiện tượng này.

### 5.7.3. Kết quả trên tập test4

Cả bốn cấu hình chạy một lần trên test4 ngày 12/12/2026.

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Đúng loại lỗi |
|---|---|---|---|---|---|---|
| B0 | 0,25 | 0,50 | 0,40 | 0 | 27 | – |
| B1 | 0,25 | 0,75 | 0,65 | 0 | 27 | – |
| B2 | 0,25 | 0,50 | 0,55 | 6.860 | 43 | 0,00 |
| Full-Routed-v3 | **1,00** | **1,00** | **1,00** | 23.678 | 212 | 0,25 |

: Bảng 5.11: Kết quả trên tập test4 (4 ca hợp lệ, chạy 1 lần)

| Ca (đáp án) | B0 | B1 | B2 | v3 | Nguồn hạng 1 của v3 |
|---|---|---|---|---|---|
| checkoutCpuThrottle (checkout) | 1 | 1 | 2 | 1 | hạng 1 của B1 (báo cáo partial) |
| cartScaleZero (cart) | – | – | 4 | 1 | ứng viên im lặng, agent kết luận cart |
| adNetworkDeny (ad) | 3 | 2 | 1 | 1 | ứng viên im lặng phía dưới frontend |
| frontendCpuThrottle (frontend) | – | 2 | – | 1 | ứng viên độ trễ tự thân phía dưới frontend-proxy |

: Bảng 5.12: Hạng của đáp án theo từng ca test4

Nhận xét:

- **v3 đúng hạng 1 ở cả 4 ca, các baseline mỗi cấu hình đúng 1/4.** B1 lại xếp bên gọi lên đầu khi gốc im lặng hoặc chậm (checkout cho cart, frontend cho ad, frontend-proxy cho frontend). B2 đoán kafka ở ca checkout, chọn checkout ở ca cart và frontend-proxy ở ca frontend.
- **Ưu thế chủ yếu đến từ phần tất định của v3, không phải từ lời giải thích của LLM.** Chỉ ở cartScaleZero văn bản của synthesizer nêu đúng service hạng 1. Ở adNetworkDeny văn bản vẫn nêu frontend; ở frontendCpuThrottle văn bản không kết luận được service nào; ở checkoutCpuThrottle báo cáo partial và hạng 1 giữ của B1. Thứ hạng đúng ở ba ca này do danh sách ứng viên bất thường và luật `v3_rank` (mục 3.8.2). Đề tài chưa có cấu hình "B1 + ứng viên bất thường, không gọi LLM" để tách phần đóng góp của LLM; nếu làm bây giờ thì đó là phân tích sau khi đã xem test4.
- **test4 nghiêng về các loại lỗi v3 được thiết kế để bắt.** Ba trong bốn ca là service im lặng hoặc độ trễ tự thân. Ca được chọn theo số span của service chứ không theo v3, nhưng đây vẫn là một thiên lệch lựa chọn cần nêu (mục 5.11.2).
- **Chi phí:** v3 dùng khoảng 3,5 lần token và 5 lần thời gian của B2. Đúng loại lỗi của cả hai đều thấp (B2 0/4, v3 1/4).

### 5.7.4. Gộp 7 ca sau khi đóng băng v3

Gộp test3 và test4 (với v3 trên test3 lấy lần chạy 1; lần 2 cho cùng thứ hạng):

| Cấu hình | AC@1 | Khoảng tin cậy 95% (Wilson) |
|---|---|---|
| B0 | 1/7 | [0,03; 0,51] |
| B1 | 2/7 | [0,08; 0,64] |
| B2 | 3/7 | [0,16; 0,75] |
| Full-Routed-v3 | 6/7 | [0,49; 0,97] |

: Bảng 5.13: AC@1 trên 7 ca kiểm thử của v3

So sánh cặp: v3 đúng mà B2 sai ở 3 ca, không ca nào ngược lại (McNemar chính xác hai phía p = 0,25); v3 so với B1 là 4–0 (p = 0,125). Hướng nghiêng rõ về v3 nhưng chưa có ý nghĩa thống kê.

## 5.8. Ablation: bỏ validator

Để đo vai trò của validator mà không tốn thêm token, bản nháp đầu tiên của synthesizer (trước khi kiểm) được so với báo cáo cuối đã lưu, trên 8 ca có lượt chạy Full-Routed (2 dev, 2 test, 4 test2). "Không validator" nghĩa là gửi thẳng bản nháp, bỏ cả bước kiểm lẫn lượt sửa mà bước kiểm kích hoạt.

| Chỉ số | Bản nháp (không validator) | Báo cáo cuối (có validator) |
|---|---|---|
| AC@1 | 0,62 | 0,50 |
| Citation (ID tồn tại, nằm trong W/B) | 1,00 | 1,00 |
| Phát biểu không đủ căn cứ được gửi đi | 46% (8/8 báo cáo) | 0% |
| Bước lan truyền khớp cạnh gọi và có span lỗi trong W | 0,07 | (đều bị gỡ) |

: Bảng 5.14: Ablation validator (8 ca)

Ba nhận xét:

1. **LLM không bịa ID.** Evidence ID trong bản nháp hợp lệ 100%. Thứ validator chặn là *phát biểu không được bằng chứng ủng hộ*, chủ yếu chuỗi lan truyền không có cạnh gọi quan sát được hoặc không có span lỗi trong W.
2. **Gần một nửa phát biểu bị gỡ**, và mọi báo cáo đều có ít nhất một phát biểu bị gỡ. Không có validator, người đọc sẽ nhận các chuỗi lan truyền nghe hợp lý nhưng sai.
3. **AC@1 của bản nháp cao hơn chỉ nhờ rơi về B1.** Ở 3/8 ca bản nháp không nêu nguyên nhân gốc nên thứ hạng lấy từ B1. Bước kiểm buộc nêu gốc cho giả thuyết đã xác nhận; lượt sửa làm đúng ở 2 ca (paymentFailure, cartCpuThrottle) và sai ở paymentUnreachable.


Validator không gắn riêng với agent. B2 trả báo cáo cùng lược đồ và đi qua cùng validator (không có lượt sửa). Tỉ lệ phát biểu của B2 bị gỡ là 0,50 (test), 0,39 (test2) và 0,48 (test3), tương đương agent (0,50; 0,47; 0,43 với v3). Nghĩa là LLM một lượt cũng sinh nhiều phát biểu không đủ căn cứ như agent, và validator có giá trị như nhau với cả hai cách dùng LLM. Đây là lý do đề tài coi validator, chứ không phải agent, là đóng góp chính.

Cũng cần đọc đúng con số "46% về 0%": tỉ lệ 0% ở báo cáo cuối đúng *theo cách xây dựng*, vì validator xoá mọi phát biểu không qua luật. Con số mang thông tin là 46%, cho biết LLM thường xuyên viết phát biểu thiếu căn cứ. Việc validator gỡ hết chúng chỉ chứng minh các phát biểu còn lại có bằng chứng hợp lệ, không chứng minh nguyên nhân gốc được nêu là đúng: AC@1 của báo cáo cuối (0,50) thậm chí thấp hơn bản nháp (0,62).

## 5.9. Thảo luận: vì sao B2 mạnh trên dữ liệu này

B2 cũng đưa ra được nguyên nhân gốc, và trên test3 còn nêu đúng loại lỗi nhiều hơn v3 (0,67 so với 0,17). Cần nhìn đúng vị trí của nó trong hệ thống:

- **B2 đứng trên phần tất định của đề tài.** Bản tóm tắt mà B2 đọc do bước thu và tóm tắt tạo ra: snapshot đóng băng, evidence ID, cạnh gọi, so sánh W với B. Trích dẫn của B2 cũng được Validator kiểm. B2 không phải "hỏi LLM là xong", mà là cách dùng LLM đơn giản nhất trên cùng nền dữ liệu.
- **Hệ thống đích nhỏ.** OpenTelemetry Demo có khoảng 15 service; bản tóm tắt của B2 (tối đa 20 span lỗi, 20 mẫu log, mọi cạnh gọi, CPU/bộ nhớ từng service) chứa gần hết thông tin cần cho một ca. Khi đó một lượt LLM đã đủ, và các bước điều tra thêm của agent chủ yếu tốn token.
- **Giới hạn 20 span và 20 mẫu log là điểm yếu tiềm tàng của B2.** Với hệ thống hàng trăm service, bản tóm tắt cố định không thể chứa hết; agent có thể tra thêm bằng công cụ khi cần. Đây là *lập luận*, chưa được kiểm chứng bằng số liệu trong báo cáo, và được đưa vào hướng phát triển (mục 6.3).

## 5.10. Trả lời các câu hỏi nghiên cứu

**RQ1: B1 có tốt hơn B0 không? Có, nhưng chỉ với một nhóm lỗi.** Gộp 6 ca test và test2, B1 đạt AC@1 0,50 so với 0,17 của B0; trên test3, 0,33 so với 0,00. Với lỗi lộ thành span lỗi tự sinh, B1 đúng cả 4 ca (2 dev, 2 test): E_own và P_prop tách được service *tạo* lỗi khỏi service *nhận* lỗi lan. Với lỗi không sinh span lỗi ở service gốc (crash, thu nhỏ về 0, khoá cơ sở dữ liệu, bóp CPU), B1 thường xếp bên gọi lên đầu.

**RQ2: Full-Routed có tốt hơn B2 không? Đã kiểm, có xu hướng ủng hộ v3 nhưng chưa xác nhận.** Gộp 6 ca, Full-Routed đạt AC@1 0,33, thấp hơn B2 (0,67) và B1 (0,50), với khoảng 3,3 lần token của B2. Nguyên nhân chính là thiết kế neo giả thuyết vào B1 (mục 5.6.2). Trên test3 (3 ca mới, thu sau khi đóng băng), v3 ngang B2 về AC@1 (0,67) và AC@3 (1,00), Avg@5 nhỉnh hơn (0,93 so với 0,87) chỉ vì một ca hơn một bậc hạng, nhưng tốn khoảng 2,8 lần token và đúng loại lỗi thấp hơn (0,17 so với 0,67). Trên test4 (4 ca mới, thu sau tag `experiment-d-freeze`), v3 đúng hạng 1 cả 4 ca còn B2 đúng 1/4; gộp 7 ca sau khi đóng băng v3, AC@1 của v3 là 6/7 so với 3/7 của B2 (McNemar p = 0,25), với khoảng 3,5 lần token. Phần lớn ưu thế này đến từ danh sách ứng viên bất thường và luật xếp hạng tất định của v3, còn lời giải thích của LLM chỉ khớp thứ hạng ở 1/4 ca test4. v1 và v2 không được chạy trên test3, test4. Kết luận đúng là: phiên bản agent ban đầu thua B2; phiên bản v3 có xu hướng tốt hơn B2 về định vị trên 7 ca mới, chủ yếu nhờ phần tất định, nhưng chưa xác nhận được về mặt thống kê (mục 5.11.4).

**RQ3: Báo cáo có bám bằng chứng không? Có, với điều kiện có validator.** Validator gỡ trung bình 46% phát biểu trong bản nháp; báo cáo cuối có Citation 1,00 trên mọi tập. Nhưng "có căn cứ" khác "đúng": chỉ số đúng loại lỗi của Full-Routed chỉ là 0,33 trên 6 ca, và trên test2 báo cáo thường mô tả lỗi tài nguyên như lỗi trả về.

## 5.11. Các mối đe doạ tính hợp lệ

Mục này nêu các lý do khiến kết quả ở trên có thể sai hoặc không tổng quát được, xếp theo mức độ nghiêm trọng.

### 5.11.1. Rủi ro rò đáp án

- *Log tự lộ lỗi.* `scrub_labels` che tên cờ lỗi và tên ca, nhưng không che nội dung thông điệp do chính ứng dụng ghi ra. Một số cờ của OpenTelemetry Demo sinh log mô tả thẳng lỗi; ví dụ ca adHighCpu có log "High CPU-Load problempattern enabled", ca paymentFailure có span lỗi "Invalid token". Với các ca này, bài toán dễ hơn nhiều so với sự cố thật, nơi thông điệp lỗi thường mơ hồ.
- *Hệ thống đích công khai.* OpenTelemetry Demo, mã nguồn và danh sách cờ lỗi của nó có trên Internet, nên mô hình LLM có thể đã thấy trong dữ liệu huấn luyện. LLM không biết ca nào bị gây lỗi gì, nhưng có thể "nhận ra" kiểu lỗi quen thuộc của demo. Rủi ro này làm *cả* B2 lẫn agent dễ hơn, nên phép so sánh B2–agent vẫn công bằng, nhưng con số tuyệt đối (AC@1 0,67) có thể cao hơn trên hệ thống chưa công khai.
- *Đáp án ở phía đánh giá.* Đáp án chỉ ở `eval/cases.py` và `results.json`; agent không có công cụ đọc chúng; việc che nhãn có kiểm thử tự động.

### 5.11.2. Hiệu chỉnh sau khi xem dữ liệu

- v2 được thiết kế sau khi xem tập test, v3 sau khi xem test2. Chỉ test2 (cho v2) và test3 (cho v3) là kết quả kiểm thử thật của chúng; với v3, đó chỉ là 3 ca.
- Tập test2 được thêm sau lần test đầu, vì 2/4 ca test bị loại; cấu hình không đổi, nhưng quyết định thêm ca đến sau khi biết kết quả.
- Tập test4 được chọn sau khi đã biết v3 mạnh ở service im lặng. Tiêu chí chọn là số span đủ để kiểm tiêu chí hợp lệ, không phải loại lỗi, nhưng 3/4 ca rơi vào loại v3 được thiết kế để bắt; kết quả test4 có thể đánh giá cao v3 so với một tập lỗi ngẫu nhiên.
- Lần chạy đánh giá đầu tiên trên test2 quên đặt biến trỏ tới file khoá nên B2/Full-Routed không gọi LLM nào (0 token, không có đầu ra mô hình nào được xem); lần chạy lại đúng cấu hình là lần chạy LLM duy nhất.

### 5.11.3. Validator: hợp lệ không có nghĩa là đúng

Validator kiểm ID có tồn tại, nằm trong cửa sổ, metric có thật sự tăng và bước lan truyền có cạnh gọi. Nó không kiểm nguyên nhân có đúng không. Việc tỉ lệ phát biểu thiếu căn cứ giảm từ 46% xuống 0% là hệ quả trực tiếp của việc xoá, nên chỉ chứng minh trích dẫn và phát biểu còn lại hợp lệ theo luật. Chỉ số "đúng loại lỗi" dựa trên từ khoá, thô, và không có người chấm độc lập.

### 5.11.4. Cỡ mẫu và thống kê

- 13 ca kiểm thử hợp lệ, mỗi cấu hình chạy một lần trên mỗi ca (v3 hai lần trên test3). Một ca đổi kết quả làm AC@1 đổi từ 0,17 (gộp 6 ca) tới 0,50 (tập test 2 ca).
- Khoảng tin cậy 95% (Wilson) cho AC@1 trên 6 ca rất rộng: B2 4/6 là [0,30; 0,90], Full-Routed 2/6 là [0,10; 0,70]; hai khoảng chồng lên nhau phần lớn.
- So sánh cặp trên cùng 6 ca: chỉ có 2 ca B2 đúng mà Full-Routed sai (emailMemoryLeak, productCatalogLockContention), không ca nào ngược lại; kiểm định McNemar chính xác hai phía cho p = 0,5. Tương tự B1 so với B0 (2 ca khác biệt, p = 0,5). Trên test3, B2 và v3 đúng hạng 1 ở cùng các ca, không có ca khác biệt. Gộp test3 và test4 (7 ca), v3 so với B2 có 3 ca khác biệt cùng chiều (p = 0,25), v3 so với B1 có 4 ca (p = 0,125); khoảng tin cậy của v3 (6/7, [0,49; 0,97]) và B2 (3/7, [0,16; 0,75]) vẫn chồng nhau.
- Kiểm định McNemar chính xác cần ít nhất 6 ca khác biệt cùng chiều để đạt p < 0,05. Với tỉ lệ ca khác biệt quan sát được (khoảng một phần ba số ca), cần khoảng 40 ca để có xác suất 80% phát hiện được khác biệt ở mức 0,05.
- Vì vậy không khác biệt nào trong chương này có ý nghĩa thống kê; mọi so sánh chỉ là chỉ báo về hướng.

### 5.11.5. Tính tổng quát

- *Một hệ thống đích, một kiểu gây lỗi.* Chỉ OpenTelemetry Demo (khoảng 15 service), lỗi gây bằng cờ flagd và vài lệnh kubectl. Chưa có lỗi mạng, node chết hay sự cố nhiều nguyên nhân.
- *Một mô hình LLM* (`gpt-oss-120b` qua Groq, gói miễn phí); chưa biết kết quả có giữ khi đổi mô hình.
- *Log bị cắt* ở giới hạn kích thước trong mọi ca test3 (khoảng 4.200–4.400 dòng mỗi ca); phần bị cắt có thể chứa thông tin hữu ích.
- *Không so sánh được với công trình khác,* vì chưa chạy trên bộ dữ liệu công khai như OpenRCA hay RCAEval (mục 6.3).

## 5.12. Tóm tắt chương

Trên các tập kiểm thử đầu, không phương pháp nào thắng ở mọi loại lỗi: B1 mạnh với lỗi trả về và kết nối, LLM một lượt mạnh với lỗi tài nguyên và service biến mất, còn agent Full-Routed bị neo vào B1 nên kém cả hai. Validator là thành phần hữu ích nhất và áp dụng được cho cả agent lẫn LLM một lượt: nó gỡ gần một nửa số phát biểu không có căn cứ của cả hai, dù không bảo đảm nguyên nhân đúng. Full-Routed-v3 khắc phục một phần điểm mù chung của B1 và Full-Routed: trên 3 ca test3 nó ngang B2, trên 4 ca test4 nó đúng cả 4 trong khi B2 đúng 1, gộp lại 6/7 so với 3/7, nhưng tốn khoảng 3 lần token, ưu thế chủ yếu đến từ phần tất định và lời giải thích của LLM thường chưa khớp thứ hạng. Với 13 ca, mỗi ca chạy một lần, rủi ro rò đáp án qua log và một hệ thống demo công khai, các kết quả chỉ mang tính chỉ báo.
