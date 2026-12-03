# Live Telemetry Capture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Người dùng bấm Điều tra; worker local thu telemetry GKE trong phạm vi đã chọn, chạy B1/agent trên một bản thu cố định, lưu bằng chứng bền và tái sử dụng dữ liệu không cần tải file thủ công.

**Architecture:** Mỗi nguồn Jaeger/OpenSearch/Prometheus/K8s Events có adapter live và snapshot cùng contract. Worker thu và chuẩn hóa trước, sau đó dùng core B1/chín công cụ đang có; capture lưu một lần trong PostgreSQL, investigation tham chiếu capture. Nguồn dữ liệu độc lập với chế độ LLM; giữ đường input/cassette cũ, B1 không cần key và replay không gọi nguồn/LLM.

**Tech Stack:** Python 3.12, FastAPI/Pydantic/SQLAlchemy/PostgreSQL, HTTPX và unittest hiện có; Next.js/TypeScript/Playwright Edge. Không thêm SDK, queue hoặc object storage.

**Spec:** [2026-12-03-live-telemetry-design.md](../specs/2026-12-03-live-telemetry-design.md), đã được user chốt để lập kế hoạch ngày 03/12/2026. PLAN/PDF gốc vẫn là yêu cầu nghiên cứu/P0; mốc này không đóng toàn bộ dự án.

## Global Constraints

- “Mỗi nguồn có cặp adapter live/snapshot cùng interface”. Namespace hiện có `depgraph-lab`.
- “Không tự xóa evidence/báo cáo sau 7 ngày”; không TTL phá báo cáo, evidence, cassette hoặc bộ thực nghiệm.
- “Giữ giới hạn upload JSON hiện tại 10.000.000 byte”; tổng JSON capture live demo cũng tối đa `10_000_000` UTF-8 bytes, gồm metadata. Đây không phải giới hạn exporter/dataset 50 snapshot nghiên cứu.
- “Trace là đơn vị giữ/bỏ nguyên vẹn”. Context ngoài W/B được giữ nếu thuộc trace và namespace hợp lệ; trace ngoài quyền/không đủ byte bị bỏ nguyên vẹn và có gap.
- “PLAN giới hạn tối đa 500 traces trong W”. Sampling tái lập được; không chọn theo ground truth/đáp án/kết quả RCA, không chỉ lấy Top-5 service.
- “Không âm thầm áp dụng RVS-02 hoặc đổi công thức B1”; giữ null khi không tính được, trọng số `0.2` và propagation lambda `0.5` như code hiện tại.
- “Nguồn telemetry tách biệt với chế độ LLM”; giữ `mode=snapshot|record|replay`, trong đó snapshot là Chỉ B1. Replay LLM vẫn cần record/cassette, chạy lại B1 thì không.
- “Không sửa provider/model, không thêm paid fallback”; dừng 429/402, giữ cancellation/deadline/budget hiện có. Mốc lập kế hoạch không gọi GKE/LLM; kiểm live bắt đầu bằng B1, LLM thật opt-in riêng.
- “Migration phải additive, tương thích investigation/input_snapshot và cassette cũ”; không tự rewrite/xóa phiên cũ, không merge/push trong các task.
- “Không tự bật/scale/deploy/tắt cụm hoặc đổi billing”; không cài lại công cụ, đổi quyền Windows hoặc tắt sandbox. Chỉ cấu hình server được phép chọn endpoint/query, agent không có shell, quyền ghi hoặc Secret.

## Review Focus

1. Hủy sau một request nguồn nhưng trước khi attach capture: không bắt đầu I/O mới sau cancel ack, không lộ capture đang ghi dở. Test tại Tasks 2, 8, 9, 11.
2. Trace đầy đủ vượt cap hoặc trang log thay đổi giữa các lần đọc: không cắt trace/đếm lặp hoặc báo coverage đầy đủ sai. Test tại Tasks 3, 4, 7.
3. Namespace, service và đơn vị không suy ra chắc chắn từ nguồn: không đoán mapping, không biến CPU percent thành cores, không cho endpoint/redirect vượt allowlist. Test tại Tasks 2, 5, 6, 7.
4. Capture bị tham chiếu từ incident khác hoặc payload cũ sau migration: giữ scope evidence/cassette, không nhân bản input lớn và không thay report cũ. Test tại Tasks 8, 9.
5. B1 chạy lại bị nhầm thành replay LLM hoặc mất nguồn bị coi là ứng dụng lỗi: UI rõ hai thao tác, giữ null/gaps, không tự gọi LLM khi nguồn không có dữ liệu. Test tại Tasks 7, 9, 10, 11.

## Execution preflight — trước khi sửa code

1. Đọc spec/AGENTS/PLAN/PROGRESS, dùng `$using-git-worktrees` để tạo nhánh/worktree riêng. Repo hiện có nhiều source **untracked**; worktree chỉ từ HEAD sẽ thiếu backend/frontend/tests. Tạo manifest SHA-256 của các file `git ls-files --cached --others --exclude-standard`, mang nguyên trạng source đang làm sang worktree, loại `.env`, `.local`, `.venv`, `node_modules`, `.next` và credential; không `git add .`, reset hoặc clean ở checkout gốc. Tạo commit baseline **trong worktree riêng**, ghi `BASELINE_SHA` vào ledger và xác nhận checksum/index checkout gốc không đổi. Review phạm vi từ baseline này; không tự merge baseline vào main.
2. Dùng Python đã cài bằng `$py = 'E:\CloudRCA-Agent\CloudRCA-Agent\.venv\Scripts\python.exe'`; mọi lệnh Python dưới đây chạy từ worktree root. Tận dụng dependencies hiện có, không copy key hoặc cài lại công cụ. Nếu thiếu dependency, ghi blocker; không dùng mock thay DB để tuyên bố tích hợp đạt.
3. Run `& $py -B -m unittest discover -s tests -q`; Expected: exit 0, 0 failures; ghi số pass/fail/skip thật và lý do. Lịch sử gần nhất 110 methods/109 pass/1 skip chỉ là tham khảo, không là bằng chứng baseline mới.
4. Khảo sát read-only khi đến phần live: `kubectl config current-context`, `kubectl -n depgraph-lab get svc`, `kubectl -n depgraph-lab get pods -o wide`; ghi service/port/image version, quyền đọc và field/label mapping **không credential/Secret/ground truth** vào tài liệu inventory git-ignored. Không bật node nếu cụm đang tắt. Mở port-forward/proxy loopback bằng context người dùng đã cấu hình khi được phép kết nối; không tạo LoadBalancer hay tự xin thêm quyền. Nếu nguồn không truy cập được, tiếp tục contract tests offline và đánh dấu live bị chặn; không đoán định dạng thực hoặc báo adapter đã tích hợp.
5. Adapter phiên đầu nhắm Jaeger query JSON `/api/*` khớp `JaegerSnapshot` hiện có; đây là API internal của Jaeger, phải ghi version/contract trong inventory. Nếu cụm chỉ hỗ trợ v3/OTLP, ghi `unsupported_schema`, không tự đổi core hoặc nâng cấp cụm. OpenSearch dùng Scroll API để giữ kết quả cố định cho cùng truy vấn trên các phiên bản cũ/mới; Prometheus cần matrix query_range, Kubernetes dùng core/v1 Events. Không giả định metric name/service label trên cụm giống fixture.

## File structure và hợp đồng dùng xuyên task

| File | Trách nhiệm |
| --- | --- |
| `shared/capture.py` | Scope, normalized data, source coverage, capture serialization/checksum; không HTTP/DB/LLM |
| `backend/telemetry/{__init__,snapshot,transport,jaeger,opensearch,prometheus,kubernetes,collection}.py` | Cặp adapter từng nguồn, HTTP chỉ đọc có giới hạn, thu và cố định dữ liệu |
| `backend/telemetry_config.py`, `config/telemetry.example.json` | Cấu hình server không secret, endpoint/field/metric allowlist |
| `backend/captures.py`, migration `0004_telemetry_capture.sql` | Giao dịch lưu/attach/load capture, incident scope; không refactor database khác |
| `backend/{schemas,config,app,worker,analysis,database}.py` | Bổ sung request live/capture, điều phối job, provenance và kết quả |
| `frontend/app/{page.tsx,globals.css}`, `frontend/tests/live.spec.ts`, `frontend/playwright.config.ts` | Chọn nguồn/thời gian, bytes/coverage, B1 chạy lại khác replay |
| `tests/test_{capture_contract,telemetry_transport,jaeger_adapter,opensearch_adapter,prometheus_adapter,k8s_adapter,capture_collection,capture_database,live_worker}.py` | Contract, parser, giới hạn, persistence và caller regression |
| `tests/fixtures/live/`, `tests/live_support.py` | Phản hồi nguồn nhỏ, ghi rõ synthetic; helper test, không fixture response trong production |
| `scripts/smoke_live.py`, README/acceptance/PROGRESS | Kiểm B1 live có opt-in, bằng chứng nghiệm thu và giới hạn |

Contract chốt ở Task 1, mọi task sau dùng đúng tên:

- `CollectionScope(namespace: Literal['depgraph-lab'], window: tuple[int,int], baseline: tuple[int,int] | None)`; Unix microseconds, nửa mở `[start,end)`, B kết thúc trước/bằng W bắt đầu, phạm vi B-start tới W-end tối đa `7_200_000_000` us. Live yêu cầu các end đã qua; nhập snapshot lịch sử không phụ thuộc đồng hồ hiện tại.
- `FetchContext(deadline: float, gate: Callable[[], ContextManager])`: deadline monotonic của toàn lần thu; gate dùng cơ chế cancel hiện có. Adapter nhận context, không tự chạy shell.
- `SourceMeta(source: Literal['jaeger','opensearch','prometheus','kubernetes'], state: Literal['ok','partial','unavailable'], query: dict, gaps: list[dict], received_bytes: int, selected_count: int, known_total: int|None, sampled: bool, coverage: dict[str,dict])`; coverage có W và B (nếu có baseline), mỗi entry chứa selected_count/known_total/sampled/complete; query loại credential; không biết total thì để null, không đoán tỷ lệ.
- `SourceResult[T](items: list[T] | None, meta: SourceMeta, details: dict[str,dict])`; `None` nghĩa nguồn chưa có dữ liệu đáng tin, `[]` là truy vấn thành công nhưng rỗng. `details` chỉ chứa nội dung bổ sung chưa có trong normalized record, keyed bằng evidence ID; không nhân bản toàn response.
- `SourceAdapter[T].fetch(scope: CollectionScope, ctx: FetchContext) -> SourceResult[T]`. T là `JaegerTrace`, `LogRecord`, `MetricSample`, hoặc `KubernetesEvent` hiện có. Bốn snapshot adapters nhận dữ liệu chuẩn hóa và thực hiện cùng contract, không HTTP.
- `NormalizedTelemetry(snapshot: JaegerSnapshot, logs: list[LogRecord]|None, signals: SignalSnapshot|None)`; trace rỗng dùng `JaegerSnapshot(data=[])` để giữ ca event/log-only.
- `FrozenCapture(scope: CollectionScope, origin: Literal['synthetic','user_provided_snapshot','live_capture'], telemetry: NormalizedTelemetry, sources: dict[str,SourceMeta], details: dict[str,dict])`; không chứa mode, replay_of, auth, LLM hoặc ground truth.
- `capture_bytes(capture: FrozenCapture) -> bytes`: sorted keys, compact UTF-8/ensure_ascii=False/allow_nan=False. `capture_checksum(capture) -> str`: SHA-256 của bytes trên. ID capture ở DB, không trong bytes/checksum. Không cập nhật nội dung capture đã lưu.

### Task 1: Contract capture và bốn snapshot adapters

**Files:** Create `shared/capture.py`, `backend/telemetry/__init__.py`, `backend/telemetry/snapshot.py`, `tests/test_capture_contract.py`, `tests/live_support.py`.

**Interfaces:** Consumes shared Jaeger/log/signal schemas; produces contracts ở trên và `JaegerSnapshotAdapter`, `LogSnapshotAdapter`, `MetricSnapshotAdapter`, `EventSnapshotAdapter`, mỗi constructor nhận `FrozenCapture`, mỗi `.fetch(scope,ctx)` trả cùng kiểu records/meta với nguồn live. Scope khác capture bị từ chối.

Assertion mẫu cho Step1 (trong unittest.TestCase; fixture/helper được định nghĩa tại task sở hữu):
```python
cap = make_capture()
ctx = FetchContext(deadline=time.monotonic() + 90, gate=nullcontext)
self.assertEqual(JaegerSnapshotAdapter(cap).fetch(cap.scope, ctx).items, cap.telemetry.snapshot.data)
self.assertEqual(LogSnapshotAdapter(cap).fetch(cap.scope, ctx).items, cap.telemetry.logs)
self.assertEqual(capture_checksum(cap), sha256(capture_bytes(cap)).hexdigest())
```

- [ ] **Step 1 — RED:** Viết `CaptureContractTests.test_each_snapshot_source_preserves_ids_units_and_scope`: dùng `demo_request()` có sẵn tạo `FrozenCapture`, assert bốn adapter trả đúng records/ID; fetch scope khác raises ValueError. `test_unknown_and_empty_are_distinct`: assert metrics None khác metrics=[]; `test_checksum_is_independent_of_dict_key_order`: assert checksum bằng nhau khi đổi thứ tự key, khác khi body thay đổi. Helper `make_capture() -> FrozenCapture` đặt ở `tests/live_support.py` và là nơi duy nhất dựng fixture capture chung.
- [ ] **Step 2:** Run `& $py -B -m unittest discover -s tests -p test_capture_contract.py -v`; Expected: FAIL vì contract/adapters chưa tồn tại, không phải sai fixture/import môi trường.
- [ ] **Step 3 — GREEN:** Cài đúng các interface, giữ metadata snapshot gốc khi chạy lại; validate finite JSON/ID/window, không sửa shared B1. Trả bản dữ liệu riêng khi đọc để caller không mutate capture trong bộ nhớ.
- [ ] **Step 4:** Run lệnh Step 2 rồi full unittest; Expected: tests mới pass, 0 failures toàn suite; skip được ghi riêng.
- [ ] **Step 5:** Commit chỉ các file Task 1: `git add shared/capture.py backend/telemetry/__init__.py backend/telemetry/snapshot.py tests/test_capture_contract.py tests/live_support.py`; `git commit -m "feat: define immutable telemetry capture contracts"`.

### Task 2: Config server và HTTP đọc có giới hạn/cancel

**Files:** Create `backend/telemetry_config.py`, `backend/telemetry/transport.py`, `config/telemetry.example.json`, `tests/test_telemetry_transport.py`; Modify `backend/config.py`, `scripts/demo.py`, `scripts/smoke_postgres.py`.

**Interfaces:** Consumes `FetchContext`; produces `TelemetryConfig`, `load_telemetry_config(path: Path, settings: Settings) -> TelemetryConfig`, `BoundedTransport(config: TelemetryConfig, transport: httpx.AsyncBaseTransport|None=None)`, `.request_json(source: str, method: str, path: str, *, params: dict|None=None, body: dict|None=None, ctx: FetchContext) -> tuple[dict,int]`. Failure throws `SourceReadError(code: str)` with a fixed safe code, never raw body/URL auth. Source configs expose fixed bases, Jaeger namespace tag, OpenSearch index/field mapping, two CPU/memory query definitions and service-label mappings, K8s pod service-label mapping; these values come from inventory, not test-result tuning.

Step1 redirect fixture trả302 với Location ngoài loopback; code lỗi chốt `redirect_rejected`:
```python
with self.assertRaises(SourceReadError) as caught:
    transport.request_json('jaeger', 'GET', '/api/services', ctx=ctx)
self.assertEqual(caught.exception.code, 'redirect_rejected')
```

- [ ] **Step 1 — RED:** `TransportTests.test_redirect_and_oversized_decoded_body_are_rejected`: MockTransport trả 302 tới ngoài allowlist và gzip body vượt `10_000_000`; assert SourceReadError và không có parsed response. `test_cancel_gate_prevents_next_page` assert cancelled gate raises AnalysisCancelled, transport không nhận request mới. `test_client_cannot_choose_host_path_or_query` assert request không thuộc allowlist bị chặn trước I/O. `test_configuration_and_errors_never_serialize_credentials` assert sentinel credential không có trong repr/status/errors/query metadata.
- [ ] **Step 2:** Run `& $py -B -m unittest discover -s tests -p test_telemetry_transport.py -v`; Expected: FAIL đúng do missing implementation.
- [ ] **Step 3 — GREEN:** Thêm `CLOUDRCA_TELEMETRY_FILE`, `TELEMETRY_OPENSEARCH_USERNAME`, `TELEMETRY_OPENSEARCH_PASSWORD`, `TELEMETRY_CA_FILE` vào explicit loader; credentials SecretStr truyền từ Settings, không JSON cấu hình công khai/API payload. Loại credentials mới khỏi env child PostgreSQL như ba provider keys hiện có. Bases chỉ literal loopback HTTP/HTTPS, không userinfo/query/fragment; `trust_env=False`, `follow_redirects=False`, TLS verification bật. Allowlist semantic read: Jaeger GET `/api/services`, `/api/traces`, `/api/traces/{id}`; Prometheus GET `/api/v1/query_range`; Kubernetes GET namespaced events/pods; OpenSearch POST search/scroll và DELETE **chỉ đóng scroll context do lần thu tạo** (read-context, không sửa index/document; cấm clear tất cả contexts). Dùng HTTPX AsyncClient + asyncio.timeout bao cả send/stream/decode; method sync bọc asyncio.run trong worker, không chạy collection trong ASGI request. Absolute deadline 10s hoặc thời gian thu còn lại; không chỉ dùng idle/read timeout và không retry tự động. Stream/count decoded bytes, không tin Content-Length; tối đa 10 MB/response và 40 MB tổng decoded/network cho một collection, deadline collection 90s; vượt giới hạn trả source partial/unavailable, không body raw trong lỗi. Giữ gate suốt một request/read bounded. File example chứa mapping mẫu synthetic được gắn nhãn và không tự active; query thực thiếu thì source not_configured. Launcher tôn trọng env-file pointer đã chỉ rõ, không copy .env sang worktree.
- [ ] **Step 4:** Run Step 2 + full suite; Expected: pass, 0 failures; kiểm deadline bằng đồng hồ điều khiển/test transport, không sleep dài.
- [ ] **Step 5:** Commit các file Task 2, message `feat: bound read-only telemetry transport and configuration`.

### Task 3: Jaeger live — trace nguyên vẹn và lấy mẫu tái lập

**Files:** Create `backend/telemetry/jaeger.py`, `tests/test_jaeger_adapter.py`, `tests/fixtures/live/jaeger.json`; reference `shared/trace_stats.py`, `shared/telemetry.py`.

**Interfaces:** Consumes Tasks 1–2; produces `JaegerLiveAdapter(config: TelemetryConfig, transport: BoundedTransport).fetch(scope,ctx) -> SourceResult[JaegerTrace]` và `select_traces(traces: list[JaegerTrace], baseline: list[JaegerTrace], scope: CollectionScope) -> tuple[list[JaegerTrace],dict]`.

Selector trả W đã chọn, adapter ghép B riêng; Step1 dùng >500 W traces:
```python
picked, info = select_traces(traces, baseline, scope)
again, _ = select_traces(list(reversed(traces)), baseline, scope)
self.assertLessEqual(len(picked), 500)
self.assertEqual([t.trace_id for t in picked], [t.trace_id for t in again])
```

- [ ] **Step 1 — RED:** `JaegerAdapterTests.test_live_and_snapshot_contract_match` assert records bằng nhau trên fixture legacy query JSON và snapshot adapter. `test_oversize_or_cross_namespace_trace_is_dropped_whole` assert zero spans từ trace bị loại, gap/coverage có lý do; `test_valid_out_of_window_parent_is_retained_as_context` assert giữ nguyên trace/processes, core không đổi nó thành evidence W. `test_sampling_over_500_is_deterministic_without_answer_labels` assert <=500 W traces, cùng input đổi thứ tự vẫn cùng trace IDs, không dùng tên kịch bản; unknown totals vẫn null.
- [ ] **Step 2:** Run `& $py -B -m unittest discover -s tests -p test_jaeger_adapter.py -v`; Expected: FAIL missing adapter/selector.
- [ ] **Step 3 — GREEN:** Tìm services từ nguồn, không chỉ candidates B1; đọc W/B và lấy trace theo ID đầy đủ nếu search response chưa đủ. Kiểm mọi process/span namespace bằng mapping đã cấu hình, không suy từ service name. Dedup trace ID; cùng ID khác nội dung báo conflict/drop thay vì lắp hai nửa. Prioritize error theo `span_tags_have_error`, rồi wall-clock trace duration (max end-min start) > nearest-rank p95 trace duration của B, rồi bình thường. Trong cùng lớp, sort SHA-256 của `namespace/W/B/trace_id` để chọn tái lập; W tối đa500, priority overflow ghi gap. Metadata giữ sampling và completeness riêng: lấy mẫu hợp lệ không giả là đọc đủ kho; search API không cung cấp tổng thì không báo tỷ lệ chính xác. B bị giới hạn theo byte/deadline và ghi coverage, không tự áp ngưỡng nghiên cứu khác. Không cố phân trang bằng tham số Jaeger không hỗ trợ; nếu search bị cap không biết tổng thì đánh dấu partial.
- [ ] **Step 4:** Run Step 2, `test_trace_stats.py`, `test_b1.py` và full suite; Expected: ID/self-time/schema regression giữ nguyên, tests mới pass; fixture không chứng minh schema GKE thật.
- [ ] **Step 5:** Commit files Task 3, message `feat: collect bounded complete Jaeger traces`.

### Task 4: OpenSearch live — logs phân trang ổn định

**Files:** Create `backend/telemetry/opensearch.py`, `tests/test_opensearch_adapter.py`, `tests/fixtures/live/opensearch-pages.json`.

**Interfaces:** Consumes Tasks 1–2; produces `OpenSearchLiveAdapter(config,transport).fetch(scope,ctx) -> SourceResult[LogRecord]`.

Step1 hai documents cùng timestamp, fixture `_index=logs`, `_id=a/b`, cùng scroll ID:
```python
result = adapter.fetch(scope, ctx)
self.assertEqual({log.evidence_id for log in result.items}, {'ev:log:logs/a', 'ev:log:logs/b'})
self.assertEqual(result.meta.state, 'ok')
```

- [ ] **Step 1 — RED:** `OpenSearchAdapterTests.test_two_pages_with_same_timestamp_preserve_both_documents` assert unique IDs từ `_index/_id`, đúng body/trace/span IDs. `test_scroll_expiry_or_repeated_page_is_partial` assert dừng, giữ records đã đọc và gap, không vòng lặp; cùng scroll_id trên hai trang khác records vẫn hợp lệ. `test_namespace_and_windows_are_in_generated_query` assert query server-generated đúng namespace, hai range B/W, không nhận DSL từ user; `test_missing_mapping_does_not_invent_service` assert record lỗi không xuất hiện và source partial.
- [ ] **Step 2:** Run `& $py -B -m unittest discover -s tests -p test_opensearch_adapter.py -v`; Expected: FAIL missing adapter.
- [ ] **Step 3 — GREEN:** Dùng Scroll keep_alive=2m, query cố định gồm B/W/namespace và sort _doc, page size200, tối đa50 pages/source và Task2 budgets; kiểm phiên bản/mapping từ inventory. Dùng scroll_id mới nhất; cùng ID giữa các trang vẫn hợp lệ. Phát hiện trang records lặp/không tiến triển, không coi ID không đổi là lỗi. Không retry scroll sau timeout vì server có thể đã tiến trang: giữ phần đã thu và partial. Scroll là read-context; đóng riêng context trong finally khi còn gate/time, hết hạn tự giải phóng; sau cancel ack không gửi DELETE mới. Context không được hỗ trợ/cấp quyền thì unavailable thay vì pagination không nhất quán giả complete; không persist opaque scroll IDs vào metadata. Chuyển timestamp nguồn về us bằng parse chính xác; W/B nửa mở; giữ original document identity. Cùng ID khác nội dung báo conflict. Không bỏ log bình thường để chỉ giữ errors; template baseline cần cả hai.
- [ ] **Step 4:** Run Step 2 + `test_correlation.py`, `test_b1.py`, full suite; Expected: pass, phân trang không mất log cùng timestamp, không đổi thuật toán ghép.
- [ ] **Step 5:** Commit files Task 4, message `feat: collect scoped OpenSearch logs with stable pagination`.

### Task 5: Prometheus live — đơn vị và định danh metric

**Files:** Create `backend/telemetry/prometheus.py`, `tests/test_prometheus_adapter.py`, `tests/fixtures/live/prometheus-matrix.json`.

**Interfaces:** Consumes Tasks 1–2; produces `PrometheusLiveAdapter(config,transport).fetch(scope,ctx) -> SourceResult[MetricSample]`.

Step1 matrix fixture có cpu=0.25 cores và memory=1024 bytes, một điểm lỗi NaN:
```python
result = adapter.fetch(scope, ctx)
self.assertEqual({(p.resource, p.unit, p.value) for p in result.items},
                 {('cpu', 'cores', 0.25), ('memory', 'bytes', 1024.0)})
self.assertEqual(len({p.evidence_id for p in result.items}), len(result.items))
self.assertTrue(result.meta.gaps)  # NaN is omitted, never filled with zero.
```

- [ ] **Step 1 — RED:** `MetricsAdapterTests.test_cpu_and_memory_keep_service_units_and_unique_evidence_ids` assert cpu=cores, memory=bytes, timestamp_us đúng, hai service cùng timestamp không trùng evidence IDs. `test_nan_infinity_counter_units_or_missing_service_are_not_zero` assert invalid points bị loại với gap, không sinh value=0. `test_live_and_snapshot_matrix_contract_match` assert MetricSample lists bằng nhau và source namespace không vượt scope.
- [ ] **Step 2:** Run `& $py -B -m unittest discover -s tests -p test_prometheus_adapter.py -v`; Expected: FAIL missing adapter.
- [ ] **Step 3 — GREEN:** Chỉ hai resource cpu/memory; query_range GET riêng W/B, step=30s, lọc end exclusive sau response. Server config chứa query đã xác minh từ inventory, aggregate theo service và giữ namespace; kiểm namespace label trên từng series, thiếu label/sai scope thì bỏ với gap, không tin service name để suy namespace. Không đoán tên metric/query khi thiếu. Counter CPU phải rate thành cores tại query, không nhận counter gốc là cores; memory gauge bytes. Parse timestamp bằng Decimal trước đổi us, values finite/nonnegative. query_key gồm resource + service + fingerprint query/series không secret để không collision. Nhiều series cùng service/resource/time nhưng chưa được aggregate không tự cộng đoán; báo mapping conflict/partial. Query warnings/truncation/không đủ B samples được giữ; B1 tự tính statistics hiện có.
- [ ] **Step 4:** Run Step2 + `test_b1.py`, full suite; Expected: pass, không đổi z-score/weights để khớp fixture.
- [ ] **Step 5:** Commit files Task5, message `feat: collect normalized Prometheus CPU and memory samples`.

### Task 6: Kubernetes Events live — event-only và service mapping

**Files:** Create `backend/telemetry/kubernetes.py`, `tests/test_k8s_adapter.py`, `tests/fixtures/live/kubernetes-pages.json`.

**Interfaces:** Consumes Tasks1–2; produces `KubernetesLiveAdapter(config,transport).fetch(scope,ctx) -> SourceResult[KubernetesEvent]`; `details[evidence_id]` lưu message đã che, resource UID/ref, namespace, observed/query time và event count/series metadata, không sửa định nghĩa core đếm unique event UIDs.

Step1 fixture cart BackOff, UID=cart-event, không span cart:
```python
result = adapter.fetch(scope, ctx)
self.assertEqual([(e.uid, e.service, e.reason) for e in result.items],
                 [('cart-event', 'cart', 'BackOff')])
self.assertIn('ev:k8s:cart-event', result.details)
```

- [ ] **Step1 — RED:** `EventsAdapterTests.test_backoff_cart_without_trace_is_kept` assert normalized event.service='cart', reason='BackOff', UID giữ nguyên; qua B1 vẫn có cart với span components null. `test_continuation_and_uid_updates_do_not_double_count` assert mỗi UID một event, repeated cursor/410 có gap. `test_missing_service_mapping_is_not_guessed_from_pod_suffix` assert không tạo service đoán, partial ghi unmapped resource; `test_live_and_snapshot_event_contract_match` assert cùng normalized fields.
- [ ] **Step2:** Run `& $py -B -m unittest discover -s tests -p test_k8s_adapter.py -v`; Expected: FAIL missing adapter.
- [ ] **Step3 — GREEN:** GET `/api/v1/namespaces/depgraph-lab/events` và pods metadata để map resource UID/pod -> service theo label key đã xác minh; không GET Secret/spec env, không parse suffix pod. limit200, continue token/resourceVersion theo API, tối đa50 pages/source. Chọn event time ưu tiên eventTime, series.lastObservedTime, lastTimestamp, firstTimestamp, creationTimestamp; ghi trường đã dùng vào details. Dedup UID bằng bản quan sát mới nhất, không cộng count vào số abnormal UIDs. List Events hiện tại không phải kho lịch sử: nếu không chứng minh nguồn còn bao phủ W/B, ghi events_retention_unknown/partial (kể cả list rỗng), không coi đó là K_k8s=0 hoàn chỉnh. Nếu response/pod thiếu namespace hoặc mapping, ghi gap; không sửa RBAC/cluster để làm test qua. Client có thể dùng proxy loopback do operator cấu hình; điều này chưa chứng minh worker ServiceAccount cloud đạt F11.
- [ ] **Step4:** Run Step2 + `test_b1.py`, full suite; Expected: event-only/null regression đạt, không làm source hết retention thành lỗi service.
- [ ] **Step5:** Commit files Task6, message `feat: collect namespaced Kubernetes event evidence`.

### Task 7: Thu bốn nguồn, redaction, giới hạn capture và chất lượng B1

**Files:** Create `backend/telemetry/collection.py`, `tests/test_capture_collection.py`; Modify `backend/analysis.py`; reuse `shared/redaction.py`, `shared/b1.py` không đổi formulas.

**Interfaces:** Consumes four `SourceAdapter`s; produces `collect_capture(scope, adapters: dict[str,SourceAdapter], ctx) -> FrozenCapture`, `analyze_capture(capture: FrozenCapture) -> dict`. Không có dữ liệu ở nguồn nào raises `NoTelemetryData`; B1 result giữ API schema hiện có và thêm `collection` gồm source status/byte/coverage. Snapshot adapters dùng dữ liệu capture đã cố định; upload/input v1 vẫn có đường legacy hiện có, không bắt buộc chuyển toàn bộ dữ liệu cũ thành capture.

Step1 partial Events fixture giữ một cart event rồi lỗi trang sau:
```python
capture = collect_capture(scope, adapters, ctx)
report = analyze_capture(capture)
cart = next(row for row in report['b1']['services'] if row['service'] == 'cart')
self.assertIsNone(cart['components']['K_k8s']['raw_value'])
self.assertIn('ev:k8s:cart-event', report['evidence'])
self.assertLessEqual(len(capture_bytes(capture)), 10_000_000)
```

- [ ] **Step1 — RED:** `CaptureCollectionTests.test_live_and_snapshot_have_same_core_result` assert B1/IDs cùng input normalized bằng nhau, bỏ metadata source/query-time khỏi phép so. `test_budget_drops_whole_trace_but_keeps_other_source_evidence` assert capture_bytes<=10_000_000, không partial trace, có gap. `test_partial_source_never_becomes_complete_zero` assert nguồn Events lỗi giữa trang giữ event evidence nhưng K_k8s.raw_value=None, source failure không làm root-cause claim. `test_redaction_preserves_identity_and_never_persists_sentinel_credentials` assert body/details che token, ID/time/calculation tags giữ nguyên. `test_no_data_stops_before_llm` assert NoTelemetryData khi mọi items None hoặc [] và không có valid records.
- [ ] **Step2:** Run `& $py -B -m unittest discover -s tests -p test_capture_collection.py -v`; Expected: FAIL missing collector/analysis path.
- [ ] **Step3 — GREEN:** Order thu cố định prometheus, kubernetes, opensearch, jaeger để tín hiệu nhỏ không bị trace lấp hết; tổng normalized JSON cap10MB **gồm meta/details**. Truncate metadata/gap samples có giới hạn và giữ tổng dropped_count để metadata không tự vượt cap; byte size/checksum tính sau redaction. Nội dung credentials che bằng existing helpers trên các field nội dung, không sửa IDs/service identity/calculation tags. Không mặc định file temp hoặc raw-response cache. Analyze gọi core hiện có, merge details chỉ vào record cùng ID/source/time đã kiểm; không cho details ghi đè identity. Nguồn unavailable/partial do lỗi/cap/unmapped giữ evidence nhưng null component phụ thuộc nó rồi gọi lại `combine_components` hiện có: Jaeger -> E_own/L_self/P_prop, logs -> G_log, events -> K_k8s, metrics -> M_res. Không đổi weights/formulas; chủ động sampling trace hợp lệ được ghi sampled/coverage riêng, không đánh đồng với transport loss. Known empty source vẫn khác missing. Gaps mới làm status partial; không đưa known labels/ground truth vào agent (giữ guard LLM đang có). Chỉ đánh dấu origin=live_capture ở đường worker thu thật; không biến upload người dùng thành live.
- [ ] **Step4:** Run Step2 + related shared tests + full suite; Expected: contract equality khi source complete; source loss null/gaps, log/metric/event-only không mất service.
- [ ] **Step5:** Commit files Task7, message `feat: freeze bounded telemetry captures with explicit source quality`.

### Task 8: PostgreSQL lưu capture một lần, giữ phiên cũ và incident scope

**Files:** Create `backend/captures.py`, `backend/migrations/0004_telemetry_capture.sql`, `tests/test_capture_database.py`; Modify `backend/database.py`, `scripts/smoke_postgres.py`.

**Interfaces:** Consumes FrozenCapture/checksum; produces `CaptureStore(database: Database).attach(investigation_id: str, capture: FrozenCapture) -> str`, `.load(capture_id: str, incident_id: str) -> FrozenCapture | None`, `.metadata(capture_id,incident_id) -> dict | None`. Database.claim_next/investigation/incident_investigations bổ sung capture_id/incident_id như caller cần, không bỏ fields cũ. `Database.finish(..., error_code: str|None=None)` optional để giữ lý do all-sources-failed, default giữ hành vi cũ.

Metadata trả id/checksum/byte_count/origin/sources/created_at, không trả normalized payload. Step1 trên DB thật, job đã running:
```python
capture_id = store.attach(job_id, capture)
self.assertEqual(store.attach(job_id, capture), capture_id)
self.assertEqual(store.metadata(capture_id, incident_id)['byte_count'], len(capture_bytes(capture)))
self.assertIsNone(store.load(capture_id, other_incident_id))
```

- [ ] **Step1 — RED:** `CaptureDatabaseTests.test_reuse_does_not_duplicate_input_and_preserves_evidence_scope` trên PostgreSQL riêng: assert một capture row/hai investigation cùng incident, input_snapshot của lần dùng lại chỉ là request nhỏ, không copy telemetry; evidence khác investigation vẫn không đọc chéo qua API. `test_cross_incident_reference_is_rejected` assert load/queue foreign capture trả404. `test_cancelled_or_interrupted_attach_is_not_published` assert attach sau terminal state không tạo row/link. `test_migration_keeps_legacy_input_calls_and_report` assert input_snapshot/cassette/report cũ byte-equivalent về nội dung sau migration chạy hai lần. `test_checksum_detects_payload_change` assert load từ chối corruption, không tự viết lại hash.
- [ ] **Step2:** Run `& $py -B -m unittest discover -s tests -p test_capture_database.py -v` với dedicated test URL; Expected: FAIL vì schema/store chưa có. Khi URL/dependency thiếu: test SKIP rõ và native smoke là gate tích hợp bắt buộc, không tính RED/PASS giả.
- [ ] **Step3 — GREEN:** Migration additive tạo telemetry_capture(id UUID PK, incident_id FK, payload JSONB NOT NULL, checksum TEXT, byte_count BIGINT CHECK<=10_000_000, created_at), thêm nullable investigation.capture_id FK; không DROP input_snapshot, không tự backfill/xóa dữ liệu cũ. Attach cùng action/cancel gate và transaction row lock; insert+link atomic chỉ khi running, lặp attach cùng job trả capture cũ sau checksum verify, không global dedup sang incident khác. Capture không có UPDATE/TTL codepath. JSON request cho job mới có thể ở input_snapshot, chỉ tham chiếu capture khi reuse. Duy trì evidence table per investigation; không xóa nội dung để tiết kiệm khi chưa chứng minh có thể dựng lại. Khởi động lại DB đọc được nội dung, không cần nguồn.
- [ ] **Step4:** Run Step2 + `& $py -B -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api` + full suite; Expected: native persistence/cleanup verified, old API/evidence isolation không hồi quy; pass/fail/skip tách rõ. Smoke tạo cluster riêng trong .local, không chạm service PostgreSQL khác; không cần key/GKE.
- [ ] **Step5:** Commit files Task8, message `feat: persist scoped immutable telemetry captures`.

### Task 9: API/worker chọn nguồn live/capture, giữ legacy và cancel/recovery

**Files:** Modify `backend/schemas.py`, `backend/app.py`, `backend/worker.py`, `backend/config.py`, `scripts/smoke_demo.py`; Create `tests/test_live_worker.py`.

**Interfaces:** Consumes Tasks7–8. Existing POST `/api/incidents/{id}/investigations` nhận union: legacy `SnapshotAnalysisInput`; `LiveAnalysisInput(source='live', namespace='depgraph-lab', window, baseline, mode='snapshot'|'record')`; `CaptureAnalysisInput(source='capture', capture_id: UUID, mode='snapshot'|'record'|'replay', replay_of: UUID|None)`. `replay_of` chỉ cho mode=replay, record gốc phải cùng incident/capture; live+replay bị422. `parse_analysis_request(value: dict) -> SnapshotAnalysisInput | LiveAnalysisInput | CaptureAnalysisInput` reject ambiguous source/inline telemetry/arbitrary URLs/unknown fields. `payload_from_capture(capture: FrozenCapture, mode: str, replay_of: str|None) -> SnapshotAnalysisInput` là conversion nội bộ; bổ sung literal live_capture cho provenance nội bộ nhưng parser API vẫn cấm client snapshot tự nhận live. GET `/api/telemetry/status` auth-only trả configured flags, không truy vấn kho; GET investigation thêm metadata capture/source/coverage/bytes, không payload raw.

Step1 B1 rerun không cần cassette (same-incident capture đã lưu bằng fixture):
```python
request = {'source': 'capture', 'capture_id': capture_id, 'mode': 'snapshot'}
response = client.post(f'/api/incidents/{incident_id}/investigations', json=request)
self.assertEqual(response.status_code, 202)
with patch('backend.llm._request', side_effect=AssertionError('No LLM')):
    self.assertIn(run_once(database, settings), {'completed', 'partial'})
# Separately deny transport I/O and compare B1/evidence to the original capture result.
```

- [ ] **Step1 — RED:** `LiveWorkerTests.test_enqueue_is_nonblocking_and_source_mode_are_independent` assert POST trả202 trước adapter I/O, mode=snapshot không gọi ModelCalls. `test_live_failure_becomes_partial_or_failed_with_reason` assert một source lỗi có partial/gaps, tất cả không có valid data -> failed telemetry_unavailable, không LLM. `test_cancel_ack_prevents_next_source_and_capture_attach` assert không request/attach sau ack. `test_b1_capture_rerun_needs_no_cassette_and_no_network` assert cùng B1, capture_id giữ nguyên. `test_record_replay_uses_original_capture_without_keys` assert report equality trừ mode/usage, không gọi transport/_request; `test_legacy_record_replay_is_unchanged` chạy cassette Groq/hybrid/Gemini cũ. `test_upload_cannot_claim_live_origin` assert legacy payload tự gán live_capture bị422.
- [ ] **Step2:** Run `& $py -B -m unittest discover -s tests -p test_live_worker.py -v`; Expected: FAIL missing new schemas/worker paths, DB tests báo điều kiện thật.
- [ ] **Step3 — GREEN:** API xác thực/validate trước queue, không gọi sources. Worker nhận request, lấy existing gate trước **mọi** source I/O và attach; chỉ live mới collect, chỉ capture mới load, legacy giữ nhánh cũ. attach rồi analyze trên data đã cố định; toàn bộ lần dùng lại bỏ qua collectors. Job origin từ server metadata, không tin client. B1/LLM nhận cùng normalized data; merge source gaps/quality trước prompt, giữ giới hạn 5min/12calls/20tools/60k input bytes của LLM. Nếu capture collection90s + LLM300s, ghi hai pha thời gian riêng, không quảng cáo SLA330s. F09 vẫn interrupted, không resume tự động/thu lại dữ liệu; retry do user chủ động có thể dùng capture đã attach. Không bỏ broad-error sanitization hiện có.
- [ ] **Step4:** Run Step2 + `& $py -B -m scripts.smoke_demo` + full suite; Expected: F08/F09/session/native DB pass không GKE/LLM, gate không tạo duplicate terminal result; tests cho typed errors và legacy replay pass.
- [ ] **Step5:** Commit files Task9, message `feat: investigate live or saved captures through the durable worker`.

### Task 10: UI nguồn live, thời gian, bytes và B1 chạy lại

**Files:** Modify `frontend/app/page.tsx`, `frontend/app/globals.css`, `frontend/playwright.config.ts`, `frontend/tests/demo.spec.ts`; Create `frontend/tests/live.spec.ts`.

**Interfaces:** Consumes API union/metadata/status của Task9. UI copy cố định: nguồn `GKE trực tiếp`, `Snapshot JSON`, `Dữ liệu đã lưu`; thời gian `Khoảng xảy ra sự cố (W)`, `Khoảng trước đó để so sánh (B)`; action `Phân tích lại dữ liệu đã lưu` khác `Replay phản hồi LLM`. Nguồn live mặc định `Chỉ B1 · không LLM`; không probe nguồn hoặc gọi LLM khi chỉ mở trang/chọn dropdown.

Step1 sau khi chọn nguồn live (giữ snapshot tổng hợp hiện có cho regression):
```typescript
await page.getByRole('combobox', { name: 'Nguồn dữ liệu', exact: true }).selectOption('live');
await expect(page.getByRole('combobox', { name: 'Chế độ', exact: true })).toHaveValue('snapshot');
await expect(page.getByRole('button', { name: 'Replay phản hồi LLM', exact: true })).toBeDisabled();
```

- [ ] **Step1 — RED:** Playwright `live B1 rerun uses one capture without LLM`: tạo job live qua four fake HTTP sources ở backend integration harness, assert UI gửi source=live/mode=snapshot, hiển thị capture_id/byte counts/gaps, rerun gửi source=capture cùng ID và không có replay_of. Assert replay cassette disabled nếu chưa record; foreign capture/failed collection hiển thị lỗi có thể đọc được. Test client future window bị chặn và server cũng422 khi bypass browser. Harness dùng native PG + HTTP fixture servers ngoài production, không mock B1/worker hoặc chỉ intercept API trả báo cáo giả.
- [ ] **Step2:** From frontend, `npm.cmd run test:e2e -- tests/live.spec.ts`; Expected: FAIL vì controls/flow mới chưa có; không fail do missing server/fixture.
- [ ] **Step3 — GREEN:** Giữ upload/old history/report/evidence flow, tách state nguồn và mode; convert datetime-local của trình duyệt sang UTC integer us, server vẫn là thẩm quyền validate. Khi đổi investigation clear report/evidence/events ngay như hiện có. Hiển thị configured là “đã cấu hình”, không giả “nguồn khỏe” trước truy vấn. Default B1 giúp user chủ động opt-in record. Deadline browser B1=150s; LLM opt-in tối đa420s/job, test runner timeout đủ cho record+replay (480s), không đổi runtime LLM timeout để né Gemini503.
- [ ] **Step4:** Run `npm.cmd run build`, existing snapshot E2E và live.spec offline, full Python suite; Expected: build exit0, browser pass desktop/mobile/evidence/reload, không có outbound LLM request; failures/skip ghi đúng.
- [ ] **Step5:** Commit files Task10, message `feat: expose live capture and saved-data analysis in the demo UI`.

### Task 11: Smoke thật có opt-in, đo dung lượng và bàn giao

**Files:** Create `scripts/smoke_live.py`, `tests/test_smoke_live.py`, `docs/LIVE_TELEMETRY.md`; Modify `scripts/demo.py`, `README.md`, `docs/acceptance.md`, `docs/PROGRESS.md`.

**Interfaces:** `python -m scripts.smoke_live --telemetry-file PATH --window START_US END_US --baseline START_US END_US [--connect-live] [--llm]`; `build_parser() -> argparse.ArgumentParser`, `run(args: argparse.Namespace) -> dict`, `main()` in JSON đã sanitize và exit0 chỉ khi gate đã chọn đạt. Mặc định chỉ kiểm cấu hình/contract, không GKE/LLM; `--llm` đòi `--connect-live` và chủ động opt-in, combination sai exit2. Metadata report gồm source status/received bytes/normalized bytes/capture checksum/capture ID, không key/raw labels. Đo logical capture bytes và DB storage riêng, không cộng WAL/thư mục test thành telemetry.

Step1 valid CLI arguments dùng file config synthetic của test, W/B đã kết thúc:
```python
args = build_parser().parse_args(valid_args)
self.assertFalse(args.connect_live)
self.assertFalse(args.llm)
with patch('backend.llm._request', side_effect=AssertionError('No LLM')):
    self.assertEqual(run(args)['network_calls'], 0)
```

- [ ] **Step1 — RED:** `LiveAcceptanceTests.test_default_never_connects_and_llm_requires_live_optin` assert chưa flag không nguồn/LLM I/O. `test_persisted_evidence_and_b1_survive_disconnected_sources` native PG + HTTP fixtures: collect/analyze, đóng fixture servers, run lại capture và mở API evidence vẫn cùng nội dung; assert report byte_count đúng capture_bytes. `test_cancelled_collection_stops_requests` dùng barrier/cancel ack để chốt F08 thực, không sleep đoán thời điểm.
- [ ] **Step2:** Run `& $py -B -m unittest discover -s tests -p test_smoke_live.py -v`; Expected: FAIL missing CLI/harness, không dùng skip làm RED.
- [ ] **Step3 — GREEN:** CLI cùng codepaths worker/API, native test DB riêng; không nâng quyền, in secret hoặc tự bật node. Runbook hướng dẫn tìm đúng services/ports/schema, port-forward loopback và K8s context/proxy chỉ đọc do operator cung cấp; không hardcode service names chưa xác minh. Ghi Scroll là read-context và nhu cầu read privileges; không tự sửa quyền. Khởi động launcher chỉ sau khi build xong và kiểm không phá job đang chạy; env-file pointer tường minh, không copy key vào worktree. Dừng đúng child/tunnel thuộc script, không kill theo tên ứng dụng rộng. Không tự xóa cluster test/dataset/evidence để “tiết kiệm”.
- [ ] **Step4 — offline gate:** Run Step2, full Python suite, native PostgreSQL smoke, process smoke, frontend build + snapshot/live-fixture browser. Expected: 0 failures; đếm riêng từng skip, ghi giới hạn test fixture, DB sau smoke xác nhận stop. Test mới phải có RED→GREEN đã quan sát, không chỉ suite xanh.
- [ ] **Step5 — live B1 gate:** Khi nguồn đang chạy và operator cho phép kết nối, `& $py -B -m scripts.smoke_live --telemetry-file '<server-config-path>' --window <W_START_US> <W_END_US> --baseline <B_START_US> <B_END_US> --connect-live`. Bốn số phải là khoảng sự cố thực đã kết thúc, không dùng timestamp fixture. Expected: xác nhận từng nguồn có dữ liệu/mapping thực hoặc ghi rõ partial/unavailable; capture<=10MB; evidence mở lại sau ngắt nguồn; B1 rerun không network/cassette. Mất dependency/quyền/endpoint/cluster tắt thì ghi blocked, không scale hoặc coi fixture là live pass. LLM thật không bắt buộc để đạt adapter B1; chỉ chạy thêm --llm khi được chủ động chọn, có tiêu quota và phải báo lỗi provider riêng.
- [ ] **Step6:** Cập nhật docs kết quả thực (pass/fail/skip/blockers, bytes từng source/capture, version/mapping, model thực nếu có, limits P0/F11/dataset50ca). Commit files Task11, message `docs: verify and document live telemetry capture workflow`.

## Self-review và bàn giao

- Spec coverage: paired adapters Tasks1,3–6; scope/atomic traces Tasks1–3,7; normalization/source gaps Tasks3–7; no duplicate input/durable evidence/legacy Tasks8–9; source vs LLM mode/B1 rerun Tasks9–10; real-world proof/bytes/blockers Task11. Cloud deployment, đầy đủ pod context, dataset/exporter/evaluator không nằm trong mốc, không đánh dấu đạt.
- Interfaces: chỉ một `SourceAdapter.fetch(scope,ctx)`; SourceMeta/status dùng chung; CaptureStore.load luôn kèm incident_id; SnapshotAnalysisInput cũ không bị thay bằng request live. Khai báo kiểu mới và enum provenance trong task sở hữu trước khi caller dùng; không `TBD`/interface chưa định nghĩa để executor tự đoán.
- Review Focus đã có test tại task sở hữu; partial/loss khác với intentional sampling, scope/cancel/checksum/legacy và replay không LLM không bị bỏ khỏi gate.
- Lượt tự rà đã chốt lại ba chi tiết dễ sai: dùng Scroll thay vì mặc định OpenSearch hỗ trợ tiebreaker của Elasticsearch; HTTP deadline bao cả stream bằng asyncio.timeout; Events list không tự chứng minh coverage lịch sử nên không điền K_k8s=0 khi retention chưa biết. Đây là quyết định triển khai trong phạm vi builder được giao, không đổi PLAN/weights/dataset hoặc yêu cầu người dùng duyệt thiết kế lại.
- Chỉ documentation được viết ở lượt lập kế hoạch này. Các command/assertions trên là việc **cần chạy khi triển khai**, chưa được thực thi để công nhận code hoặc live đạt.
- Khi user duyệt plan và chọn cách triển khai: dùng skill tương ứng, ledger theo plan; đề xuất **Native/inline** để giữ một context cho các interface phụ thuộc nhau, rồi một reviewer độc lập cuối nhánh. Không tự merge/push. Giữ nguyên các thay đổi checkout gốc; trước bàn giao cuối verify lại phạm vi baseline/branch, tests và blockers.

## Nguồn kỹ thuật đã đối chiếu

- [Jaeger read APIs và mức bảo đảm compatibility](https://www.jaegertracing.io/docs/2.23/architecture/apis/): `/api/*` JSON internal khác `/api/v3/*`; không mặc định schema giống nhau.
- [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/): query_range/matrix, timestamps và warnings.
- [OpenSearch pagination/Scroll](https://docs.opensearch.org/latest/search-plugins/searching-data/paginate/): Scroll giữ kết quả cố định cho cùng truy vấn; không retry mù trang lỗi, search_after đơn thuần không freeze nguồn.
- [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/): paginated list/resourceVersion/continue; context CLI không thay bằng chứng F11.
