# Thực nghiệm A + live GKE + trang kết quả — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Có bảng kết quả B0/B1/B2/Full trên 6 ca bơm lỗi thật từ OTel Demo trên GKE (2 dev + 4 test), app web điều tra được trực tiếp từ GKE, và có trang kết quả thực nghiệm.

**Architecture:**
- Một module thu dữ liệu duy nhất, `shared/capture.py`, chuẩn hóa Jaeger/OpenSearch/Prometheus/K8s Events về `SnapshotAnalysisInput` đang có. Cả script thực nghiệm và worker của app đều dùng module này.
- `eval/` chạy bốn cấu hình offline, không cần PostgreSQL, rồi ghi `results.json`.
- App đọc file `results.json` qua một API chỉ đọc.

**Tech Stack:** Python 3.12+ (đang chạy trên 3.13), Pydantic, httpx, `kubectl` qua subprocess, unittest, FastAPI, Next.js 16 / React 19. **Không thêm dependency.**

**Spec:** [docs/superpowers/specs/2026-12-07-experiment-a-design.md](../specs/2026-12-07-experiment-a-design.md). PLAN phần C (D-01 đến D-06) vẫn áp dụng.

## Global Constraints

**Thứ tự ưu tiên khi hết giờ:** cắt từ dưới lên. Task 1–8 là thực nghiệm; Task 9 là live; Task 10 là trang kết quả; Task 11 là sơ đồ.

**Dữ liệu và cửa sổ thời gian:**
- Cụm `gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot`, namespace `depgraph-lab`. Chỉ đọc, ngoại trừ ConfigMap flagd do `inject.py` sửa bằng quyền của người dùng.
- W = [t_on, t_on + 600_000_000 µs). B = [t_on − 1_200_000_000, t_on − 600_000_000).
- Ca sau phải có `t_on ≥ t_off` của ca trước + 1_800_000_000 µs.
- Giới hạn mỗi lần thu:
  - ≤ 500 trace mỗi cửa sổ, ưu tiên trace có lỗi;
  - ≤ 5.000 log;
  - JSON thu được ≤ 10_000_000 byte.

  Vượt giới hạn thì cắt bớt và ghi gap, không làm hỏng lần thu.
- `data_origin` của dữ liệu thu từ cụm là `"gke_capture"`.

**Nhãn đáp án:**
- File nhãn chỉ nằm ở `datasets/labels/`. Không module nào trong `backend/` đọc thư mục này. Không đưa tên cờ vào mô tả, snapshot hay prompt.
- Chuỗi phải che: tên 6 cờ, `flagd`, khóa `feature_flag.*`. Thay bằng `[REDACTED_LABEL]` và ghi danh sách vào manifest.

**Ca thực nghiệm:**
- Dev: `paymentFailure` (gốc `payment`), `adHighCpu` (gốc `ad`).
- Test: `cartFailure` (gốc `cart`), `adFailure` (gốc `ad`), `productCatalogFailure` (gốc `product-catalog`), `paymentUnreachable` (gốc `checkout`).
- Tên service phải đối chiếu với output của `discover.py`, rồi sửa trong `eval/cases.py` trước khi khóa.

**Ngân sách và khóa:**
- Giữ nguyên trần PLAN 7.4: 12 lượt LLM, 20 tool, 60_000 byte input, 300 giây mỗi phiên.
- Sau commit `freeze`, không sửa `shared/`, `backend/agents.py`, `backend/llm.py`, `eval/b2.py`, `eval/cases.py`. Nếu buộc phải sửa, chạy lại toàn bộ ca test và ghi lý do vào PROGRESS.

**Hai cách xếp hạng:**
- Full: `[root_cause.service]` trước, rồi đến `b1.ranking` (bỏ trùng). Nếu `root_cause` null thì dùng nguyên `b1.ranking` và cờ `full_fallback=true`.
- B2: chỉ dùng `ranked_services` của LLM, không bù bằng B1.

**Bảo mật và quy trình:**
- Không ghi API key vào file, log hay manifest. URL các kho chỉ lấy từ file cấu hình. API không nhận URL, PromQL hay DSL từ người dùng.
- Máy người dùng là Windows: mọi lệnh có bản PowerShell. Dùng `.\.venv\Scripts\python.exe -B -m ...`.
- Sau mỗi task chạy `python -B -m unittest discover -s tests`. Baseline hiện tại: 121 test đạt, 1 bỏ qua.

## Review Focus

1. **Port-forward rớt giữa chừng** (một nguồn timeout hoặc connection refused): lần thu vẫn trả payload, nguồn đó là `null`, có gap `source_unavailable:<nguồn>`, phiên ra partial, không crash. Test ở Task 1 và Task 9.
2. **Không có trace nào trong W** (sai namespace, sai giờ, collector chưa đẩy): `export.py` không đánh dấu ca hợp lệ, manifest có `valid=false` và lý do, `eval/run.py` bỏ qua ca đó và in cảnh báo. Test ở Task 4 và Task 6.
3. **Giờ nhập trên UI là Asia/Ho_Chi_Minh (UTC+7)**: đổi sang µs UTC phải đúng. Ví dụ `2026-12-08 14:05` → `1796713500000000`. Test ở Task 9.
4. **Tên cờ lọt vào body log hoặc tag span** (ví dụ `feature_flag.key=paymentFailure`): bị che trong snapshot đã ghi và không bao giờ xuất hiện trong request gửi LLM. Test ở Task 1.
5. **Trace vượt giới hạn hoặc có span nằm ngoài W/B**: trace được giữ hoặc bỏ nguyên vẹn, không cắt span, có ghi tỉ lệ lấy mẫu. Test ở Task 1.

---

## Cấu trúc file

| File | Trách nhiệm |
| --- | --- |
| `shared/capture.py` (mới) | `CaptureConfig`; chuẩn hóa từng nguồn; che nhãn; `capture()` gọi HTTP/kubectl |
| `scripts/experiment/discover.py` (mới) | Dò cụm, ghi `datasets/experiment-config.json` |
| `scripts/experiment/inject.py` (mới) | Bật/tắt cờ flagd, ghi nhãn |
| `scripts/experiment/export.py` (mới) | Thu một ca, ghi `datasets/snapshots/<case>/request.json` và `manifest.json` |
| `eval/cases.py` (mới) | Danh mục 6 ca (cờ, variant, service gốc, cơ chế, split, mô tả trung tính) |
| `eval/metrics.py` (mới) | AC@k, Avg@k, tỉ lệ citation hợp lệ |
| `eval/b2.py` (mới) | Bản tóm tắt cố định và gọi LLM một lượt |
| `eval/run.py` (mới) | Chạy B0/B1/B2/Full, ghi kết quả |
| `backend/schemas.py` | Thêm `gke_capture`; thêm `LiveAnalysisInput` |
| `backend/agents.py` | Thu gọn dữ liệu gửi LLM (spec mục 6) |
| `backend/llm.py` | Role `b2` dùng route giống `synthesizer` |
| `backend/config.py`, `backend/app.py`, `backend/worker.py`, `backend/database.py` | Chế độ live, health theo nguồn, API kết quả |
| `frontend/app/page.tsx`, `frontend/app/results/page.tsx` (mới) | Chọn nguồn live, trang kết quả, sơ đồ |
| `docs/experiment-runbook.md` (mới) | Lệnh PowerShell để chạy từng ca |
| `tests/test_capture.py`, `tests/test_eval.py`, `tests/test_live.py` (mới), `tests/fixtures/live/*.json` (mới) | Test |

`.gitignore` thêm `datasets/snapshots/`, `datasets/runs/` và `datasets/labels/`. `datasets/results/` được commit.

---

### Task 1: `shared/capture.py`: chuẩn hóa và thu

**Files:**
- Create: `shared/capture.py`
- Create: `tests/test_capture.py`
- Create: `tests/fixtures/live/jaeger_traces.json`, `opensearch_hits.json`, `prometheus_range.json`, `k8s_events.json` (mẫu nhỏ, viết tay theo đúng hình dạng API thật)

**Interfaces:**
- Produces:
  - `class CaptureConfig(BaseModel)`, strict, extra=forbid. Các trường:
    - `jaeger_url: str`, `opensearch_url: str | None`, `opensearch_index: str`
    - `log_fields: dict[str, str]`, gồm các khóa `timestamp`, `service`, `severity`, `body`, `trace_id`, `span_id`, `pod`; giá trị là đường dẫn chấm trong `_source`
    - `prometheus_url: str | None`
    - `metric_queries: dict[Literal["cpu","memory"], str]`, PromQL có placeholder `{namespace}`
    - `metric_service_label: str`
    - `namespace: str = "depgraph-lab"`, `kube_context: str`
    - `event_service_rule: Literal["name_prefix"] = "name_prefix"`
    - `label_strings: list[str]`
  - `load_capture_config(path: Path) -> CaptureConfig`
  - `normalize_jaeger(responses: list[dict], window: tuple[int,int], baseline: tuple[int,int], cap: int = 500) -> tuple[dict, dict]`: trả `(jaeger_snapshot_dict, stats)`, trong đó `stats = {"W": {"seen", "kept"}, "B": {...}}`
  - `normalize_opensearch(hits: list[dict], config: CaptureConfig, cap: int = 5000) -> tuple[list[dict], bool]`: trả danh sách dict `LogRecord` và cờ `truncated`
  - `normalize_prometheus(matrix: list[dict], resource: Literal["cpu","memory"], config: CaptureConfig) -> list[dict]`: trả danh sách dict `MetricSample`, với `query_key = f"{resource}:{service}"` và đơn vị `cores` / `bytes`
  - `normalize_events(event_list: dict, services: set[str]) -> list[dict]`: trả danh sách dict `KubernetesEvent`; service là phần tử dài nhất trong `services` mà `involvedObject.name` bắt đầu bằng nó; event không khớp service nào thì bỏ
  - `scrub_labels(value: Any, strings: list[str]) -> tuple[Any, list[str]]`: bỏ tag có key bắt đầu bằng `feature_flag`; thay chuỗi (không phân biệt hoa thường) bằng `[REDACTED_LABEL]`; trả danh sách chuỗi đã gặp
  - `capture(config: CaptureConfig, window, baseline, *, client: httpx.Client, kubectl: Callable[[list[str]], str]) -> dict`: trả `{"payload": dict, "manifest": dict, "gaps": list[str]}`. `payload` validate được bằng `SnapshotAnalysisInput` với `data_origin="gke_capture"`

- [ ] **Step 1: Viết test thất bại.** Trong `tests/test_capture.py`:
  - `test_jaeger_keeps_error_traces_first_and_whole`: fixture có 3 trace, trong đó 1 trace có lỗi; `cap=2` thì giữ trace lỗi; số span của mỗi trace giữ đúng như input; `stats["W"] == {"seen": 3, "kept": 2}`.
  - `test_jaeger_merges_duplicate_trace_ids`: hai response chứa cùng traceID thì chỉ còn 1 trace.
  - `test_opensearch_maps_fields_and_builds_evidence_ids`: `index` lấy từ `_index`, `doc_id` từ `_id`; timestamp ISO `2026-12-08T07:05:00.123456Z` → `1796713500123456`; record validate được bằng `LogRecord`.
  - `test_prometheus_matrix_to_samples`: 2 series × 3 điểm cho 6 mẫu, `value` là float, `timestamp_us = int(ts * 1_000_000)`.
  - `test_events_mapped_by_longest_prefix`: `cart-7c9f-abc` có `services={"cart","cartservice"}` → `cart`; `ad-...` có `{"ad","ads"}` → `ad`; tên không khớp thì bị bỏ.
  - `test_scrub_removes_flag_tags_and_strings` (Review Focus 4): body `"flag paymentFailure on"` → `"flag [REDACTED_LABEL] on"`; tag `feature_flag.key` bị xóa; giá trị trả về chứa `"paymentFailure"`.
  - `test_capture_marks_unavailable_source` (Review Focus 1): `httpx.MockTransport` trả lỗi kết nối cho OpenSearch → `payload["logs"] is None`, `"source_unavailable:opensearch"` có trong gaps, Jaeger vẫn có dữ liệu.
  - `test_capture_payload_validates`: `SnapshotAnalysisInput.model_validate(result["payload"])` không lỗi.
- [ ] **Step 2: Chạy test, xác nhận thất bại.** `python -B -m unittest tests.test_capture -v`. Kết quả mong đợi: `ModuleNotFoundError: shared.capture`.
- [ ] **Step 3: Thêm `"gke_capture"` vào `Literal` của `data_origin`** trong `backend/schemas.py:23`.
- [ ] **Step 4: Viết `shared/capture.py`** theo Interfaces.
  - Jaeger: `GET {jaeger_url}/api/services`, rồi `GET /api/traces?service=&start=&end=&limit=500` cho từng service, chạy riêng cho W và B.
  - OpenSearch: `POST {url}/{index}/_search` với `range` trên trường timestamp, `size=1000`, phân trang bằng `search_after` và `sort` theo timestamp rồi `_id`.
  - Prometheus: `GET {url}/api/v1/query_range` với `step=15s`.
  - Events: `kubectl --context <ctx> -n <ns> get events -o json`.
  - Timeout 20 giây mỗi request. Lỗi mạng hoặc HTTP của một nguồn chỉ làm nguồn đó thành `null` và ghi gap. Gọi `scrub_labels` trên toàn payload trước khi trả.
  - Nếu JSON payload > 10_000_000 byte thì bỏ dần trace không lỗi của W, ghi gap `capture_truncated_bytes`.
- [ ] **Step 5: Chạy lại test, xác nhận đạt.**
- [ ] **Step 6: Commit** `feat(capture): normalize Jaeger/OpenSearch/Prometheus/K8s into snapshot input`.

### Task 2: `discover.py` và file cấu hình

**Files:**
- Create: `scripts/experiment/__init__.py`, `scripts/experiment/discover.py`
- Create: `datasets/experiment-config.example.json`
- Test: `tests/test_capture.py` (thêm)

**Interfaces:**
- Consumes: `CaptureConfig`, `load_capture_config`.
- Produces: file `datasets/experiment-config.json`, đọc được bằng `load_capture_config`.

- [ ] **Step 1: Viết test.** `test_example_config_loads`: `load_capture_config("datasets/experiment-config.example.json")` không lỗi và `namespace == "depgraph-lab"`.
- [ ] **Step 2: Viết `discover.py --context <ctx> --jaeger-url --opensearch-url --prometheus-url`.**
  - In ra:
    - các ConfigMap có chữ `flagd` và tên các cờ trong file JSON của chúng;
    - danh sách service trong Jaeger;
    - các index có chữ `log` kèm 1 document mẫu (chỉ in tên trường, không in giá trị);
    - các metric chứa `cpu` hoặc `memory` (`/api/v1/label/__name__/values`).
  - Ghi bản nháp `datasets/experiment-config.json` để người dùng sửa tay các trường chưa chắc.
- [ ] **Step 3: Chạy test, xác nhận đạt. Commit** `feat(experiment): cluster discovery and capture config`.

### Task 3: `eval/cases.py` và `inject.py`

**Files:**
- Create: `eval/__init__.py`, `eval/cases.py`, `scripts/experiment/inject.py`
- Test: `tests/test_eval.py`

**Interfaces:**
- Produces:
  - `CASES: dict[str, Case]`. `Case` là `NamedTuple(flag, on_variant, root_service, mechanism, split: Literal["dev","test"], difficulty, description)`.
    - `paymentFailure` dùng `on_variant="100%"`; các cờ khác dùng `"on"`. Đối chiếu bằng discover.
    - `description` là câu trung tính không chứa tên cờ, ví dụ `"Người dùng báo checkout lỗi"`.
  - `set_flag_variant(flagd_doc: dict, flag: str, variant: str) -> dict`: trả bản sao, chỉ đổi `flags[flag].defaultVariant`. Variant không tồn tại thì `ValueError`.
  - `write_label(case: str, *, t_on: int | None = None, t_off: int | None = None, root: Path = Path("datasets/labels")) -> Path`
- [ ] **Step 1: Viết test.**
  - `test_cases_have_six_with_two_dev`.
  - `test_descriptions_do_not_leak_flags`: không `description` nào chứa tên cờ nào (so không phân biệt hoa thường).
  - `test_set_flag_variant_changes_only_target`.
  - `test_set_flag_variant_rejects_unknown_variant`.
- [ ] **Step 2: Viết `inject.py --case <id> --on|--off --context <ctx> --configmap <tên> --key <file trong configmap>`.**
  - Đọc ConfigMap bằng `kubectl get configmap -o json`, sửa bằng `set_flag_variant`, ghi lại bằng `kubectl apply -f -`.
  - Ghi `t_on`/`t_off` theo `time.time_ns() // 1000` ngay sau khi apply thành công.
  - In nhắc: flagd có thể mất đến khoảng 60 giây mới nhận thay đổi.
- [ ] **Step 3: Chạy test, xác nhận đạt. Commit** `feat(experiment): case catalog and flag injection`.

### Task 4: `export.py`

**Files:**
- Create: `scripts/experiment/export.py`
- Test: `tests/test_eval.py` (thêm)

**Interfaces:**
- Consumes: `capture()`, `CASES`, file nhãn.
- Produces:
  - `windows_for(t_on: int) -> tuple[tuple[int,int], tuple[int,int]]` theo Global Constraints.
  - `validate_capture(payload: dict, root_service: str | None) -> tuple[bool, list[str]]`.
  - Các file `datasets/snapshots/<case>/request.json` và `manifest.json`. Manifest gồm `case`, `t_on`, `window`, `baseline`, số trace/log/metric/event, `sampling`, `gaps`, `redacted_strings`, `sha256`, `git_commit`, `valid`, `invalid_reasons`.
- [ ] **Step 1: Viết test.**
  - `test_windows_for`: `t_on=1_800_000_000_000_000` → W = `(1_800_000_000_000_000, 1_800_000_600_000_000)`, B = `(1_799_998_800_000_000, 1_799_999_400_000_000)`.
  - `test_validate_capture_rejects_no_w_traces` (Review Focus 2): không có span trong W → `(False, ["no_spans_in_W"])`.
  - `test_validate_capture_flags_dirty_baseline`: B chứa span lỗi ở root_service của ca trước → lý do `baseline_contains_errors`. Đây chỉ là cảnh báo, `valid` vẫn True.
- [ ] **Step 2: Viết `export.py --case <id> --config datasets/experiment-config.json`.** Đọc `t_on` từ nhãn và từ chối nếu chưa có `t_off`. Gọi `capture` rồi ghi file. Ghi `git_commit` bằng `git rev-parse HEAD`; không có git thì ghi `"unknown"`.
- [ ] **Step 3: Chạy test, xác nhận đạt. Commit** `feat(experiment): export one case into a frozen snapshot`.

### Task 5: Thu gọn dữ liệu gửi LLM (spec mục 6)

**Files:**
- Modify: `backend/agents.py` (`SnapshotTools.call`, `investigate`)
- Test: `tests/test_agents.py` (thêm)

**Interfaces:**
- Produces: hành vi mới của `get_trace`, `overview` và lượt repair; signature không đổi.
- [ ] **Step 1: Viết test.**
  - `test_get_trace_returns_error_path_only_capped_50`: fixture tạo trace 120 span có 1 span lỗi sâu 3 tầng. Kết quả chỉ gồm span lỗi và tổ tiên của nó, `len(items) <= 50`, `truncated` đúng.
  - `test_llm_bound_tool_items_have_no_process_tags`.
  - `test_overview_limited_to_top10`: B1 có 15 service thì `overview["services"]` có 10 phần tử.
  - `test_repair_receives_only_cited_and_checked_ids`: dùng một `calls` giả để bắt message của role `synthesizer_repair`; `allowed_evidence_ids` ⊆ các ID trong findings ∪ checked.
- [ ] **Step 2: Sửa `backend/agents.py`.**
  - `get_trace`: nếu trace có span `error_marked`, giữ các span đó cộng tổ tiên của chúng (theo `child_evidence_ids` ngược); ngược lại giữ 50 span đầu theo `start_time_us`.
  - Bỏ khóa `process_tags` trong mọi item tool trả ra.
  - `overview`: lấy 10 service đầu theo `ranking`, phần còn lại theo `partial_score`.
  - Repair chỉ nhận `allowed_evidence_ids = ids ∪ checked`.
- [ ] **Step 3: Chạy toàn bộ suite, xác nhận đạt. Commit** `perf(agents): bound LLM payloads for real snapshots`.

### Task 6: `eval/metrics.py` và `eval/run.py` cho B0, B1, Full

**Files:**
- Create: `eval/metrics.py`, `eval/run.py`
- Test: `tests/test_eval.py` (thêm)

**Interfaces:**
- Consumes: `analyze_input`, `investigate`, `SnapshotTools`, `ModelCalls`, `Budget`, `validate_report`, `CASES`.
- Produces:
  - `ac_at_k(rankings: list[list[str]], truths: list[str], k: int) -> float`
  - `avg_at_k(rankings, truths, k: int = 5) -> float` (trung bình AC@1..AC@k)
  - `citation_validity(report: dict, registry: dict) -> float | None` (None khi không trích ID nào)
  - `rank_full(report: dict, b1_ranking: list[dict]) -> tuple[list[str], bool]` theo Global Constraints
  - `run_case(case: str, configs: list[str], *, settings, out: Path) -> dict`, một dòng kết quả cho mỗi config. Mỗi dòng gồm `case`, `split`, `difficulty`, `config`, `ranking`, `hit_rank`, `citation_validity`, `llm_calls`, `total_tokens`, `seconds`, `partial`, `full_fallback`.
  - CLI: `python -m eval.run --split dev|test|all --configs B0,B1,B2,Full`. Ghi `datasets/results/results.json` (`{"generated_at", "git_commit", "rows", "summary"}`), `results.csv` và `summary.md`.
- [ ] **Step 1: Viết test.**
  - `test_ac_and_avg_by_hand`: rankings `[["a","b","c"],["x","y","z"]]`, truths `["b","q"]` → AC@1 = 0, AC@3 = 0.5, Avg@5 = (0 + 0.5 + 0.5 + 0.5 + 0.5) / 5 = 0.4.
  - `test_rank_full_puts_root_first_and_dedups`.
  - `test_rank_full_fallback_when_root_null`.
  - `test_run_case_skips_invalid_manifest` (Review Focus 2): manifest có `valid=false` → không có dòng nào và có cảnh báo trong `summary`.
  - `test_run_case_b0_b1_on_demo_snapshot`: dùng `scripts.demo_request` ghi tạm thành một ca giả; B1 ranking khớp `analyze_input`.
- [ ] **Step 2: Viết hai file.**
  - Full chạy với `ModelCalls(settings, Budget(), nullcontext, save)`, trong đó `save` thêm vào một list rồi ghi ra `datasets/runs/<case>/Full-calls.json`.
  - `summary` có hai mức: theo `config × split`, và theo `config × difficulty` (chỉ trên test).
- [ ] **Step 3: Chạy test, xác nhận đạt. Commit** `feat(eval): AC@k runner for B0/B1/Full`.

### Task 7: B2 — gọi LLM một lượt

**Files:**
- Create: `eval/b2.py`
- Modify: `backend/llm.py:98` (role `"b2"` đi cùng route với `"synthesizer"` trong `demo_mixed`), `eval/run.py`
- Test: `tests/test_eval.py` (thêm)

**Interfaces:**
- Produces:
  - `build_summary(correlation: dict) -> dict` với các khóa:
    - `error_spans`: tối đa 20 mục `{service, operation, evidence_id}` trong W, sắp theo service rồi thời gian;
    - `log_templates`: tối đa 20 mẫu ERROR/exception mới trong W, mỗi mục `{service, evidence_id, w_count, b_count}`;
    - `call_graph`: `[{caller, callee, calls}]`;
    - `metrics`: tóm tắt mean W/B theo service và tài nguyên;
    - `events`: tối đa 20 mục.

    **Không có điểm B1, `ranking` hay `partial_score`.**
  - `run_b2(payload, correlation, calls: ModelCalls) -> tuple[dict, list[str]]`: trả `(report_đã_validate, ranked_services)`. LLM trả JSON theo `RcaReport` cộng `ranked_services: list[str]` tối đa 5 mục. Kiểm citation bằng `validate_report`, không có lượt repair. Service không có trong snapshot bị loại khỏi `ranked_services`.
- [ ] **Step 1: Viết test.**
  - `test_summary_has_no_b1_scores`: dump JSON của summary không chứa `"score"`, `"ranking"` hay `"partial_score"`.
  - `test_summary_caps_20`.
  - `test_b2_one_call_and_validated`: `_request` giả trả report có một ID bịa → đúng 1 lượt gọi; claim chứa ID bịa bị loại; `ranked_services` lọc bỏ service lạ.
  - `test_b2_routes_like_synthesizer`: trong `demo_mixed`, role `b2` có provider `openrouter`.
- [ ] **Step 2: Viết `eval/b2.py`, sửa `llm.py`, và gắn `"B2"` vào `run_case`.**
- [ ] **Step 3: Chạy test, xác nhận đạt. Commit** `feat(eval): B2 single-call LLM baseline`.

### Task 8: Chạy dev, khóa, chạy test

**Files:**
- Create: `docs/experiment-runbook.md`
- Modify: `docs/PROGRESS.md`
- Modify: `eval/cases.py` (chỉ trước khi khóa)

- [ ] **Step 1: Viết runbook.** Gồm: lệnh port-forward cho 3 kho; `discover`; và cho mỗi ca: `inject --on`, chờ 10 phút, `inject --off`, `export`, chờ ít nhất 30 phút trước ca sau. Thêm bảng thời gian dự kiến cho 6 ca.
- [ ] **Step 2: Chạy discover.** Sửa `datasets/experiment-config.json` và `eval/cases.py` theo tên thật. Nếu thiếu cờ nào, thay theo PLAN 10 và ghi lý do vào PROGRESS.
- [ ] **Step 3: Thu 2 ca dev.** Chạy `python -m eval.run --split dev --configs B0,B1,B2,Full`. Kết quả mong đợi: 8 dòng, manifest `valid=true`.
- [ ] **Step 4: Sửa lỗi phát hiện trên dev** (chỉ code và prompt). Chạy lại dev.
- [ ] **Step 5: Khóa.**
  ```powershell
  git add -A; git commit -m "freeze: experiment A configuration"; git tag experiment-a-freeze
  ```
  Ghi commit hash vào PROGRESS.
- [ ] **Step 6: Thu 4 ca test** theo runbook, rồi chạy `python -m eval.run --split test --configs B0,B1,B2,Full`. Kết quả mong đợi: 16 dòng, `git_commit` trùng tag.
- [ ] **Step 7: Chấm tay điểm cơ chế cho Full.** Ghi `mechanism_score` vào `datasets/results/manual_scores.json`, rồi chạy lại `eval.run --summarize-only` để gộp vào summary.
- [ ] **Step 8: Commit kết quả và cập nhật PROGRESS.** Ghi lệnh, số ca, giới hạn, và câu "6 ca, chỉ báo".

### Task 9: Chế độ live GKE trong app

**Files:**
- Modify: `backend/config.py` (`capture_config_path: str | None`, biến `CLOUDRCA_CAPTURE_CONFIG`)
- Modify: `backend/schemas.py` (`LiveAnalysisInput`)
- Modify: `backend/app.py` (enqueue nhận union; health theo nguồn)
- Modify: `backend/database.py` (`replace_input`)
- Modify: `backend/worker.py`
- Modify: `frontend/app/page.tsx`
- Test: `tests/test_live.py`

**Interfaces:**
- Consumes: `capture()`, `load_capture_config`.
- Produces:
  - `class LiveAnalysisInput(BaseModel)`, strict, extra=forbid. Các trường: `source: Literal["gke_live"]`, `window: list[int]` (2), `baseline: list[int]` (2), `mode: Literal["snapshot","record","replay"]`, `replay_of: str | None`. Validate cửa sổ giống `SnapshotAnalysisInput`; độ dài W ≤ 7_200_000_000 µs.
  - `Database.replace_input(investigation_id: UUID, payload: dict) -> None`, chỉ khi status là `running`.
  - Worker: `input_snapshot.source == "gke_live"`:
    - Nếu `mode == "replay"`: không thu; dùng `input_snapshot` đã đóng băng của `replay_of`. Nếu bản đó không phải `gke_capture` thì `ProviderUnavailable("replay_snapshot_mismatch")`.
    - Ngược lại: event `capture`, gọi `capture(...)`, rồi `replace_input`, rồi chạy tiếp như snapshot. Gaps của lần thu được nối vào gaps của correlation.
  - `GET /api/health` thêm `sources: {"jaeger"|"opensearch"|"prometheus"|"kubernetes": "reachable"|"unavailable"|"not_configured"}`. Mỗi nguồn kiểm bằng một request nhẹ, timeout 2 giây.
  - UI:
    - Radio "Nguồn: Snapshot / GKE live".
    - Khi chọn live: hai ô `datetime-local` (bắt đầu sự cố, kết thúc sự cố). B được tự tính theo Global Constraints và hiển thị.
    - Đổi giờ bằng `toUtcMicros(local: string) -> number`, với `local` hiểu là Asia/Ho_Chi_Minh (UTC+7).
- [ ] **Step 1: Viết test.**
  - `test_live_input_rejects_snapshot_fields`: gửi kèm `snapshot` vào `LiveAnalysisInput` thì `ValidationError`.
  - `test_worker_live_capture_freezes_input`: database fake và `capture` giả trả payload demo → `replace_input` được gọi đúng một lần với payload có `data_origin == "gke_capture"`; kết quả B1 có ranking.
  - `test_worker_live_replay_does_not_capture`: `capture` giả ném lỗi nếu bị gọi; replay dùng input của `replay_of`.
  - `test_worker_live_source_down_partial` (Review Focus 1): `capture` trả `logs=None` kèm gap `source_unavailable:opensearch` → phiên kết thúc, gap có trong `correlation_result`.
  - `test_health_reports_sources_not_configured` khi không có `capture_config_path`.
  - `test_to_utc_micros` (Review Focus 3): trích hàm vào `frontend/app/time.ts`, kiểm bằng một test Playwright nhỏ hoặc test TS đặt trong `frontend/tests/`. `"2026-12-08T14:05"` → `1796713500000000`.
- [ ] **Step 2: Cài đặt theo Interfaces.**
- [ ] **Step 3: Chạy unittest và `npm run build`, xác nhận đạt.** Thử tay: port-forward rồi tạo một phiên live "Chỉ B1" trên giao diện.
- [ ] **Step 4: Commit** `feat(live): investigate directly from GKE via frozen capture`.

### Task 10: Trang kết quả thực nghiệm

**Files:**
- Modify: `backend/config.py` (`results_path`, mặc định `datasets/results/results.json`, biến `CLOUDRCA_RESULTS_PATH`)
- Modify: `backend/app.py`
- Create: `frontend/app/results/page.tsx`
- Modify: `frontend/app/page.tsx` (thêm link "Kết quả thực nghiệm")
- Test: `tests/test_live.py` (thêm)

**Interfaces:**
- Produces: `GET /api/experiments/results`. Cần đăng nhập. Đọc file JSON (≤ 5 MB) và trả nguyên văn. Không có file thì 404 `"Chưa có kết quả thực nghiệm"`. Đường dẫn chỉ lấy từ cấu hình, không lấy từ request.
- [ ] **Step 1: Viết test.**
  - `test_results_endpoint_requires_auth`.
  - `test_results_endpoint_404_when_missing`.
  - `test_results_endpoint_returns_file`.
- [ ] **Step 2: Viết API và trang.** Trang có ba bảng:
  1. Theo cấu hình × split. Cột: AC@1, AC@3, Avg@5, citation, token TB, giây TB, % partial.
  2. Theo độ khó (test).
  3. Từng ca: đáp án; Top-3 của B0/B1/B2/Full; ✓/✗ tại hạng đúng.

  Kèm dòng ghi chú cố định: "6 ca (2 dev, 4 test); kết quả chỉ báo, không kiểm định thống kê." Dev và test hiển thị tách biệt.
- [ ] **Step 3: Chạy unittest và `npm run build`, xác nhận đạt. Commit** `feat(ui): experiment results page`.

### Task 11 (nếu còn giờ): Sơ đồ service

**Files:**
- Create: `frontend/app/ServiceGraph.tsx`
- Modify: `frontend/app/page.tsx`

**Interfaces:**
- Consumes: `correlation.graph` (`nodes: string[]`, `edges: {caller, callee, evidence: {trace_id, span_id}[]}[]`), `correlation.b1.services`, `correlation.evidence[*].error_marked`.
- Produces: `<ServiceGraph correlation={...} onOpenEvidence={(id) => ...} />`.

- [ ] **Step 1: Vẽ SVG thuần.**
  - Xếp lớp theo độ sâu BFS từ các nút không có cạnh đi vào.
  - Màu nút nội suy theo `partial_score` (0 → xám, cao nhất → cam).
  - Cạnh tô đỏ khi có evidence span `error_marked`.
  - Bấm vào nút hoặc cạnh thì gọi `onOpenEvidence` với ID đầu tiên.
- [ ] **Step 2: `npm run build` đạt.** Kiểm tay trên snapshot demo. **Commit** `feat(ui): service call graph`.
