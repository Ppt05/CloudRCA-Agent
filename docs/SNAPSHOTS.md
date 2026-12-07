# Snapshot, đồ thị, B0, ghép logs, self-time và B1

P0-S1 đọc/validate Jaeger JSON; S2 dựng đồ thị service; S3 thống kê W/B và phương pháp nền B0. S4 tái sử dụng các phần đó để ghép log–span L1/L2/L3, tính self-time và xuất báo cáo tương quan offline có bằng chứng. CLI mặc định, `--graph`, `--stats` giữ cách chạy cũ; thêm `--correlate`. Không cần cluster, Docker, network hoặc API key. Chưa phải luồng RCA qua LLM/backend/frontend.

S5 thêm `--b1` và `--signals` để tính thành phần/điểm từng phần với bằng chứng, giữ nguyên `--correlate`. Xem [B1_API.md](B1_API.md) cho công thức, dữ liệu thiếu, cấu hình env ngoài repo và mã FastAPI/PostgreSQL. Lõi tính toán đã kiểm thử; miner Drain3 và API/database thật chưa kiểm chứng do dependency/server bị chặn. Không coi điểm từng phần là B1 đầy đủ hoặc dùng mock để công nhận lưu trữ.

## Chạy trên máy hiện tại

Mở PowerShell tại `E:\CloudRCA-Agent\CloudRCA-Agent`. Máy đang có Python trong runtime Codex; không cần cài thêm để chạy mốc này:

```powershell
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s tests -v
```

Kết quả lệnh đầu:

```json
{"trace_count": 1, "span_count": 2, "services": ["checkout", "payment"]}
```

**File `tests/fixtures/synthetic_jaeger.json` được viết tay, hoàn toàn tổng hợp**, không lấy từ `depgraph-pilot`, không phải snapshot thật, không có nhãn đáp án và không phải kết quả thực nghiệm AC@k. Các tên service/operation và timestamp chỉ phục vụ kiểm thử parser.

Khi có Python 3.12 riêng, dependency trực tiếp được ghi trong `requirements.txt`; có thể dùng `python -m pip install -r requirements.txt` rồi chạy các lệnh module tương tự. Phiên này không tải/cài package; đã dùng Pydantic 2.14.3 có sẵn. `requirements.txt` chưa phải lockfile đầy đủ của ứng dụng tương lai.

## Đầu vào đang hỗ trợ

Một file JSON UTF-8 (chấp nhận BOM), dạng response Jaeger query:

- Object gốc có `data` là danh sách trace; `data: []` hợp lệ và cho số đếm 0, không có nghĩa hệ thống không có sự cố. Thiếu/null/sai kiểu `data` là lỗi.
- Mỗi trace có `traceID`, `spans` không rỗng, `processes` là map process ID sang object có `serviceName` không trống.
- Mỗi span có `traceID`, `spanID`, `operationName`, `processID`, `startTime`, `duration`.
- Trace ID là 16 hoặc 32 ký tự hex thường; span ID là 16 ký tự hex thường, không toàn số 0. Không tự chuyển ID, tên service hoặc đơn vị thời gian.
- `startTime`: số nguyên microsecond từ Unix epoch, không âm; `duration`: số nguyên microsecond không âm, cho phép 0. Chuỗi số, boolean và float bị từ chối thay vì ép kiểu.
- Mọi span phải có cùng trace ID với trace chứa nó và có process tương ứng. Từ chối span ID lặp trong một trace và trace ID lặp trong file.
- Response có `errors` khác null/danh sách rỗng bị từ chối để không coi kết quả lỗi/một phần là dữ liệu đầy đủ. Đây là hành vi của reader cục bộ, chưa phải luồng báo cáo partial của ứng dụng.
- Nếu `references` có giá trị khác null, phải là danh sách reference có `refType` không trống, `traceID` và `spanID` đúng định dạng ID trên. Trường bổ sung trong reference được giữ nguyên. Thiếu/null vẫn đọc được để đồ thị ghi nhận gap; `[]` nghĩa là không khai báo parent.
- JSON hỏng, khóa JSON trùng (kể cả lồng nhau), NaN/Infinity, sai encoding hoặc không đọc được file đều báo lỗi. CLI trả mã 2, không in traceback hay payload telemetry trong lỗi schema; thành công trả mã 0 và in JSON số đếm hoặc đồ thị.

Các trường khác được giữ lại, kể cả tags, logs trong span, warnings và metadata. **Giữ lại không đồng nghĩa đã kiểm tra ngữ nghĩa của chúng.** P0-S2 dùng `references`; P0-S3 chỉ đọc các tag trạng thái lỗi nêu dưới đây. Log không được dùng để nhận diện span lỗi. Không yêu cầu parent xuất hiện đầy đủ, vì snapshot có thể thiếu spans. Khi cần giữ cả việc một trường tùy chọn không có trong đầu vào, dùng `model_dump(by_alias=True, exclude_unset=True)`.

## Dùng từ Python

```python
from shared.snapshot import load_jaeger_snapshot

snapshot = load_jaeger_snapshot("tests/fixtures/synthetic_jaeger.json")
for trace in snapshot.data:
    for span in trace.spans:
        service = trace.processes[span.process_id].service_name
        print(service, span.trace_id, span.span_id, span.start_time, span.duration)

# Giữ tên trường/metadata gốc khi cần xem lại dữ liệu đã kiểm tra.
payload = snapshot.model_dump(by_alias=True, exclude_unset=True)
```

Reader chỉ đọc đúng file được chỉ định; không quét thư mục, tự tìm nhãn hoặc sửa file. Caller nhận `OSError`, `UnicodeError`, `ValueError`/`pydantic.ValidationError` nếu đầu vào không hợp lệ; tránh ghi nguyên `ValidationError` có input vào log ứng dụng sau này. Model không tạo evidence ID và không chứng minh nguyên nhân sự cố.

## P0-S2: xuất đồ thị từ CLI hoặc Python

Chạy tại gốc repo; lệnh thứ hai lưu JSON UTF-8 vào file (chọn tên file đầu ra riêng để tránh ghi đè snapshot):

```powershell
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json --graph
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json --graph | Set-Content -Encoding UTF8 service-graph.json
```

Kết quả với fixture tổng hợp hiện có:

```json
{"nodes": ["checkout", "payment"], "edges": [{"caller": "checkout", "callee": "payment", "evidence": [{"trace_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "span_id": "2222222222222222", "parent_span_id": "1111111111111111"}]}], "gaps": []}
```

```python
from shared.service_graph import build_service_graph
from shared.snapshot import load_jaeger_snapshot

graph = build_service_graph(load_jaeger_snapshot("tests/fixtures/synthetic_jaeger.json"))
```

- `nodes`: tên service từ process của các span có mặt, kể cả service cô lập; process không có span không tạo nút. Hai process cùng `serviceName` là một nút.
- `edges`: gom theo cặp `caller`, `callee`. Chỉ dùng reference `CHILD_OF` có parent xuất hiện **trong cùng trace**. Caller là service của parent, callee là service của child; không tạo cạnh khi hai service giống nhau. Không suy ra cạnh từ thời gian, tên operation hay `peer.service`; `FOLLOWS_FROM` và loại reference khác được giữ trong model nhưng không dùng làm cạnh parent-child.
- Mỗi phần tử `evidence` giữ `trace_id`, `span_id` của child và `parent_span_id` của parent. Gom cạnh vẫn giữ mọi cặp span quan sát được, kể cả nhiều trace. Reference lặp không nhân đôi bằng chứng; nhiều parent được giữ riêng. Span/process ID chỉ được tra trong trace chứa chúng.
- `gaps`: giữ `trace_id`/`span_id` của child và `reason`. `missing_parent` là không tìm thấy parent trong trace; `missing_references` là trường references thiếu/null; `cross_trace_parent` là reference trỏ trace khác (kể cả trace đó có trong file); `self_parent` là span tự nhận làm parent. Ba trường hợp có reference giữ thêm `parent_trace_id`/`parent_span_id`. Không tạo cạnh từ các reference này. `references: []` không tự tạo gap vì không đủ cơ sở phân biệt root thật với dữ liệu bị cắt mất reference.
- Nút, cạnh và bằng chứng được sắp theo service/ID để đầu ra lặp lại được, độc lập thứ tự trace/span/reference. Snapshot `data: []` cho ba danh sách rỗng; không chứng minh nguồn dữ liệu đầy đủ hoặc ứng dụng khỏe.

**Đây chỉ là đồ thị lời gọi quan sát được.** Evidence hỗ trợ quan hệ parent-child, không chứng minh nguyên nhân hay lỗi lan truyền, ngay cả khi cả hai span có tag lỗi. `gaps: []` không chứng minh snapshot đầy đủ. Chưa kiểm tra chu trình span nhiều bước; đồ thị service có thể có chu trình gọi hợp lệ.

## P0-S3: thống kê theo service và phương pháp nền B0

`tests/fixtures/synthetic_statistics.json` là **fixture viết tay hoàn toàn tổng hợp** cho kiểm thử phần mềm S3: 2 trace, 7 span, 3 service; thời điểm nằm trong các giây đầu Unix epoch để dễ kiểm tra biên. Không lấy từ cluster, không có ground truth, không phải tập dev/test nghiên cứu. B = `[1000000, 2000000)`, W = `[3000000, 4000000)` là các khoảng minh họa do người viết fixture chọn, không phải cửa sổ sự cố thật hoặc cấu hình nghiên cứu đã duyệt.

Chạy từ gốc Git bằng PowerShell:

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m shared.snapshot tests/fixtures/synthetic_statistics.json --stats --window 3000000 4000000 --baseline 1000000 2000000
& $pythonExe -m unittest discover -s tests -v
```

CLI trả JSON qua stdout. Muốn lưu file, thêm `| Set-Content -Encoding UTF8 service-stats.json` vào lệnh thống kê và chọn file đầu ra riêng. Nhánh lỗi của fixture trả:

```json
[
  {"rank": 1, "service": "payment", "error_span_count": 2},
  {"rank": 2, "service": "checkout", "error_span_count": 1}
]
```

Đây là trường `b0.ranking` trong báo cáo đầy đủ, không phải toàn bộ stdout. Báo cáo còn có `window`, `baseline`, `duration_unit`, `p95_method`, `statistics.window`, `statistics.baseline`, `warnings`, cùng `b0.status/method/latency_changes/gaps/excluded_services`.

```python
from shared.snapshot import load_jaeger_snapshot
from shared.trace_stats import analyze_snapshot

snapshot = load_jaeger_snapshot("tests/fixtures/synthetic_statistics.json")
report = analyze_snapshot(snapshot, window=(3000000, 4000000), baseline=(1000000, 2000000))
print(report["b0"])
```

### Cửa sổ và thống kê

- `--stats` bắt buộc có `--window START_US END_US`. `--baseline START_US END_US` là tùy chọn để báo được trường hợp thiếu B; nhánh latency cần B. Cả hai dùng số nguyên microsecond từ Unix epoch, `0 <= start < end`, lấy biên trái và bỏ biên phải. B phải kết thúc trước hoặc đúng lúc W bắt đầu. Không suy ra thời điểm sự cố, không tự lấy cửa sổ mặc định và không coi các đề xuất RVS là đã duyệt. CLI nhận khoảng tường minh; không ép cùng độ dài hoặc khoảng cách B/W để thay quyết định thí nghiệm của người dùng.
- Chọn **từng span theo `startTime`**, không theo thời điểm bắt đầu trace, giao khoảng hay thời điểm kết thúc span. Span bắt đầu trước W bị loại kể cả kéo dài vào W; span bắt đầu trong W được lấy toàn bộ `duration` dù kết thúc ngoài W. Không cắt ngắn thời lượng. B dùng cùng quy tắc; một span không thuộc cả hai khoảng.
- Service lấy qua `processID → processes[processID].serviceName` trong chính trace, như S2. Tính trên mọi loại span được chọn (kể cả internal/client/server), không phải số RPC hoặc số request duy nhất. Không suy trạng thái lỗi của span cha từ span con/đồ thị.
- Mỗi dòng thống kê có `service`, `span_count`, `error_span_count`, `error_rate` (phân số trong `[0,1]`), `p95_duration_us` và `error_spans` là danh sách `{trace_id, span_id}` để đối chiếu. Gom theo tên service, không gom process ID giữa các trace. Hai bảng W/B dùng hợp các service quan sát được trong W hoặc B; service chỉ ngoài hai khoảng không xuất hiện.
- p95 dùng **nearest-rank**: sắp duration tăng dần, lấy phần tử thứ `ceil(0.95 * n)`, đánh số từ 1, không nội suy. Một mẫu vẫn tính được p95 thực nghiệm bằng duration đó; n nhỏ chưa cho ước lượng p95 ổn định. Khi n = 0, `span_count`/số lỗi quan sát được là 0, `error_rate` và `p95_duration_us` là null, bằng chứng rỗng; không coi mẫu thiếu là latency 0. Đơn vị duration/p95/mức tăng là **microseconds**, không phải milliseconds.

### Nhận diện span lỗi từ Jaeger query JSON

Chỉ xét **tag trên span**:

- `{"key": "error", "type": "bool", "value": true}`; hoặc
- `{"key": "otel.status_code", "type": "string", "value": "ERROR"}` cho trạng thái OTel được giữ trong Jaeger JSON.

Chỉ cần một marker dương là span lỗi; marker lặp hoặc có cả hai chỉ tính một lần. `error=false`, `otel.status_code=OK/UNSET`, tags thiếu/null/rỗng không tăng số lỗi. Đây là số span **được đánh dấu lỗi**, không chứng nhận mọi span còn lại khỏe. Không suy từ `operationName`, chuỗi `error` trong log/tag khác, HTTP 4xx hoặc HTTP 5xx nếu không có marker trên. Không ép chuỗi `"true"`/số `1` thành boolean. OTLP JSON trực tiếp hay các kiểu marker khác chưa được hỗ trợ.

Trong các span được chọn vào W/B, `tags` khác null phải là list các object có `key` dạng chuỗi; các tag `error`/`otel.status_code` phải đúng type/value trên (với false/OK/UNSET cũng hợp lệ). Sai cấu trúc thì `--stats` báo lỗi mã 2 với thông báo cố định, không in payload và không chuyển sang latency khi không đọc được lỗi. Tag không được dùng chỉ được giữ lại; span ngoài W/B không được thống kê hoặc kiểm tra tag bởi S3. Reader và các CLI cũ giữ hành vi S1/S2.

### B0 và dữ liệu không đủ

Theo mục 11.1 PLAN, B0 dùng số span lỗi trước; chỉ khi không có lỗi trong các service ứng viên ở W mới dùng latency:

1. Có lỗi: xếp các service có ít nhất một span lỗi theo `error_span_count` giảm dần, `method=error_span_count`. Service có 0 lỗi vẫn có trong thống kê, không được điền vào danh sách khuyến nghị. Nhánh này không cần B; lỗi/mẫu thiếu B không ngăn xếp theo số lỗi W.
2. Không có lỗi: so sánh **mức tăng tuyệt đối** `p95_increase_us = p95(W) - p95(B)` cho mỗi service ứng viên trong W, `method=p95_increase_us`. Không dùng tỷ lệ phần trăm, nên p95(B) = 0 vẫn tính được. Trả các phép so sánh ở `latency_changes`; khi đủ mẫu cho mọi ứng viên, xếp các service tăng dương theo mức tăng giảm dần. Nếu tất cả mức tăng <= 0, trả `status=no_increase`, ranking rỗng; không chọn service theo tên.
3. Không có W/ứng viên: `status=insufficient_data`, ranking rỗng, gap `no_candidate_spans_in_window`. Nhánh latency thiếu khoảng B: gap `missing_baseline_window`; có B nhưng không có mẫu B của một service trong W: gap `no_baseline_samples` kèm service. Chỉ cần một ứng viên thiếu mẫu B thì **không xếp hạng từ phần dữ liệu còn lại**; vẫn trả các so sánh tính được, không bịa giá trị cho phần thiếu. Kết quả dữ liệu không đủ vẫn là JSON thành công mã 0; đầu vào sai mới là mã 2.

Đồng điểm giữ **cùng hạng cạnh tranh** (`1, 1, 3`); tên service tăng dần chỉ để hiển thị ổn định, không phá hòa để khẳng định một service tốt hơn. Không tự chọn một service gốc khi đồng hạng. Đây là quy ước thực thi S3, cùng với p95/mức tăng tuyệt đối; không tự phê duyệt schema evaluator hoặc đề xuất RVS-05.

Theo mục 10.2 PLAN, các tên service OTel Demo chính xác `flagd` và `loadgenerator` được giữ trong thống kê nhưng loại khỏi ứng viên B0; tên đã loại được ghi trong `b0.excluded_services`. Chưa tự chuẩn hóa alias hoặc đoán service nào có vai trò load generator khi chưa kiểm chứng dữ liệu thật. Nếu B có span được đánh dấu lỗi, `warnings` ghi `baseline_contains_error_spans` kèm service; không gắn lỗi B sang W.

**B0 chỉ là phương pháp nền**, không phải kết luận nguyên nhân gốc hay bằng chứng lỗi lan truyền. Thống kê phản ánh các span có trong file và cửa sổ được nhập, không chứng minh đầy đủ dữ liệu, sampling hay mức tải tương đương B/W. S3 không tính B1, self-time, ghép logs hoặc thêm LLM/frontend.

## P0-S4: ghép logs–traces, self-time và báo cáo tích hợp offline

Fixture `synthetic_correlation.json` và `synthetic_logs.ndjson` trong `tests/fixtures/` đều **viết tay hoàn toàn tổng hợp**, không xuất từ GKE/OpenSearch/Jaeger thật, không có nhãn nghiên cứu. Có 2 trace/8 span và 8 log. W = `[10000000, 11000000)`, B = `[1000000, 2000000)` là thời gian giả định ở đầu Unix epoch cho kiểm thử; không thay cấu hình cửa sổ nghiên cứu.

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m shared.snapshot tests/fixtures/synthetic_correlation.json --correlate --logs tests/fixtures/synthetic_logs.ndjson --window 10000000 11000000 --baseline 1000000 2000000
& $pythonExe -m unittest discover -s tests -v
```

Thêm `| Set-Content -Encoding UTF8 correlation-demo.json` nếu muốn lưu stdout vào file riêng. Không dùng tên snapshot đầu vào làm đầu ra. API Python tương ứng:

```python
from shared.correlation import correlate_snapshot
from shared.logs import load_log_snapshot
from shared.snapshot import load_jaeger_snapshot

report = correlate_snapshot(
    load_jaeger_snapshot("tests/fixtures/synthetic_correlation.json"),
    window=(10000000, 11000000), baseline=(1000000, 2000000),
    logs=load_log_snapshot("tests/fixtures/synthetic_logs.ndjson"),
)
```

### Định dạng log cục bộ

`load_log_snapshot()` đọc NDJSON UTF-8/BOM, mỗi dòng không trống là một object chuẩn hóa:

```json
{"index":"synthetic-logs","doc_id":"l1","timestamp_us":10001500,"service":"payment","pod":"payment-0","trace_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","span_id":"2222222222222222","severity":"ERROR","body":"synthetic payment failure"}
```

`index`, `doc_id`, `service` là chuỗi không trống; `timestamp_us` là số nguyên microsecond không âm; `body` là chuỗi. `pod`, `trace_id`, `span_id`, `severity` tùy chọn/null; ID tuân thủ schema S1. Trường thêm được giữ trong model. Từ chối JSON/encoding sai, khóa trùng, NaN/Infinity, kiểu sai hoặc `(index, doc_id)` trùng. File rỗng là nguồn log được cung cấp nhưng không có bản ghi; không truyền `--logs` nghĩa là **chưa có nguồn log**, hai trường hợp được ghi khác nhau.

Đây là **định dạng chuẩn hóa cục bộ**, chưa phải adapter tự hiểu mọi OpenSearch `_index/_id/_source`, OTel resource hay timestamp ISO. Chưa tự đoán tên trường hoặc đổi đơn vị. Cần adapter/đối chiếu export thật trước khi tuyên bố tương thích nguồn thực.

### Quy tắc ghép theo PLAN 6.2

- **L1, high:** cùng trace_id/span_id có mặt và service của log khớp service của span. ID không tìm thấy hoặc service không khớp thì giữ log chưa ghép, không hạ xuống L2/L3 để đoán.
- **L2, medium:** có trace_id, không có span_id; chọn gốc service trong trace, tức span không có parent cùng service trong các liên kết `CHILD_OF` quan sát được. Chỉ gắn khi gốc duy nhất và parentage của service đủ để xác định gốc. Nhiều gốc, parent thiếu/reference thiếu hoặc chu trình thì không tự chọn. Span_id mà không có trace_id cũng được giữ chưa ghép.
- **L3, low:** không có cả hai ID; phải cùng service, cùng pod và cách khoảng chạy `[startTime, startTime + duration]` của span tối đa **2.000.000 µs** (kể cả biên). Pod của span lấy duy nhất từ process tag Jaeger `k8s.pod.name` có type string; thiếu hoặc có giá trị mâu thuẫn thì không đoán. Giữ **mọi ứng viên** phù hợp, không chọn một span tùy tiện. `basis=time_only_hint` biểu thị đây chỉ là gợi ý thời gian, không phải bằng chứng nhân quả hay ghép chắc chắn.

Ghép không dùng nội dung body/severity để đoán ID hoặc gán lỗi span. Log không ghép được luôn được giữ theo service trong `logs.unmatched_by_service` với lý do và evidence ID, kể cả service không có trong trace.

Log được chọn vào W/B theo timestamp với biên `[start,end)` giống S3; số log ngoài hai khoảng được ghi riêng. Việc ghép tra toàn bộ snapshot để giữ được span bắt đầu ngoài W/B nhưng là context hợp lệ. L1/L2 dựa trên ID nên không ép timestamp log nằm trong span; evidence lưu scope `W`, `B` hoặc `context`. Đồ thị vẫn phản ánh **toàn bộ snapshot context**, không được gắn nhãn đồ thị W/B.

### Self-time và bằng chứng

Self-time = duration của span trừ **độ dài hợp các khoảng chạy của con trực tiếp** trong cùng trace, gồm con nội service và liên service. Khoảng con chồng lấn chỉ bị trừ một lần; không trừ thêm cháu sau khi đã trừ con. Reference lặp được loại trùng. Thiếu parent không tạo cạnh giả. Tái sử dụng `trace_parent_links()` của S2 để có cùng quy tắc liên kết/gaps.

Đây là `coverage=observed_children_only`: snapshot có thể thiếu con mà không có dấu hiệu để phát hiện, nên giá trị không chứng minh self-time thật đầy đủ. Nếu con vượt khoảng cha, self-time của cha là null kèm gap. Self-parent cũng cho null; phát hiện chu trình span thì bỏ self-time toàn trace và không dùng L2 để chọn gốc trace đó. Đồ thị service có thể có chu trình hợp lệ; kiểm tra này là chu trình **span**, không phải service.

`self_time.statistics.W/B` ghi số span, số self-time tính được, p95 nearest-rank trên các giá trị không null (đơn vị microsecond) và danh sách bằng chứng. Span không hợp lệ bị loại khỏi p95 nhưng vẫn hiện trong registry và số mẫu không hợp lệ có thể suy từ hai số đếm; không bịa giá trị 0.

`evidence` là registry metadata để đối chiếu:

- `ev:span:<trace_id>/<span_id>` giữ service, thời điểm, duration, self-time và ID con trực tiếp.
- `ev:log:<index>/<doc_id>` giữ index/doc_id, service/pod/ID, thời điểm, severity và scope. Index/doc_id được percent-encode khi có ký tự phân cách để tránh trùng ID.

Mọi ID trong ghép log và self-time đều tra được trong registry. Sau sửa review 02/12/2026, registry giữ thêm body/exception_type log và operation_name/tags/process_tags span đã che credential/email theo `shared/redaction.py`; giữ ID/source/timestamp/scope. Trường tùy ý khác của log không tự chép vào output. Có mã endpoint mở evidence đúng investigation và mã lưu PostgreSQL theo [B1_API.md](B1_API.md), nhưng persistence/API roundtrip thật còn bị chặn ở bước khởi động PostgreSQL; chưa có UI hoặc validator citation LLM. Nội dung thiếu ở bản ghi metadata cũ không tự khôi phục được.

### Kết quả, nguồn thiếu và cấu hình bí mật

Fixture cho 7 log trong W/B, 1 ngoài khoảng; 4 log được ghép (L1: 2, L2: 1, L3: 1) và 3 chưa ghép. Checkout root W có self-time 5.000 µs, payment W có 3.000 µs; p95 self-time payment B là 1.500 µs. Báo cáo tái sử dụng nguyên thống kê/B0 S3 và đồ thị S2, không thay B0 bằng điểm B1.

Báo cáo có `kind=offline_correlation`; hiện trả `status=partial` và gaps **metrics/Kubernetes Events chưa được cung cấp**. Log thiếu/rỗng, W rỗng, baseline thiếu, parent thiếu, dữ liệu thời gian sai và log chưa ghép đều được chỉ rõ. Không tạo metric/event giả, không tính B1 thiếu nguồn thành điểm 0, không suy ra nguyên nhân/lỗi lan truyền từ cạnh hoặc tag lỗi.

Đã tìm thấy `.env` tại `E:\CloudRCA-Agent\.env`, ngoài gốc Git `E:\CloudRCA-Agent\CloudRCA-Agent`; file này không thuộc cây Git của repo. `.gitignore` trong repo đã thêm `.env`/`.env.*`, kiểm chứng bằng `git check-ignore`; không có file env trong index. Kiểm tra cấu hình chỉ trả boolean: có key trong file, chưa có key trong môi trường tiến trình. Giá trị không được in, lưu báo cáo/cassette hoặc sao chép vào repo. CLI offline không đọc `.env` và chưa có loader/Groq client; file đặt ở thư mục cha không tự được nạp vào ứng dụng.

Đoạn trên là quan sát ở lượt S4. Lượt B1/API đã thêm loader tường minh và phát hiện vị trí file khác; xem [hiện trạng cấu hình](B1_API.md#cấu-hình-env-bằng-đường-dẫn-tường-minh), không dùng đường dẫn cũ như một xác nhận file vẫn tồn tại.

Chưa gọi LLM thật hoặc kiểm chứng điều kiện Groq miễn phí. Giới hạn người dùng cho phép khi tích hợp sẵn sàng: tối đa **2 lượt smoke** với dữ liệu demo/tổng hợp, chỉ sau khi xác nhận được miễn phí; không bật billing/nạp tiền/chuyển provider. Lượt này dùng **0/2**, không liên lạc cloud hoặc bật GKE.

## Tiêu chí và giới hạn của mốc

Hoàn thành khi load được fixture thành model, giữ nguyên nội dung/đơn vị, từ chối dữ liệu sai theo các quy tắc trên, CLI thành công/thất bại đúng và kiểm thử tự động đạt. Đây là kiểm thử phần mềm parser bằng dữ liệu tổng hợp, độc lập với tập dev/test nghiên cứu và chưa nghiệm thu F01-F13 hay G0/G1.

P0-S2 đã triển khai và kiểm thử phạm vi offline: cạnh đúng chiều có bằng chứng, không tạo cạnh nội service hoặc nối khác trace, thiếu parent có gap, gom cạnh không mất bằng chứng và CLI xuất JSON. Kiểm thử tái sử dụng fixture P0-S1 cùng các biến thể tổng hợp trong `tests/test_service_graph.py`; repo chưa có snapshot thật. Chưa chứng minh tương thích Jaeger live hay hoàn thành toàn bộ mục 6.3 của PDF. Chưa tính số RPC, tỉ lệ lỗi, p95, self-time, W/B, scoring hoặc dựng nút callee suy đoán.

S4 bổ sung NDJSON chuẩn hóa, ghép logs và observed self-time; chưa hỗ trợ raw OpenSearch export, Prometheus, K8s Events, OTLP JSON, file nén, manifest/split, tự chọn W/B, sampling, Drain3/template mới, B1, LLM, database hoặc live adapter. Reader nạp dữ liệu vào bộ nhớ; chỉ cân nhắc streaming/index tối ưu khi đo snapshot thật. Chưa kiểm chứng định dạng export/phiên bản Jaeger của cụm hiện có; cần đối chiếu file thật trước khi tuyên bố tương thích tích hợp.

RVS-01 đến RVS-08 trong PLAN vẫn là đề xuất, chưa thành yêu cầu đã duyệt. Mốc này chỉ định nghĩa tập trường reader hỗ trợ; không quyết định cửa sổ thu ca, ground truth, schema báo cáo hoặc evaluator. Cụm Standard `depgraph-pilot` và namespace `depgraph-lab` giữ nguyên trạng thái do người dùng quản lý.
