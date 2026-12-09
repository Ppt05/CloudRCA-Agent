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
- token, thời gian, điểm cơ chế chấm tay.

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

### Đọc kết quả thế nào

- **RQ1 (B1 có tốt hơn B0 không): có.** B1 đúng hạng 1 ở cả 4 ca hợp lệ, B0 đúng 1/4. Service báo nhiều lỗi nhất thường chỉ chịu lỗi lan.
- **RQ2 (Full-Routed có tốt hơn B2 không): không, trên dữ liệu hiện có.** Trên test hai cấu hình ngang nhau (AC@1 = 0,50), và Full-Routed không tốt hơn B1 (1,00). Với n = 2, không đủ để nói Full-Routed kém hơn; chỉ có thể nói nó không tốt hơn.
- **RQ3 (báo cáo có bám bằng chứng không): có, nhờ validator.** Validator gỡ 38–50% phát biểu trong bản nháp; báo cáo cuối của Full-Routed có Citation = 1,00 ở cả dev và test (B2: 0,94 trên test).
- **Bài học:** B1 tìm *ở đâu*; agent giải thích *vì sao* với bằng chứng kiểm chứng được. Ở paymentUnreachable, việc để LLM ghi đè thứ hạng của B1 đã làm kết quả tệ đi (phân tích sau thực nghiệm, xem mục 6.2 bản nháp bài báo). Ý tưởng "giữ service gốc theo B1 trừ khi có bằng chứng bác bỏ" chỉ là hướng phát triển, chưa được thử.

Với n = 2, các con số trên chỉ mang tính chỉ báo. Bảng đầy đủ ở `datasets/results/summary.md` và trang `/results`. Bản nháp bài báo: [docs/bai-bao-nhap.md](docs/bai-bao-nhap.md).

## Triển khai lên Kubernetes

Nhánh `deploy/k8s-helm` (chưa merge) chứa:
- Dockerfile cho api/worker và web;
- Helm chart cho namespace `cloudrca-app`: PostgreSQL có PVC, worker có Role chỉ đọc trong `depgraph-lab`, LLM key lấy từ Secret ngoài Git, NetworkPolicy default-deny;
- runbook `docs/k8s-runbook.md`.

Image được build từ code tại thời điểm build. Muốn cập nhật code đang chạy trên cụm, phải build lại image với tag mới rồi chạy `helm upgrade`.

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
eval/        B2 và đánh giá B0/B1/B2/Full-Routed
frontend/    Next.js: trang điều tra và /results
scripts/     launcher demo, smoke test, công cụ thực nghiệm (discover, inject, export)
datasets/    cấu hình capture và kết quả; snapshots/, runs/, labels/ không vào Git
docs/        runbook thực nghiệm, mô tả B1, nháp bài báo, sơ đồ
tests/       unittest + fixture tổng hợp
```

## Giới hạn đã biết

- **Quy mô nhỏ.** Chỉ 4 ca hợp lệ (2 dev, 2 test) trên một hệ thống (OpenTelemetry Demo), mỗi ca chạy 1 lần; tập test bổ sung (test2: emailMemoryLeak, productCatalogLockContention) đang thu, recommendationCacheFailure bị loại ở bước thử nhanh. Kết quả chỉ mang tính chỉ báo và không có kiểm định thống kê.
- **Hai ca dev không độc lập.** Sau lần chạy dev đầu, Full-Routed được chỉnh **2 vòng** trên dev rồi mới chốt:
  - vòng 1: giả thuyết nói về lỗi của chính một service;
  - vòng 2: chỉ được bác bỏ bằng dữ liệu kiểm được đúng cơ chế, và tự điền danh sách rỗng còn thiếu trong báo cáo.

  Số ca tự kết luận đúng qua các lần là 1/2, 0/2, 2/2. Kết quả chính phải lấy từ tập test.
- **Hai ca test bị loại.** Lần thu ngày 09/12/2026, bộ kiểm snapshot loại 2/4 ca test theo tiêu chí định trước (`no_fault_signal_in_W`: service gốc phải có ≥ 3 span lỗi trong W và nhiều hơn B). `adFailure` chỉ có 2 span lỗi ở `ad` (cờ của demo chỉ làm khoảng 1/10 lượt GetAds lỗi); `productCatalogFailure` không sinh lỗi nào ở `product-catalog` trong cả 2 lần thu, kể cả sau khi khởi động lại service. Ngưỡng không được hạ sau khi xem dữ liệu test. Tập test vì vậy còn 2 ca (`paymentUnreachable`, `cartFailure`).
- **Không có ablation.** Vì quota LLM có hạn, không có thực nghiệm thay router bằng thứ tự cố định, bỏ manh mối đồ thị hay bỏ validator, nên chưa tách được đóng góp của từng thành phần. Cột *Removed* cho biết validator gỡ bao nhiêu phát biểu không có căn cứ khỏi bản nháp của Full-Routed.
- **Log có thể lộ lỗi.** Một số cờ lỗi của demo ghi thông điệp lỗi khá rõ trong log, làm bài toán dễ hơn thực tế.
- **Citation hợp lệ không phải nhân quả.** Validator chỉ kiểm rằng chuỗi lan truyền không mâu thuẫn với đồ thị gọi.
- **LLM không tất định.** Đường điều tra có thể khác giữa các lần chạy; mọi quyết định của router được ghi lại.
- **Redaction chưa đủ.** Che theo mẫu/khoá nên chưa bắt được mọi secret không có nhãn.

## Ghi nguồn

- Logo trong `docs/assets/logos/` lấy từ [Simple Icons](https://simpleicons.org) (CC0; riêng logo OpenTelemetry theo CC-BY-4.0 của CNCF).
- Logo Groq lấy từ [@lobehub/icons-static-svg](https://github.com/lobehub/lobe-icons) (MIT).
- Các logo là nhãn hiệu của chủ sở hữu tương ứng, chỉ dùng để nhận diện công nghệ.
- Font sơ đồ: [Patrick Hand](https://fonts.google.com/specimen/Patrick+Hand) (SIL OFL).
