# CHƯƠNG 3. PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG

## 3.1. Yêu cầu

Từ các mục tiêu ở Chương 1, hệ thống cần thoả các yêu cầu sau.

**Yêu cầu chức năng.**

- Thu telemetry của một khoảng thời gian sự cố từ bốn nguồn (trace, log, metric, sự kiện Kubernetes) và đóng băng thành snapshot.
- Xếp hạng các service nghi vấn một cách tất định, có giải thích.
- Điều tra bằng agent LLM và viết báo cáo gồm: service gốc, cơ chế, độ tin cậy, chuỗi lan truyền, giả thuyết thay thế, khoảng trống dữ liệu, bước tiếp theo.
- Kiểm chứng mọi phát biểu của báo cáo với dữ liệu trong snapshot.
- Lưu sự cố, báo cáo và bằng chứng; hiển thị trên giao diện web có đăng nhập.
- Có bộ đánh giá tự động so sánh các cấu hình trên các ca có đáp án.

**Yêu cầu phi chức năng.**

- **An toàn:** agent không có shell, không có quyền ghi trên cụm, không đọc Secret.
- **Không rò đáp án:** nhãn đáp án chỉ nằm phía đánh giá; chuỗi trùng tên cờ lỗi bị che trong telemetry.
- **Tái lập:** cùng snapshot cho cùng đầu vào; mọi lời gọi LLM được ghi lại.
- **Giới hạn chi phí:** mỗi phiên điều tra có ngân sách lượt gọi LLM, lượt gọi công cụ, kích thước đầu vào và thời gian.
- **Bảo mật dữ liệu:** che secret, email, địa chỉ IP nội bộ trong nội dung bằng chứng.

## 3.2. Kiến trúc tổng thể

Hình 3.1 là sơ đồ tổng thể, chia thành năm vùng. Viền xám nét đứt là phần kế thừa, viền cam là phần đề tài xây dựng.

- **Vùng ① – hệ bị quan sát:** OpenTelemetry Demo trên GKE với 13 dịch vụ ứng dụng, bộ sinh tải load-generator, và flagd giữ các cờ lỗi do người thực nghiệm bật.
- **Vùng ② – thu thập telemetry:** OpenTelemetry Collector nhận dữ liệu từ mọi dịch vụ và ghi trace vào Jaeger, log vào OpenSearch, metric vào Prometheus; Kubernetes API giữ sự kiện.
- **Vùng ③ – worker của CloudRCA-Agent:** (1) thu và tóm tắt, chỉ đọc từ vùng ②; (2) xếp hạng tất định B1 cùng ứng viên bất thường của v3, song song với B2 (một lượt LLM) dùng làm baseline; (3) hệ multi-agent; (4) Validator, với dự phòng B1. Groq API nằm ngoài cụm.
- **Vùng ④ – lưu trữ và hiển thị:** PostgreSQL, API và web cho kỹ sư vận hành.
- **Vùng ⑤ – thực nghiệm offline:** snapshot đóng băng được dùng để chạy mọi cấu hình, lưu và phát lại lượt gọi LLM, rồi tính chỉ số cho các tập dev, test, test2, test3.

![Hình 3.1: Sơ đồ tổng thể của CloudRCA-Agent](hinh/tong-the.png)

Hình 3.2 mô tả luồng xử lý một ca qua sáu bước, từ lúc tạo sự cố tới lúc lưu báo cáo, cùng hai cửa sổ thời gian mà bước thu dữ liệu đọc.

![Hình 3.2: Luồng xử lý một ca và hai cửa sổ thời gian](hinh/luong-ca.png)

Về mặt mã nguồn, hệ thống gồm các phần:

| Thư mục | Vai trò |
|---|---|
| `shared/` | Lõi tất định dùng chung: thu và chuẩn hoá telemetry (`capture.py`), che dữ liệu nhạy cảm (`redaction.py`), dựng đồ thị (`service_graph.py`), thống kê trace và B0 (`trace_stats.py`), tương quan và self-time (`correlation.py`), B1 (`b1.py`) |
| `backend/` | API FastAPI (`app.py`), worker (`worker.py`), agent (`agents.py`), ứng viên bất thường (`candidates.py`), lớp gọi LLM và ngân sách (`llm.py`), cơ sở dữ liệu (`database.py`) |
| `frontend/` | Giao diện web Next.js: trang điều tra và trang kết quả thực nghiệm |
| `eval/` | Định nghĩa ca và đáp án (`cases.py`), chạy đánh giá (`run.py`), chỉ số (`metrics.py`), B2 (`b2.py`), luật v2/v3 (`anchor.py`), loại lỗi (`fault_type.py`), ablation |
| `scripts/experiment/` | Gây lỗi bằng cờ (`inject.py`) và kubectl (`infra.py`), xuất và kiểm hợp lệ snapshot (`export.py`) |
| `deploy/` | Dockerfile, Helm chart, script triển khai lên GKE |

: Bảng 3.1: Cấu trúc mã nguồn

## 3.3. Snapshot và bằng chứng

### 3.3.1. Cửa sổ thời gian

Mỗi sự cố có thời điểm bật lỗi *T*. Hệ thống dùng hai cửa sổ (phần dưới của Hình 3.2):

- **Cửa sổ sự cố W = [T, T + 10 phút):** dữ liệu lúc có lỗi.
- **Baseline B = [T − 20, T − 10 phút):** dữ liệu lúc bình thường, dùng để so sánh.

Khoảng đệm 10 phút giữa B và W tránh trường hợp B chứa dư âm của các thay đổi trước sự cố. Mọi chỉ số "tăng" trong hệ thống đều là tăng so với B.


### 3.3.2. Thu và chuẩn hoá

Hàm `capture` trong `shared/capture.py` đọc:

- **trace** từ API của Jaeger (các trace có span trong W hoặc B);
- **log** từ OpenSearch theo khoảng thời gian, kèm trace ID và tên pod;
- **metric** CPU và bộ nhớ theo container từ Prometheus, bằng các truy vấn PromQL cố định;
- **sự kiện** bằng `kubectl get events` của namespace đích.

Mỗi nguồn được chuẩn hoá về một lược đồ chung (`normalize_jaeger`, `normalize_opensearch`, `normalize_prometheus`, `normalize_events`). Một chi tiết thực tế: Envoy (frontend-proxy) ghi thẻ `error` dạng chuỗi `"true"` thay vì kiểu bool; bộ thu chuyển đúng dạng này trước khi đóng băng.

### 3.3.3. Che nhãn và dữ liệu nhạy cảm

Hai bước che được áp dụng trước khi dữ liệu đến agent:

- **Che nhãn** (`scrub_labels`): mọi chuỗi trùng tên cờ lỗi hoặc tên ca thực nghiệm (ví dụ `paymentFailure`) bị thay thế, để LLM không thể đọc ra đáp án từ tên cờ trong log của flagd.
- **Che dữ liệu nhạy cảm** (`shared/redaction.py`): khoá xác thực, header Bearer/Basic, mật khẩu, token, cookie, thông tin đăng nhập trong URL, email, khoá riêng PEM và địa chỉ IP nội bộ.

Đáp án (service gốc của từng ca) chỉ nằm trong `eval/cases.py`, phía bộ đánh giá; agent không có công cụ nào đọc được file này.

### 3.3.4. Evidence ID

Snapshot được đóng băng thành `request.json` kèm `manifest.json` chứa mã băm SHA-256, nên mọi lần chạy đều đọc đúng cùng dữ liệu. Hàm `analyze_input` (`backend/analysis.py`) biến snapshot thành một *sổ bằng chứng* (evidence registry), trong đó mỗi quan sát có một mã ổn định:

| Tiền tố | Loại bằng chứng |
|---|---|
| `ev:span:<trace>/<span>` | Một span trace |
| `ev:log:...` | Một dòng log |
| `ev:tpl:<service>/<hash>` | Một mẫu log do Drain3 gom, kèm danh sách log gốc |
| `ev:metric:...` | Một điểm metric CPU/bộ nhớ |
| `ev:k8s:<uid>` | Một sự kiện Kubernetes |

: Bảng 3.2: Các loại evidence ID

Mỗi bản ghi giữ nguồn, service, thời điểm và phạm vi (W, B hoặc ngữ cảnh). Đây là nền tảng để validator kiểm trích dẫn.

## 3.4. Đồ thị phụ thuộc và các manh mối

Hàm `build_service_graph` (`shared/service_graph.py`) dựng đồ thị từ quan hệ cha–con giữa các span thuộc hai service khác nhau: nếu span cha thuộc A và span con thuộc B thì có cạnh A → B. Với mỗi cạnh, hệ thống đếm số lời gọi và số lời gọi lỗi trong W và B (`edge_stats`).

Hai manh mối được tính cho agent:

- **Cạnh tăng lỗi** (`growing_links`): các cạnh có tỉ lệ lỗi trong W cao hơn trong B.
- **Biên lỗi** (`error_frontier`): các service có lỗi tăng mà không callee nào của nó tăng lỗi, tức là nơi lỗi *có vẻ* bắt đầu.

Các manh mối được đưa cho agent và ghi rõ là *gợi ý nơi điều tra*, không phải bằng chứng nhân quả.

**Vì sao gọi là "dẫn hướng theo đồ thị".** Đồ thị phụ thuộc không chỉ là đầu vào của B1 mà điều khiển cả ba khâu của hệ multi-agent:

1. **Giả thuyết ban đầu lấy từ đồ thị.** Coordinator đặt giả thuyết từ thứ hạng B1, vốn tính trên đồ thị (lỗi tự sinh, hệ số lan truyền P_prop theo cạnh). Ở v3, ứng viên bổ sung cũng dựa vào đồ thị: một dịch vụ được coi là *im lặng* khi số span của nó trong W giảm còn rất ít so với B trong khi ít nhất một bên gọi nó (theo cạnh của đồ thị) vẫn có span trong W (`backend/candidates.py`).
2. **Trace agent truy vấn theo cạnh.** Hai trong bốn công cụ của Trace agent làm việc trên đồ thị: `get_service_dependencies` trả về các cạnh chạm tới dịch vụ đang xét kèm số lời gọi và mức tăng lỗi, `get_neighbors` trả về các cạnh vào và ra của một dịch vụ.
3. **Validator kiểm bước lan truyền theo cạnh.** Mỗi bước "A làm hỏng B" trong báo cáo chỉ được giữ khi có cạnh quan sát được giữa A và B và có span lỗi trong W (`_propagation_problem`, mục 3.7).

## 3.5. Các cấu hình xếp hạng

### 3.5.1. B0: đếm span lỗi

B0 xếp service theo số span lỗi trong W, giảm dần. Đây là cách một người vận hành chưa có công cụ thường làm đầu tiên: "service nào lỗi nhiều nhất?".

### 3.5.2. B1: heuristic trên đồ thị phụ thuộc

B1 (`shared/b1.py`) tính năm thành phần cho mỗi service:

| Thành phần | Ý nghĩa | Cách tính |
|---|---|---|
| E_own | Lỗi tự sinh | Số span lỗi trong W không có span con trực tiếp nào lỗi, chia tổng span W của service |
| L_self | Độ trễ tự thân tăng | max(0, p95 self-time(W) − p95 self-time(B)), micro giây |
| G_log | Mẫu log lỗi mới | Số mẫu log mức ERROR/có exception xuất hiện trong W mà không có trong B (Drain3) |
| K_k8s | Sự kiện bất thường | Số sự kiện Warning hoặc OOMKilled/Unhealthy/BackOff trong W |
| M_res | Tài nguyên tăng | max trên CPU và bộ nhớ của max(0, (mean(W) − mean(B)) / độ lệch chuẩn(B)) |

: Bảng 3.3: Năm thành phần của B1

Mỗi cột được chuẩn hoá bằng cách chia cho giá trị lớn nhất của cột trên các service ứng viên. Điểm của service *s* là:

> score(s) = 0,2 × (E_own + L_self + G_log + K_k8s + M_res)ₙₒᵣₘ × (1 − 0,5 × P_prop)

trong đó **P_prop** là tỉ lệ span lỗi trong W có span con trực tiếp lỗi *ở service khác*. P_prop cao nghĩa là lỗi của service này phần lớn đi kèm lỗi của callee, tức nó có vẻ chỉ *chịu* lỗi lan, nên điểm bị giảm. Trọng số bằng nhau 0,2 và hệ số λ = 0,5 được chốt từ kế hoạch ban đầu và không được hiệu chỉnh.

Hình 3.3 minh hoạ hệ số này trên đồ thị phụ thuộc: khi product-catalog tự sinh lỗi, frontend, checkout và recommendation đều có span lỗi, nhưng các span đó có con lỗi ở product-catalog nên P_prop gần 1 và điểm của chúng chỉ còn khoảng một nửa.

![Hình 3.3: Minh hoạ B1 trừ điểm lỗi lan truyền trên đồ thị phụ thuộc](hinh/b1-do-thi.png)

Hai quy ước quan trọng:

- **Thiếu dữ liệu không bằng 0.** Một thành phần không tính được (ví dụ service không có span nào trong W) được ghi null kèm lý do, không bị coi là 0 và không chia lại trọng số cho các thành phần còn lại.
- **Mọi thành phần giữ evidence ID nguồn** và cách tính, để người đọc kiểm lại được.

**Ví dụ: ca paymentUnreachable.** Trong ca này, checkout bị cấu hình sai địa chỉ của payment, nên mọi lời gọi từ checkout tới payment thất bại ngay tại checkout. Bảng 3.4 là số liệu thật của B0 và B1 trên snapshot của ca.

| Service | Span lỗi W (B0) | E_own (chuẩn hoá) | L_self (chuẩn hoá) | M_res (chuẩn hoá) | P_prop | Điểm B1 |
|---|---|---|---|---|---|---|
| frontend | 40 (hạng 1) | 0 | 0,012 | 0,076 | 10/40 = 0,25 | ≈ 0,015 |
| checkout | 20 | 1,0 | 1,0 | 0,119 | 0/20 = 0 | **≈ 0,424 (hạng 1)** |
| frontend-proxy | 20 | 0 | 0,003 | 0,275 | 10/20 = 0,5 | ≈ 0,042 |
| payment | 0 | null (không có span) | null | (thấp) | null | – |

: Bảng 3.4: B0 và B1 trên ca paymentUnreachable

B0 chọn frontend vì nó có nhiều span lỗi nhất. B1 chọn đúng checkout: E_own = 1 (lỗi phát sinh tại checkout, không có con lỗi) và P_prop = 0 (không phải lỗi lan từ dưới lên), nên điểm = 0,2 × (1 + 1 + 0 + 0 + 0,119) × 1 ≈ 0,424. Payment không có span nào trong W vì yêu cầu không bao giờ tới được nó; các thành phần dựa trên trace của payment là null chứ không phải 0.

Ví dụ này cũng cho thấy điểm mù của B1: khi service gốc *không có span nào* (crash, bị thu nhỏ về 0), B1 không có E_own để nhận ra nó, và sẽ xếp bên gọi lên đầu.

### 3.5.3. B2: LLM một lượt

B2 (`eval/b2.py`) gọi LLM **một lần** trên một bản tóm tắt telemetry cố định, không có công cụ và không có điểm B1. Bản tóm tắt gồm: tối đa 20 span lỗi (chia đều giữa các service), 20 mẫu log lỗi hoặc mới, danh sách cạnh gọi, trung bình CPU/bộ nhớ trong W và B của từng service, và các sự kiện Kubernetes; mỗi mục kèm evidence ID. LLM trả báo cáo cùng lược đồ JSON với agent, cộng danh sách tối đa 5 service xếp hạng. Trích dẫn của B2 cũng được validator kiểm nhưng không có lượt sửa. B2 dùng cùng mô hình với agent. Đây là baseline "dùng LLM một cách đơn giản nhất" mà một nhóm vận hành có thể làm.

## 3.6. Agent Full-Routed

Hình 3.4 mô tả luồng điều tra của hệ multi-agent Full-Routed và các điểm v3 thay đổi (hàm `investigate` trong `backend/agents.py`).

![Hình 3.4: Luồng điều tra của hệ multi-agent Full-Routed và v3](hinh/luong-agent.png)

### 3.6.1. Công cụ chỉ đọc

Agent có 10 công cụ, tất cả chỉ đọc trên snapshot đóng băng (lớp `SnapshotTools`):

| Nhóm | Công cụ | Chức năng |
|---|---|---|
| Trace | `find_traces` | Tìm trace lỗi hoặc chậm theo service |
| | `get_trace` | Xem cây span của một trace |
| | `get_service_dependencies` | Xem các cạnh gọi và số lỗi |
| | `get_neighbors` | Xem caller/callee của một service |
| Ngữ cảnh | `search_logs` | Tìm log theo service, mức độ, từ khoá |
| | `get_log_templates` | Xem các mẫu log (Drain3) của service |
| | `query_metric` | Xem CPU/bộ nhớ trong W và B |
| | `get_k8s_context` | Xem thông tin pod, deployment |
| | `get_k8s_events` | Xem sự kiện Kubernetes |
| Chung | `get_evidence` | Đọc một bằng chứng theo evidence ID |

: Bảng 3.5: Các công cụ của agent

Đầu ra của mọi công cụ được rút gọn và giới hạn kích thước, và nội dung telemetry được đánh dấu là dữ liệu, không phải chỉ dẫn, để chống tấn công chèn lệnh qua log.

### 3.6.2. Các vai

1. **Coordinator** đọc bản tổng quan (`build_overview`): Top-5 của B1 với từng thành phần, biên lỗi, cạnh tăng lỗi, khoảng trống dữ liệu. Nó đặt tối đa 3 giả thuyết; mỗi giả thuyết là một phát biểu kiểm chứng được về lỗi *của chính một service* trong W.
2. **Router** chọn bước kế tiếp trong bốn hành động: `trace` hoặc `context` trên một giả thuyết, `replan` (sửa giả thuyết, tối đa 1 lần) hoặc `synthesize` (dừng và tổng hợp). Router được ra tối đa 6 quyết định mỗi phiên. Nó được hướng dẫn ưu tiên service nằm trên biên lỗi hoặc là callee của cạnh tăng lỗi, tìm cả bằng chứng trace lẫn log/metric cho một giả thuyết, và chuyển giả thuyết khi gặp kết quả bác bỏ.
3. **Trace agent** dùng 4 công cụ trace; **Logs/Context agent** dùng 5 công cụ ngữ cảnh. Mỗi agent trả về một kết luận (verdict) cho giả thuyết: `supports`, `refutes` hoặc `inconclusive`, kèm evidence ID. Luật quan trọng: agent chỉ được `refutes` khi dữ liệu nó có kiểm được đúng cơ chế của giả thuyết. Ví dụ trace không thể hiện CPU, nên Trace agent không bao giờ được bác bỏ giả thuyết bão hoà CPU.
4. **Synthesizer** viết báo cáo JSON từ các kết quả kiểm chứng.

### 3.6.3. Luật dừng sớm

Một giả thuyết được coi là **đã xác nhận** khi nó có ít nhất 2 bằng chứng, từ ít nhất 2 loại nguồn khác nhau (ví dụ trace và metric), có bằng chứng trong W và không bị bác bỏ. Khi có giả thuyết đã xác nhận, mã nguồn (không phải LLM) dừng vòng điều tra và chuyển sang tổng hợp. Luật này tránh tốn lượt gọi khi đã đủ căn cứ.

### 3.6.4. Ngân sách và dự phòng

Mỗi phiên bị giới hạn bởi ngân sách cứng (`backend/llm.py`): 12 lượt gọi LLM, 30 lượt gọi công cụ, 90.000 byte đầu vào và 300 giây. Hết ngân sách thì phiên chuyển thẳng sang tổng hợp với những gì đã có.

Nếu bản nháp của synthesizer bị validator đánh lỗi (ví dụ giả thuyết đã xác nhận nhưng báo cáo không nêu nguyên nhân gốc), synthesizer được sửa **một lần**. Nếu sau khi kiểm vẫn không còn nguyên nhân gốc, báo cáo được đánh *partial* và thứ hạng lấy từ Top-5 của B1. Trường hợp này được đếm riêng là *Fallback B1* để không lẫn thành tích của B1 vào thành tích của agent.

### 3.6.5. Lược đồ báo cáo

Báo cáo gồm các trường: `root_cause` (service, cơ chế, mô tả, độ tin cậy, evidence ID), `propagation` (các bước lan truyền, mỗi bước có caller, callee và evidence ID), `alternatives` (giả thuyết thay thế), `gaps` (khoảng trống dữ liệu), `next_steps` (bước tiếp theo cho kỹ sư) và `claims` (các phát biểu có trích dẫn). Lược đồ được kiểm bằng Pydantic; LLM trả JSON không đúng lược đồ thì bị từ chối.

## 3.7. Validator tất định

Validator (`validate_report` trong `backend/agents.py`) chạy sau synthesizer. Nó tách báo cáo thành các khẳng định (tóm tắt, nguyên nhân gốc, từng bước lan truyền, giả thuyết thay thế, các phát biểu) và cho mỗi khẳng định qua ba câu hỏi (Hình 3.5):

1. **Có trích dẫn không?** Khẳng định bắt buộc phải có ít nhất một evidence ID.
2. **ID có thật không?** Mọi ID phải có trong sổ bằng chứng của snapshot và thuộc W hoặc B.
3. **Đúng đối tượng không?** Service được nêu phải tồn tại; nguyên nhân gốc phải có ít nhất một bằng chứng trong W; trích dẫn metric phải có giá trị cao hơn đỉnh của baseline (`_metric_not_elevated`), tức "CPU tăng" mà thực ra không tăng thì bị gỡ; bước lan truyền phải có span lỗi trong W và cạnh gọi quan sát được giữa hai service (`_propagation_problem`).

Khẳng định không qua được câu nào thì bị xoá và lý do được ghi lại. Nếu sau đó báo cáo mất nguyên nhân gốc, synthesizer được sửa một lần; vẫn không có thì dùng dự phòng B1 (mục 3.6.4).

![Hình 3.5: Luồng kiểm tra của Validator](hinh/validator.png)

Validator không dùng LLM, nên không thể bị thuyết phục bởi lời lẽ của LLM. Nó chỉ đảm bảo phát biểu có bằng chứng và chuỗi lan truyền *không mâu thuẫn* với đồ thị quan sát được; nó không chứng minh quan hệ nhân quả.

## 3.8. Các phiên bản cải tiến

### 3.8.1. Full-Routed-v2: neo vào B1

v2 không gọi thêm LLM; nó áp một luật tất định lên báo cáo đã lưu của Full-Routed (`anchor_to_b1` trong `eval/anchor.py`). Hạng 1 cuối cùng là hạng 1 của B1, *trừ khi* hạng 1 đó không nhận được kết quả `supports` nào, và service agent kết luận là giả thuyết đã xác nhận hoặc hạng 1 của B1 bị `refutes`. Luật được thiết kế sau khi thấy synthesizer gạt bỏ đáp án đúng của B1 ở ca paymentUnreachable (mục 5.6), và được đóng băng bằng tag `experiment-b-freeze` trước khi thu tập test2.

### 3.8.2. Full-Routed-v3: nghi phạm ngoài B1

Kết quả test2 cho thấy vấn đề ngược lại: khi B1 sai, agent điều tra đúng những gì B1 gợi ý nên cũng sai. v3 sửa ở gốc: thêm các nghi phạm từ những tín hiệu B1 dùng kém. Hàm `anomaly_candidates` (`backend/candidates.py`) tìm, trong các service có mặt trên đồ thị phụ thuộc:

| Tín hiệu | Điều kiện | Mức |
|---|---|---|
| Im lặng (silent) | Số span trong W ≤ 20% của B (B ≥ 10 span), vẫn có caller hoạt động trong W, và chính service có thay đổi: có sự kiện Kubernetes trong W hoặc số mẫu metric giảm hơn một nửa | mạnh |
| Cảnh báo k8s | ≥ 1 sự kiện Warning trong W | mạnh |
| Bộ nhớ / CPU | Trung bình W / B ≥ 1,5 | vừa |
| Độ trễ tự thân | p95 self-time W / B ≥ 2 | yếu |

: Bảng 3.6: Tín hiệu ứng viên bất thường của v3

Điều kiện "chính service có thay đổi" của tín hiệu im lặng giúp phân biệt service thật sự chết với service chỉ không được gọi tới (như payment ở ca paymentUnreachable).

v3 khác Full-Routed ở ba điểm:

1. **Giả thuyết:** luôn gồm hạng 1 của B1 và tối đa 2 ứng viên bất thường (không trùng hạng 1), mỗi ứng viên kèm mô tả tín hiệu quan sát được; coordinator được nhắc thêm rằng thông điệp "không kết nối được" có thể là lỗi cấu hình của chính bên gọi.
2. **Định tuyến:** mỗi giả thuyết phải được kiểm ít nhất một lần trước khi được dừng vì đã xác nhận; ứng viên bất thường được kiểm bằng log/metric/sự kiện trước, vì service im lặng không để lại trace lỗi.
3. **Xếp hạng cuối** (`v3_rank`): một ứng viên không bị bác bỏ, nằm *phía dưới* hạng 1 của B1 trên đồ thị phụ thuộc (là callee trực tiếp hoặc gián tiếp), và được `supports` hoặc có tín hiệu mạnh (im lặng, Warning), sẽ thay hạng 1. Ứng viên không nằm phía dưới chỉ thắng khi nó được `supports` mà hạng 1 của B1 thì không. Các trường hợp khác giữ hạng 1 của B1.

Như vậy v3 vẫn dựa vào đồ thị phụ thuộc: đồ thị quyết định ứng viên nào được phép thay thế B1. Lý do là lỗi lan ngược theo chiều gọi, nên nếu một callee có dấu hiệu tự hỏng thì nó hợp lý hơn bên gọi nó.

v3 được thiết kế sau khi xem test2, nên 8 ca cũ là dữ liệu phát triển (gọi là `v3-dev`). Cấu hình được đóng băng bằng tag `experiment-c-freeze` trước khi thu tập test3.

## 3.9. Ứng dụng web, API và worker

- **API** (FastAPI, `backend/app.py`): đăng nhập (mật khẩu băm, phiên bằng cookie HttpOnly, SameSite=Strict), tạo sự cố (từ snapshot hoặc từ cửa sổ thời gian sống), xem báo cáo và bằng chứng. API từ chối yêu cầu ghi có header Origin lạ và giới hạn số lần đăng nhập sai.
- **Worker** (`backend/worker.py`): lấy sự cố trong hàng đợi (dùng khoá tư vấn của PostgreSQL để chỉ một worker xử lý), thu dữ liệu sống nếu cần, chạy phân tích, gọi agent và lưu báo cáo. Worker là thành phần duy nhất giữ khoá LLM.
- **Cơ sở dữ liệu** PostgreSQL lưu người dùng, sự cố, báo cáo, bằng chứng (đã che dữ liệu nhạy cảm khi ghi và khi đọc).
- **Web** (Next.js): trang điều tra cho phép chọn sự cố, xem đồ thị phụ thuộc có tô màu lỗi, Top-5 của B1, báo cáo và mở từng bằng chứng; trang kết quả hiển thị bảng thực nghiệm.

Khi không có khoá LLM, hệ thống vẫn chạy với B1 và bảng tín hiệu; báo cáo được đánh dấu thiếu phần LLM.

## 3.10. Tóm tắt chương

Chương 3 đã trình bày thiết kế của CloudRCA-Agent: snapshot đóng băng với evidence ID, ba cấu hình so sánh B0, B1, B2, agent Full-Routed với công cụ chỉ đọc, luật dừng và ngân sách, validator tất định, và hai phiên bản cải tiến v2, v3. Chương 4 trình bày cách đưa hệ thống lên Google Cloud.
