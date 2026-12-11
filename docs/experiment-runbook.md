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
.\.venv\Scripts\python.exe -B -m eval.run --split dev --runs 3     # 4 cấu hình; B2/Full-Routed chạy 3 lần
```

Mặc định chạy đủ 4 cấu hình: baseline B0, B1, B2 và **Full-Routed (phương pháp của đề tài)**. `--runs N` (1–5) cho các cấu hình có LLM chạy N lần trên cùng snapshot đã đóng băng, để đo độ dao động giữa các lần gọi LLM; không cần bật cluster. B0/B1 tất định nên chỉ chạy 1 lần. Bảng ghi AC@1/AC@3/Avg@5 dạng trung bình ± độ lệch chuẩn giữa các lần chạy, cột *Lần* là số lần chạy. Lần 1 lưu ở `datasets/runs/<ca>/<cấu hình>-calls.json`, các lần sau ở `<cấu hình>-run<N>-calls.json`. Tốn quota gấp N lần: với 2 ca dev, `--runs 1` là 4 phiên LLM (2 B2 + 2 Full-Routed), `--runs 3` là 12 phiên. Rẻ nhất: `--configs B0,B1,Full-Routed` chỉ tốn 1 phiên LLM mỗi ca.

Trong lúc chạy dev, chỉ sửa code hoặc prompt; ngưỡng và trọng số B1 giữ nguyên. Sửa xong thì chạy lại dev. Sau đó khóa cấu hình:

```powershell
git add -A; git commit -m "freeze: experiment A configuration"; git tag experiment-a-freeze
```

Ghi lại commit hash. Từ đây không sửa `shared/`, `backend/agents.py`, `backend/llm.py`, `eval/b2.py`, `eval/cases.py`.

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --split test --runs 3    # cùng 4 cấu hình và cùng số lần chạy như dev
```

Tập test phải chạy cùng cấu hình và cùng `--runs` đã dùng lúc khóa, gồm cả Full-Routed. Chọn phương pháp chính sau khi xem kết quả test là không hợp lệ.

## 3. Chấm điểm cơ chế (B2 và Full-Routed)

Nhãn cơ chế chỉ nằm phía eval (`eval/cases.py`, trường `mechanism`), không có trong công cụ hay prompt của agent. Người chấm đọc `datasets/runs/<ca>/<B2|Full-Routed>-report.json`, tra từng evidence ID được trích trong snapshot, rồi chấm theo rubric:

- **2 — đúng:** `root_cause.service` đúng service gốc **và** `mechanism`/`text` nêu đúng loại cơ chế của nhãn (ví dụ: request bị lỗi/bị từ chối/không kết nối được, khác với chậm hoặc bão hòa CPU/bộ nhớ) **và** ít nhất một evidence ID trích cho root_cause thật sự thể hiện cơ chế đó (span lỗi với thông điệp lỗi, log lỗi, metric tài nguyên tăng ở W so với B).
- **1 — đúng một phần:** đúng service nhưng cơ chế mơ hồ/sai một nửa, hoặc evidence trích cho root_cause không thể hiện cơ chế; hoặc root_cause sai/null nhưng cơ chế đúng được nêu ở `alternatives`/`summary` kèm evidence đúng.
- **0 — sai:** root_cause null hoặc sai service, và cơ chế đúng không xuất hiện ở đâu trong báo cáo.

Evidence ID hợp lệ chưa đủ: phải kiểm tra nội dung bằng chứng hỗ trợ đúng điều được khẳng định. Ghi người chấm, ngày và một dòng lý do cho mỗi điểm vào `datasets/results/manual_scores.json` và nhật ký chấm của bạn.

Ghi điểm vào `datasets/results/manual_scores.json` (file cũ có số đứng riêng là điểm của pipeline Full cũ, không còn được tính):

```json
{"paymentFailure": {"B2": 2, "Full-Routed": 2}, "adHighCpu": {"B2": 0, "Full-Routed": 1}}
```

Khi chạy với `--runs N`, chấm báo cáo của lần chạy 1 (`<cấu hình>-report.json`); điểm đó áp cho cả nhóm.

Sau đó gộp điểm vào bảng:

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --summarize-only
```

Kết quả nằm trong `datasets/results/results.json`, `results.csv` và `summary.md`. Trang `/results` của app đọc `results.json`.

## 4. Độ đo chất lượng báo cáo (chốt trước khi chạy test)

Tính tự động cho B2 và Full-Routed, không gọi LLM; B0/B1 để trống. `--rescore` tính lại từ `datasets/runs/<ca>/`.

| Cột | Định nghĩa |
|---|---|
| Citation | Tỉ lệ evidence ID trong bản nháp đầu tồn tại trong registry và thuộc W/B (đã có) |
| Removed | Tỉ lệ claim (root_cause, propagation, alternatives) của bản nháp đầu bị `validate_report` gỡ |
| Root types | Số loại nguồn telemetry mà root_cause cuối cùng trích (template tính theo lineage); 0 khi không có root |
| Propagation | Tỉ lệ claim propagation của bản nháp đầu đi theo một cạnh gọi có thật và trích ít nhất 1 span lỗi trong W |
| AC@1/1K tok | AC@1 của nhóm chia cho (token trung bình / 1000); chỉ mang tính chỉ báo với 6 ca |

## 5. Full-Routed

Full-Routed là phương pháp của đề tài; so sánh với baseline B0, B1 (không LLM) và B2 (một lượt LLM), cùng snapshot và model (`single_groq`). Sau bước lập giả thuyết, một lượt LLM `router` chọn bước tiếp theo: `trace` hoặc `context` trên một giả thuyết, `replan` (tối đa 1 lần) hoặc `synthesize`. Tối đa 6 quyết định; hết ngân sách thì tự chuyển sang tổng hợp. Lựa chọn không hợp lệ hoặc lặp lại thì lấy bước chưa chạy kế tiếp (ghi `router_fallback` vào gaps). Các quyết định nằm ở `budget.router_decisions` trong report. Khi đã có giả thuyết được xác nhận (≥ 2 bằng chứng, ≥ 2 loại nguồn, 1 trong W, không bị bác bỏ), code dừng và tổng hợp ngay, không hỏi router (`router_stopped_confirmed`). Router nhận thêm `error_frontier` và tối đa 3 cạnh có lỗi tăng (`growing_links`) làm gợi ý. Mỗi bước trace gọi `get_neighbors(service)`: các cạnh gọi vào (upstream) và gọi ra (downstream) của service đang xét, kèm số call, số lỗi ở W/B và evidence ID, cạnh có lỗi tăng xếp trước. Bảng kết quả có cột Fallback B1 (tỉ lệ ca Full-Routed không tự kết luận) và AC@1 self (n) (AC@1 trên các ca tự kết luận).

Lời gọi lưu ở `datasets/runs/<ca>/Full-Routed-*.json`.

**Hiệu chỉnh trên dev:** Sau lần chạy dev đầu tiên, Full-Routed được chỉnh **2 vòng** trên dev rồi chốt (tag `experiment-a-freeze`): (1) mỗi giả thuyết chỉ nói về lỗi của chính một service, agent chấm "supports" khi chính service đó lỗi trong W; (2) chỉ được "refutes" khi dữ liệu đang xem kiểm được đúng cơ chế (trace không bác giả thuyết CPU/RAM), và báo cáo thiếu danh sách rỗng được điền `[]` trước khi kiểm schema. Lần 1 agent tự kết luận đúng 1/2 ca dev, sau vòng 1 là 0/2, sau vòng 2 là 2/2. Hai ca dev vì vậy không còn là dữ liệu độc lập; chỉ tập test (chạy một lần sau khi chốt) mới dùng để báo cáo kết quả.

**Thu tập test (09/12/2026):** hợp lệ `paymentUnreachable`, `cartFailure`; bị loại `adFailure` (2 span lỗi ở `ad` < `MIN_FAULT_ERRORS` = 3) và `productCatalogFailure` (0 span lỗi, cả lần thu lại sau khi restart product-catalog). Ngưỡng giữ nguyên.

**Full-Routed-v2 (10/12/2026, tag `experiment-b-freeze`):** cùng phiên Full-Routed, thêm luật tất định ở `eval/anchor.py`: service gốc cuối = hạng 1 của B1, trừ khi hạng 1 của B1 không có kết quả *supports* nào và service của agent là giả thuyết đã xác nhận (hoặc hạng 1 của B1 bị *refutes*); service agent bị bác giữ hạng 2. Không thêm lượt LLM hay token (`python -B -m eval.run --derive-v2` tính lại từ báo cáo đã lưu). v2 được thiết kế sau khi xem paymentUnreachable, nên trên 4 ca cũ (`V2_DEV_CASES`) kết quả v2 nằm ở tập `v2-dev`, không phải kết quả test. Chỉ các ca thu sau tag này mới là test của v2.

**Giới hạn (ghi vào luận văn):** không chạy thực nghiệm cắt bớt thành phần (thứ tự cố định thay router, bỏ manh mối đồ thị, bỏ validator) vì quota LLM có hạn, nên chưa tách riêng được đóng góp của router, đồ thị và validator. Cột *Removed* cho biết validator đã gỡ bao nhiêu phát biểu không có căn cứ khỏi bản nháp của Full-Routed.


## Lưu dữ liệu trên GCS

`datasets/` không vào Git. Để không mất dữ liệu khi hỏng máy, sao nó lên một bucket GCS riêng bằng `deploy/scripts/storage.ps1` (nhánh `storage-gcs`/`deploy/k8s-helm`). Cần `gcloud auth login` bằng tài khoản có quyền trên project của cụm `depgraph-pilot`; script luôn truyền `--project`, không cần `gcloud config set project`.

- `init`: tạo bucket `<project>-cloudrca-data` (ghi đè bằng `$env:CLOUDRCA_BUCKET`) ở `us-central1`, lớp Standard, `--uniform-bucket-level-access`, `--public-access-prevention`, bật versioning. Chạy lại không sao.
- `push`: `gcloud storage rsync datasets gs://BUCKET/datasets --recursive`, không có `--delete-unmatched-destination-objects`, nên file xóa ở máy vẫn còn trong bucket. Bỏ qua `.env*`, `.local/`, `*.pem|key|p12|pfx` và file JSON tên chứa credential/secret/service-account. Thư mục khác: `-Datasets <đường dẫn>` hoặc `$env:CLOUDRCA_DATASETS` (cần khi chạy từ worktree, vì `datasets/` chỉ có ở bản checkout chính).
- `pull`: rsync ngược về `datasets/`, không xóa file local.
- `backup-db`: nếu cụm có node và `cloudrca-postgres-0` đang Running, chạy `pg_dump -Fc` trong pod (mật khẩu lấy từ biến môi trường của container, không in ra), kiểm bằng `pg_restore -l`, rồi đẩy lên `gs://BUCKET/db-backups/<UTC>.dump`. Cụm 0 node hoặc CloudRCA đã về 0: báo và thoát mã 2, không tự bật cụm. Nên chạy trước `down.ps1` nếu phiên vừa tạo sự cố mới.

Chi phí: khoảng 140 MB (151 file, 12/2026), dưới 0,01 USD/tháng; versioning giữ bản cũ khi file bị ghi đè nên dung lượng tăng chậm theo số lần sửa. `labels/` là ground truth: bucket phải private, không cấp quyền `allUsers`, và agent/worker không được đọc bucket.

## Ghi chú

- Export ngay sau khi tắt cờ: Kubernetes chỉ giữ event khoảng 1 giờ.
- `datasets/snapshots/`, `datasets/runs/` và `datasets/labels/` không commit. Nhãn ở đó chỉ dùng để chấm điểm.
- Snapshot đã che tên cờ (`[REDACTED_LABEL]`) và các khóa `feature_flag.*`. Lớp gửi LLM che thêm lần nữa.
- Kết luận chỉ mang tính chỉ báo: 6 ca, không kiểm định thống kê. `--runs` chỉ đo độ dao động của LLM trên cùng snapshot, không thay cho việc có thêm ca.

**Thu và chạy test2 (10/12/2026):** cụm bật 21:25Z ngày 9/12, tắt 01:27Z. Đo thử nhanh ca hạ tầng bị bỏ vì khoảng B của phép đo thử rơi vào lúc cụm vừa khởi động; thay vào đó cả 5 ca được thu và tiêu chí đã commit (707f277) quyết định. Hợp lệ: productCatalogLockContention, emailMemoryLeak, adScaleZero, cartCpuThrottle. Loại: recommendationOOM (giới hạn 30Mi không gây OOMKill; 11 sự kiện k8s đều Normal; span 3 so với 22, trên ngưỡng 10%). recommendationCacheFailure đã bị bỏ từ lúc đo thử trước đó. Lần chạy eval đầu tiên quên đặt `CLOUDRCA_ENV_FILE` nên B2/Full-Routed không gọi LLM nào (0 token, 0 lượt); không có đầu ra mô hình nào được xem, nên chạy lại một lần với profile `single_groq`. Đây là lần chạy duy nhất có LLM trên test2.

**Chấm tay mù (10/12/2026):** `python -B -m eval.blind export` tạo `docs/cham-tay/phieu-cham-mu.md` (16 báo cáo B2/Full-Routed của 8 ca, mã R01–R16 xếp ngẫu nhiên, chỉ giữ các trường cả hai cấu hình đều có; các dòng khoảng trống do pipeline sinh ra được ẩn) và `docs/cham-tay/diem.csv`. Khoá mã → (ca, cấu hình) nằm ở `.local/blind-key.json`, ngoài Git; chỉ mở sau khi chấm xong. Chấm xong chạy `python -B -m eval.blind import` rồi `python -B -m eval.run --summarize-only`. Che mù không hoàn hảo: văn bản do chính model viết đôi khi nhắc thuật ngữ của B1 (ví dụ `E_own`), nên có thể đoán được báo cáo của tác tử. Điểm cũ của 2 ca dev (khoá `Full`, chấm không mù) bị thay bằng điểm mù khi import.

**Ablation validator (10/12/2026):** `python -B -m eval.ablation` so bản nháp đầu của synthesizer với báo cáo cuối của Full-Routed đã lưu (8 ca), ghi `datasets/results/ablation.md`/`.json`; không gọi LLM.

**Full-Routed-v3 và test3 (10/12/2026, tag `experiment-c-freeze`):** v3 là một phiên tác tử riêng (`--configs Full-Routed-v3`), khác Full-Routed ở 3 điểm: (1) coordinator nhận thêm `anomaly_candidates` (`backend/candidates.py`: service im lặng trong W kèm thay đổi của chính nó, sự kiện k8s Warning, RAM/CPU ≥ 1,5× B, độ trễ tự thân p95 ≥ 2× B), và giả thuyết luôn gồm hạng 1 của B1 cùng các ứng viên đó; (2) mỗi giả thuyết được kiểm ít nhất 1 lần trước khi được dừng vì đã xác nhận, ứng viên được kiểm bằng log/metric/sự kiện trước; (3) xếp hạng cuối theo `eval/anchor.py v3_rank`: ứng viên nằm *phía dưới* hạng 1 của B1 trên đồ thị gọi thay hạng 1 nếu được *supports* hoặc có tín hiệu mạnh (im lặng/Warning) và không bị *refutes*. v3 được thiết kế sau khi xem test2, nên 8 ca cũ là dữ liệu phát triển (`v3-dev`); chạy thử trực tiếp 2 ca (emailMemoryLeak, adScaleZero), cả 2 đúng hạng 1, khoảng 46K token. Giới hạn: phần chữ của báo cáo vẫn do synthesizer viết nên có thể nêu nguyên nhân gốc khác thứ hạng của v3. Ca test3 và tiêu chí chốt cùng tag: failedReadinessProbe (cart, sự kiện Warning hoặc vắng mặt), adManualGc (ad, p95), recommendationScaleZero (recommendation, vắng mặt), productCatalogCpuThrottle (product-catalog, giới hạn CPU 1m, p95).
