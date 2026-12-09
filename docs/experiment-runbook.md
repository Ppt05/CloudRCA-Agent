# Runbook thực nghiệm A (6 ca × 1 lần)

Mọi lệnh chạy bằng PowerShell, từ thư mục gốc repo, trên máy đã đăng nhập `gcloud`/`kubectl`.
Agent chỉ đọc dữ liệu đã export; chỉ bạn bật/tắt cờ.

## 0. Chuẩn bị (một lần)

```powershell
$ctx = "gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot"
kubectl --context $ctx -n depgraph-lab get svc   # xác nhận tên service của Jaeger/OpenSearch/Prometheus
```

Mở 3 cửa sổ PowerShell riêng cho port-forward. Đổi tên service nếu lệnh `get svc` ở trên cho tên khác.

Trên `depgraph-lab`, service Jaeger tên là `jaeger` (không phải `jaeger-query`).

```powershell
kubectl --context $ctx -n depgraph-lab port-forward svc/jaeger 16686:16686
kubectl --context $ctx -n depgraph-lab port-forward svc/opensearch 9200:9200
kubectl --context $ctx -n depgraph-lab port-forward svc/prometheus 9090:9090
```

Dò cụm và tạo file cấu hình nháp:

```powershell
.\.venv\Scripts\python.exe -B -m scripts.experiment.discover --context $ctx
```

Tiếp theo, mở `datasets/experiment-config.json` và kiểm tra ba nhóm trường dựa trên danh sách mà discover in ra:

- **`log_fields`:** đường dẫn trường trong document log. Khóa chứa dấu chấm như `resource.service.name` vẫn dùng được.
- **`metric_queries` và `metric_service_label`:** nhãn đang dùng để lấy tên service. Thường là `container`.
- **`jaeger_url`:** thường là `http://127.0.0.1:16686/jaeger/ui`. Nếu `/api/services` trả 404 thì bỏ phần `/jaeger/ui`.

Ghi lại tên ConfigMap flagd và data key mà discover in ra, rồi đặt vào biến:

```powershell
$cm = "<tên ConfigMap flagd>"; $key = "<data key, ví dụ demo.flagd.json>"
```

Đối chiếu `eval/cases.py` với danh sách service Jaeger. Mỗi `root_service` phải trùng đúng một tên. Với `paymentFailure`, variant phải có `100%`.

## 1. Lịch chạy một ca

| Bước | Thời điểm | Lệnh |
|---|---|---|
| Bật cờ | T | `inject --case <ca> --on` |
| Tắt cờ | T + 11 phút | `inject --case <ca> --off` |
| Export | ngay sau khi tắt | `export --case <ca>` |
| Ca tiếp theo | ≥ lúc tắt + 30 phút | |

Vì sao có các mốc này:

- **W** = [T, T+10 phút) và **B** = [T−20, T−10 phút).
- Tắt sau 11 phút để W nằm trọn trong lúc lỗi.
- Chờ 30 phút giữa hai ca để B của ca sau sạch.

```powershell
$ca = "paymentFailure"
.\.venv\Scripts\python.exe -B -m scripts.experiment.inject --case $ca --on --configmap $cm --key $key
# ... chờ 11 phút ...
.\.venv\Scripts\python.exe -B -m scripts.experiment.inject --case $ca --off --configmap $cm --key $key
.\.venv\Scripts\python.exe -B -m scripts.experiment.export --case $ca
```

Export in ra `counts`, `gaps` và `valid`. Hai trường hợp cần xử lý:

- **`valid=false`, lý do `no_spans_in_W`:** xem lại port-forward hoặc giờ, rồi export lại.
- **Cảnh báo `baseline_contains_errors`:** ghi vào PROGRESS và chạy lại ca sau 30 phút.

Thứ tự chạy, mỗi ca khoảng 41 phút, tổng khoảng 4 giờ:

1. paymentFailure (dev)
2. adHighCpu (dev)
3. cartFailure (test)
4. adFailure (test)
5. productCatalogFailure (test)
6. paymentUnreachable (test)

## 2. Dev → khóa → test

`eval.run` chỉ đọc key LLM khi có `CLOUDRCA_ENV_FILE`. Thực nghiệm bắt buộc dùng profile `single_groq` (D-02). Đặt hai biến này một lần trong cửa sổ PowerShell:

```powershell
$env:CLOUDRCA_ENV_FILE = (Resolve-Path .env).Path
$env:CLOUDRCA_LLM_PROFILE = "single_groq"
```

- Groq gói miễn phí giới hạn 8.000 token mỗi phút. Khi gặp 429, mỗi lượt gọi chờ theo `retry-after` hoặc `x-ratelimit-reset-tokens`, tối đa 60 giây mỗi lần và 4 lần. Lượt chờ không tính vào trần 12 lượt gọi.
- Một phiên eval có trần 900 giây; muốn đổi thì đặt `CLOUDRCA_SESSION_SECONDS`. App vẫn giữ trần 300 giây.

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --split dev --runs 3     # 8 cấu hình; 6 cấu hình có LLM chạy 3 lần
```

Mặc định chạy đủ 8 cấu hình: B0, B1, B2, **Full-Routed (phương pháp chính)** và 4 ablation của nó (Full, Full-Routed-NoGraph, Full-Routed-NoValidator, Single-Agent; xem mục 5). `--runs N` (1–5) cho các cấu hình có LLM chạy N lần trên cùng snapshot đã đóng băng, để đo độ dao động giữa các lần gọi LLM; không cần bật cluster. B0/B1 tất định nên chỉ chạy 1 lần. Bảng ghi AC@1/AC@3/Avg@5 dạng trung bình ± độ lệch chuẩn giữa các lần chạy, cột *Lần* là số lần chạy. Lần 1 lưu ở `datasets/runs/<ca>/<cấu hình>-calls.json`, các lần sau ở `<cấu hình>-run<N>-calls.json`. Tốn quota gấp N lần: với 2 ca dev và `--runs 3` là 2 × 6 × 3 = 36 phiên LLM (B2 khoảng 1–2 lượt gọi, mỗi phiên agent tới 12 lượt). Chỉ chạy một phần thì dùng `--configs`, ví dụ `--configs B0,B1,Full-Routed`.

Trong lúc chạy dev, chỉ sửa code hoặc prompt; ngưỡng và trọng số B1 giữ nguyên. Sửa xong thì chạy lại dev. Sau đó khóa cấu hình:

```powershell
git add -A; git commit -m "freeze: experiment A configuration"; git tag experiment-a-freeze
```

Ghi lại commit hash. Từ đây không sửa `shared/`, `backend/agents.py`, `backend/llm.py`, `eval/b2.py`, `eval/cases.py`.

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --split test --runs 3    # cùng 8 cấu hình và cùng số lần chạy như dev
```

Tập test phải chạy cùng cấu hình và cùng `--runs` đã dùng lúc khóa, gồm cả Full-Routed. Chọn phương pháp chính sau khi xem kết quả test là không hợp lệ.

## 3. Chấm điểm cơ chế (B2 và các cấu hình agent)

Nhãn cơ chế chỉ nằm phía eval (`eval/cases.py`, trường `mechanism`), không có trong công cụ hay prompt của agent. Người chấm đọc `datasets/runs/<ca>/<B2|Full>-report.json`, tra từng evidence ID được trích trong snapshot, rồi chấm theo rubric:

- **2 — đúng:** `root_cause.service` đúng service gốc **và** `mechanism`/`text` nêu đúng loại cơ chế của nhãn (ví dụ: request bị lỗi/bị từ chối/không kết nối được, khác với chậm hoặc bão hòa CPU/bộ nhớ) **và** ít nhất một evidence ID trích cho root_cause thật sự thể hiện cơ chế đó (span lỗi với thông điệp lỗi, log lỗi, metric tài nguyên tăng ở W so với B).
- **1 — đúng một phần:** đúng service nhưng cơ chế mơ hồ/sai một nửa, hoặc evidence trích cho root_cause không thể hiện cơ chế; hoặc root_cause sai/null nhưng cơ chế đúng được nêu ở `alternatives`/`summary` kèm evidence đúng.
- **0 — sai:** root_cause null hoặc sai service, và cơ chế đúng không xuất hiện ở đâu trong báo cáo.

Evidence ID hợp lệ chưa đủ: phải kiểm tra nội dung bằng chứng hỗ trợ đúng điều được khẳng định. Ghi người chấm, ngày và một dòng lý do cho mỗi điểm vào `datasets/results/manual_scores.json` và nhật ký chấm của bạn.

Ghi điểm vào `datasets/results/manual_scores.json` (số đứng riêng = chỉ chấm Full, như file cũ):

```json
{"paymentFailure": {"B2": 2, "Full": 1}, "adHighCpu": {"B2": 0, "Full": 1}}
```

Khi chạy với `--runs N`, chấm báo cáo của lần chạy 1 (`<cấu hình>-report.json`); điểm đó áp cho cả nhóm.

Sau đó gộp điểm vào bảng:

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --summarize-only
```

Kết quả nằm trong `datasets/results/results.json`, `results.csv` và `summary.md`. Trang `/results` của app đọc `results.json`.

## 4. Độ đo chất lượng báo cáo (chốt trước khi chạy test)

Tính tự động cho B2 và mọi cấu hình agent, không gọi LLM; B0/B1 để trống. `--rescore` tính lại từ `datasets/runs/<ca>/`.

| Cột | Định nghĩa |
|---|---|
| Citation | Tỉ lệ evidence ID trong bản nháp đầu tồn tại trong registry và thuộc W/B (đã có) |
| Removed | Tỉ lệ claim (root_cause, propagation, alternatives) của bản nháp đầu bị `validate_report` gỡ |
| Unsupported | Tỉ lệ claim trong báo cáo cuối mà `validate_report` sẽ gỡ. Khi validator bật thì gần 0; với Full-Routed-NoValidator đây là số phát biểu không có căn cứ tới tay người đọc (RQ4) |
| Root types | Số loại nguồn telemetry mà root_cause cuối cùng trích (template tính theo lineage); 0 khi không có root |
| Propagation | Tỉ lệ claim propagation của bản nháp đầu đi theo một cạnh gọi có thật và trích ít nhất 1 span lỗi trong W |
| AC@1/1K tok | AC@1 của nhóm chia cho (token trung bình / 1000); chỉ mang tính chỉ báo với 6 ca |

## 5. Full-Routed (phương pháp chính) và 4 ablation

Full-Routed là phương pháp chính của đề tài. Full là ablation: cùng snapshot, model (`single_groq`), tool, ngân sách và `validate_report`, chỉ khác cách điều phối (thứ tự cố định, không có router). Sau bước lập giả thuyết, một lượt LLM `router` chọn bước tiếp theo: `trace` hoặc `context` trên một giả thuyết, `replan` (tối đa 1 lần) hoặc `synthesize`. Tối đa 6 quyết định; hết ngân sách thì tự chuyển sang tổng hợp. Lựa chọn không hợp lệ hoặc lặp lại thì lấy bước chưa chạy kế tiếp (ghi `router_fallback` vào gaps). Các quyết định nằm ở `budget.router_decisions` trong report. Khi đã có giả thuyết được xác nhận (≥ 2 bằng chứng, ≥ 2 loại nguồn, 1 trong W, không bị bác bỏ), code dừng và tổng hợp ngay, không hỏi router (`router_stopped_confirmed`). Router nhận thêm `error_frontier` và tối đa 3 cạnh có lỗi tăng (`growing_links`) làm gợi ý. Mỗi bước trace gọi `get_neighbors(service)`: các cạnh gọi vào (upstream) và gọi ra (downstream) của service đang xét, kèm số call, số lỗi ở W/B và evidence ID, cạnh có lỗi tăng xếp trước. Bảng kết quả có cột Fallback B1 (tỉ lệ ca Full/Full-Routed không tự kết luận) và AC@1 self (n) (AC@1 trên các ca tự kết luận).

Bốn ablation dưới đây chỉ dùng khi chạy eval (app không đổi). Mỗi cái giống Full-Routed ở snapshot, model (`single_groq`), công cụ và ngân sách (12 lượt LLM, 30 lượt công cụ, 90 KB input, tối đa 6 bước), chỉ bỏ hoặc đổi đúng một phần:

| Cấu hình | Khác Full-Routed ở đâu | Trả lời câu hỏi |
|---|---|---|
| Full | Thứ tự cố định coordinator → trace → logs → (re-plan) → synthesizer, không có router | Router đóng góp bao nhiêu |
| Full-Routed-NoGraph | Agent không thấy `error_frontier`, `growing_links`, không gọi `get_neighbors`; prompt bỏ câu về đồ thị. Validator giữ nguyên (vẫn kiểm lan truyền theo cạnh gọi) | Manh mối đồ thị đóng góp bao nhiêu |
| Full-Routed-NoValidator | Bản nháp của synthesizer chỉ được kiểm schema (một lượt sửa schema), không gỡ citation sai, ngoài W, metric không tăng hay lan truyền không khớp | RQ4: kiểm citation bằng code gỡ được bao nhiêu phát biểu không có căn cứ (cột Unsupported) |
| Single-Agent | Một vai trò LLM (`single`) tự chọn bước `trace`/`context` trên một service, đọc cùng các khung quan sát (trace + neighbors; log, template, metric, k8s) và tự viết báo cáo; cùng trần 6 bước và cùng validator, một lượt sửa | RQ3: nhiều vai trò có hơn một agent không |

Tất cả nằm trong lệnh chạy mặc định; lời gọi lưu ở `datasets/runs/<ca>/<cấu hình>-calls.json`. Nhãn đáp án không đi vào prompt hay input của bất kỳ cấu hình nào (`tests/test_ablations.py`).


## Ghi chú

- Export ngay sau khi tắt cờ: Kubernetes chỉ giữ event khoảng 1 giờ.
- `datasets/snapshots/`, `datasets/runs/` và `datasets/labels/` không commit. Nhãn ở đó chỉ dùng để chấm điểm.
- Snapshot đã che tên cờ (`[REDACTED_LABEL]`) và các khóa `feature_flag.*`. Lớp gửi LLM che thêm lần nữa.
- Kết luận chỉ mang tính chỉ báo: 6 ca, không kiểm định thống kê. `--runs` chỉ đo độ dao động của LLM trên cùng snapshot, không thay cho việc có thêm ca.
