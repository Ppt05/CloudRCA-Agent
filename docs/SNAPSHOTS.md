# Mốc P0-S1: đọc JSON trace Jaeger cục bộ

Mốc này thực hiện một phần mục 5/10.1 của [kế hoạch](PLAN.md): đọc dữ liệu traces đã lưu từ Jaeger, kiểm tra cấu trúc rồi trả model Pydantic dùng được từ Python. Có CLI kiểm tra file và đếm trace/span/service. Không cần cluster, Docker, network hoặc API key.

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
- JSON hỏng, khóa JSON trùng (kể cả lồng nhau), NaN/Infinity, sai encoding hoặc không đọc được file đều báo lỗi. CLI trả mã 2, không in traceback hay payload telemetry trong lỗi schema; thành công trả mã 0 và chỉ in số đếm/tên service.

Các trường khác được giữ lại, kể cả tags, references, logs trong span, warnings và metadata. **Giữ lại không đồng nghĩa đã kiểm tra ngữ nghĩa của chúng.** `references` chưa được dùng để kiểm tra parent, phát hiện chu trình hay dựng đồ thị; tags chưa được dùng để suy ra trạng thái lỗi. Không yêu cầu parent xuất hiện đầy đủ, vì snapshot có thể thiếu spans.

## Dùng từ Python

```python
from shared.snapshot import load_jaeger_snapshot

snapshot = load_jaeger_snapshot("tests/fixtures/synthetic_jaeger.json")
for trace in snapshot.data:
    for span in trace.spans:
        service = trace.processes[span.process_id].service_name
        print(service, span.trace_id, span.span_id, span.start_time, span.duration)

# Giữ tên trường/metadata gốc khi cần xem lại dữ liệu đã kiểm tra.
payload = snapshot.model_dump(by_alias=True)
```

Reader chỉ đọc đúng file được chỉ định; không quét thư mục, tự tìm nhãn hoặc sửa file. Caller nhận `OSError`, `UnicodeError`, `ValueError`/`pydantic.ValidationError` nếu đầu vào không hợp lệ; tránh ghi nguyên `ValidationError` có input vào log ứng dụng sau này. Model không tạo evidence ID và không chứng minh nguyên nhân sự cố.

## Tiêu chí và giới hạn của mốc

Hoàn thành khi load được fixture thành model, giữ nguyên nội dung/đơn vị, từ chối dữ liệu sai theo các quy tắc trên, CLI thành công/thất bại đúng và kiểm thử tự động đạt. Đây là kiểm thử phần mềm parser bằng dữ liệu tổng hợp, độc lập với tập dev/test nghiên cứu và chưa nghiệm thu F01-F13 hay G0/G1.

Chưa hỗ trợ OpenSearch NDJSON, Prometheus, K8s Events, OTLP JSON, file nén, manifest/split, chọn W/B, sampling, tương quan, LLM, database hoặc live adapter. Reader nạp một file vào bộ nhớ; chỉ cân nhắc streaming khi đo kích thước snapshot thật. Chưa kiểm chứng định dạng export/phiên bản Jaeger của cụm hiện có; cần đối chiếu một file thật trước khi tuyên bố tương thích tích hợp.

RVS-01 đến RVS-08 trong PLAN vẫn là đề xuất, chưa thành yêu cầu đã duyệt. Mốc này chỉ định nghĩa tập trường reader hỗ trợ; không quyết định cửa sổ thu ca, ground truth, schema báo cáo hoặc evaluator. Cụm Standard `depgraph-pilot` và namespace `depgraph-lab` giữ nguyên trạng thái do người dùng quản lý.
