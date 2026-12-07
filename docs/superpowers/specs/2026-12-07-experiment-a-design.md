# Thiết kế: thực nghiệm gọn (phương án A), live GKE trong app và trang kết quả

Ngày: 07/12/2026, Asia/Ho_Chi_Minh. Trạng thái: **người dùng đã chốt phạm vi và thứ tự ngày 08/12, 01:45**. Thời hạn: khoảng 1 ngày.

**Thứ tự ưu tiên đã chốt:**
1. Thực nghiệm.
2. Chế độ live GKE trong app.
3. Trang kết quả thực nghiệm trên UI.
4. Sơ đồ service trên web, chỉ làm nếu còn thời gian.

Nếu hết giờ, cắt từ dưới lên.

## Mục đích

Có kết quả thực nghiệm đầu tiên trên dữ liệu thật trước buổi trình bày. Dữ liệu là traces, logs, metrics và K8s Events từ OTel Demo trên cụm `depgraph-pilot`, khi bật lỗi bằng cờ flagd. Kết quả trả lời RQ1 (B1 có tốt hơn B0 không) và RQ2 (agent có thêm giá trị so với B1 và so với một lần gọi LLM B2 không). Với 6 ca, mọi con số chỉ có tính chỉ báo. Luận văn ghi rõ điều này.

## Mục tiêu

- **6 kịch bản × 1 lần chạy:**

  | Kịch bản | Độ khó |
  | --- | --- |
  | paymentFailure | dễ |
  | cartFailure | dễ |
  | adFailure | dễ |
  | productCatalogFailure | trung bình |
  | paymentUnreachable | trung bình |
  | adHighCpu | khó |

  Nhãn đáp án theo PLAN mục 10.
- **4 cấu hình:** B0, B1, B2 (gọi LLM một lượt), Full (4 agent, phân vai `demo_mixed` hiện tại).
- **Vì sao có B2:** OpenRCA (ICLR 2025) và nghiên cứu agent RCA của Microsoft (2024) đều so agent với cách gọi LLM không dùng agent. Thiếu B2 thì không trả lời được agent hơn gì một lần hỏi LLM.
- **Chỉ số tính tự động:**
  - AC@1, AC@3, Avg@5.
  - Tỉ lệ citation hợp lệ (B2 và Full).
  - Số lượt LLM, token, thời gian chạy.
  - Tỉ lệ kết quả partial.
- **Chỉ số chấm tay:** điểm cơ chế 0/1/2 theo rubric PLAN 11.2.
- **Đầu ra:** một bảng kết quả và phân tích từng ca sai, dùng cho slide.

## Không làm

- B3, A1–A3. Một thuật toán ngoài như BARO của RCAEval cũng để làm hướng tiếp theo.
- Lặp nhiều lần, kiểm định McNemar.
- Kế hoạch live đầy đủ 11 task ngày 03/12, gồm adapter scroll, quota byte phức tạp và capture lưu chung. Chỉ làm bản gọn ở mục 9.
- Triển khai cloud.

## Điều làm hỏng thực nghiệm dù code chạy

- **Lộ đáp án.** Tên cờ, `flagd` hoặc thuộc tính `feature_flag.*` lọt vào snapshot hay prompt. File nhãn nằm ở thư mục mà công cụ agent không đọc.
- **Chỉnh theo kết quả.** Sửa trọng số, λ, prompt hoặc quy tắc chấm sau khi đã thấy kết quả. Mọi thứ khóa ở commit hiện tại, và commit hash được ghi vào kết quả.
- **Tuyên bố có ý nghĩa thống kê.**

## Ràng buộc

- **Máy chạy:** Windows của người dùng, đã có kubectl context `gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot`, namespace `depgraph-lab`.
- **Kết nối:** Jaeger, OpenSearch, Prometheus truy vấn được qua port-forward (người dùng đã xác nhận).
- **LLM:** dùng quota miễn phí. Full gọi tối đa 12 lượt mỗi ca, trong đó tối đa 2 lượt OpenRouter, nên 6 ca nằm trong giới hạn.
- **K8s Events** thường chỉ giữ khoảng 1 giờ, nên phải xuất ngay sau mỗi ca.

## Các phương án đã cân nhắc

| Phương án | Ưu | Nhược | Kết quả |
| --- | --- | --- | --- |
| A. 6 kịch bản × 1, B0/B1/Full, sau đó thêm B2 | Vừa 1 ngày; B2 không tốn thêm thời gian chạy cụm | Mẫu nhỏ | **Người dùng chọn** (thêm B2 ngày 07/12) |
| B. 10 kịch bản × 1, thêm B2 | Trả lời RQ2 rõ hơn | Thêm khoảng 5 giờ cụm và 1–2 giờ code; rủi ro không kịp | Không chọn |
| C. Đủ như PDF (10×5, B3, A1–A3) | Đúng kế hoạch gốc | Không khả thi trong 1 ngày | Loại |

Về cách thu dữ liệu, chọn **script xuất snapshot ngoài app** thay cho adapter live tích hợp. Script ngắn hơn nhiều và dùng lại được schema snapshot đã có test. Adapter live để sau.

## Cửa sổ thời gian (cố định trước khi chạy)

- `t_on` là lúc bật cờ.
- **W** = [t_on, t_on + 10 phút).
- **B** = [t_on − 20 phút, t_on − 10 phút): cùng độ dài, kết thúc 10 phút trước W, theo PLAN 6.1.
- **Mỗi ca:**
  1. Chạy bình thường ít nhất 20 phút.
  2. Bật cờ 10 phút.
  3. Tắt cờ.
  4. Xuất snapshot ngay.

  Mỗi ca khoảng 40 phút, 6 ca khoảng 4 giờ.
- **Giãn cách giữa hai ca (quyết định của người viết):** `t_on` của ca sau phải cách `t_off` của ca trước ít nhất 30 phút. Như vậy B bắt đầu sau ít nhất 10 phút hồi phục, theo RVS-02.
- **Kiểm tra B sạch:** `export.py` kiểm tra B bằng cảnh báo `baseline_contains_error_spans` sẵn có. Nếu service gốc của ca trước vẫn còn lỗi trong B, ghi vào manifest và lùi lại 10 phút rồi xuất lại.

## Thiết kế

### 1. `scripts/experiment/discover.py`

Chạy 1 lần, khoảng 30 phút. In ra để chốt cấu hình:
- Tên ConfigMap và file của flagd; danh sách cờ hiện có.
- Danh sách service trong Jaeger.
- Index log trong OpenSearch và tên trường (service, severity, trace_id, span_id, pod, body).
- Metric CPU/memory theo service có trong Prometheus.

Kết quả ghi vào `datasets/experiment-config.json`. Nếu cờ nào không có, thay bằng cờ cùng loại tín hiệu theo PLAN 10 và ghi lý do.

### 2. `scripts/experiment/inject.py --case <id> --flag <cờ> --on|--off`

- Đổi `defaultVariant` của cờ trong ConfigMap flagd bằng kubectl. Đây là thao tác ghi duy nhất, chạy bằng quyền của người dùng. Agent không có quyền này.
- Khi `--on`: ghi `datasets/labels/<case>.json` gồm cờ, service gốc, cơ chế, `t_on` (Unix µs) và mô tả sự cố trung tính.
- Khi `--off`: ghi thêm `t_off`.

### 3. `scripts/experiment/export.py --case <id>`

Đọc `t_on` từ nhãn để tính W/B. Truy vấn qua port-forward rồi chuẩn hóa về đúng `SnapshotAnalysisInput` đang có:

- **Jaeger:** `/api/services`, rồi `/api/traces?service=&start=&end=&limit=` cho W và B. Gộp và bỏ trùng theo traceID. Giữ tối đa 500 trace mỗi cửa sổ: trace lỗi trước, phần còn lại lấy theo thứ tự. Ghi tỉ lệ lấy mẫu.
- **OpenSearch:** `_search` theo khoảng thời gian, phân trang `search_after`, đổi sang `LogRecord`.
- **Prometheus:** `query_range` CPU/memory theo service, đổi sang `MetricSample`. Nếu cụm không có metric này thì để `metrics=null`, B1 ghi thiếu theo D-01.
- **K8s Events:** `kubectl get events -o json`, đổi sang `KubernetesEvent`. Service lấy theo tên đối tượng hoặc nhãn component.
- **Chống lộ đáp án:** xóa tag `feature_flag.*`; thay tên cờ và `flagd` bằng `[REDACTED_LABEL]`; ghi danh sách chuỗi đã che.

Đầu ra:
- `datasets/snapshots/<case>/request.json`.
- `manifest.json` gồm thời điểm, số trace/log/metric/event, tỉ lệ lấy mẫu, SHA-256 và commit hash.

Thêm giá trị `gke_capture` vào `data_origin` để không ghi sai thành dữ liệu tổng hợp.

### 4. `eval/run.py`

Chạy không cần PostgreSQL. Với mỗi ca:
- **B0:** `statistics.b0.ranking`.
- **B1:** `b1.ranking` (theo D-01).
- **B2:**
  - Tạo bản tóm tắt cố định bằng code từ snapshot, không dùng điểm B1:
    - Top-20 span lỗi: service, operation, evidence ID.
    - Top-20 mẫu log ERROR/exception: số lần xuất hiện ở W và ở B, evidence ID.
    - Đồ thị gọi: các cạnh caller → callee kèm số lời gọi.
    - Tóm tắt metric và K8s Events nếu có.
  - Gọi LLM **đúng một lần**:
    - Dùng cùng model với Synthesizer của Full, cùng trần 60.000 byte.
    - Yêu cầu trả JSON theo schema báo cáo của Full, thêm `ranked_services` gồm tối đa 5 service.
  - Kiểm citation bằng chính `validate_report` của Full, không có lượt sửa.
  - Danh sách xếp hạng là `ranked_services` của LLM, không bù bằng B1.
  - Lưu lượt gọi để chạy lại được.
- **Full:**
  - Gọi `investigate()` với gate rỗng.
  - Lưu lượt gọi LLM ra `datasets/runs/<case>/full-calls.json` để chạy lại được.
  - Danh sách xếp hạng = `root_cause.service` đứng đầu, sau đó các service của B1 theo thứ tự (bỏ trùng). Nếu `root_cause` null thì dùng nguyên ranking của B1, và đánh dấu ca đó.
- **AC@k:** so với service gốc trong nhãn.
- **Citation hợp lệ:** số evidence ID tồn tại và đúng scope chia cho tổng ID trích.

Xuất `datasets/results/results.csv` và `summary.md` gồm bảng theo cấu hình và theo độ khó, kèm cột ghi chú từng ca. Rubric điểm cơ chế được in sẵn để người dùng chấm tay.

### 5. Tập dev, tập test và việc khóa cấu hình (quyết định theo PLAN 10 và AGENTS.md)

- **Tập dev (2 ca):** paymentFailure, adHighCpu. Được dùng để chạy thử và sửa.
- **Tập test (4 ca):** cartFailure, adFailure, productCatalogFailure, paymentUnreachable.
- **Thứ tự:** chạy hai ca dev trước. Sau đó khóa code bằng một commit và ghi commit hash. Chỉ khi đó mới thu và chạy các ca test.
- **Khi chạy ca test:** không sửa gì nữa. Nếu buộc phải sửa lỗi chặn chạy, chạy lại mọi ca test và ghi lý do.
- **Bảng kết quả:** tách dev và test. Kết luận chỉ dựa trên test (4 ca), dev chỉ để minh họa.

### 6. Kích thước dữ liệu gửi LLM (quyết định của người viết, làm trên tập dev)

- **Vấn đề:** dữ liệu thật lớn hơn fixture nhiều. Full dễ chạm trần 60.000 byte input rồi dừng partial, khi đó Full trùng với B1.
- **Giữ nguyên:** các trần ngân sách theo PLAN 7.4 (12 lượt LLM, 20 tool, 60.000 byte, 5 phút).
- **Được phép thu gọn dữ liệu gửi đi:**
  - `get_trace` chỉ trả span lỗi và span trên đường đi tới span lỗi, tối đa 50 span.
  - Bỏ `process_tags` khỏi dữ liệu gửi LLM.
  - `synthesizer_repair` chỉ nhận ID đã có trong các phát hiện và bằng chứng đã kiểm, không nhận toàn bộ registry.
  - Overview chỉ gồm Top-10 service của B1.
- **Thời điểm:** làm trên tập dev, trước khi khóa.
- **Ghi nhận:** số ca Full partial do ngân sách được báo riêng trong bảng.

### 7. Điểm cơ chế (quyết định của người viết)

- Chỉ chấm cho Full, vì B0 và B1 không sinh mô tả cơ chế.
- Bảng ghi đây là cột riêng của Full, không so giữa các cấu hình.
- So sánh giữa cấu hình dùng AC@k.

### 8. Thứ tự làm

| Bước | Việc | Thời gian ước tính |
| --- | --- | --- |
| 1 | discover | 30 phút |
| 2 | inject + export | 2 giờ |
| 3 | eval (B0, B1, Full) | 1 giờ |
| 3b | B2: bản tóm tắt, prompt, chạy và kiểm citation | 1–1,5 giờ |
| 4 | Thu và chạy 2 ca dev cho cả 4 cấu hình, thu gọn dữ liệu gửi LLM, sửa lỗi; khóa commit (gồm cả prompt B2) | 1,5 giờ |
| 5 | Thu và chạy 4 ca test | 2,7 giờ |
| 6 | Chấm tay và hoàn thiện bảng | 1 giờ |

Test: mỗi hàm chuẩn hóa có test với mẫu JSON nhỏ. Test không gọi cụm.

## Để lại cho người làm

- Tên index, trường và metric cụ thể: lấy từ bước discover.
- Cách ánh xạ event sang service.
- Định dạng chi tiết của CSV.

## 9. Chế độ live GKE trong app (ưu tiên 2)

- **Module chung:** `shared/capture.py` chứa các hàm thu và chuẩn hóa Jaeger, OpenSearch, Prometheus và K8s Events. `scripts/experiment/export.py` cũng gọi các hàm này, nên thực nghiệm và app dùng đúng một đường thu.
- **Cấu hình:** URL các kho (port-forward trên loopback), tên index và metric lấy từ `.env` hoặc `datasets/experiment-config.json` do `discover.py` tạo. API không nhận URL, PromQL hay truy vấn từ người dùng.
- **API:** `POST /api/incidents/{id}/investigations` nhận thêm `source="gke_live"` kèm `window`/`baseline`, thay cho `snapshot`. API chỉ xếp hàng, không tự thu.
- **Worker:**
  1. Thu dữ liệu.
  2. Kiểm tra bằng đúng `SnapshotAnalysisInput`.
  3. Ghi đè `input_snapshot` của investigation bằng bản thu, để đóng băng.
  4. Chạy B1 và agent như với snapshot.

  Replay dùng bản thu đã lưu, không thu lại. Nguồn nào lỗi thì để `null` và ghi gap `source_unavailable:<nguồn>`, không coi là bằng chứng lỗi ứng dụng.
- **Giới hạn:** tối đa 500 trace mỗi cửa sổ, 5.000 log, toàn bộ bản thu không quá 10 MB. Vượt giới hạn thì cắt có ghi gap.
- **UI:** chọn nguồn "GKE live" hoặc "Snapshot", nhập W/B theo giờ Asia/Ho_Chi_Minh. Tiến trình hiện bước "thu dữ liệu".
- **Health:** `/api/health` báo từng nguồn reachable/unavailable.

## 10. Trang kết quả thực nghiệm (ưu tiên 3)

- `eval/run.py` ghi `datasets/results/results.json`.
- API chỉ đọc `GET /api/experiments/results` trả nội dung file đó, có kiểm tra đăng nhập.
- **Trang `/results`** gồm:
  - Bảng theo cấu hình: AC@1, AC@3, Avg@5, citation hợp lệ, token trung bình, thời gian trung bình, tỉ lệ partial.
  - Bảng theo độ khó.
  - Bảng từng ca: đáp án, Top-3 của từng cấu hình, đúng/sai.
  - Dòng ghi chú "6 ca, kết quả chỉ báo; dev tách khỏi test".
- Không vẽ biểu đồ phức tạp.

## 11. Sơ đồ service (ưu tiên 4, nếu còn giờ)

- Vẽ SVG thuần từ `graph` của `/api/investigations/{id}/correlation`, không thêm thư viện.
- Nút là service, tô màu theo điểm B1. Cạnh có span lỗi tô đỏ.
- Bấm vào nút hoặc cạnh thì mở bằng chứng đầu tiên của nó.

