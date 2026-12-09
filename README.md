# CloudRCA-Agent

**Phân tích nguyên nhân gốc (RCA) cho sự cố microservice trên Kubernetes: đồ thị phụ thuộc dẫn đường cho các agent LLM chỉ đọc, mọi kết luận phải có bằng chứng kiểm chứng được.**

Hệ thống lấy trace, log, metric và Kubernetes events trong một cửa sổ sự cố, đóng băng thành snapshot đã che nhãn, dựng đồ thị gọi giữa các service và xếp hạng nghi vấn bằng thuật toán tất định (B1). Sau đó một **router (supervisor) LLM** dùng đồ thị làm manh mối, tự chọn bước điều tra tiếp theo cho agent trace hoặc agent logs/context, dừng khi có giả thuyết được xác nhận, rồi synthesizer viết báo cáo. Validator tất định gỡ mọi phát biểu không có evidence ID hợp lệ, và gỡ cả chuỗi lan truyền không khớp một cạnh gọi có thật trong cửa sổ sự cố. Metric được dẫn làm bằng chứng phải cao hơn mức cao nhất của baseline; nếu không, citation đó bị gỡ vì con số không cho thấy gì bất thường. Môi trường thử là OpenTelemetry Demo chạy trên GKE, lỗi được gây có kiểm soát bằng feature flag của flagd.

## Luồng hoạt động

```mermaid
flowchart TD
    U["Người dùng / eval.run"] --> API["FastAPI + hàng đợi PostgreSQL"]
    API --> W["Worker"]
    W --> CAP["capture_live: Jaeger, OpenSearch, Prometheus, k8s events (chỉ đọc)"]
    CAP --> SNAP[("Snapshot đóng băng: cửa sổ W + baseline B, che nhãn, evidence ID")]
    SNAP --> B1["B0 / B1: xếp hạng tất định, không LLM"]
    SNAP --> G["Đồ thị gọi: edge_stats, error_frontier"]
    B1 --> CO
    G --> CO["Coordinator: đặt tối đa 3 giả thuyết từ Top-5 + manh mối đồ thị"]
    CO --> R{"Router / supervisor (≤ 6 quyết định)"}
    R -- "trace" --> TA["Agent trace: find_traces, get_trace, get_neighbors"]
    R -- "logs" --> LA["Agent logs/context: search_logs, templates, metric, k8s"]
    TA --> R
    LA --> R
    R -- "replan (1 lần)" --> CO
    R -- "đã xác nhận / hết ngân sách" --> S["Synthesizer: viết báo cáo"]
    S --> V["Validator tất định: citation có thật, thuộc W, ≥ 2 nguồn, đường lan truyền khớp cạnh gọi"]
    V --> REP["Báo cáo: root cause, propagation, alternatives, gaps"]
    V -. "không có giả thuyết đứng vững" .-> FB["Fallback Top-5 của B1"]
    FB --> REP
```

**Full-Routed** (router chọn từng bước) là phương pháp của hệ thống; mọi phiên mới đều chạy Full-Routed. Replay luôn dùng phương pháp của phiên đã record, nên các phiên cũ ghi bằng pipeline thứ tự cố định (Full) vẫn phát lại được và hiện là “Full (phiên cũ)”. Trang sự cố đặt **kết luận lên đầu** (nguyên nhân gốc → độ tin cậy → bằng chứng); cấu hình phiên và tiến trình được thu gọn ở cuối trang. Bấm vào **điểm B1** của một service để xem cách tính (giá trị B/W, chuẩn hoá, × trọng số, hệ số lan truyền); rê chuột lên tên cột để xem giải thích. Giao diện bằng tiếng Việt; agent viết báo cáo bằng tiếng Anh để tiết kiệm token (Groq free giới hạn 8K token/phút). Báo cáo chưa đủ bằng chứng hiện là “Chưa đủ bằng chứng để kết luận”. Dưới kết luận có khung **Đường điều tra**: các giả thuyết, manh mối từ đồ thị (error frontier, cạnh có lỗi tăng), từng bước router đã chọn và kết luận của agent ở bước đó; trên sơ đồ gọi, service frontier có viền vàng và cạnh lỗi tăng được tô vàng.

| Bước | Diễn ra ở đâu | Việc gì |
| --- | --- | --- |
| **D1** | `frontend/app/page.tsx` → `backend/app.py` | Người dùng đăng nhập, tạo sự cố bằng mô tả trung tính, chọn nguồn: snapshot tổng hợp, snapshot JSON tự nạp, **GKE live** hoặc replay. |
| **D2–D3** | `backend/database.py`, `backend/worker.py` | API ghi investigation vào hàng đợi PostgreSQL; worker giữ advisory lock và nhận việc bằng `FOR UPDATE SKIP LOCKED`. |
| **D4–D5** | `shared/capture.py` | Với GKE live, `capture_live` đọc Jaeger, OpenSearch, Prometheus và `kubectl get events` (chỉ đọc), chuẩn hoá cửa sổ W và baseline B, **che chuỗi nhãn đáp án**, redaction secret/email/IP nội bộ, rồi đóng băng thành snapshot. |
| **D6** | `shared/trace_stats.py`, `shared/b1.py`, `shared/correlation.py` | B0 (thống kê span lỗi) và B1 (`Σ wᵢ·chỉ số × (1 − λ·P_prop)` trên đồ thị gọi) xếp hạng service, không gọi LLM. |
| **D7** | `backend/agents.py` (`edge_stats`, `error_frontier`, `build_overview`) | Mỗi cạnh gọi có số call và số lỗi ở W và B, mức tăng lỗi và evidence ID. *Error frontier* là các service có lỗi tăng mà không service nào nó gọi tăng lỗi. Top-5 B1 cùng các manh mối này được đưa cho coordinator, ghi rõ là manh mối chứ không phải bằng chứng. |
| **D8** | `backend/agents.py` (`investigate(..., routed=True)`) | Router chọn bước kế tiếp (trace, logs, replan, stop), ưu tiên frontier và cạnh có lỗi tăng; mỗi bước trace xem thêm `get_neighbors` của service đang xét; chọn sai hoặc lặp thì rơi về bước chưa kiểm kế tiếp (`router_fallback`). Dừng ngay khi có giả thuyết được xác nhận. |
| **D9** | `backend/agents.py` (`validate_report`) | Synthesizer viết báo cáo, có một lượt sửa schema/citation. Validator gỡ phát biểu sai citation; gỡ citation metric không cao hơn baseline; gỡ phát biểu lan truyền nếu không có span lỗi trong W hoặc không có cạnh gọi quan sát được giữa các service được dẫn. Báo cáo chỉ bị đánh *partial* khi thiếu root cause hoặc có citation bịa/ngoài phạm vi; bước lan truyền bị gỡ được đếm riêng (`validation.propagation_removed`). |
| **D10** | `backend/worker.py`, `/api/investigations/{id}/report`, `/api/evidence/{id}` | Lưu báo cáo, từng lượt LLM (hash request đã che, usage, quyết định của router). UI hiển thị báo cáo, đồ thị service và mở evidence khi bấm chip. |
| **E1** | `scripts/experiment/inject.py` | Người vận hành bật một cờ lỗi trong flagd (vd `cartFailure`) và ghi `t_on`/`t_off` vào nhãn ở `datasets/labels` (không đưa cho agent). |
| **E2** | `scripts/experiment/export.py` → `eval/run.py` | Chụp snapshot từng ca, chạy B0 / B1 / B2 / Full-Routed, ghi `datasets/results`, trang `/results` hiển thị. |

## Các agent và model

Agent chỉ có 10 công cụ đọc snapshot (`find_traces`, `get_trace`, `get_service_dependencies`, `get_neighbors`, `search_logs`, `get_log_templates`, `query_metric`, `get_k8s_context`, `get_k8s_events`, `get_evidence`), không có shell, quyền ghi hay Secret. `get_service_dependencies` trả về số call, số lỗi ở W/B, mức tăng lỗi và evidence ID của từng cạnh; `get_neighbors(service)` chỉ trả một bước quanh một service (ai gọi nó, nó gọi ai), cạnh có lỗi tăng xếp trước.

| Vai trò | Hồ sơ `demo_mixed` (mặc định) | Việc |
| --- | --- | --- |
| Coordinator | Gemini (`GEMINI_MODEL`) | Đọc Top-5 và manh mối đồ thị, đặt tối đa 3 giả thuyết |
| Router (Full-Routed) | Groq · `openai/gpt-oss-120b` | Chọn bước kế tiếp, dừng khi đã xác nhận |
| Trace | Groq · `openai/gpt-oss-120b` | Kiểm giả thuyết trên trace và cạnh gọi |
| Logs / context | OpenRouter key 1 · `nvidia/nemotron-3.5-super-vl:free` | Kiểm trên log template, metric, k8s events |
| Synthesizer (+ repair, B2) | OpenRouter key 2 · `nvidia/nemotron-3-ultra-550b-a55b:free` | Viết báo cáo; validator kiểm citation và đường lan truyền |

Hồ sơ `single_groq` (`CLOUDRCA_LLM_PROFILE=single_groq`) cho mọi vai trò chạy cùng Groq `openai/gpt-oss-120b`; dùng hồ sơ này khi so sánh các phương pháp để mọi cấu hình chạy cùng một model.

**Khi hết quota.** Trong `demo_mixed`, khi Groq báo hết quota ngày, lượt đó tự chuyển sang OpenRouter `openai/gpt-oss-120b:free` (cùng model), rồi tới Gemini; sau lần đầu hết quota, các lượt Groq còn lại của phiên đi thẳng sang provider dự phòng. Mỗi lần chuyển được ghi vào `budget.fallbacks` và vào gaps của báo cáo (`llm_fallback:…`). Trong `single_groq` chế độ này tắt mặc định để giữ một model cho thực nghiệm; bật/tắt bằng `CLOUDRCA_QUOTA_FALLBACK=1/0`. Lượt Gemini/OpenRouter bị lỗi được thử lại một lần bằng Groq; lỗi bảo mật và vượt ngân sách thì không fallback. Không bao giờ tự nâng gói trả phí: model OpenRouter cố định `:free` với giá tối đa 0.

Ngân sách mỗi investigation: 5 phút, 12 lượt LLM (kể cả retry), 30 lượt công cụ, 90.000 byte input, tối đa 6 quyết định của router.

## Chạy local

Yêu cầu: Python 3.12+, Node.js 20+, PostgreSQL 17 (chỉ cần binary, launcher tự tạo cụm riêng).

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend; npm.cmd ci; npm.cmd run build; Set-Location ..
.\.venv\Scripts\python.exe -m scripts.demo
```

Mở http://127.0.0.1:3000, đăng nhập `demo@localhost`; mật khẩu sinh ngẫu nhiên nằm ở `.local/demo/login.json`. API ở `127.0.0.1:8000`. Dừng bằng Ctrl+C hoặc `python -m scripts.demo --stop`.

Chép `.env.example` thành `.env` ở gốc repo (không commit) rồi điền key:

```dotenv
GROQ_API_KEY=...
OPENROUTER_API_KEY=...
OPENROUTER_API_KEY_2=...
GEMINI_API_KEY=...          # hoặc GOOGLE_API_KEY
GEMINI_MODEL=gemini-...
# CLOUDRCA_LLM_PROFILE=single_groq
# CLOUDRCA_QUOTA_FALLBACK=1     # tự chuyển Groq -> OpenRouter gpt-oss -> Gemini khi hết quota
# CLOUDRCA_CAPTURE_CONFIG=datasets/experiment-config.json   # bật nguồn GKE live
```

Không có key vẫn chạy được chế độ **Chỉ B1** và **replay** cassette đã ghi.

## Live GKE và thực nghiệm

1. Port-forward Jaeger, OpenSearch, Prometheus của namespace `depgraph-lab` và tạo `datasets/experiment-config.json` theo [docs/experiment-runbook.md](docs/experiment-runbook.md) (mẫu: `datasets/experiment-config.example.json`).
2. Gây lỗi và chụp từng ca: `python -m scripts.experiment.inject …`, sau đó `python -m scripts.experiment.export …`.
3. Chạy đánh giá (mặc định đủ 4 cấu hình: baseline B0, B1, B2 và Full-Routed; `--runs 3` cho B2/Full-Routed chạy 3 lần trên cùng snapshot, bảng ghi trung bình ± độ lệch):

```powershell
.\.venv\Scripts\python.exe -B -m eval.run --split dev --runs 3
# tính lại chỉ số chất lượng báo cáo từ kết quả đã có, không gọi LLM:
.\.venv\Scripts\python.exe -B -m eval.run --rescore
```

Chỉ số xếp hạng: AC@1, AC@3, Avg@5 (theo RCAEval). Chỉ số chất lượng báo cáo: tỉ lệ phát biểu bị validator gỡ, loại nguồn của evidence cho root cause (trace, log, metric, k8s), tỉ lệ chuỗi lan truyền khớp cạnh gọi có thật, AC@1 trên 1.000 token. Với Full-Routed, bảng tách tỉ lệ ca phải rơi về Top-5 của B1 và AC@1 của riêng các ca agent tự kết luận (`AC@1 self (n)`), để không tính công của B1 cho agent. Ngoài ra có token, thời gian, tỉ lệ partial và điểm cơ chế chấm tay. Định nghĩa chi tiết ở [docs/experiment-runbook.md](docs/experiment-runbook.md) mục 4–5.

Kết quả chạy bằng pipeline cũ được đánh dấu bằng `--mark-stale B2,Full-Routed`: chúng vẫn được liệt kê trong `summary.md` nhưng không được tính vào bảng, cho tới khi chạy lại. Hiệu chỉnh chỉ trên dev; tập test chạy một lần sau khi khoá cấu hình. Kết quả hiện có chỉ mang tính chỉ báo; xem trang `/results` hoặc `datasets/results/summary.md`.

## Triển khai lên Kubernetes

Dockerfile cho api/worker và web, Helm chart cho namespace `cloudrca-app` (PostgreSQL có PVC, worker có Role chỉ đọc trong `depgraph-lab`, LLM key từ Secret ngoài Git, NetworkPolicy default-deny) đang nằm trên nhánh `deploy/k8s-helm`, kèm runbook `docs/k8s-runbook.md`. Chưa merge vào nhánh chính.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
.\.venv\Scripts\python.exe -B -m scripts.smoke_demo            # thêm --llm để gọi provider thật
Set-Location frontend; npm.cmd run test:unit; npm.cmd run test:e2e
```

## Cấu trúc thư mục

```text
backend/     FastAPI, worker, LangGraph agents, LLM adapter, migrations
shared/      capture, snapshot, trace stats, B1, correlation, redaction
eval/        chạy B0/B1/B2/Full-Routed và tính chỉ số
frontend/    Next.js (trang điều tra và /results)
scripts/     launcher demo, smoke test, công cụ thực nghiệm (discover, inject, export)
datasets/    cấu hình capture; snapshots/, runs/, labels/ không vào Git
docs/        runbook thực nghiệm, nghiệm thu, B1 API, sơ đồ
tests/       unittest + fixture tổng hợp
```

## Giới hạn đã biết

- Báo cáo có citation hợp lệ chưa có nghĩa là cơ chế nhân quả đã được chứng minh. Cạnh gọi và error frontier chỉ là manh mối để chọn chỗ điều tra; validator chỉ kiểm rằng chuỗi lan truyền *không mâu thuẫn* với đồ thị, không chứng minh nhân quả.
- Sau lần chạy dev đầu tiên, Full-Routed được chỉnh **2 vòng** trên dev rồi chốt (tag `experiment-a-freeze`): (1) mỗi giả thuyết chỉ nói về lỗi của chính một service, agent chấm "supports" khi chính service đó lỗi trong W; (2) chỉ được "refutes" khi dữ liệu đang xem kiểm được đúng cơ chế (trace không bác giả thuyết CPU/RAM), và báo cáo thiếu danh sách rỗng được điền `[]` trước khi kiểm schema. Lần 1 agent tự kết luận đúng 1/2 ca dev, sau vòng 1 là 0/2, sau vòng 2 là 2/2. Hai ca dev vì vậy không còn là dữ liệu độc lập; chỉ tập test (chạy một lần sau khi chốt) mới dùng để báo cáo kết quả.
- Không có thực nghiệm cắt bớt thành phần (thứ tự cố định thay router, bỏ manh mối đồ thị, bỏ validator) vì quota LLM có hạn, nên chưa tách riêng được đóng góp của router, đồ thị và validator. Cột *Removed* cho biết validator đã gỡ bao nhiêu phát biểu không có căn cứ khỏi bản nháp của Full-Routed.
- Router dùng LLM nên đường điều tra có thể khác nhau giữa các lần chạy; mọi quyết định được ghi lại trong `budget.router_decisions`.
- Redaction theo mẫu/khoá, chưa bắt được mọi secret không nhãn.
- Cassette ghi trước khi đổi prompt có thể không replay được.
- Chi tiết nghiệm thu: [docs/acceptance.md](docs/acceptance.md).

## Ghi nguồn

Sơ đồ PNG cũ (pipeline cố định) vẫn ở `docs/assets/architecture.png`, sinh từ `docs/assets/build_diagram.py`. Logo trong `docs/assets/logos/` lấy từ [Simple Icons](https://simpleicons.org) v16.40.0 (CC0; riêng logo OpenTelemetry theo CC-BY-4.0 của CNCF) và logo Groq từ [@lobehub/icons-static-svg](https://github.com/lobehub/lobe-icons) (MIT). Các logo là nhãn hiệu của chủ sở hữu tương ứng, dùng ở đây chỉ để nhận diện công nghệ. Font sơ đồ: [Patrick Hand](https://fonts.google.com/specimen/Patrick+Hand) (SIL OFL).
