# CloudRCA-Agent: Phân tích nguyên nhân gốc sự cố microservice bằng tác tử LLM chỉ đọc, dẫn đường bởi đồ thị phụ thuộc và ràng buộc bằng chứng

*Bản nháp theo cấu trúc bài báo khoa học (IMRaD). Tập test và tập test bổ sung (test2) đều được chạy đúng một lần trên cấu hình đã chốt (tag `experiment-a-freeze`; luật v2 chốt ở tag `experiment-b-freeze` trước khi thu test2), ngày 10/12/2026. Điểm chấm tay mù đang được thực hiện và sẽ bổ sung.*

---

## Tóm tắt

Phân tích nguyên nhân gốc (Root Cause Analysis, RCA) trong hệ thống microservice đòi hỏi kết hợp trace, log, metric và sự kiện Kubernetes. Mô hình ngôn ngữ lớn (LLM) có thể viết giải thích tự nhiên nhưng dễ đưa ra kết luận nghe hợp lý mà không có căn cứ. Bài báo xây dựng **CloudRCA-Agent**, gồm:

- dữ liệu sự cố được đóng băng thành snapshot đã che nhãn, mỗi quan sát có một mã bằng chứng (evidence ID);
- một heuristic xếp hạng tất định trên đồ thị gọi (B1), tổng hợp các tín hiệu đã dùng trong các nghiên cứu trước;
- một hệ tác tử LLM chỉ đọc có router (Full-Routed), dùng B1 và các manh mối đồ thị để chọn bước điều tra;
- một validator tất định gỡ mọi phát biểu không có bằng chứng hợp lệ.

Hệ thống được đánh giá trên OpenTelemetry Demo chạy trên GKE, với sự cố được gây có kiểm soát và một quy trình chặt: tách dev/test, tiêu chí hợp lệ của snapshot chốt trước, cấu hình chốt trước khi chạy test.

Kết quả chính có bốn ý, trên 6 ca test hợp lệ (2 ca test lỗi trả về/kết nối, 4 ca test2 lỗi độ trễ, bộ nhớ, service biến mất, CPU):

1. **Không phương pháp nào thắng ở mọi loại lỗi.** B1 đúng hạng 1 ở cả 2 ca test (lỗi trả về/kết nối) nhưng chỉ 1/4 ca test2 (lỗi tài nguyên và service biến mất). LLM một lượt (B2) ngược lại: 1/2 trên test, 3/4 trên test2. Gộp 6 ca: AC@1 của B2 0,67; B1 0,50; Full-Routed 0,33; B0 0,17.
2. **Tác tử bị neo vào B1.** Full-Routed xuất phát từ Top-5 của B1 và trên cả 4 ca test2 kết luận đúng service hạng 1 của B1, kể cả khi B1 sai. Luật Full-Routed-v2 (giữ hạng 1 của B1 trừ khi có bằng chứng bác bỏ), thiết kế sau ca paymentUnreachable, không đổi kết quả nào trên test2 (AC@1 0,25, như v1 và B1).
3. **Bằng chứng.** Validator gỡ trung bình 46% phát biểu trong bản nháp của tác tử (8/8 báo cáo có phát biểu bị gỡ, gần như toàn bộ chuỗi lan truyền). Báo cáo cuối của Full-Routed có Citation = 1,00 trên mọi tập. Tuy vậy, chỉ số tự động "đúng loại lỗi" thấp với mọi cấu hình LLM (0,33 trên 6 ca): báo cáo thường gọi lỗi tài nguyên là "lỗi trả về".
4. **Chi phí.** Full-Routed tốn khoảng 19.500 token và 2,5 phút mỗi ca, gấp khoảng 3 lần B2.

Thông điệp rút ra: heuristic đồ thị mạnh khi lỗi lộ ra thành span lỗi tự sinh, nhưng mù với service "im lặng" (crash, bị scale về 0) và lỗi tài nguyên; một kiến trúc tác tử chỉ xếp lại danh sách của heuristic sẽ thừa hưởng điểm mù đó. Số ca nhỏ nên mọi kết quả chỉ mang tính chỉ báo.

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

Câu trả lời tóm tắt: RQ1 *có, nhưng chỉ với lỗi lộ thành span lỗi* (gộp 6 ca test, B1 0,50 so với B0 0,17; trên test2 B1 chỉ đúng 1/4); RQ2 *không* (gộp 6 ca, Full-Routed 0,33 so với B2 0,67); RQ3 *có, với điều kiện có validator* (Citation 1,00, nhưng đúng loại lỗi thấp). Kết quả âm tính ở RQ2 được giữ nguyên và phân tích ở mục 6, vì nó chỉ ra điểm yếu kiến trúc: tác tử bị neo vào heuristic.

**Đóng góp:**

1. Một hệ thống RCA chạy trên Kubernetes thật (GKE), với quy trình gây lỗi, thu và đóng băng dữ liệu tái lập được.
2. Một kiến trúc trong đó LLM chỉ đọc snapshot đóng băng qua 10 công cụ chỉ đọc, được dẫn đường bởi heuristic đồ thị, và mọi kết luận phải dẫn evidence ID.
3. Một validator tất định (không dùng LLM) kiểm citation, cửa sổ thời gian, chiều của metric so với baseline, và tính nhất quán của chuỗi lan truyền với đồ thị gọi quan sát được.
4. Một đánh giá có kiểm soát trên 2 nhóm lỗi khác nhau (lỗi do feature flag và lỗi hạ tầng tự gây bằng kubectl), cho thấy ưu thế của heuristic đồ thị và của LLM đảo chiều theo loại lỗi, và tác tử dẫn đường bởi heuristic thừa hưởng điểm mù của heuristic.
5. Một ablation không tốn token về validator, tính từ bản nháp đã lưu.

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

**Môi trường.** OpenTelemetry Demo trên GKE Standard (cụm `depgraph-pilot`, 2 node). Lỗi được gây bằng feature flag của flagd, hoặc (3 ca hạ tầng của test2) bằng kubectl: scale deployment về 0, đặt giới hạn RAM/CPU rất thấp; script lưu cấu hình gốc và khôi phục đúng sau mỗi ca.

**Các ca.**

| Ca | Tập | Service gốc | Kiểm hợp lệ (chốt trước khi thu) | Trạng thái |
|---|---|---|---|---|
| paymentFailure | dev | payment | ≥ 3 span lỗi ở gốc, nhiều hơn B | hợp lệ |
| adHighCpu | dev | ad | CPU gốc ≥ 1,5 × B | hợp lệ |
| cartFailure | test | cart | span lỗi | hợp lệ |
| paymentUnreachable | test | checkout | span lỗi | hợp lệ |
| adFailure | test | ad | span lỗi | bị loại (2 span lỗi < 3) |
| productCatalogFailure | test | product-catalog | span lỗi | bị loại (0 span lỗi, 2 lần thu) |
| emailMemoryLeak | test2 | email | RAM gốc ≥ 1,5 × B | hợp lệ (RAM 1,63×; email crash, sự kiện BackOff) |
| productCatalogLockContention | test2 | product-catalog | p95 span gốc ≥ 2 × B (≥ 20 span) | hợp lệ (p95 15 ms → 28 s) |
| recommendationCacheFailure | test2 | recommendation | span lỗi, hoặc RAM ≥ 1,5 × B | bị loại ở bước thử nhanh |
| adScaleZero | test2 | ad | span gốc trong W ≤ 10% B (B ≥ 20 span) | hợp lệ (82 → 1 span) |
| cartCpuThrottle | test2 | cart | p95 span gốc ≥ 2 × B (≥ 20 span) | hợp lệ (p95 11 ms → 10,9 s) |
| recommendationOOM | test2 | recommendation | ≥ 1 sự kiện Warning ở gốc trong W, hoặc như adScaleZero | bị loại (không xảy ra OOMKill) |

**Quy trình.** Với mỗi ca: bật cờ, chờ 11 phút, tắt cờ, chụp snapshot ngay. Hai ca liên tiếp cách nhau ít nhất 30 phút để baseline của ca sau không bị lỗi của ca trước làm bẩn. Ca nào không qua kiểm hợp lệ thì bị loại; ngưỡng không được nới sau khi xem dữ liệu. Nhãn đáp án chỉ nằm phía đánh giá.

**Tập test bổ sung (test2).** Được thêm *sau* lần chạy test đầu, vì 2/4 ca test bị loại khiến tập test quá nhỏ. Cấu hình phương pháp giữ nguyên (cùng tag `experiment-a-freeze`). Sáu ca (3 ca cờ, 3 ca hạ tầng), tiêu chí hợp lệ, nhãn loại lỗi và bảng từ khoá của chỉ số "đúng loại lỗi" đều được commit trước khi thu (commit 3ba5ff5 và 707f277). Các ca được thu một lần, cách nhau 30 phút; ca không qua tiêu chí thì loại, không đổi ngưỡng. Phép đo thử nhanh cho ca hạ tầng bị bỏ vì baseline của nó rơi vào lúc cụm vừa khởi động; khi đó tiêu chí đã commit là thứ duy nhất quyết định hợp lệ. Lần chạy đánh giá đầu tiên trên test2 quên đặt biến trỏ tới file khoá nên B2/Full-Routed không gọi LLM nào (0 token); không có đầu ra mô hình nào được xem, và lần chạy lại đúng cấu hình là lần chạy LLM duy nhất trên test2.

**Cấu hình so sánh.** B0, B1, B2, Full-Routed và Full-Routed-v2. B2 và Full-Routed dùng cùng model (`openai/gpt-oss-120b` qua Groq, hồ sơ `single_groq`), cùng snapshot và cùng validator. Full-Routed-v2 không gọi thêm LLM: nó áp một luật tất định lên báo cáo đã lưu của Full-Routed (giữ hạng 1 của B1 trừ khi hạng 1 đó không có kết quả *supports* và service của tác tử là giả thuyết đã xác nhận, hoặc hạng 1 bị *refutes*). Luật này được thiết kế sau khi xem ca paymentUnreachable, nên trên 4 ca dev/test cũ nó chỉ là dữ liệu phát triển; chỉ test2 là kết quả test của v2.

**Hiệu chỉnh.** Chỉ hiệu chỉnh trên 2 ca dev. Sau lần chạy dev đầu, prompt được chỉnh 2 vòng, rồi cấu hình được chốt bằng tag `experiment-a-freeze` trước khi chụp và chạy tập test. Mỗi tập test được chạy đúng một lần.

**Chỉ số.**

- Định vị: AC@1, AC@3, Avg@5 (theo RCAEval); AC@1 self, tức chỉ tính các ca tác tử tự kết luận, không dựa vào Fallback B1.
- Bằng chứng: tỉ lệ phát biểu bị validator gỡ; Citation của báo cáo cuối; tỉ lệ chuỗi lan truyền khớp cạnh gọi thật.
- Đúng loại lỗi (tự động): văn bản cơ chế của nguyên nhân gốc được ánh xạ vào 1 trong 6 loại (bộ nhớ, CPU, service biến mất, kết nối, độ trễ, lỗi trả về) bằng bảng từ khoá cố định, rồi so với nhãn loại lỗi của ca. Chỉ số này thô: nó cho biết báo cáo có gọi đúng *loại* lỗi không, không chấm toàn bộ lời giải thích.
- Chi phí: token, thời gian, AC@1 trên 1.000 token.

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

### 5.3. Tập test bổ sung (test2: 4 ca hợp lệ, chạy 1 lần)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Đúng loại lỗi | Fallback B1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,00 | 0,00 | 0,10 | 0 | 5 | – | – | – |
| B1 | 0,25 | 0,50 | 0,45 | 0 | 5 | – | – | – |
| B2 | **0,75** | **1,00** | **0,90** | 6.208 | 39 | 1,00 | 0,25 | – |
| Full-Routed | 0,25 | 0,50 | 0,45 | 18.349 | 149 | 1,00 | 0,00 | 0% |
| Full-Routed-v2 | 0,25 | 0,50 | 0,45 | 18.349 | 149 | 1,00 | 0,00 | – |

Hạng của đáp án theo từng ca ("–" = không có trong Top-5):

| Ca (đáp án) | B0 | B1 | B2 | Full-Routed / v2 |
|---|---|---|---|---|
| productCatalogLockContention (product-catalog) | – | 2 | 1 | 2 |
| emailMemoryLeak (email) | – | – | 1 | – |
| adScaleZero (ad) | – | – | 3 | – |
| cartCpuThrottle (cart) | 4 | 1 | 1 | 1 |

- **emailMemoryLeak.** email rò bộ nhớ tới mức crash (sự kiện BackOff), nên trong W email *không có span nào*. B1 không thấy email (không span lỗi, không độ trễ) và xếp checkout, bên gọi email, hạng 1. Full-Routed kiểm checkout, kết luận *checkout tự lỗi*. B2 kết luận *email, timeout do quá tải*: đúng service, sai loại lỗi.
- **productCatalogLockContention.** Độ trễ của product-catalog tăng hơn 1.800 lần nhưng không có span lỗi; lỗi lộ ra ở frontend-proxy dưới dạng 504. B1 và Full-Routed chọn frontend-proxy. B2 chọn product-catalog với cơ chế *khoá ACCESS EXCLUSIVE trên bảng sản phẩm*, khớp đúng lỗi được gây.
- **adScaleZero.** ad biến mất (0 replica); lỗi chỉ hiện ở frontend. B1, Full-Routed chọn frontend; B2 chọn frontend nhưng xếp ad hạng 3.
- **cartCpuThrottle.** Mọi cấu hình trừ B0 chọn cart. Full-Routed mô tả *cart trả UNAVAILABLE*, B2 mô tả *kết nối Redis chậm*; không cấu hình nào nhận ra bóp CPU.
- **Full-Routed-v2.** Ở cả 4 ca, service tác tử kết luận trùng hạng 1 của B1 (quyết định `agent_agrees`), nên luật v2 không đổi kết quả nào.

### 5.4. Gộp toàn bộ tập test (6 ca: 2 test + 4 test2)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Citation | Đúng loại lỗi |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,17 | 0,33 | 0,37 | 0 | – | – |
| B1 | 0,50 | 0,67 | 0,63 | 0 | – | – |
| B2 | **0,67** | **1,00** | **0,90** | 5.970 | 0,98 | 0,33 |
| Full-Routed | 0,33 | 0,67 | 0,60 | 19.542 | 1,00 | 0,33 |
| Full-Routed-v2 (chỉ test2, n = 4) | 0,25 | 0,50 | 0,45 | 18.349 | 1,00 | 0,00 |

v2 không được đánh giá trên tập test đầu vì luật của nó được thiết kế sau khi xem tập đó.

### 5.5. Ablation: bỏ validator

Tính từ bản nháp đầu tiên của synthesizer (trước khi kiểm) và báo cáo cuối đã lưu, trên 8 ca có lượt chạy Full-Routed (2 dev, 2 test, 4 test2); không tốn token. "Không validator" nghĩa là gửi thẳng bản nháp, bỏ cả bước kiểm lẫn lượt sửa mà bước kiểm kích hoạt.

| Chỉ số | Bản nháp (không validator) | Báo cáo cuối (có validator) |
|---|---|---|
| AC@1 | 0,62 | 0,50 |
| Citation (ID tồn tại, nằm trong W/B) | 1,00 | 1,00 |
| Phát biểu không đủ căn cứ được gửi đi | 46% (8/8 báo cáo) | 0% |
| Bước lan truyền khớp cạnh gọi và có span lỗi trong W | 0,07 | (đều bị gỡ) |

- Ở 3/8 ca bản nháp không nêu nguyên nhân gốc, nên thứ hạng rơi về B1. Bước kiểm yêu cầu nêu gốc cho giả thuyết đã xác nhận; lượt sửa làm đúng ở 2 ca (paymentFailure, cartCpuThrottle) và sai ở paymentUnreachable (chọn payment thay vì checkout). Vì vậy AC@1 của bản nháp cao hơn, nhưng chỉ nhờ rơi về B1.
- ID bằng chứng trong bản nháp đã hợp lệ 100%: LLM không bịa ID. Thứ validator chặn là *phát biểu không được bằng chứng hỗ trợ*, chủ yếu chuỗi lan truyền không có cạnh gọi quan sát được hoặc không có span lỗi trong W.

## 6. Thảo luận

### 6.1. Trả lời các câu hỏi nghiên cứu

- **RQ1: có, nhưng chỉ với một nhóm lỗi.** Trên 6 ca test gộp, B1 đạt AC@1 0,50 so với 0,17 của B0. Với lỗi lộ thành span lỗi tự sinh (cartFailure, paymentUnreachable, và 2 ca dev), B1 đúng cả 4: E_own và P_prop tách được service *tạo* lỗi khỏi service *nhận* lỗi lan. Với lỗi không sinh span lỗi ở chính service gốc (crash, scale về 0, khoá DB), B1 xếp bên gọi lên đầu vì chỉ bên gọi có lỗi.
- **RQ2: không.** Gộp 6 ca test, Full-Routed đạt AC@1 0,33, thấp hơn cả B2 (0,67) lẫn B1 (0,50), với khoảng 3 lần token của B2. Nguyên nhân chính là thiết kế: coordinator đặt giả thuyết từ Top-5 của B1, nên khi B1 sai thì tác tử điều tra sai chỗ và xác nhận sai service. B2 không bị neo như vậy: nó đọc thẳng bản tóm tắt telemetry và nhận ra email, product-catalog nhờ thông điệp log và độ trễ.
- **RQ3: có, với điều kiện có validator.** Validator gỡ trung bình 46% phát biểu trong bản nháp của Full-Routed; báo cáo cuối có Citation = 1,00 trên mọi tập. Nhưng "có căn cứ" khác "đúng": chỉ số đúng loại lỗi của Full-Routed là 0,33 trên 6 ca test (2/2 trên test, 0/4 trên test2), và trên test2 báo cáo thường mô tả lỗi tài nguyên như lỗi trả về.

### 6.2. Phân tích lỗi: nhầm bên gọi và bên bị gọi (post-hoc)

*Phân tích này được làm sau khi xem kết quả test, nên là giải thích một ca, không phải giả thuyết đã kiểm định.*

Ở paymentUnreachable, checkout được cấu hình sai địa chỉ payment nên mọi lời gọi tới payment thất bại *ngay tại checkout*. Trong dữ liệu:

- span lỗi nằm ở checkout, không có span con nào của payment, vì request không bao giờ tới payment;
- thông điệp lỗi nói "không kết nối được payment".

B1 dựa vào cấu trúc: lỗi tự sinh ở checkout, không có con lỗi, nên checkout đứng đầu. Cả hai cấu hình LLM lại dựa vào *ngữ nghĩa thông điệp* và quy lỗi cho payment. Full-Routed thậm chí đã có giả thuyết checkout được tác tử trace *supports*, nhưng synthesizer vẫn kết luận payment.

Hai nhận xét:

1. Đây là một lỗi suy luận có hệ thống của LLM: thông điệp "không gọi được X" được hiểu là "X hỏng". Với lỗi cấu hình phía bên gọi, cách hiểu này sai.
2. Lỗi xuất hiện vì thiết kế cho phép synthesizer ghi đè thứ hạng của B1 mà không cần bằng chứng mạnh hơn. Từ đó Full-Routed-v2 được thiết kế: giữ service gốc theo B1 trừ khi tác tử có bằng chứng trực tiếp. v2 sửa được ca này, nhưng vì được thiết kế sau khi xem nó, kết quả đó không tính là kết quả test. Trên test2, các ca chưa từng thấy, v2 không giúp gì (mục 5.3): vấn đề ở test2 không phải tác tử ghi đè B1, mà là B1 sai và tác tử đồng ý với B1.

### 6.3. Phân vai giữa heuristic và LLM, và điểm mù chung

Hai nhóm lỗi cho hai bức tranh ngược nhau:

- **Lỗi trả về / kết nối** (dev, test): B1 đúng 4/4. LLM, cả một lượt lẫn tác tử, có lúc nhầm bên gọi với bên bị gọi (mục 6.2).
- **Lỗi tài nguyên / service biến mất / độ trễ** (test2): B1 đúng 1/4, vì service gốc không tự sinh span lỗi; nó im lặng hoặc chỉ chậm. B2 đúng 3/4 nhờ đọc thông điệp log và độ trễ mà không bị neo vào danh sách của B1.

Full-Routed được thiết kế để LLM *kiểm* các giả thuyết đến từ B1, nên nó mạnh đúng chỗ B1 mạnh và yếu đúng chỗ B1 yếu. Giá trị riêng của nó nằm ở báo cáo: cơ chế, chuỗi lan truyền đã kiểm với đồ thị, giả thuyết thay thế, khoảng trống và bước tiếp theo, mỗi phát biểu có evidence ID, và validator bắt buộc (bỏ nó thì 46% phát biểu không có căn cứ được gửi đi). Hướng sửa rút ra từ phân tích, chưa thử: cho coordinator thêm giả thuyết từ những tín hiệu B1 không dùng tốt, như service biến mất khỏi trace so với B, sự kiện k8s Warning, độ trễ tự thân và tài nguyên, thay vì chỉ từ Top-5 của B1.

### 6.4. So sánh định tính với các hướng liên quan

- So với MicroRank, TraceRCA, MicroHECL: B1 dùng cùng loại tín hiệu cấu trúc nhưng có giải thích từng thành phần, gắn evidence ID, và ghi null rõ ràng khi thiếu dữ liệu.
- So với RCACopilot và các tác tử LLM khác: CloudRCA-Agent giới hạn LLM ở công cụ chỉ đọc trên snapshot đóng băng, và đặt một validator tất định giữa tác tử và báo cáo cuối.

## 7. Giới hạn

- **Quy mô rất nhỏ.** 8 ca hợp lệ (2 dev, 2 test, 4 test2), mỗi ca chạy 1 lần, trên một hệ thống. Kết quả mang tính chỉ báo, không có kiểm định thống kê.
- **Ca bị loại.** Theo tiêu chí định trước, `adFailure` (2 span lỗi ở ad < 3, vì cờ của demo chỉ làm khoảng 1/10 lượt gọi lỗi) và `productCatalogFailure` (0 span lỗi trong cả 2 lần thu, kể cả sau khi khởi động lại service) bị loại; `recommendationCacheFailure` bị loại ở bước thử nhanh (không có lỗi, RAM chỉ tăng 1,1×); `recommendationOOM` bị loại vì giới hạn 30Mi không gây OOMKill (11 sự kiện k8s đều Normal). Ngưỡng không được nới sau khi xem dữ liệu.
- **Chỉ số đúng loại lỗi thô.** Bảng từ khoá chốt trước, không chấm toàn bộ lời giải thích; điểm chấm tay mù đang được bổ sung, do một người chấm (chính tác giả, đã che tên cấu hình), nên không đo được độ đồng thuận giữa người chấm.
- **Tập test2 được thêm sau lần chạy test đầu.** Cấu hình phương pháp không đổi, tiêu chí chốt trước khi thu, nhưng quyết định thêm ca được đưa ra sau khi biết tập test quá nhỏ.
- **Hai ca dev không độc lập.** Cấu hình đã được chỉnh 2 vòng theo chính 2 ca này.
- **Lỗi hạ tầng còn ít.** Có 2 ca hạ tầng hợp lệ (scale về 0, giới hạn CPU); chưa có node chết, trễ mạng hay xoá Service. Các ca cờ không sinh sự kiện Kubernetes; các ca test2 có 3–14 sự kiện, nên K_k8s mới được thử trên ít dữ liệu.
- **Ablation hạn chế.** Chỉ có ablation validator (tính từ bản nháp đã lưu). Vì quota LLM có hạn, chưa tách được đóng góp riêng của router và manh mối đồ thị.
- **Một model, một lần chạy.** LLM không tất định; độ dao động giữa các lần chạy chưa được đo.
- **Lỗi tự lộ trong log.** Một số flag của demo ghi thông điệp lỗi khá rõ, có thể làm bài toán dễ hơn thực tế.
- **Citation hợp lệ chưa phải chứng minh nhân quả.** Validator chỉ đảm bảo phát biểu có bằng chứng và chuỗi lan truyền *không mâu thuẫn* với đồ thị quan sát được.
- **Một lỗi định dạng dữ liệu ở bước thu.** Envoy (frontend-proxy) ghi tag `error` dạng chuỗi. Bộ thu chuyển đúng dạng này sang bool; việc này không thay đổi tác tử hay ngưỡng.

## 8. Kết luận và hướng phát triển

CloudRCA-Agent cho thấy có thể dùng LLM cho RCA mà vẫn giữ kỷ luật bằng chứng: tác tử chỉ đọc snapshot đóng băng, được dẫn đường bởi đồ thị gọi, và mọi phát biểu phải qua validator tất định (bỏ validator thì 46% phát biểu không có căn cứ được gửi đi). Tuy nhiên, giả thuyết rằng tác tử LLM *định vị* tốt hơn các cách đơn giản không được dữ liệu ủng hộ: gộp 6 ca test, Full-Routed đạt AC@1 0,33, so với 0,50 của B1 và 0,67 của LLM một lượt.

Phát hiện chính là ưu thế đảo chiều theo loại lỗi: heuristic đồ thị đúng với lỗi lộ thành span lỗi và mù với service im lặng hay lỗi tài nguyên; LLM đọc thẳng telemetry thì ngược lại. Tác tử dẫn đường bởi heuristic thừa hưởng điểm mù của heuristic, và luật "tin heuristic" (v2) không chữa được điểm mù đó.

Hướng tiếp theo:

- **Giả thuyết từ nhiều nguồn:** cho coordinator đặt giả thuyết cả từ tín hiệu B1 không bắt được (service biến mất khỏi trace, sự kiện k8s Warning, độ trễ và tài nguyên tự thân), rồi đánh giá trên các ca mới, chưa từng dùng.
- **Mở rộng tập ca** bằng nhiều lỗi hạ tầng hơn (node chết, trễ mạng, xoá Service), và **chạy lặp** để đo độ dao động.
- **Chấm tay có hai người chấm** để đo độ đồng thuận.

---

### Phụ lục: tái lập

- Mã nguồn: nhánh `exp/experiment-live`; tag `experiment-a-freeze` (cấu hình phương pháp) và `experiment-b-freeze` (luật v2).
- Lệnh chạy đánh giá: `python -B -m eval.run --split test` và `--split test2` (hồ sơ `single_groq`); v2: `--derive-v2`; ablation validator: `python -B -m eval.ablation` (`datasets/results/ablation.md`).
- Quy trình chụp dữ liệu: `docs/experiment-runbook.md`.
- Kết quả: `datasets/results/summary.md`; lời gọi LLM đã ghi: `datasets/runs/<ca>/`.
