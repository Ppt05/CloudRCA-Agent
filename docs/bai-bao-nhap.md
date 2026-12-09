# CloudRCA-Agent: Phân tích nguyên nhân gốc sự cố microservice bằng tác tử LLM chỉ đọc, dẫn đường bởi đồ thị phụ thuộc và ràng buộc bằng chứng

*Bản nháp theo cấu trúc bài báo khoa học (IMRaD). Kết quả tập test được chạy đúng một lần trên cấu hình đã chốt (tag `experiment-a-freeze`) ngày 10/12/2026.*

---

## Tóm tắt

Phân tích nguyên nhân gốc (Root Cause Analysis, RCA) trong hệ thống microservice đòi hỏi kết hợp trace, log, metric và sự kiện Kubernetes, trong khi các mô hình ngôn ngữ lớn (LLM) dễ đưa ra kết luận nghe hợp lý nhưng không có căn cứ. Bài báo đề xuất **CloudRCA-Agent**, một hệ thống RCA trong đó (i) dữ liệu sự cố được đóng băng thành snapshot đã che nhãn, mỗi quan sát có một mã bằng chứng (evidence ID); (ii) một thuật toán xếp hạng tất định trên đồ thị gọi (B1) đề xuất các service nghi vấn; (iii) một **router LLM** dùng các manh mối đồ thị (error frontier, cạnh có lỗi tăng) để chọn từng bước điều tra cho các tác tử chỉ đọc; và (iv) một **validator tất định** gỡ mọi phát biểu không có bằng chứng hợp lệ, gỡ citation metric không vượt baseline, và gỡ chuỗi lan truyền không khớp một cạnh gọi thực sự quan sát được. Hệ thống được đánh giá trên OpenTelemetry Demo chạy trên GKE với 6 sự cố được gây có kiểm soát bằng feature flag (2 ca hiệu chỉnh, 4 ca kiểm tra), so với ba baseline: đếm span lỗi (B0), xếp hạng đồ thị tất định (B1) và gọi LLM một lượt (B2). Trên tập hiệu chỉnh, Full-Routed tự kết luận đúng nguyên nhân gốc ở cả 2 ca (AC@1 = 1,00, không phải dựa vào B1), trong khi B2 sai ở cả 2 ca (AC@1 = 0,00). Trên tập kiểm tra, chỉ 2/4 ca qua được bước kiểm snapshot; ở đó Full-Routed đúng 1/2 ca (AC@1 = 0,50, AC@3 = 1,00), ngang B0 và B2, thấp hơn B1 (AC@1 = 1,00). Với số ca rất nhỏ, kết quả chỉ mang tính chỉ báo.

**Từ khoá:** root cause analysis, microservices, LLM agents, observability, evidence grounding, Kubernetes.

---

## 1. Giới thiệu

Khi một microservice gặp sự cố, lỗi lan theo các lời gọi giữa service: service bị lỗi gốc thường không phải là service báo nhiều lỗi nhất. Người vận hành phải đối chiếu trace phân tán, log, metric tài nguyên và sự kiện Kubernetes trong một khoảng thời gian ngắn. Các phương pháp thống kê trên đồ thị gọi cho thứ hạng nghi vấn nhưng không giải thích cơ chế. Ngược lại, LLM có thể viết giải thích tự nhiên nhưng dễ "bịa" bằng chứng, nhầm tương quan thành nhân quả, và tốn token khi phải đọc toàn bộ telemetry.

Bài báo trả lời ba câu hỏi nghiên cứu:

- **RQ1.** Một thuật toán xếp hạng tất định trên đồ thị gọi (B1) có tốt hơn cách đếm span lỗi đơn giản (B0) không?
- **RQ2.** Một hệ tác tử LLM có router, dẫn đường bởi đồ thị và có kiểm chứng (Full-Routed), có tốt hơn việc gọi LLM một lượt trên bản tóm tắt telemetry (B2) không?
- **RQ3.** Báo cáo của tác tử có bám bằng chứng không: bao nhiêu phát biểu bị validator gỡ, loại nguồn nào được dẫn, và chuỗi lan truyền có khớp cạnh gọi thật không?

**Đóng góp:**

1. Một kiến trúc RCA trong đó LLM chỉ được đọc snapshot đóng băng qua 10 công cụ chỉ đọc, mọi kết luận phải dẫn evidence ID.
2. Cơ chế điều phối bằng router LLM, dùng error frontier và cạnh có lỗi tăng làm *manh mối* (không phải bằng chứng) để chọn bước điều tra, dừng sớm khi giả thuyết đã được xác nhận.
3. Validator tất định kiểm citation, cửa sổ thời gian, chiều của metric so với baseline và tính nhất quán của chuỗi lan truyền với đồ thị gọi quan sát được.
4. Một quy trình thực nghiệm tái lập được: gây lỗi bằng flagd, chụp snapshot có che nhãn, tách dev/test, chốt cấu hình trước khi chạy test.

## 2. Công trình liên quan

*(Cần bổ sung trích dẫn.)* Các hướng chính:

- **RCA dựa trên đồ thị và thống kê:** MicroRCA, MicroRank, TraceRCA, CIRCA… xếp hạng service trên đồ thị phụ thuộc bằng tương quan hoặc random walk.
- **Bộ đánh giá:** RCAEval cung cấp chỉ số AC@k và Avg@k được dùng trong bài này.
- **LLM cho vận hành (AIOps):** RCACopilot, các hệ tác tử dùng công cụ để truy vấn telemetry. Các hệ này thường thiếu cơ chế kiểm chứng bằng chứng một cách tất định.

Điểm khác của CloudRCA-Agent là kết hợp xếp hạng tất định với tác tử LLM, đồng thời đặt một validator không dùng LLM giữa tác tử và báo cáo cuối.

## 3. Phương pháp

### 3.1. Snapshot và bằng chứng

Mỗi sự cố có thời điểm bật lỗi *T*. Cửa sổ sự cố W = [T, T+10 phút) và baseline B = [T−20, T−10 phút). Bộ thu đọc Jaeger, OpenSearch, Prometheus và `kubectl get events` (chỉ đọc), chuẩn hoá dữ liệu, che các chuỗi trùng tên nhãn đáp án và che secret, email, IP nội bộ. Kết quả được đóng băng thành snapshot kèm mã băm SHA-256. Mỗi span, log, điểm metric và sự kiện có một evidence ID ổn định.

### 3.2. Xếp hạng tất định

- **B0** xếp service theo số span lỗi trong W.
- **B1** tính 5 thành phần cho mỗi service: tỉ lệ lỗi của chính service (E_own), độ trễ tự thân (L_self), tăng log lỗi (G_log), sự kiện Kubernetes (K_k8s) và mức dùng tài nguyên (M_res). Mỗi thành phần được chuẩn hoá theo giá trị lớn nhất và có trọng số bằng nhau 0,2. Điểm được nhân hệ số (1 − λ·P_prop) với λ = 0,5, để giảm điểm của service có vẻ chỉ chịu lỗi lan từ phía sau. Thành phần thiếu dữ liệu được ghi rõ lý do và không được chia lại trọng số.

### 3.3. Manh mối đồ thị

Với mỗi cạnh gọi, hệ thống tính số lời gọi và số lỗi ở W và B, cùng mức tăng lỗi. **Error frontier** là các service có lỗi tăng mà không service nào nó gọi tăng lỗi, tức là nơi lỗi có vẻ bắt đầu. Các manh mối này được đưa cho tác tử và ghi rõ là *gợi ý nơi điều tra*, không phải bằng chứng nhân quả.

### 3.4. Điều phối Full-Routed

1. **Coordinator** đọc Top-5 của B1 cùng các manh mối, rồi đặt tối đa 3 giả thuyết. Mỗi giả thuyết là một phát biểu kiểm chứng được về lỗi của chính một service.
2. **Router** chọn bước kế tiếp: `trace` hoặc `context` trên một giả thuyết, `replan` (tối đa 1 lần) hoặc `synthesize`. Router được quyết định tối đa 6 lần.
   - **Tác tử trace** dùng `find_traces`, `get_trace` và `get_neighbors`.
   - **Tác tử logs/context** dùng mẫu log, metric CPU/RAM và sự kiện k8s.
   - Mỗi tác tử chấm `supports`, `refutes` hoặc `inconclusive`. Tác tử chỉ được `refutes` khi dữ liệu nó có kiểm được đúng cơ chế; ví dụ trace không thể bác bỏ giả thuyết bão hoà CPU.
3. **Dừng sớm.** Khi một giả thuyết có ít nhất 2 bằng chứng, từ ít nhất 2 loại nguồn, có bằng chứng trong W và không bị bác bỏ, code dừng và chuyển sang tổng hợp mà không hỏi router thêm.
4. **Synthesizer** viết báo cáo JSON gồm root cause, propagation, alternatives, gaps và next steps, có một lượt sửa lỗi.

Ngân sách mỗi phiên: 12 lượt LLM, 30 lượt công cụ, 90.000 byte đầu vào, 5 phút.

### 3.5. Validator tất định

Validator gỡ:

- phát biểu có evidence ID không tồn tại hoặc nằm ngoài W;
- citation metric không cao hơn đỉnh của baseline;
- phát biểu lan truyền khi không có span lỗi trong W, hoặc khi không có cạnh gọi quan sát được giữa các service được dẫn.

Nếu sau khi kiểm không còn root cause, báo cáo được đánh *partial* và thứ hạng lấy từ Top-5 của B1. Trường hợp này được đếm riêng là *Fallback B1*.

## 4. Thiết kế thực nghiệm

**Môi trường.** OpenTelemetry Demo trên GKE Standard (cụm `depgraph-pilot`, 2 node), lỗi được gây bằng feature flag của flagd.

**Các ca.**

| Ca | Tập | Service gốc |
|---|---|---|
| paymentFailure | dev | payment |
| adHighCpu | dev | ad |
| cartFailure | test | cart |
| adFailure | test | ad |
| productCatalogFailure | test | product-catalog |
| paymentUnreachable | test | checkout |

**Quy trình.** Với mỗi ca: bật cờ, chờ 11 phút, tắt cờ, chụp snapshot ngay. Hai ca liên tiếp cách nhau ít nhất 30 phút để baseline của ca sau không bị lỗi của ca trước làm bẩn. Nhãn đáp án chỉ nằm phía đánh giá.

**Cấu hình so sánh.** B0, B1, B2 và Full-Routed. B2 và Full-Routed dùng cùng model (`openai/gpt-oss-120b` qua Groq, hồ sơ `single_groq`), cùng snapshot và cùng validator.

**Hiệu chỉnh.** Chỉ hiệu chỉnh trên 2 ca dev. Sau lần chạy dev đầu, prompt được chỉnh 2 vòng, rồi cấu hình được chốt bằng tag `experiment-a-freeze` trước khi chụp và chạy tập test. Tập test được chạy đúng một lần.

**Chỉ số.**

- AC@1, AC@3, Avg@5 (theo RCAEval).
- Tỉ lệ phát biểu bị validator gỡ.
- Loại nguồn của bằng chứng cho root cause.
- Tỉ lệ chuỗi lan truyền khớp cạnh gọi thật.
- AC@1 trên 1.000 token.
- Tỉ lệ Fallback B1, và AC@1 chỉ tính trên các ca tác tử tự kết luận (AC@1 self).
- Token và thời gian chạy.
- Điểm cơ chế chấm tay theo rubric 0–2.

## 5. Kết quả

### 5.1. Tập dev (cấu hình cuối, mỗi ca 1 lần)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Fallback B1 | AC@1 self (n) |
|---|---|---|---|---|---|---|---|
| B0 | 0,00 | 1,00 | 0,60 | 0 | 18 | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 18 | – | – |
| B2 | 0,00 | 0,50 | 0,40 | 6.343 | 31 | – | – |
| Full-Routed | 1,00 | 1,00 | 1,00 | 24.328 | 156 | 0% | 1,00 (2) |

Chi tiết từng ca:

- **paymentFailure.** Full-Routed kết luận *payment, lỗi xác thực token gián đoạn* (độ tin cậy thấp), sau 11 lượt LLM. B2 đoán *kafka* và xếp payment ở hạng 3.
- **adHighCpu.** Agent trace chấm *inconclusive* (trace không thể hiện CPU), agent logs/context chấm *supports* dựa trên metric CPU, và router dừng vì giả thuyết đã được xác nhận. Kết luận là *ad, bão hoà CPU làm tăng thời gian xử lý* (độ tin cậy trung bình). B2 lại đoán *kafka*, xếp ad ở hạng 5.

Lịch sử hiệu chỉnh trên dev, tính theo số ca Full-Routed tự kết luận đúng: lần đầu 1/2; sau vòng 1 là 0/2 (quy tắc bác bỏ quá mạnh và lỗi schema); sau vòng 2 là 2/2.

### 5.2. Tập test

Trong 4 ca test, 2 ca bị loại ở bước kiểm snapshot vì không quan sát được tín hiệu lỗi ở service gốc theo ngưỡng định trước (`adFailure`: 2 span lỗi < 3; `productCatalogFailure`: 0 span lỗi qua 2 lần thu). Kết quả dưới đây tính trên 2 ca còn lại.

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Fallback B1 | AC@1 self (n) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,50 | 1,00 | 0,90 | 0 | 14 | – | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 14 | – | – | – |
| B2 | 0,50 | 1,00 | 0,90 | 5.494 | 22 | 0,94 | – | – |
| Full-Routed | 0,50 | 1,00 | 0,90 | 21.930 | 175 | 1,00 | 0% | 0,50 (2) |

- **cartFailure** (đáp án: cart). Full-Routed kiểm cart bằng trace rồi log/metric, cả hai *supports*, router dừng vì giả thuyết đã xác nhận: kết luận *cart, lỗi kết nối Redis làm cart tự lỗi* (7 lượt LLM, 16.374 token). B2 cũng đúng: *cart, lỗi kết nối Redis*.
- **paymentUnreachable** (đáp án: checkout, vì checkout được cấu hình sai địa chỉ của payment). Full-Routed kiểm checkout (trace *supports*, log *inconclusive*) rồi frontend-proxy, hết ngân sách (11 lượt LLM, 27.485 token) và kết luận *payment, phân giải tên trả về danh sách địa chỉ rỗng*: cơ chế đúng (không tới được payment) nhưng quy cho service bị gọi thay vì service gọi, nên checkout xếp hạng 2. B2 sai theo cùng kiểu (*payment, timeout khi gọi Charge*). B1 xếp checkout hạng 1.

Điểm cơ chế chấm tay: chưa chấm (cần người chấm độc lập theo rubric ở runbook mục 3).

## 6. Thảo luận

- **RQ1.** Trên dev, B1 đúng hạng 1 ở cả 2 ca, còn B0 thì không, vì service báo nhiều lỗi nhất là service chịu lỗi lan (checkout, email) chứ không phải service gốc. Trên test, B1 đúng hạng 1 ở cả 2 ca, B0 đúng 1/2 (ở paymentUnreachable, frontend báo nhiều lỗi nhất).
- **RQ2.** B2 bị cuốn vào log ồn của kafka ở cả hai ca dev. Ngược lại, Full-Routed nhờ giả thuyết từ B1 và việc kiểm chứng từng service nên đi đúng hướng. Đổi lại, Full-Routed tốn khoảng 4 lần token và 5 lần thời gian so với B2. Trên test, B2 và Full-Routed cùng đúng cartFailure và cùng sai paymentUnreachable theo một kiểu: quy lỗi "không gọi được payment" cho payment thay vì cho checkout, service gọi bị cấu hình sai. Lợi thế của Full-Routed so với B2 trên dev vì vậy chưa được xác nhận trên test.
- **RQ3.** Validator gỡ trung bình 38% phát biểu trong bản nháp của Full-Routed (chủ yếu là chuỗi lan truyền không có cạnh gọi quan sát được) và 58% ở B2. Các báo cáo cuối có Citation = 1,00. Trên test, tỉ lệ gỡ là 50% ở cả B2 và Full-Routed; Citation sau kiểm là 1,00 với Full-Routed và 0,94 với B2.
- **Vai trò của B1.** Trên các ca hiện có, B1 đã đúng hạng 1. Giá trị thêm của tác tử vì vậy nằm ở *cơ chế* và *bằng chứng* chứ không phải thứ hạng. Chỉ số AC@1 self và điểm cơ chế được tách riêng để không tính công của B1 cho tác tử.

## 7. Giới hạn

- **Quy mô nhỏ.** Chỉ có 6 ca, mỗi ca chạy 1 lần, trên một hệ thống (OpenTelemetry Demo). Kết quả mang tính chỉ báo và không có kiểm định thống kê.
- **Hai ca test bị loại.** Lần thu ngày 09/12/2026, bộ kiểm snapshot loại 2/4 ca test theo tiêu chí định trước (`no_fault_signal_in_W`: service gốc phải có ≥ 3 span lỗi trong W và nhiều hơn B). `adFailure` chỉ có 2 span lỗi ở `ad` (cờ của demo chỉ làm khoảng 1/10 lượt GetAds lỗi); `productCatalogFailure` không sinh lỗi nào ở `product-catalog` trong cả 2 lần thu, kể cả sau khi khởi động lại service. Ngưỡng không được hạ sau khi xem dữ liệu test. Tập test vì vậy còn 2 ca (`paymentUnreachable`, `cartFailure`).
- **Hai ca dev không độc lập.** Cấu hình đã được chỉnh 2 vòng theo chính 2 ca này; chỉ tập test được dùng để kết luận.
- **Không có ablation.** Vì quota LLM có hạn, không có thực nghiệm cắt bớt thành phần (thứ tự cố định thay router, bỏ manh mối đồ thị, bỏ validator). Do đó chưa tách được đóng góp riêng của từng thành phần.
- **LLM không tất định.** Đường điều tra có thể khác giữa các lần chạy; mọi quyết định của router được ghi lại.
- **Lỗi tự lộ trong log.** Một số flag của demo ghi thông điệp lỗi khá rõ, có thể làm bài toán dễ hơn thực tế.
- **Citation hợp lệ chưa phải chứng minh nhân quả.** Validator chỉ đảm bảo chuỗi lan truyền *không mâu thuẫn* với đồ thị quan sát được.
- **Một lỗi định dạng dữ liệu ở bước thu.** Envoy (frontend-proxy) ghi tag `error` dạng chuỗi. Bộ thu chuyển đúng dạng này sang bool; việc này không thay đổi tác tử hay ngưỡng.

## 8. Kết luận

CloudRCA-Agent cho thấy có thể dùng LLM cho RCA mà vẫn giữ kỷ luật bằng chứng: tác tử chỉ đọc snapshot đóng băng, được dẫn đường bởi đồ thị gọi, và mọi phát biểu phải qua validator tất định. Trên tập dev, phương pháp tự kết luận đúng cả hai ca, trong khi LLM một lượt sai cả hai. Trên 2 ca test hợp lệ, Full-Routed đúng 1/2, ngang B2 và thấp hơn B1; lỗi chung của cả hai cấu hình LLM là quy nhầm sự cố "không gọi được" cho service bị gọi. Hướng tiếp theo:

- mở rộng số ca và số hệ thống;
- chạy lặp nhiều lần để đo độ dao động;
- thực nghiệm ablation khi có đủ quota.

---

### Phụ lục: tái lập

- Mã nguồn: nhánh `exp/experiment-live`, tag `experiment-a-freeze`.
- Lệnh chạy đánh giá: `python -B -m eval.run --split test` (hồ sơ `single_groq`).
- Quy trình chụp dữ liệu: `docs/experiment-runbook.md`.
- Kết quả: `datasets/results/summary.md`; lời gọi LLM đã ghi: `datasets/runs/<ca>/`.
