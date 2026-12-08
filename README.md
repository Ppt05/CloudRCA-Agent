# CloudRCA-Agent — demo local

Luồng demo: Next.js → session → FastAPI → hàng đợi PostgreSQL → worker → bốn vai trò LangGraph/Gemini + Groq + OpenRouter → báo cáo → evidence. Demo dùng snapshot tổng hợp hoặc snapshot JSON người dùng cung cấp; **chưa có adapter telemetry live**.

Mốc sửa lỗi 07/12/2026: 121 Python tests pass (cả test DB khi cấp PostgreSQL), smoke_demo và production build đạt trên Linux; chưa chạy lại Playwright/LLM thật. Prompt agent đã đổi nên cassette record trước 07/12 không replay được nữa, cần record lại. Kiểm chứng mốc Gemini trước đó: 109 Python tests pass, 1 skip DB opt-in; production build và browser snapshot đạt. Gemini trả JSON hợp lệ trong smoke nhỏ; luồng DB/API/worker/replay ba provider đạt với phản hồi LLM giả lập. **Browser dùng LLM thật chưa đạt toàn luồng** do Gemini 503/timeout; trả partial có lý do, chưa có mẫu live đầy đủ của cấu hình ba provider. Xem PROGRESS để phân biệt kết quả và số request thật đã dùng.

## Chạy trên máy này

Từ PowerShell trong `E:\CloudRCA-Agent\CloudRCA-Agent`:

```powershell
# Chỉ cần sau khi thay dependency; không cài vào Python runtime chung.
.\.venv\Scripts\python.exe -m pip install -r requirements-demo.txt
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ..

# Giữ terminal này mở.
.\.venv\Scripts\python.exe -m scripts.demo
```

Cũng có wrapper `scripts/demo.ps1` nếu policy hiện tại cho phép chạy script; không cần đổi execution policy. Mở **http://127.0.0.1:3000**. Tài khoản là `demo@localhost`; mở `.local/demo/login.json` bằng editor để lấy mật khẩu demo được tạo ngẫu nhiên. Không phải key Groq, không commit/chia sẻ file này. Session dùng cookie HttpOnly/SameSite=Strict, lưu hash token trong PostgreSQL và hết hạn sau 8 giờ.

Launcher tự tạo **PostgreSQL local riêng**, SCRAM/password ngẫu nhiên, cổng loopback trống; không dùng database hiện có. API bind `127.0.0.1:8000`, web `127.0.0.1:3000`; nếu cổng bận launcher dừng trước khi khởi động. `.env` chỉ được nạp qua loader cho GROQ_API_KEY, OPENROUTER_API_KEY, GEMINI_API_KEY (hoặc GOOGLE_API_KEY) và GEMINI_MODEL; DATABASE_URL của demo được truyền trong environment, không in ra.

Để dừng, nhấn Ctrl+C trong terminal launcher hoặc chạy ở terminal khác:

```powershell
.\.venv\Scripts\python.exe -m scripts.demo --stop
```

Launcher dừng đúng các tiến trình nó tạo và PostgreSQL riêng, giữ dữ liệu dưới `.local/demo/data`. Chạy lại cùng lệnh để đọc các sự cố/báo cáo cũ. Log từng tiến trình nằm dưới `.local/demo`; không publish API chưa qua nghiệm thu cloud ra mạng.

## Model theo vai trò

`CLOUDRCA_LLM_PROFILE` (trong `.env` hoặc environment) chọn cấu hình: `demo_mixed` (mặc định, bảng dưới) hoặc `single_groq` (mọi vai trò dùng Groq `openai/gpt-oss-120b`). Phân vai trong bảng dưới là thiết kế mặc định; `single_groq` dùng khi cần so sánh các phương pháp trên cùng một model, xem PLAN D-02. `/api/health` cho biết cấu hình đang dùng.

Thực nghiệm và live GKE: đặt `CLOUDRCA_CAPTURE_CONFIG=datasets/experiment-config.json` để bật nguồn "GKE live" trong UI (port-forward Jaeger/OpenSearch/Prometheus như [runbook](docs/experiment-runbook.md)). `CLOUDRCA_RESULTS_PATH` (mặc định `datasets/results/results.json`) là file mà trang `/results` đọc.

Triển khai lên GKE (Docker, Helm chart, RBAC chỉ đọc, NetworkPolicy, script bật/tắt): xem [docs/k8s-runbook.md](docs/k8s-runbook.md).

| Vai trò | Provider/model |
| --- | --- |
| Coordinator | Gemini / GEMINI_MODEL trong .env; hiện gemini-4-hydrogen |
| Trace, Logs/context | Groq / openai/gpt-oss-120b |
| Synthesizer, Synthesizer repair | OpenRouter / nvidia/nemotron-3.5-super-vl:free |

Đã có ba key trong `.env`; loader chỉ báo presence, không in giá trị. Gemini dùng endpoint tương thích OpenAI của Google, reasoning_effort=low, JSON object; không thêm SDK hoặc công cụ trả phí của Google. Vì trần token Gemini bao gồm cả suy luận bắt buộc, adapter dùng max(role limit, 4096) làm trần tổng; finish_reason=length dừng với `gemini_output_truncated`, không retry. Cap được ghi vào usage để cassette cũ dùng cap gốc. Không chỉnh prompt/trọng số theo kết quả thử.

Cần GEMINI_MODEL là mã model đầy đủ (ví dụ `gemini-4-hydrogen`, không phải `gemini-4-hydro`). Loader chấp nhận GEMINI_API_KEY hoặc GOOGLE_API_KEY, ưu tiên environment tiến trình hơn file; cùng lớp cấu hình thì GEMINI_API_KEY được ưu tiên. Thiếu key/model trả partial, không tự dùng Groq thay Coordinator.

Model OpenRouter được cố định `:free`, giá prompt/completion bị giới hạn 0 và tắt provider fallback. Reasoning được tắt cho synthesis, không lưu reasoning_details của các provider. Thiếu key/quota không tự chuyển provider hoặc model trả phí. Trong báo cáo mở **Model theo vai trò** để xem provider/model thực tế đã gọi. App không biết số lượt dùng từ ứng dụng khác; lấy dashboard tài khoản làm căn cứ quota. Cấu hình ba provider là cấu hình demo riêng, không lấy nó thay cùng-model baseline trong thực nghiệm.

### Dừng khi hết quota, tránh phí API

Lượt gọi thật nhận HTTP 429 hoặc 402 dừng investigation ngay, ghi `quota_exhausted` hoặc `payment_required` vào gaps và trả báo cáo partial. Không đợi/retry lỗi quota, không chạy tiếp vai trò sau, không tự đổi provider/model hoặc nâng billing. Phiên record mới do người dùng tạo vẫn có thể gửi request mới; app không có bộ đếm quota toàn tài khoản. Replay cassette cũ có thể phát lại các retry đã lưu nhưng không gọi mạng.

Điều kiện tránh phí còn nằm ở tài khoản nhà cung cấp: giữ Groq ở Free Plan; dùng Gemini key thuộc **project Free Tier riêng, chưa liên kết billing**. Không bấm Set up billing/nâng tier/nạp tiền. Không tắt billing của project GKE đang dùng chung vì có thể ảnh hưởng tài nguyên cloud. OpenRouter giữ model `:free` và giá prompt/completion tối đa 0. Chỉ giới hạn số request/token trong app không chứng minh một key thuộc gói miễn phí; key thuộc paid tier có thể bị tính phí ngay từ request đầu. Chưa xác minh billing tài khoản.

Nguồn: [Gemini billing](https://aistudio.google.com/docs/billing), [Groq rate limits](https://console.groq.com/docs/rate-limits), [OpenRouter free models](https://openrouter.ai/docs/guides/routing/model-variants/free).

## Trình diễn trong 5 phút

1. Đăng nhập. Chọn sự cố đã có để xem lịch sử, hoặc tạo sự cố với mô tả biểu hiện trung tính, không dùng tên cờ/nhãn đáp án.
2. Chọn snapshot tổng hợp. `Chỉ B1` chạy không có LLM; điểm thiếu vẫn null, không tự điền ranking.
3. Chọn `LLM thật + record` nếu cần một lượt mới: Coordinator dùng Gemini, Trace/Logs dùng Groq, Synthesizer/repair dùng nvidia/nemotron-3.5-super-vl:free trên OpenRouter. Lượt này tiêu quota thật; theo dõi agent/tool trong tiến trình. Fixture thiếu dữ liệu nên báo cáo partial hoặc `root_cause=null` là kết quả hợp lệ.
4. Bấm evidence chip hoặc thành phần B1 để mở bản ghi đã che; Escape/Đóng để trở lại. Thời gian UI dùng Asia/Ho_Chi_Minh.
5. Chọn một phiên **record**, bấm `Dùng ID cho replay`, bắt đầu phiên mới. Phải dùng cùng snapshot. Giao diện ghi ĐANG PHÁT LẠI và 0 token mới; cassette giữ provider/model gốc kể cả khi cấu hình .env đã đổi.

Nhập snapshot riêng bằng file JSON có cùng schema với `/api/demo/snapshot`: data_origin, window/baseline (Unix microseconds), snapshot Jaeger và logs/signals normalized. File tối đa 10 MB; nguồn được gắn user_provided_snapshot, không tự chứng nhận dữ liệu thật. UI không nhận file key, đường dẫn máy chủ hay ground truth.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
.\.venv\Scripts\python.exe -B -m scripts.smoke_demo

# Opt-in: chạy Gemini + Groq + OpenRouter thật, record rồi replay không cần key.
.\.venv\Scripts\python.exe -B -m scripts.smoke_demo --llm

# Khi demo launcher đang chạy; dùng Microsoft Edge cài trên máy.
Set-Location frontend
npm.cmd run test:e2e
# Opt-in: browser tạo record thật và replay, có tiêu quota ba provider.
$env:DEMO_TEST_LLM = '1'
npm.cmd run test:e2e
Remove-Item Env:\DEMO_TEST_LLM
```

Smoke dùng cluster thử UUID riêng, test worker chết/worker thứ hai/retry, hủy phiên running, session và persistence. Chỉ công nhận roundtrip khi exit 0. Test PostgreSQL opt-in trong unittest có thể skip khi không cấp URL; không tính skip là pass. Screenshot sau đăng nhập ở `.local/browser`; không lưu trace đăng nhập.

## Chuẩn bị chạy ngoài máy local

Chưa triển khai cloud. Các điểm cấu hình đã sẵn:
- `DATABASE_URL` mặc định chỉ nhận loopback. Muốn dùng PostgreSQL trong cluster, khai báo đúng host trong `CLOUDRCA_DATABASE_HOSTS`, ví dụ `cloudrca-postgres.cloudrca-app.svc.cluster.local`.
- Web đọc `API_ORIGIN` lúc build để trỏ proxy `/api` tới API Service.
- Launcher demo nhận `CLOUDRCA_PG_BIN` hoặc `--pg-bin` trên Linux/macOS.

## Thiết kế và giới hạn

- Một worker hoạt động tại một thời điểm theo PLAN. PostgreSQL session advisory lock được giải phóng khi worker chết; worker tiếp theo giữ lock rồi chuyển running cũ sang interrupted. Không resume checkpoint. Finish chỉ ghi khi status còn running, terminal result không ghi lại.
- Hủy dùng cùng transaction advisory gate với công cụ/LLM. Request hủy có thể đợi lượt đang chạy (HTTP tối đa 30 giây); sau khi xác nhận không có lượt mới. Lượt đã gửi không thể thu hồi token.
- LangGraph chạy một vòng coordinator → trace → logs/context → synthesizer, có một lượt sửa báo cáo khi schema/citation sai. Runtime cấp công cụ theo vai trò, không giao shell/quyền ghi/Secret cho agent. Đây **chưa phải** vòng điều phối nhiều lượt/điều kiện dừng đầy đủ mục 7.1 hay baseline B3 ReAct.
- Chín công cụ chỉ đọc snapshot có giới hạn số bản ghi và cửa sổ tối đa 2 giờ. `get_k8s_context` báo thiếu pod specs vì schema normalized hiện chỉ có events. Đồ thị chưa có đầy đủ thống kê cạnh W/B.
- Ngân sách: 5 phút, 12 lượt LLM gồm retry, 20 lượt tool, 60.000 UTF-8 input bytes làm cận trên bảo thủ cho token. Per-call HTTP có deadline tuyệt đối tối đa 30 giây. Retry 5xx/network và lỗi JSON sinh ra bị provider từ chối, tối đa 2 lần; dừng ngay ở 429/402, không retry lỗi auth/parameter thông thường, không tự chuyển provider. OpenRouter tối đa 2 lượt mỗi investigation gồm retry/repair. Quota/budget/missing data trả partial có lý do.
- Migration 0003 thêm provider/model cho từng llm_call; report có models theo vai trò. Chỉ lưu hash request đã che, message trả lời và usage; không lưu authorization hoặc reasoning nội bộ. Replay kiểm hash request/role theo thứ tự, từ chối lệch snapshot/cassette; thay pipeline/prompt có thể khiến cassette cũ không còn khớp. Giữ phiên bản code khi trình diễn replay. Cassette Groq/hybrid cũ giữ provider/model đã ghi, không tự đổi Coordinator sang Gemini hoặc Synthesizer sang OpenRouter. Cassette Gemini giữ model đã ghi kể cả khi GEMINI_MODEL đổi hoặc không còn key; record mới dùng phân vai mới.
- Validator xác minh citation tồn tại, đúng phiên/scope W/B và lineage template. Template cùng log nguồn không phải hai nguồn độc lập. Kiểm tra này không chứng minh cơ chế nhân quả; cần người đối chiếu hỗ trợ phát biểu. Redaction theo mẫu/khóa, email và IP nội bộ, chưa nhận diện mọi secret không nhãn. Input gốc lưu riêng cho worker, không được trả qua API evidence.
- GKE chưa được triển khai bởi mốc này. Kiểm tra chỉ đọc ngày 03/12 thấy cluster hiện có 2 node RUNNING, nhiều workload Running và một collector Pending; không tạo/tăng/tắt tài nguyên cloud. Sản phẩm local không tự tắt cluster đó. Không tuyên bố F11/RBAC của worker cloud hoặc toàn bộ P0 đã đạt.

Kết quả nghiệm thu và phần còn thiếu: [docs/acceptance.md](docs/acceptance.md). Lịch sử thực hiện: [docs/PROGRESS.md](docs/PROGRESS.md).

Nguồn API đối chiếu: [Gemini OpenAI compatibility](https://aistudio.google.com/docs/openai), [Gemini thinking/token cap](https://aistudio.google.com/docs/thinking#token-limits), [Groq GPT-OSS](https://console.groq.com/docs/model/openai/gpt-oss-120b), [Groq structured outputs](https://console.groq.com/docs/structured-outputs), [LangGraph graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [Next.js installation](https://nextjs.org/docs/app/getting-started/installation).
