# CloudRCA-Agent: Phân tích nguyên nhân gốc sự cố microservice bằng tác tử LLM chỉ đọc, dẫn đường bởi đồ thị phụ thuộc và ràng buộc bằng chứng

*Bản nháp theo cấu trúc bài báo khoa học (IMRaD). Kết quả tập test được chạy đúng một lần trên cấu hình đã chốt (tag `experiment-a-freeze`) ngày 10/12/2026. Tập test bổ sung (test2) đang thu; các chỗ đánh dấu **[TEST2]** sẽ được điền sau.*

---

## Tóm tắt

Phân tích nguyên nhân gốc (Root Cause Analysis, RCA) trong hệ thống microservice đòi hỏi kết hợp trace, log, metric và sự kiện Kubernetes. Mô hình ngôn ngữ lớn (LLM) có thể viết giải thích tự nhiên nhưng dễ đưa ra kết luận nghe hợp lý mà không có căn cứ. Bài báo xây dựng **CloudRCA-Agent**, gồm:

- dữ liệu sự cố được đóng băng thành snapshot đã che nhãn, mỗi quan sát có một mã bằng chứng (evidence ID);
- một heuristic xếp hạng tất định trên đồ thị gọi (B1), tổng hợp các tín hiệu đã dùng trong các nghiên cứu trước;
- một hệ tác tử LLM chỉ đọc có router (Full-Routed), dùng B1 và các manh mối đồ thị để chọn bước điều tra;
- một validator tất định gỡ mọi phát biểu không có bằng chứng hợp lệ.

Hệ thống được đánh giá trên OpenTelemetry Demo chạy trên GKE, với sự cố được gây có kiểm soát và một quy trình chặt: tách dev/test, tiêu chí hợp lệ của snapshot chốt trước, cấu hình chốt trước khi chạy test.

Kết quả chính có ba ý:

1. **Định vị.** Tác tử LLM *không* xếp hạng tốt hơn heuristic đồ thị. Trên 2 ca test hợp lệ, B1 đúng hạng 1 ở cả 2 ca (AC@1 = 1,00). Full-Routed và LLM một lượt (B2) cùng đạt AC@1 = 0,50, và cùng nhầm theo một kiểu: quy sự cố "không gọi được service X" cho X thay vì cho service gọi bị cấu hình sai.
2. **Bằng chứng.** Validator gỡ 38–50% phát biểu trong bản nháp của tác tử. Báo cáo cuối của Full-Routed có Citation = 1,00 trên cả dev và test (B2: 0,94 trên test).
3. **Chi phí.** Full-Routed tốn khoảng 22.000 token và 3 phút mỗi ca, so với 0 token và 14 giây của B1.

Thông điệp rút ra: trên các ca này, heuristic đồ thị nên đảm nhận việc *định vị*; LLM có giá trị ở việc *giải thích* cơ chế kèm bằng chứng kiểm chứng được, chứ không nên được ghi đè thứ hạng của heuristic khi thiếu bằng chứng mạnh. Số ca nhỏ nên mọi kết quả chỉ mang tính chỉ báo.

**Từ khoá:** root cause analysis, microservices, LLM agents, observability, evidence grounding, Kubernetes.

---

## 1. Giới thiệu

Khi một microservice gặp sự cố, lỗi lan theo các lời gọi giữa service. Service bị lỗi gốc thường không phải là service báo nhiều lỗi nhất. Người vận hành phải đối chiếu trace phân tán, log, metric tài nguyên và sự kiện Kubernetes trong thời gian ngắn.

Hai hướng tiếp cận hiện có có điểm yếu ngược nhau:

- **Phương pháp thống kê trên đồ thị gọi** cho thứ hạng nghi vấn, rẻ và tất định, nhưng chỉ trả một danh sách tên service, không giải thích cơ chế.
- **LLM** viết được giải thích tự nhiên, nhưng dễ "bịa" bằng chứng, nhầm tương quan thành nhân quả, và tốn token khi đọc toàn bộ telemetry.

Bài báo kiểm tra liệu kết hợp hai hướng (heuristic đồ thị dẫn đường cho tác tử LLM, có validator kiểm bằng chứng) có cho kết quả tốt hơn từng hướng riêng lẻ không. Ba câu hỏi nghiên cứu được đặt từ trước thực nghiệm:

- **RQ1.** Heuristic xếp hạng tất định trên đồ thị gọi (B1) có định vị service gốc tốt hơn cách đếm span lỗi đơn giản (B0) không?
- **RQ2.** Một hệ tác tử LLM có router, dẫn đường bởi đồ thị và có kiểm chứng (Full-Routed), có tốt hơn việc gọi LLM một lượt trên bản tóm tắt telemetry (B2) không?
- **RQ3.** Báo cáo của tác tử có bám bằng chứng không: bao nhiêu phát biểu bị validator gỡ, loại nguồn nào được dẫn, và chuỗi lan truyền có khớp cạnh gọi thật không?

Ba câu hỏi được giữ nguyên như khi lập kế hoạch. Vì Full-Routed dùng B1 làm điểm xuất phát, bài cũng báo cáo so sánh Full-Routed với B1.

Câu trả lời tóm tắt: RQ1 *có*; RQ2 *không* trên dữ liệu hiện có (Full-Routed ngang B2 trên test và không tốt hơn B1; số ca quá ít để nói là kém hơn); RQ3 *có*, với điều kiện có validator. Kết quả âm tính ở RQ2 được giữ nguyên và phân tích ở mục 6, vì nó cho biết nên phân vai giữa heuristic và LLM thế nào.

**Đóng góp:**

1. Một hệ thống RCA chạy trên Kubernetes thật (GKE), với quy trình gây lỗi, thu và đóng băng dữ liệu tái lập được.
2. Một kiến trúc trong đó LLM chỉ đọc snapshot đóng băng qua 10 công cụ chỉ đọc, được dẫn đường bởi heuristic đồ thị, và mọi kết luận phải dẫn evidence ID.
3. Một validator tất định (không dùng LLM) kiểm citation, cửa sổ thời gian, chiều của metric so với baseline, và tính nhất quán của chuỗi lan truyền với đồ thị gọi quan sát được.
4. Một phân tích sau thực nghiệm (post-hoc) về một ca LLM làm tệ hơn heuristic: khi được phép ghi đè thứ hạng mà không có bằng chứng mạnh hơn.

## 2. Công trình liên quan

*(Cần kiểm lại năm và hội nghị của từng bài trước khi trích dẫn.)*

- **RCA dựa trên trace và đồ thị gọi.** MicroRank xếp hạng service bằng random walk có trọng số trên đồ thị gọi. TraceRCA và MicroHECL phân tích lỗi và độ trễ lan theo quan hệ gọi để phân biệt service gây lỗi với service chịu lỗi. CIRCA, RCD, BARO dùng suy luận nhân quả hoặc thống kê trên metric.
- **RCA đa nguồn.** Eadro, Nezha kết hợp trace, log và metric.
- **Xử lý log.** Drain gom mẫu log theo cấu trúc, được dùng rộng rãi.
- **Bộ đánh giá.** RCAEval cung cấp chỉ số AC@k và Avg@k, được dùng trong bài này.
- **LLM cho vận hành (AIOps).** RCACopilot và các hệ tác tử dùng công cụ để truy vấn telemetry. Các hệ này thường thiếu cơ chế kiểm chứng bằng chứng một cách tất định.

**Vị trí của bài này.** B1 *không* phải phương pháp mới: nó tổng hợp các tín hiệu đã có ở trên (tỉ lệ lỗi tự sinh, độ trễ tự thân, mẫu log mới, sự kiện k8s, tài nguyên, hệ số trừ lỗi lan) thành một công thức tất định có giải thích. Đóng góp của bài nằm ở cách dùng heuristic này để dẫn đường và kiểm soát tác tử LLM, cùng validator và quy trình đánh giá. Bài không so sánh định lượng với các phương pháp trên; so sánh định tính nằm ở mục 6.4.

## 3. Phương pháp

### 3.1. Snapshot và bằng chứng

Mỗi sự cố có thời điểm bật lỗi *T*. Cửa sổ sự cố W = [T, T+10 phút) và baseline B = [T−20, T−10 phút). Bộ thu đọc Jaeger, OpenSearch, Prometheus và `kubectl get events` (chỉ đọc), chuẩn hoá dữ liệu, che các chuỗi trùng tên nhãn đáp án, che secret, email và IP nội bộ. Kết quả được đóng băng thành snapshot kèm mã băm SHA-256. Mỗi span, log, điểm metric và sự kiện có một evidence ID ổn định.

### 3.2. Xếp hạng tất định

- **B0** xếp service theo số span lỗi trong W.
- **B1** tính 5 thành phần cho mỗi service:
  - E_own: tỉ lệ span lỗi không có con trực tiếp nào lỗi, tức lỗi phát sinh tại chính service;
  - L_self: mức tăng p95 độ trễ tự thân so với B;
  - G_log: số mẫu log lỗi mới xuất hiện trong W (gom bằng Drain3);
  - K_k8s: số sự kiện Kubernetes bất thường;
  - M_res: mức tăng CPU/RAM tính theo độ lệch chuẩn của B.

  Mỗi thành phần được chuẩn hoá theo giá trị lớn nhất, trọng số bằng nhau 0,2. Điểm được nhân hệ số (1 − λ·P_prop) với λ = 0,5, trong đó P_prop là tỉ lệ lỗi lan từ service con, để giảm điểm của service có vẻ chỉ chịu lỗi lan. Thành phần thiếu dữ liệu được ghi null kèm lý do, không bị coi là 0 và không chia lại trọng số. Trọng số được chốt từ kế hoạch ban đầu, không hiệu chỉnh.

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

Lưu ý thiết kế: synthesizer *được phép* kết luận service gốc khác với hạng 1 của B1. Mục 6.2 cho thấy đây chính là nguồn gốc của lỗi trên test.

### 3.5. Validator tất định

Validator gỡ:

- phát biểu có evidence ID không tồn tại hoặc nằm ngoài W;
- citation metric không cao hơn đỉnh của baseline;
- phát biểu lan truyền khi không có span lỗi trong W, hoặc khi không có cạnh gọi quan sát được giữa các service được dẫn.

Nếu sau khi kiểm không còn root cause, báo cáo được đánh *partial* và thứ hạng lấy từ Top-5 của B1. Trường hợp này được đếm riêng là *Fallback B1*.

## 4. Thiết kế thực nghiệm

**Môi trường.** OpenTelemetry Demo trên GKE Standard (cụm `depgraph-pilot`, 2 node), lỗi được gây bằng feature flag của flagd.

**Các ca.**

| Ca | Tập | Service gốc | Kiểm hợp lệ (chốt trước khi thu) | Trạng thái |
|---|---|---|---|---|
| paymentFailure | dev | payment | ≥ 3 span lỗi ở gốc, nhiều hơn B | hợp lệ |
| adHighCpu | dev | ad | CPU gốc ≥ 1,5 × B | hợp lệ |
| cartFailure | test | cart | span lỗi | hợp lệ |
| paymentUnreachable | test | checkout | span lỗi | hợp lệ |
| adFailure | test | ad | span lỗi | bị loại (2 span lỗi < 3) |
| productCatalogFailure | test | product-catalog | span lỗi | bị loại (0 span lỗi, 2 lần thu) |
| emailMemoryLeak | test2 | email | RAM gốc ≥ 1,5 × B | **[TEST2]** |
| productCatalogLockContention | test2 | product-catalog | p95 span gốc ≥ 2 × B (≥ 20 span) | **[TEST2]** |
| recommendationCacheFailure | test2 | recommendation | span lỗi, hoặc RAM ≥ 1,5 × B | bị loại ở bước thử nhanh |

**Quy trình.** Với mỗi ca: bật cờ, chờ 11 phút, tắt cờ, chụp snapshot ngay. Hai ca liên tiếp cách nhau ít nhất 30 phút để baseline của ca sau không bị lỗi của ca trước làm bẩn. Ca nào không qua kiểm hợp lệ thì bị loại; ngưỡng không được nới sau khi xem dữ liệu. Nhãn đáp án chỉ nằm phía đánh giá.

**Tập test bổ sung (test2).** Được thêm *sau* lần chạy test đầu, vì 2/4 ca test bị loại khiến tập test quá nhỏ. Cấu hình phương pháp giữ nguyên (cùng tag `experiment-a-freeze`). Ba ca và tiêu chí hợp lệ của chúng được commit trước khi thu. Mỗi cờ được thử nhanh 4 phút trước; cờ không cho tín hiệu thì loại, không đổi tiêu chí.

**Cấu hình so sánh.** B0, B1, B2 và Full-Routed. B2 và Full-Routed dùng cùng model (`openai/gpt-oss-120b` qua Groq, hồ sơ `single_groq`), cùng snapshot và cùng validator.

**Hiệu chỉnh.** Chỉ hiệu chỉnh trên 2 ca dev. Sau lần chạy dev đầu, prompt được chỉnh 2 vòng, rồi cấu hình được chốt bằng tag `experiment-a-freeze` trước khi chụp và chạy tập test. Mỗi tập test được chạy đúng một lần.

**Chỉ số.**

- Định vị: AC@1, AC@3, Avg@5 (theo RCAEval); AC@1 self, tức chỉ tính các ca tác tử tự kết luận, không dựa vào Fallback B1.
- Bằng chứng: tỉ lệ phát biểu bị validator gỡ; Citation của báo cáo cuối; tỉ lệ chuỗi lan truyền khớp cạnh gọi thật.
- Chi phí: token, thời gian, AC@1 trên 1.000 token.
- Giải thích: điểm cơ chế chấm tay theo rubric 0–2.

## 5. Kết quả

### 5.1. Tập dev (cấu hình cuối, mỗi ca 1 lần)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Fallback B1 | AC@1 self (n) |
|---|---|---|---|---|---|---|---|
| B0 | 0,00 | 1,00 | 0,60 | 0 | 18 | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 18 | – | – |
| B2 | 0,00 | 0,50 | 0,40 | 6.343 | 31 | – | – |
| Full-Routed | 1,00 | 1,00 | 1,00 | 24.328 | 156 | 0% | 1,00 (2) |

- **paymentFailure.** Full-Routed kết luận *payment, lỗi xác thực token gián đoạn* (độ tin cậy thấp), sau 11 lượt LLM. B2 đoán *kafka* và xếp payment ở hạng 3.
- **adHighCpu.** Tác tử trace chấm *inconclusive* (trace không thể hiện CPU), tác tử logs/context chấm *supports* dựa trên metric CPU, và router dừng vì giả thuyết đã được xác nhận. Kết luận là *ad, bão hoà CPU làm tăng thời gian xử lý* (độ tin cậy trung bình). B2 lại đoán *kafka*, xếp ad ở hạng 5.

Lịch sử hiệu chỉnh trên dev, tính theo số ca Full-Routed tự kết luận đúng: lần đầu 1/2; sau vòng 1 là 0/2 (quy tắc bác bỏ quá mạnh và lỗi schema); sau vòng 2 là 2/2. Vì đã hiệu chỉnh trên chính 2 ca này, kết quả dev không dùng để kết luận.

### 5.2. Tập test (2 ca hợp lệ, chạy 1 lần)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Fallback B1 | AC@1 self (n) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,50 | 1,00 | 0,90 | 0 | 14 | – | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 14 | – | – | – |
| B2 | 0,50 | 1,00 | 0,90 | 5.494 | 22 | 0,94 | – | – |
| Full-Routed | 0,50 | 1,00 | 0,90 | 21.930 | 175 | 1,00 | 0% | 0,50 (2) |

- **cartFailure** (đáp án: cart). Full-Routed kiểm cart bằng trace rồi log/metric, cả hai *supports*, router dừng vì giả thuyết đã xác nhận: kết luận *cart, lỗi kết nối Redis làm cart tự lỗi* (7 lượt LLM, 16.374 token). B2 cũng đúng: *cart, lỗi kết nối Redis*. B0, B1 cùng xếp cart hạng 1.
- **paymentUnreachable** (đáp án: checkout, vì checkout được cấu hình sai địa chỉ của payment). B1 xếp checkout hạng 1. Full-Routed kiểm checkout (trace *supports*, log *inconclusive*) rồi frontend-proxy, hết ngân sách (11 lượt LLM, 27.485 token), và kết luận *payment, phân giải tên trả về danh sách địa chỉ rỗng*; checkout bị đẩy xuống hạng 2. B2 sai theo cùng kiểu (*payment, timeout khi gọi Charge*). B0 xếp frontend hạng 1.

### 5.3. Tập test bổ sung

**[TEST2]** Bảng và chi tiết từng ca.

### 5.4. Điểm cơ chế chấm tay

**[Chưa chấm]** Cần người chấm độc lập theo rubric ở runbook mục 3, cho B2 và Full-Routed trên các ca test.

## 6. Thảo luận

### 6.1. Trả lời các câu hỏi nghiên cứu

- **RQ1: có.** B1 đúng hạng 1 ở cả 4 ca hợp lệ (2 dev, 2 test); B0 đúng 1/4. Lý do: service báo nhiều lỗi nhất thường là service chịu lỗi lan (checkout, email ở dev; frontend ở paymentUnreachable). Thành phần E_own và hệ số P_prop của B1 tách được service *tạo* lỗi khỏi service *nhận* lỗi lan.
- **RQ2: không, trên dữ liệu hiện có.**
  - So với B1: Full-Routed hoà trên dev và thấp hơn trên test (0,50 so với 1,00). Không có ca nào Full-Routed đúng mà B1 sai. Với n = 2, không đủ để kết luận Full-Routed kém hơn, chỉ có thể nói nó không tốt hơn.
  - So với B2: Full-Routed tốt hơn trên dev (B2 bị cuốn vào log ồn của kafka ở cả 2 ca), nhưng ngang trên test. Vì dev đã dùng để hiệu chỉnh, lợi thế trên dev không được tính là bằng chứng.
  - Đổi lại, Full-Routed tốn khoảng 4 lần token và 5–8 lần thời gian so với B2.
- **RQ3: có, nhờ validator.** Validator gỡ 38% phát biểu trong bản nháp của Full-Routed trên dev và 50% trên test, chủ yếu là chuỗi lan truyền không có cạnh gọi quan sát được. B2 bị gỡ 58% (dev) và 50% (test). Báo cáo cuối của Full-Routed có Citation = 1,00 ở cả hai tập; B2 đạt 0,94 trên test. Không có ca nào phải rơi về B1.

### 6.2. Phân tích lỗi: nhầm bên gọi và bên bị gọi (post-hoc)

*Phân tích này được làm sau khi xem kết quả test, nên là giải thích một ca, không phải giả thuyết đã kiểm định.*

Ở paymentUnreachable, checkout được cấu hình sai địa chỉ payment nên mọi lời gọi tới payment thất bại *ngay tại checkout*. Trong dữ liệu:

- span lỗi nằm ở checkout, không có span con nào của payment, vì request không bao giờ tới payment;
- thông điệp lỗi nói "không kết nối được payment".

B1 dựa vào cấu trúc: lỗi tự sinh ở checkout, không có con lỗi, nên checkout đứng đầu. Cả hai cấu hình LLM lại dựa vào *ngữ nghĩa thông điệp* và quy lỗi cho payment. Full-Routed thậm chí đã có giả thuyết checkout được tác tử trace *supports*, nhưng synthesizer vẫn kết luận payment.

Hai nhận xét:

1. Đây là một lỗi suy luận có hệ thống của LLM: thông điệp "không gọi được X" được hiểu là "X hỏng". Với lỗi cấu hình phía bên gọi, cách hiểu này sai.
2. Lỗi xuất hiện vì thiết kế cho phép synthesizer ghi đè thứ hạng của B1 mà không cần bằng chứng mạnh hơn. Một thiết kế hợp lý hơn là: giữ service gốc theo B1, trừ khi tác tử có bằng chứng trực tiếp bác bỏ nó; LLM chỉ viết cơ chế, chuỗi lan truyền và bước tiếp theo. Thiết kế này **chưa** được thử, vì thử nó trên chính các ca test là hiệu chỉnh theo test (xem mục 8).

### 6.3. Phân vai giữa heuristic và LLM

Trên các ca đã chạy, thứ hạng tốt nhất đến từ heuristic, còn LLM đóng góp ở phần heuristic không làm được:

- B1 chỉ trả danh sách tên service. Full-Routed trả cơ chế (ví dụ "lỗi kết nối Redis làm cart tự lỗi", "bão hoà CPU làm tăng thời gian xử lý"), chuỗi lan truyền đã kiểm với đồ thị, giả thuyết thay thế, khoảng trống dữ liệu và bước kiểm tiếp theo, mỗi phát biểu có evidence ID.
- Validator là thành phần bắt buộc: thiếu nó, khoảng một nửa phát biểu của LLM không có căn cứ hợp lệ.

Giá trị thực tế của hệ thống vì vậy là *một báo cáo giải thích có bằng chứng kiểm chứng được, xây trên thứ hạng của heuristic*, không phải độ chính xác xếp hạng cao hơn. Điểm cơ chế chấm tay (mục 5.4) là thước đo trực tiếp cho giá trị này.

### 6.4. So sánh định tính với các hướng liên quan

- So với MicroRank, TraceRCA, MicroHECL: B1 dùng cùng loại tín hiệu cấu trúc nhưng có giải thích từng thành phần, gắn evidence ID, và ghi null rõ ràng khi thiếu dữ liệu.
- So với RCACopilot và các tác tử LLM khác: CloudRCA-Agent giới hạn LLM ở công cụ chỉ đọc trên snapshot đóng băng, và đặt một validator tất định giữa tác tử và báo cáo cuối.

## 7. Giới hạn

- **Quy mô rất nhỏ.** Chỉ 4 ca hợp lệ (2 dev, 2 test) cộng tối đa 2 ca test2, mỗi ca chạy 1 lần, trên một hệ thống. Với n = 2, AC@1 chỉ có thể là 0; 0,5 hoặc 1. Kết quả mang tính chỉ báo, không có kiểm định thống kê.
- **Ca bị loại.** Theo tiêu chí định trước, `adFailure` (2 span lỗi ở ad < 3, vì cờ của demo chỉ làm khoảng 1/10 lượt gọi lỗi) và `productCatalogFailure` (0 span lỗi trong cả 2 lần thu, kể cả sau khi khởi động lại service) bị loại; `recommendationCacheFailure` bị loại ở bước thử nhanh (không có lỗi, RAM chỉ tăng 1,1×). Ngưỡng không được nới sau khi xem dữ liệu.
- **Tập test2 được thêm sau lần chạy test đầu.** Cấu hình phương pháp không đổi, tiêu chí chốt trước khi thu, nhưng quyết định thêm ca được đưa ra sau khi biết tập test quá nhỏ.
- **Hai ca dev không độc lập.** Cấu hình đã được chỉnh 2 vòng theo chính 2 ca này.
- **Lỗi chỉ đến từ feature flag của demo.** Chưa có lỗi hạ tầng thật như pod bị kill, node chết, trễ mạng, giới hạn CPU, OOMKill. Bộ thu ghi nhận 0 sự kiện Kubernetes trong các ca đã thu, nên thành phần K_k8s chưa được kiểm chứng trên dữ liệu thật.
- **Không có ablation.** Vì quota LLM có hạn, chưa tách được đóng góp riêng của router, manh mối đồ thị và validator.
- **Một model, một lần chạy.** LLM không tất định; độ dao động giữa các lần chạy chưa được đo.
- **Lỗi tự lộ trong log.** Một số flag của demo ghi thông điệp lỗi khá rõ, có thể làm bài toán dễ hơn thực tế.
- **Citation hợp lệ chưa phải chứng minh nhân quả.** Validator chỉ đảm bảo phát biểu có bằng chứng và chuỗi lan truyền *không mâu thuẫn* với đồ thị quan sát được.
- **Một lỗi định dạng dữ liệu ở bước thu.** Envoy (frontend-proxy) ghi tag `error` dạng chuỗi. Bộ thu chuyển đúng dạng này sang bool; việc này không thay đổi tác tử hay ngưỡng.

## 8. Kết luận và hướng phát triển

CloudRCA-Agent cho thấy có thể dùng LLM cho RCA mà vẫn giữ kỷ luật bằng chứng: tác tử chỉ đọc snapshot đóng băng, được dẫn đường bởi đồ thị gọi, và mọi phát biểu phải qua validator tất định. Tuy nhiên, giả thuyết rằng tác tử LLM *định vị* tốt hơn heuristic đồ thị không được dữ liệu ủng hộ: trên 2 ca test hợp lệ, B1 đúng cả 2, còn Full-Routed và B2 đúng 1. Lỗi chung của cả hai cấu hình LLM là quy sự cố "không gọi được" cho service bị gọi thay vì service gọi bị cấu hình sai.

Kết luận thực tế: heuristic đồ thị nên đảm nhận định vị; LLM nên đảm nhận giải thích, và cần một validator tất định để giải thích đó đáng tin.

Hướng tiếp theo:

- **Phân vai rõ (Full-Routed v2):** giữ service gốc theo B1 trừ khi có bằng chứng trực tiếp bác bỏ. Phải hiệu chỉnh trên dev, chốt tag mới, và đánh giá trên các ca chưa từng dùng.
- **Mở rộng tập ca** bằng lỗi hạ tầng tự gây (scale về 0, giới hạn CPU, trễ mạng, xoá Service, OOMKill), mục tiêu ≥ 8 ca test.
- **Chạy lặp** nhiều lần để đo độ dao động; ablation khi có đủ quota.
- **Chấm tay điểm cơ chế** bởi người chấm độc lập.

---

### Phụ lục: tái lập

- Mã nguồn: nhánh `exp/experiment-live`, tag `experiment-a-freeze`.
- Lệnh chạy đánh giá: `python -B -m eval.run --split test` và `--split test2` (hồ sơ `single_groq`).
- Quy trình chụp dữ liệu: `docs/experiment-runbook.md`.
- Kết quả: `datasets/results/summary.md`; lời gọi LLM đã ghi: `datasets/runs/<ca>/`.
