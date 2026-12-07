# B1 và tích hợp API/PostgreSQL cho snapshot

## Trạng thái kiểm chứng hiện tại

Ngày 03/12/2026: smoke `--api` trên cluster PostgreSQL local riêng và fixture tổng hợp đã exit 0. Native persistence, API/worker roundtrip và cleanup đều verified. Kiểm tra 35 evidence, nội dung đã che, cách ly hai investigation dùng chung source ID và đọc lại sau khi tạo app mới.

`.venv` đã có dependency cần thiết. Full offline suite: **87 ca, 86 đạt, 0 fail, 1 skip** (unittest integration opt-in chưa được cấp URL); cùng đường integration đã chạy thật qua smoke riêng. Lỗi restricted-token trước đây là lịch sử; không thay quyền/token/sandbox.

Kết quả chỉ xác nhận tích hợp local trên dữ liệu tổng hợp; chưa có snapshot/LLM thật, chưa nghiệm thu toàn bộ P0. Mốc demo sau đó đã thêm F09/session/LangGraph/Groq và UI; xem README và acceptance.md. Những hạn chế/kiểm tra của các mốc cũ được giữ trong PROGRESS.

## B1 đối chiếu PLAN 6.4

Giữ công thức `sum(w_i * normalized_i) * (1 - lambda * P_prop)`, 5 trọng số bằng nhau **0,2**, `lambda = 0,5`. Đây là heuristic xếp hạng trên snapshot quan sát được, không chứng minh nguyên nhân hoặc cơ chế lan truyền. Không tạo phát biểu RCA chỉ từ điểm; mọi thành phần giữ ID telemetry nguồn và cách tính. Registry không dùng `ev:corr` tự chứng minh cho điểm của chính nó.

PLAN quy định tín hiệu và hệ số nhưng chưa chốt chi tiết mọi phép tổng hợp. Các quy ước thực thi dưới đây được ghi công khai, không coi là thay đổi PLAN hoặc phê duyệt RVS, không chọn bằng hiệu chỉnh trên test nghiên cứu:

| Thành phần | Giá trị thô và phép tính | Thiếu dữ liệu / bằng chứng |
| --- | --- | --- |
| `E_own` | Số span lỗi W không có **con trực tiếp quan sát được** nào lỗi, chia tổng span W của service | Giữ toàn bộ mẫu số, ID span lỗi tự sinh quan sát được và ID con đã kiểm tra. Parentage không hợp lệ/thiếu ở mẫu W làm giá trị null. Không thấy con không chứng minh trace đầy đủ |
| `L_self` | `max(0, p95_self_time(W) - p95_self_time(B))`, đơn vị microsecond, nearest-rank như S3/S4 | Thiếu B/mẫu B, hoặc có self-time null trong W/B: null; không bỏ mẫu lỗi rồi coi là thống kê đầy đủ. ID span W/B và p95/số mẫu được lưu |
| `G_log` | Dùng **Drain3** theo service trên log B rồi W theo timestamp/evidence ID; đếm cluster mẫu ERROR/exception có trong W nhưng không ở B | `severity=ERROR` hoặc trường có cấu trúc `exception_type`, không suy từ chữ error trong body. B không có/nguồn log không có/thiếu Drain3: null. Template giữ hash và lineage log ID; body log đã che dữ liệu nhạy cảm nằm trong registry để kiểm chứng |
| `K_k8s` | Số UID event bất thường trong W: type Warning hoặc reason OOMKilled/Unhealthy/BackOff | Nguồn không được cung cấp: null. List được cung cấp nhưng rỗng: số quan sát 0, không chứng minh hệ thống khỏe. UID/reason/type/timestamp được giữ |
| `M_res` | Cho CPU và memory: `max(0, (mean(W)-mean(B))/population_stddev(B))`; lấy max của hai resource | Cần ít nhất 1 mẫu W và 2 mẫu B **cho cả hai resource**. Thiếu nguồn/mẫu: null. SD=0 và mean không đổi: 0; SD=0 nhưng có thay đổi: null, không epsilon/Infinity. Tràn số cũng null. Giữ mẫu, mean, SD, z-score, đơn vị và ID |
| `P_prop` | Số span lỗi W có con trực tiếp lỗi **ở service khác**, chia số span lỗi W | W có span nhưng không có span lỗi thì quy ước 0. Không có span W hoặc parentage không hợp lệ/thiếu: null. ID parent/child và numerator/denominator được giữ. Tên hệ số theo PLAN, chỉ là đồng xuất hiện lỗi trên quan hệ gọi, không khẳng định lỗi đã lan truyền |

Chọn W/B theo `startTime` như S3, giữ context con ngoài cửa sổ để kiểm tra trực tiếp; metric/event/log dùng timestamp `[start,end)`. Self-time có coverage observed-children như S4, không phải số đo tuyệt đối khi snapshot thiếu span. `E_own` dùng mẫu số tất cả span W, `P_prop` dùng mẫu số span lỗi W; hai tỷ lệ khác nhau.

Ứng viên B1 gồm mọi service có telemetry hợp lệ từ span/log/metric/event trong **W hoặc B**, giữ loại `flagd`/`loadgenerator`. Context ngoài W/B không sinh ứng viên. Service không có span W vẫn giữ các tín hiệu nguồn khác; `E_own`, `L_self`, `P_prop` là null với `no_spans_in_analysis_window`. Không suy thiếu span thành 0 lỗi hoặc đổi trọng số.

Registry giữ body/exception_type log và operation_name/tags/process_tags span, cùng ID/source/timestamp/scope. `shared/redaction.py` che các khóa credential, Bearer/Basic, assignment password/token/API key, cookie header, URL credential, email, PEM private key và IP nội bộ IPv4/IPv6 (private/loopback/link-local) trong nội dung; không thay identity hoặc dữ liệu nguồn đầu vào. DB che khi ghi và khi đọc evidence, giữ điều kiện investigation_id. Bản ghi cũ thiếu body/tags không tự bổ sung được. Đây là quy tắc theo mẫu đã biết, chưa phát hiện mọi secret/PII không nhãn. Input snapshot riêng cho worker vẫn theo thiết kế cũ, không được trả ở evidence endpoint.

Schema JaegerSpan kiểm tra error tag trước queue: `error` phải `type=bool`/boolean, `otel.status_code` phải `type=string`/UNSET, OK hoặc ERROR. Tag khác giữ nguyên. Tag sai ở cả W/B/context bị từ chối sớm; API trả 422 và không phản hồi raw input.

Chuẩn hóa từng cột bằng `raw / max(raw)` trên service ứng viên quan sát được; cột toàn 0 cho 0. Không dùng min-max khiến cả nhóm tín hiệu dương bằng nhau biến thành 0. Null không tham gia lấy max, giữ null và cờ `population_complete=false`; max và các service đạt max được ghi trong kết quả. Không tự loại service khỏi phép chuẩn hóa để làm điểm đẹp hơn. `flagd`/`loadgenerator` tiếp tục bị loại theo quy ước S3.

**Thiếu thành phần không đổi trọng số:** `partial_score` chỉ là tổng các phần sẵn có với đúng trọng số gốc rồi nhân hệ số, `available_weight` cho biết độ phủ. Không chia lại cho tổng trọng số còn lại. Nếu không tính được `P_prop` hoặc không có phần tính được thì partial_score cũng null. Không coi các partial_score khác độ phủ là một bảng xếp hạng B1 đầy đủ.

Chỉ khi mọi ứng viên có cả 5 phần và `P_prop` hợp lệ mới có `b1.status=complete`, `score` và `ranking`; nếu không, full score là null và ranking rỗng. `complete` ở đây chỉ là **đủ phép tính trên input đã cung cấp**, không chứng nhận đầy đủ telemetry, tính nhân quả hay nghiệm thu G1. `report.status` vẫn có thể partial vì log chưa ghép/gaps khác dù đủ phép tính B1.

Score dùng độ chính xác 12 chữ số thập phân khi so hạng; đồng điểm giữ cùng hạng cạnh tranh `1,1,3`, tên service chỉ sắp hiển thị. Top-5 tối đa 5 dòng; nếu hòa ở biên thì `tie_at_cutoff=true`, toàn bộ service/điểm vẫn có trong `services`. Không tự chọn một nguyên nhân gốc theo tên.

Mẫu p95 dưới 20 có warning/số mẫu (20 là mốc tương ứng một quan sát ở đuôi 5%); không đổi score/ngưỡng vì warning. Metric B dưới 2 không tính z-score. Tất cả thống kê chỉ mô tả mẫu hiện có, chưa đo độ ổn định hay sampling/mức tải tương đương.

## Chạy B1 hiện tại, không cần API/database

Từ `E:\CloudRCA-Agent\CloudRCA-Agent`:

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m shared.snapshot tests/fixtures/synthetic_correlation.json --b1 --logs tests/fixtures/synthetic_logs.ndjson --signals tests/fixtures/synthetic_signals.json --window 10000000 11000000 --baseline 1000000 2000000
& $pythonExe -m unittest discover -s tests -v
```

`--correlate`, `--stats`, `--graph` và CLI đếm mặc định giữ cách chạy cũ. Chỉ `--b1` nhận `--signals`. Không thay S4 thành một báo cáo LLM giả. Khi chưa có Drain3, `G_log.raw_value=null`, lý do `drain3_not_installed`; không thay bằng nhóm chuỗi exact-match hay parser khác.

`synthetic_signals.json` là fixture **viết tay hoàn toàn tổng hợp**, nối với W/B của S4. Input JSON có `metrics` và `events`, mỗi nguồn có thể là null (chưa cung cấp) hoặc list (đã cung cấp, có thể rỗng). Metric gồm `query_key`, `service`, `resource=cpu/memory`, `unit=cores/bytes`, `timestamp_us`, `value` hữu hạn không âm. Event gồm `uid`, `service`, `timestamp_us`, `event_type=Normal/Warning`, `reason`. Từ chối ID nguồn trùng, unit sai hoặc NaN/Infinity; đây chưa phải parser raw Prometheus/Kubernetes.

Đáp án tính tay chính: payment có `E_own=1/2`, tăng p95 self-time `1500 µs`; checkout có CPU B=(1,3), mean=2, SD=1, W mean=4 nên z=2; memory B=(10,14), mean=12, SD=2, W=14 nên z=1, do đó M_res checkout=2. Checkout có 1 event Unhealthy, payment có 0 event bất thường. Khi log chưa tính được, partial_score cả hai là 0,4 với độ phủ 0,8, full score null. Nếu thêm tag lỗi cho checkout root có downstream payment lỗi, P_prop checkout=1, partial_score checkout=0,2; đây vẫn chỉ là heuristic.

## Cấu hình `.env` bằng đường dẫn tường minh

`load_settings()` **chỉ** đọc đường dẫn tường minh qua `CLOUDRCA_ENV_FILE` hoặc tham số `--env-file` của lệnh kiểm tra; không quét parent/cwd tự động. Chỉ nạp `DATABASE_URL`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY` (alias `GOOGLE_API_KEY`) và `GEMINI_MODEL`; biến môi trường tiến trình có ưu tiên cao hơn file, GEMINI_API_KEY ưu tiên hơn alias trong cùng lớp. Hỗ trợ assignment một dòng, `export`, quote và comment kiểu shell; không nội suy biến hoặc hỗ trợ multiline dotenv. Không di chuyển/sao chép file key vào repo.

**Kiểm tra thực tế ở lượt này khác nhật ký trước:** không còn tìm thấy `E:\CloudRCA-Agent\.env`; quét tên file thấy `E:\CloudRCA-Agent\CloudRCA-Agent\.env`. Git xác nhận file hiện tại bị ignore và không được track. Codex không tạo, di chuyển hoặc sao chép file này. Loader chỉ xác nhận `groq_api_key_present=true`, `database_url_present=false`; không kiểm chứng key hoạt động. Ví dụ bên dưới dùng đường dẫn hiện tìm thấy; nếu người dùng giữ file ở vị trí khác ngoài repo thì đặt biến tới chính đường dẫn đó, không copy key vào repo để chạy ứng dụng.

```powershell
$env:CLOUDRCA_ENV_FILE = 'E:\CloudRCA-Agent\CloudRCA-Agent\.env'
& $pythonExe -m backend.config
# Hoặc chỉ rõ file cho lần kiểm tra:
& $pythonExe -m backend.config --env-file 'E:\CloudRCA-Agent\CloudRCA-Agent\.env'
```

Chỉ in `database_url_present`/`groq_api_key_present`/`openrouter_api_key_present`/`gemini_api_key_present`/`gemini_model_present`. Credential dùng `SecretStr`, không đi vào report, event, JSON cấu hình hoặc traceback trả về API. Lỗi validation API chỉ trả location/type, không raw input; lỗi database/worker trả mã/thông báo cố định. API không nhận đường dẫn file máy chủ để tránh biến endpoint thành cách đọc `.env`.

Để chạy lưu trữ, người dùng cần database PostgreSQL **local riêng** và đặt `DATABASE_URL` vào file env ngoài repo hoặc môi trường tiến trình. Dạng mẫu (không phải credential thật): `postgresql+psycopg://USER:PASSWORD_URL_ENCODED@127.0.0.1:5432/cloudrca_snapshot`. Loader hiện từ chối database remote/SQLite và query override; không tự liên lạc cloud. Key Groq có thể được nạp an toàn nhưng không có client/gọi Groq trong mốc này.

## Bước người dùng thực hiện để gỡ chặn kiểm chứng

Chạy bằng PowerShell người dùng thông thường có truy cập package index/PostgreSQL, **không cần thay ACL hoặc tắt sandbox của Codex**:

```powershell
# .venv đã được tạo trong repo, dùng Python/Pydantic runtime hiện có.
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-api.txt
& $py -m unittest discover -s tests -v
& $py -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
```

`requirements-api.txt` là ràng buộc version theo major, **chưa phải lockfile đã kiểm chứng tích hợp**. `.venv` hiện có dependency nhưng PostgreSQL smoke vẫn bị chặn. Cần chốt version trước thực nghiệm; không chỉnh parser/score theo tập test nghiên cứu.

Smoke dùng cluster **mới riêng** dưới `.local/pg-smoke/<uuid>`, cổng loopback trống, password ngẫu nhiên/SCRAM, không động vào service/data PostgreSQL hiện có. Chạy SQL migration rồi kiểm tra commit/đọc lại qua kết nối psql khác; với `--api` còn bắt buộc FastAPI/SQLAlchemy/worker thật, mở evidence đúng phiên và đọc lại sau khi tạo app mới. Không có SQLite/mock fallback. Script dừng server của chính nó trong finally; dữ liệu thử giữ trong `.local/` đã ignore. Nếu restricted-token error còn xảy ra, báo đúng kết quả, không bỏ cơ chế token để cố chạy server.

Không `--api` chỉ kiểm tra schema/native PostgreSQL persistence, **không** được gọi đó là API integration. Mã thoát 0 với `api_worker_roundtrip=verified` mới chứng minh luồng thật đã qua trên database thử. Lượt kiểm chứng ngày 03/12/2026 đã có kết quả verified này trên cluster thử riêng.

## Chạy API/worker sau khi đã gỡ chặn

Đặt DATABASE_URL local riêng trong env ngoài repo, rồi trong từng terminal:

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:CLOUDRCA_ENV_FILE = 'E:\CloudRCA-Agent\CloudRCA-Agent\.env'
& $py -m backend.config
& $py -m backend.database init
& $py -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000
```

Terminal worker riêng, cùng cấu hình:

```powershell
& $py -m backend.worker
# Hoặc xử lý tối đa một phiên queued:
& $py -m backend.worker --once
```

Luồng API:

| Route | Hành vi |
| --- | --- |
| `POST /api/incidents` | Tạo Incident manual, description/service |
| `GET /api/incidents` | 100 incident mới nhất |
| `POST /api/incidents/{id}/investigations` | Input JSON `data_origin`, snapshot, logs/signals tùy chọn và W/B; lưu queued, trả 202/ID. Chặn hai phiên đang hoạt động cùng incident bằng lock/index, trả 409 |
| `GET /api/investigations/{id}` | Trạng thái/UTC timestamp/error code; không trả input thô |
| `GET /api/investigations/{id}/events` | queued → running → completed/partial/failed |
| `GET /api/investigations/{id}/correlation` | Đọc CorrelationResult B1 và registry đã lưu, không phải báo cáo RCA |
| `GET /api/evidence/{evidence_id:path}?investigation_id=...` | Đúng evidence trong đúng phiên; không đọc nhầm snapshot phiên khác |
| `GET /api/health` | reachable/degraded và boolean cấu hình, không credential |

Tạo payload demo bằng `& $py -m scripts.demo_request` (chỉ fixture tổng hợp) để POST vào investigations. `data_origin` bắt buộc là synthetic hoặc user_provided_snapshot; hệ thống lưu lời khai nguồn, `origin_independently_verified=false`, `llm_used=false`, không tự gọi dữ liệu đó là snapshot thật đã được kiểm chứng.

`backend/migrations/0001_snapshot.sql` có Incident, Investigation, InvestigationEvent, CorrelationResult, Evidence và version 1. Result/evidence/trạng thái cuối ghi trong một transaction. Input lưu riêng để worker đọc sau, credentials cấu hình không nằm trong payload. Claim queue dùng `FOR UPDATE SKIP LOCKED`; worker deterministic B1 là process riêng, không chạy tính toán trong request tạo phiên.

Backend hiện đã có session, hủy, F09 local, LangGraph/Groq, RCA report và Next.js trong mốc demo ngày 03/12/2026. API mặc định yêu cầu đăng nhập; smoke cũ dùng app nội bộ opt-out auth. Xem [README](../README.md) để chạy launcher tạo database/account riêng và [acceptance.md](acceptance.md) để phân biệt phạm vi local đã đạt với live/cloud/P0 còn thiếu. Chưa có Alembic upgrade framework, live adapters hay vòng điều phối nhiều lượt đầy đủ.

Các API thư viện tham khảo từ nguồn chính thức: [FastAPI TestClient](https://fastapi.tiangolo.com/tutorial/testing/), [SQLAlchemy PostgreSQL/JSONB](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#jsonb), [Drain3 template miner](https://github.com/logpai/Drain3). Kế hoạch nội bộ vẫn là [PLAN.md](PLAN.md), kết quả chạy thực tế tại [PROGRESS.md](PROGRESS.md).
