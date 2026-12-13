# CloudRCA-Agent

**Phân tích nguyên nhân gốc (RCA) cho sự cố microservice trên Kubernetes. Đồ thị phụ thuộc dẫn đường cho các agent LLM chỉ đọc, và mọi kết luận phải có bằng chứng kiểm chứng được.**

Hệ thống chụp trace, log, metric và Kubernetes events trong một cửa sổ sự cố thành snapshot đóng băng đã che nhãn. Từ snapshot, nó xếp hạng service nghi vấn bằng một heuristic tất định trên đồ thị gọi (B1; tổng hợp các tín hiệu đã dùng trong các nghiên cứu trước như TraceRCA, MicroHECL, MicroRank và mẫu log Drain, không phải thuật toán mới). Sau đó một **router LLM** dùng đồ thị gọi làm manh mối để điều phối agent trace và agent logs/context. Cuối cùng, một **validator tất định** gỡ mọi phát biểu không có bằng chứng hợp lệ. Môi trường thử là OpenTelemetry Demo trên GKE; lỗi được gây có kiểm soát bằng feature flag của flagd.

![Luồng hoạt động của CloudRCA-Agent](docs/assets/architecture.png)

<sub>Sơ đồ sinh từ [`docs/assets/build_diagram.py`](docs/assets/build_diagram.py) (SVG: [`architecture.svg`](docs/assets/architecture.svg)); dựng lại PNG bằng `node docs/assets/render_png.mjs`.</sub>

## Luồng hoạt động

| Bước | Ở đâu | Việc gì |
| --- | --- | --- |
| **D1–D3** | `frontend/app/page.tsx`, `backend/app.py`, `backend/worker.py` | Người dùng chọn một ca thực nghiệm thật, GKE live hoặc replay. API xếp investigation vào hàng đợi PostgreSQL, worker nhận việc (`FOR UPDATE SKIP LOCKED`). |
| **D4–D5** | `shared/capture.py` | Đọc Jaeger, OpenSearch, Prometheus và `kubectl get events` (chỉ đọc). Chuẩn hoá cửa sổ sự cố W và baseline B, che chuỗi nhãn đáp án và secret/email/IP, đóng băng thành snapshot. Mỗi quan sát có một evidence ID. |
| **D6** | `shared/b1.py`, `shared/trace_stats.py` | B0 đếm span lỗi. B1 tính `Σ wᵢ·chỉ số × (1 − λ·P_prop)` trên đồ thị gọi. Cả hai không dùng LLM. |
| **D7** | `backend/agents.py` | Top-5 của B1 cùng các manh mối đồ thị: *error frontier* (service có lỗi tăng mà không service nó gọi tăng lỗi) và các cạnh có lỗi tăng. Đây là gợi ý nơi điều tra, không phải bằng chứng. |
| **D8** | `backend/agents.py` (`investigate(..., routed=True)`) | Coordinator đặt tối đa 3 giả thuyết, mỗi giả thuyết nói về lỗi của chính một service. Router lần lượt chọn `trace`, `context`, `replan` (≤ 1 lần) hoặc `synthesize`, tối đa 6 quyết định. Code dừng ngay khi có giả thuyết đã xác nhận: ≥ 2 bằng chứng, ≥ 2 loại nguồn, có bằng chứng trong W, không bị bác bỏ. |
| **D9** | `backend/agents.py` (`validate_report`) | Synthesizer viết báo cáo (có 1 lượt sửa). Validator gỡ: citation không tồn tại hoặc ngoài W, metric không vượt đỉnh baseline, chuỗi lan truyền không khớp cạnh gọi quan sát được. Nếu không còn root cause, thứ hạng lấy từ Top-5 của B1. |
| **D10** | `/api/investigations/{id}/report`, `/api/evidence/{id}` | UI hiện kết luận, đường điều tra (giả thuyết, từng bước router), đồ thị gọi và evidence. Đáp án của ca chỉ hiện sau khi có kết luận. |
| **E1–E2** | `scripts/experiment/inject.py`, `export.py`, `eval/run.py` | Bật cờ lỗi, chụp snapshot, chạy B0 / B1 / B2 / Full-Routed, ghi `datasets/results`. Kết quả xem ở trang `/results`. |

## Agent và model

Agent chỉ dùng 10 công cụ đọc snapshot: `find_traces`, `get_trace`, `get_service_dependencies`, `get_neighbors`, `search_logs`, `get_log_templates`, `query_metric`, `get_k8s_context`, `get_k8s_events`, `get_evidence`. Agent không có shell, quyền ghi hay Secret.

| Vai trò | Demo (`demo_mixed`, mặc định) | Thực nghiệm (`single_groq`) |
| --- | --- | --- |
| Coordinator | Gemini | Groq · `openai/gpt-oss-120b` |
| Router | Groq · `openai/gpt-oss-120b` | như trên |
| Trace | Groq · `openai/gpt-oss-120b` | như trên |
| Logs / context | OpenRouter · `nvidia/nemotron-3.5-super-vl:free` | như trên |
| Synthesizer, B2 | OpenRouter · `nvidia/nemotron-3-ultra-550b-a55b:free` | như trên |

Ngân sách mỗi investigation: 5 phút, 12 lượt LLM, 30 lượt công cụ, 90.000 byte đầu vào.

Hết quota:
- Ở `demo_mixed`, khi Groq hết quota, lượt đó chuyển sang OpenRouter cùng model rồi tới Gemini; mỗi lần chuyển đều được ghi vào báo cáo.
- Ở `single_groq`, chế độ này tắt để giữ một model cho thực nghiệm.
- Hệ thống không bao giờ tự nâng gói trả phí.

## Chạy local

Cần Python 3.12+, Node.js 20+ và PostgreSQL 17 (chỉ cần binary).

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend; npm.cmd ci; npm.cmd run build; Set-Location ..
.\.venv\Scripts\python.exe -m scripts.demo
```

- Mở http://127.0.0.1:3000 và đăng nhập `demo@localhost`; mật khẩu sinh ngẫu nhiên nằm ở `.local/demo/login.json`.
- Dừng demo bằng `python -m scripts.demo --stop`.
- Key LLM đặt trong `.env`, chép từ `.env.example`, không commit.
- Không có key vẫn chạy được chế độ chỉ B1 và replay.

## Thực nghiệm

Quy trình chi tiết ở [docs/experiment-runbook.md](docs/experiment-runbook.md). Tóm tắt:

1. Port-forward Jaeger, OpenSearch, Prometheus của namespace `depgraph-lab`. Tạo `datasets/experiment-config.json`, mẫu là `datasets/experiment-config.example.json`.
2. Với mỗi ca:
   - bật cờ bằng `scripts.experiment.inject --on`;
   - sau 11 phút tắt bằng `--off`;
   - chụp ngay bằng `scripts.experiment.export`.

   Hai ca cách nhau ít nhất 30 phút để baseline sạch.
3. Chạy đánh giá:

```powershell
$env:CLOUDRCA_ENV_FILE = (Resolve-Path .env).Path; $env:CLOUDRCA_LLM_PROFILE = "single_groq"
.\.venv\Scripts\python.exe -B -m eval.run --split dev                                # B0, B1, B2, Full-Routed
.\.venv\Scripts\python.exe -B -m eval.run --split dev --configs B0,B1,Full-Routed    # rẻ nhất: 1 phiên LLM mỗi ca
.\.venv\Scripts\python.exe -B -m eval.run --summarize-only                           # tính lại bảng, không gọi LLM
```

Có 6 ca: 2 ca dev (`paymentFailure`, `adHighCpu`) và 4 ca test (`cartFailure`, `adFailure`, `productCatalogFailure`, `paymentUnreachable`).

Chỉ hiệu chỉnh trên dev. Cấu hình được chốt bằng tag `experiment-a-freeze`, sau đó tập test chạy đúng một lần.

Các chỉ số:
- AC@1, AC@3, Avg@5 (theo RCAEval);
- Citation, và *Removed*: tỉ lệ phát biểu bị validator gỡ;
- loại nguồn của bằng chứng, tỉ lệ chuỗi lan truyền khớp cạnh gọi;
- *Fallback B1* và *AC@1 self*: AC@1 chỉ tính các ca agent tự kết luận, để không tính công của B1 cho agent;
- token, thời gian.

### Kết quả hiện có (dev, cấu hình đã chốt, mỗi ca 1 lần)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Fallback B1 | AC@1 self (n) |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,00 | 1,00 | 0,60 | 0 | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | – | – |
| B2 | 0,00 | 0,50 | 0,40 | 6.343 | – | – |
| Full-Routed | 1,00 | 1,00 | 1,00 | 24.328 | 0% | 1,00 (2) |

### Tập test (chạy 1 lần trên cấu hình đã chốt; 2 ca hợp lệ, 2 ca bị loại, xem *Giới hạn*)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Giây TB/ca | Citation | Fallback B1 | AC@1 self (n) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,50 | 1,00 | 0,90 | 0 | 14 | – | – | – |
| B1 | 1,00 | 1,00 | 1,00 | 0 | 14 | – | – | – |
| B2 | 0,50 | 1,00 | 0,90 | 5.494 | 22 | 0,94 | – | – |
| Full-Routed | 0,50 | 1,00 | 0,90 | 21.930 | 175 | 1,00 | 0% | 0,50 (2) |

- **cartFailure** (đáp án: cart). Full-Routed kiểm cart bằng trace rồi log/metric, cả hai *supports*, router dừng vì giả thuyết đã xác nhận: kết luận *cart, lỗi kết nối Redis làm cart tự lỗi* (7 lượt LLM, 16.374 token). B2 cũng đúng: *cart, lỗi kết nối Redis*.
- **paymentUnreachable** (đáp án: checkout, vì checkout được cấu hình sai địa chỉ của payment). Full-Routed kiểm checkout (trace *supports*, log *inconclusive*) rồi frontend-proxy, hết ngân sách (11 lượt LLM, 27.485 token) và kết luận *payment, phân giải tên trả về danh sách địa chỉ rỗng*: cơ chế đúng (không tới được payment) nhưng quy cho service bị gọi thay vì service gọi, nên checkout xếp hạng 2. B2 sai theo cùng kiểu (*payment, timeout khi gọi Charge*). B1 xếp checkout hạng 1.

### Tập test bổ sung (test2: 4 ca hợp lệ, chạy 1 lần)

Lỗi độ trễ (khoá DB), bộ nhớ (email rò bộ nhớ tới crash), service biến mất (scale `ad` về 0) và CPU (giới hạn CPU của `cart`). Ca, tiêu chí hợp lệ và nhãn loại lỗi được commit trước khi thu; `recommendationOOM` bị loại vì không xảy ra OOMKill. Lần chạy đầu quên đặt `CLOUDRCA_ENV_FILE` nên không gọi LLM nào (0 token); lần chạy lại đúng cấu hình là lần chạy LLM duy nhất trên test2.

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Citation | Đúng loại lỗi |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,00 | 0,00 | 0,10 | 0 | – | – |
| B1 | 0,25 | 0,50 | 0,45 | 0 | – | – |
| B2 | 0,75 | 1,00 | 0,90 | 6.208 | 1,00 | 0,25 |
| Full-Routed | 0,25 | 0,50 | 0,45 | 18.349 | 1,00 | 0,00 |
| Full-Routed-v2 | 0,25 | 0,50 | 0,45 | 18.349 | 1,00 | 0,00 |

**Full-Routed-v2** là phương pháp chính phiên bản mới: cùng lượt chạy của Full-Routed (không thêm token), thêm một luật tất định (`eval/anchor.py`): giữ hạng 1 của B1 trừ khi tác tử có bằng chứng trực tiếp. Luật được chốt (tag `experiment-b-freeze`) trước khi thu test2. Trên 4 ca cũ nó là dữ liệu phát triển (`v2-dev`), không phải kết quả test.

### Gộp 6 ca test (2 test + 4 test2)

| Cấu hình | AC@1 | AC@3 | Avg@5 | Token TB/ca | Citation | Đúng loại lỗi |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 0,17 | 0,33 | 0,37 | 0 | – | – |
| B1 | 0,50 | 0,67 | 0,63 | 0 | – | – |
| B2 | 0,67 | 1,00 | 0,90 | 5.970 | 0,98 | 0,33 |
| Full-Routed | 0,33 | 0,67 | 0,60 | 19.542 | 1,00 | 0,33 |
| Full-Routed-v2 (chỉ test2, n = 4) | 0,25 | 0,50 | 0,45 | 18.349 | 1,00 | 0,00 |

### Ablation: bỏ validator (từ bản nháp đã lưu, 0 token, 8 ca)

Bản nháp gửi thẳng không qua validator: AC@1 0,62 (cuối 0,50, nhưng 3 bản nháp không nêu gốc nên rơi về B1); ID bằng chứng hợp lệ 100% ở cả hai; **46% phát biểu không có căn cứ sẽ được gửi đi** (8/8 báo cáo), chủ yếu chuỗi lan truyền không có cạnh gọi hoặc span lỗi trong W (chỉ 7% bước lan truyền của bản nháp hợp lệ). Chi tiết: `datasets/results/ablation.md`.

### Đọc kết quả thế nào

- **Không phương pháp nào thắng ở mọi loại lỗi.** Với lỗi lộ thành span lỗi (trả về, kết nối), B1 đúng 4/4 ca dev/test. Với lỗi mà service gốc *im lặng* hoặc chỉ chậm (crash, scale về 0, khoá DB), B1 xếp bên gọi lên đầu và chỉ đúng 1/4. LLM một lượt (B2) ngược lại: 1/2 trên test, 3/4 trên test2.
- **RQ1 (B1 có tốt hơn B0 không): có, nhưng chỉ với lỗi lộ thành span lỗi.** Gộp 6 ca test: 0,50 so với 0,17.
- **RQ2 (Full-Routed có tốt hơn B2 không): không.** Gộp 6 ca test: 0,33 so với 0,67, tốn khoảng 3 lần token. Tác tử đặt giả thuyết từ Top-5 của B1 nên *bị neo vào B1*: trên cả 4 ca test2 nó đồng ý với hạng 1 của B1, kể cả khi B1 sai. Vì vậy v2 ("tin B1") cũng không đổi được kết quả nào.
- **RQ3 (báo cáo có bám bằng chứng không): có, với điều kiện có validator.** Citation = 1,00 trên mọi tập; bỏ validator thì 46% phát biểu không có căn cứ được gửi đi. Nhưng có căn cứ chưa phải đúng: chỉ số tự động "đúng loại lỗi" chỉ 0,33, vì báo cáo thường gọi lỗi tài nguyên là lỗi trả về.
- **Hướng phát triển** (chưa thử, không hiệu chỉnh trên test2): cho tác tử đặt giả thuyết cả từ tín hiệu B1 không bắt được, như service biến mất khỏi trace, sự kiện k8s Warning, độ trễ và tài nguyên tự thân, thay vì chỉ xếp lại danh sách của B1.

Với 6 ca test, các con số trên chỉ mang tính chỉ báo. Bảng đầy đủ ở `datasets/results/summary.md` và trang `/results`. Bản nháp bài báo: [docs/bai-bao-nhap.md](docs/bai-bao-nhap.md).

## Triển khai lên Kubernetes

Phần triển khai nằm trong `deploy/` và `docs/k8s-runbook.md` (image mới nhất `v0.3.0`, build từ main cdc068b, có Full-Routed-v3 và đủ ca test4):
- `deploy/docker/`: Dockerfile cho api/worker và web;
- `deploy/helm/cloudrca/`: Helm chart cho namespace `cloudrca-app`: PostgreSQL có PVC, worker có Role chỉ đọc trong `depgraph-lab`, LLM key lấy từ Secret ngoài Git, NetworkPolicy default-deny;
- `deploy/scripts/`: bật/tắt cụm (`up.ps1`, `down.ps1`), build image, tạo Secret, kiểm RBAC, lưu dữ liệu lên GCS (`storage.ps1`).

Image được build từ code tại thời điểm build. Muốn cập nhật code đang chạy trên cụm, phải build lại image với tag mới rồi chạy `helm upgrade`.

### Lưu dữ liệu thực nghiệm trên GCS

`datasets/` (snapshot, nhãn, lượt chạy, kết quả) không vào Git, nên được sao lên một bucket riêng để không chỉ nằm trên một máy. Script `deploy/scripts/storage.ps1` (cần `gcloud auth login` trước):

```powershell
.\deploy\scripts\storage.ps1 init        # tạo bucket <project>-cloudrca-data một lần (private, có versioning)
.\deploy\scripts\storage.ps1 push        # datasets\ -> gs://.../datasets, không xóa gì trong bucket
.\deploy\scripts\storage.ps1 pull        # bucket -> datasets\, không xóa file local
.\deploy\scripts\storage.ps1 backup-db   # pg_dump PostgreSQL trên GKE -> gs://.../db-backups/ (chỉ khi cụm đang chạy)
```

Khoảng 140 MB, tốn dưới 0,01 USD/tháng (Standard, us-central1). `labels/` là đáp án nên bucket phải private; agent không đọc bucket. Chi tiết: `docs/experiment-runbook.md`, mục *Lưu dữ liệu trên GCS*.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
Set-Location frontend; npx.cmd tsc --noEmit; npm.cmd run test:unit; npm.cmd run test:e2e
```

## Cấu trúc thư mục

```text
backend/     FastAPI, worker, agent LangGraph (router, validator), LLM adapter, migrations
shared/      capture, snapshot, trace stats, B1, correlation, redaction
eval/        B2, đánh giá B0/B1/B2/Full-Routed/v2, loại lỗi, ablation validator
frontend/    Next.js: trang điều tra và /results
scripts/     launcher demo, smoke test, công cụ thực nghiệm (discover, inject, export)
datasets/    cấu hình capture và kết quả; snapshots/, runs/, labels/ không vào Git
docs/        runbook thực nghiệm, mô tả B1, nháp bài báo, sơ đồ
tests/       unittest + fixture tổng hợp
```

## Giới hạn đã biết

- **Quy mô nhỏ.** 8 ca hợp lệ (2 dev, 2 test, 4 test2) trên một hệ thống (OpenTelemetry Demo), mỗi ca chạy 1 lần. `recommendationCacheFailure` bị loại ở bước thử nhanh, `recommendationOOM` bị loại vì không xảy ra OOMKill. Kết quả chỉ mang tính chỉ báo và không có kiểm định thống kê.
- **Tập test2 được thêm sau lần chạy test đầu,** vì tập test chỉ còn 2 ca. Cấu hình phương pháp không đổi; ca, tiêu chí và nhãn loại lỗi chốt trước khi thu.
- **Hai ca dev không độc lập.** Sau lần chạy dev đầu, Full-Routed được chỉnh **2 vòng** trên dev rồi mới chốt:
  - vòng 1: giả thuyết nói về lỗi của chính một service;
  - vòng 2: chỉ được bác bỏ bằng dữ liệu kiểm được đúng cơ chế, và tự điền danh sách rỗng còn thiếu trong báo cáo.

  Số ca tự kết luận đúng qua các lần là 1/2, 0/2, 2/2. Kết quả chính phải lấy từ tập test.
- **Hai ca test bị loại.** Lần thu ngày 09/12/2026, bộ kiểm snapshot loại 2/4 ca test theo tiêu chí định trước (`no_fault_signal_in_W`: service gốc phải có ≥ 3 span lỗi trong W và nhiều hơn B). `adFailure` chỉ có 2 span lỗi ở `ad` (cờ của demo chỉ làm khoảng 1/10 lượt GetAds lỗi); `productCatalogFailure` không sinh lỗi nào ở `product-catalog` trong cả 2 lần thu, kể cả sau khi khởi động lại service. Ngưỡng không được hạ sau khi xem dữ liệu test. Tập test vì vậy còn 2 ca (`paymentUnreachable`, `cartFailure`).
- **Ablation hạn chế.** Chỉ có ablation validator, tính từ bản nháp đã lưu. Vì quota LLM có hạn, chưa có thực nghiệm thay router bằng thứ tự cố định hay bỏ manh mối đồ thị.
- **Chỉ số đúng loại lỗi thô.** Bảng từ khoá cố định (`eval/fault_type.py`), không chấm toàn bộ lời giải thích.
- **Log có thể lộ lỗi.** Một số cờ lỗi của demo ghi thông điệp lỗi khá rõ trong log, làm bài toán dễ hơn thực tế.
- **Citation hợp lệ không phải nhân quả.** Validator chỉ kiểm rằng chuỗi lan truyền không mâu thuẫn với đồ thị gọi.
- **LLM không tất định.** Đường điều tra có thể khác giữa các lần chạy; mọi quyết định của router được ghi lại.
- **Redaction chưa đủ.** Che theo mẫu/khoá nên chưa bắt được mọi secret không có nhãn.

## Ghi nguồn

- Logo trong `docs/assets/logos/` lấy từ [Simple Icons](https://simpleicons.org) (CC0; riêng logo OpenTelemetry theo CC-BY-4.0 của CNCF).
- Logo Groq lấy từ [@lobehub/icons-static-svg](https://github.com/lobehub/lobe-icons) (MIT).
- Các logo là nhãn hiệu của chủ sở hữu tương ứng, chỉ dùng để nhận diện công nghệ.
- Font sơ đồ: [Patrick Hand](https://fonts.google.com/specimen/Patrick+Hand) (SIL OFL).
