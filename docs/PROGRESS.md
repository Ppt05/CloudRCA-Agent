# Tiến độ CloudRCA-Agent

Cập nhật: 03/12/2026, Asia/Ho_Chi_Minh. **Coordinator đã nối Gemini gemini-4-hydrogen; Trace/Logs giữ Groq, Synthesizer/repair giữ OpenRouter :free.** Ba provider dừng investigation ở HTTP 429/402, không retry quota/payment hoặc fallback. Full suite mới: **110 ca — 109 pass, 0 fail, 1 skip**. Smoke Gemini JSON thật đạt; PostgreSQL/API/worker/metadata/replay ba provider đạt với LLM fixture. Production build và browser snapshot đạt. **Browser LLM thật chưa đạt**: 3 lần kiểm tra thất bại do cutoff ban đầu (đã sửa), sau đó Gemini 503 và timeout. Đã dừng gọi API thật sau tổng 8 HTTP completion attempts trong mốc này; chưa có bằng chứng live toàn luồng ba provider. Chưa xác minh billing tài khoản; giới hạn live adapters/agent loop/full P0 vẫn theo README/acceptance.

## Hạ tầng hiện có do người dùng cung cấp

Nguồn: kết quả kiểm tra trực tiếp Google Cloud Console do người dùng cung cấp ngày 01/12/2026; Codex chưa truy vấn Console/API/cluster để xác minh độc lập.

| Thuộc tính | Thông tin được cung cấp |
| --- | --- |
| Project | `vivid-cache-514312-p2` |
| Cluster | `depgraph-pilot` |
| Zone | `us-central1-a` |
| Loại cụm | **GKE Standard**, khác GKE Autopilot trong PDF |
| Namespace | `depgraph-lab`, khác `cloudrca-lab` dự kiến trong PDF |
| Workload đã có | OpenTelemetry Demo, Jaeger, Prometheus, OpenSearch, `otel-collector-agent` |
| Node hiện tại | **0 node do người dùng chủ động tắt để tiết kiệm chi phí; không phải lỗi cần sửa** |
| Telemetry | Chưa kiểm chứng hoạt động hoặc khả năng truy vấn |

Ưu tiên tận dụng cụm/workload hiện có. Không bật cụm, tăng node, tạo cụm mới hoặc triển khai lại trong lượt này. Ghi nhận Standard/Autopilot và namespace là khác biệt thực tế cần đối chiếu khi làm hạ tầng; chưa sửa yêu cầu gốc trong PLAN, chưa coi các dự toán/quy tắc riêng Autopilot áp dụng được cho cụm Standard. RVS-01 đến RVS-08 vẫn là đề xuất chưa được duyệt; mốc cục bộ này không chốt cửa sổ B/W, ground truth, scoring hoặc schema báo cáo RCA.

## Nguồn và thư mục

- Thư mục làm việc ban đầu: `E:\CloudRCA-Agent`.
- Gốc Git thực tế, đã tồn tại trước phiên: `E:\CloudRCA-Agent\CloudRCA-Agent`.
- PDF duy nhất tìm được khi quét đệ quy: `E:\CloudRCA-Agent\CloudRCA-Agent\CloudRCA-Agent - Kế hoạch đề tài và triển khai (bản sửa đổi).pdf` (28 trang, 1.181.106 byte).
- SHA-256 PDF: `80dc041952144f1ebb5609d0c3f21af32118e75839c929e62811bd54bc2990f1`.
- [PLAN.md](PLAN.md) chứa toàn văn chuyển đổi theo trang, nội dung hình, liên kết gốc và phần đề xuất sửa riêng. [AGENTS.md](../AGENTS.md) hướng dẫn các phiên sau. [SNAPSHOTS.md](SNAPSHOTS.md) mô tả reader cục bộ, đầu vào hỗ trợ và cách chạy.

## Kiểm tra môi trường ban đầu (phiên tài liệu)

| Hạng mục | Kết quả quan sát | Giới hạn |
| --- | --- | --- |
| Cấu trúc ban đầu | Gốc Git chỉ có `.git/` và PDF; không thấy source, README, dependencies, test, fixture, config hay AGENTS cũ trong cây dự án | Chưa có code để chạy hoặc đánh giá tái sử dụng |
| Git | 2.44.0.windows.1; nhánh `main`, chưa có commit; PDF ban đầu chưa được track; upstream hiện `[gone]` trong metadata cục bộ | Không fetch, không kiểm tra remote, không commit/push |
| Quyền Git | Git báo khác chủ sở hữu do tài khoản sandbox khác tài khoản người dùng | Đọc bằng `git -c safe.directory=E:/CloudRCA-Agent/CloudRCA-Agent ...`; không sửa cấu hình global |
| Node | `node --version`: v24.14.0; có `npm.cmd`; danh sách package global trống | Chưa có frontend/dependencies để kiểm thử |
| Python trên PATH | Không có lệnh `python`; `py` có launcher nhưng báo không có Python đã cài | Chưa có môi trường Python riêng cho repo |
| Python cục bộ của Codex | Python 3.12.14 tại `C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`; có pypdf, pdfplumber, pypdfium2 | Đã dùng đọc và render PDF; không xem đây là môi trường phát triển đã thiết lập |
| PDF tools | Có `pdfinfo.exe`, `pdftoppm.exe` trong runtime Poppler của Codex; không có trên PATH; không tìm thấy `pdftotext` trên PATH | Dùng pypdf + pdfplumber để trích chữ, pypdfium2 để render |
| Docker | CLI 28.4.0; `docker info --format '{{.ServerVersion}}'` không kết nối được vì Access denied với config và named pipe daemon | Chưa xác nhận daemon hoạt động hay khả năng build/chạy container; không kết luận Docker hỏng |
| Kubernetes/cloud tools | Có `kubectl.exe` kèm Docker; không tìm thấy `gcloud`, `helm`, `uv`, `pytest` trên PATH | Không truy vấn cluster, tài khoản, billing, quota hoặc credential |
| Pilot cũ | Không có `DepGraph-RCA-thuc-nghiem` trong cây dự án đã quét | Chưa thể đánh giá adapter/parser tái sử dụng; không suy ra pilot không tồn tại ở nơi khác |

Trong phiên tài liệu không cài phần mềm, sửa PATH, đọc key, bật container, tạo cluster hoặc gọi LLM. Các quan sát “chưa có code” trong bảng là hiện trạng trước P0-S1; xem kết quả mới dưới đây.

## Việc đã hoàn thành trong phiên tài liệu

- [x] Quét thư mục gốc và các thư mục con, xác định repo và PDF; không tạo thêm thư mục dự án lồng nhau.
- [x] Đọc đủ 28/28 trang bằng trích xuất văn bản, đối chiếu ảnh render của mọi trang và đọc riêng sơ đồ trang 6.
- [x] Lưu toàn văn kế hoạch, P0/P1/P2, F01-F18, phương pháp đánh giá, công thức, lịch và URL trong PLAN. Ghi rõ lỗi định dạng chuyển đổi và ba ký tự khôi phục sau đối chiếu ảnh.
- [x] Ghi các đề xuất RVS-01 đến RVS-08 riêng, chưa sửa yêu cầu gốc: rò rỉ test, cửa sổ dữ liệu, citation, ground truth, đầu ra AC@k, thống kê, giao diện công cụ và điều kiện môi trường.
- [x] Tạo AGENTS và sổ tiến độ này.
- [x] Kiểm tra lại tính toàn vẹn tài liệu, liên kết nội bộ, đủ trang/mã tiêu chí và SHA-256 PDF sau khi ghi.

## Các mốc và tiêu chí hoàn thành

Lịch dưới đây giữ theo mục 13 của PDF, không phải cam kết đã thực hiện. Ngày nộp/bảo vệ chưa được xác nhận. Đã kiểm thử các lát cắt cục bộ P0-S1–S4; các mốc G0-G5 và phần còn lại chưa đạt. Các đề xuất rà soát vẫn cần được thống nhất trước khi thiết kế phần phụ thuộc vào chúng.

| Mốc | Thời gian gốc | Đầu ra và tiêu chí hoàn thành | Trạng thái / còn thiếu |
| --- | --- | --- | --- |
| D0 - Chuẩn bị tài liệu | 01/12/2026 | Đủ ba tài liệu; đọc đủ PDF; rà soát riêng; kiểm tra môi trường; PDF nguyên vẹn | Đã hoàn thành phạm vi tài liệu; không thay cho G0 |
| P0-S1 - Reader Jaeger cục bộ | 01/12/2026 (mốc nhỏ bổ sung theo chỉ đạo người dùng) | Schema trace/span/process; đọc JSON; từ chối đầu vào sai; giữ trường gốc; CLI chạy được; test tự động đạt | Đã hoàn thành phần parser với fixture tổng hợp; không thay cho nghiệm thu tích hợp/live |
| P0-S2 - Đồ thị gọi service offline | 02/12/2026 (mốc nhỏ theo chỉ đạo người dùng) | Tái sử dụng S1; nút từ process/span; cạnh parent-child liên service cùng trace; trace/span evidence; gaps khi thiếu parent; CLI JSON và kiểm thử | Đã đạt phạm vi offline được giao: 23 tests OK gồm hồi quy S1; chỉ dùng fixture tổng hợp, chưa kiểm chứng snapshot thật/live, không thay cho G1 |
| P0-S3 - Thống kê service và B0 offline | 02/12/2026 (mốc nhỏ theo chỉ đạo người dùng) | W/B tường minh; số span/lỗi, tỷ lệ lỗi, p95 microsecond và evidence; B0 theo số lỗi hoặc mức tăng p95, báo thiếu mẫu; CLI JSON/test | Đã đạt phạm vi offline: 38 tests OK gồm hồi quy S1/S2; chỉ dùng fixture tổng hợp, chưa nghiệm thu snapshot thật, nghiên cứu hay G1 |
| P0-S4 - Ghép logs, self-time và tích hợp snapshot | 02/12/2026 (mốc đầu còn thiếu theo chỉ đạo mới) | NDJSON chuẩn hóa, L1/L2/L3/unmatched, self-time con chồng lấn, W/B, evidence và CLI tích hợp, không phá S1–S3 | Đã đạt phạm vi offline: 55 tests OK; JSON partial nêu metrics/K8s Events chưa có, không coi là RCA/LLM thật |
| P0-S5 - B1 có bằng chứng | 02/12/2026 | 5 phần điểm, lambda/trọng số đúng PLAN, traceable calculation, null cho phần thiếu, phân biệt full/partial, ca tính tay | Lõi/CLI/tín hiệu, Drain3 thật và ca tính tay đã qua kiểm thử local; chưa có telemetry thật hoặc đánh giá G1 |
| P0-S6a - API/PostgreSQL snapshot | 02/12/2026 | Incident/Investigation queued, process worker, CorrelationResult/Evidence lưu bền, đọc API đúng phiên | Smoke PostgreSQL/API/worker và evidence đã đạt local trên fixture tổng hợp ngày 03/12; chưa nghiệm thu cloud/F01–F13 |
| G0 - Hạ tầng, tuần 0 | 30/11-06/12/2026 | Xác nhận credit/quota, chart/model; truy vấn trace/log/metric; 10 cờ có biểu hiện; bảng requests thực sau admission; Docker dùng được | Chưa đạt; đã có thông tin Console do người dùng cung cấp về cụm Standard/workload, chưa kiểm chứng telemetry/quota/LLM; giữ 0 node |
| Tuần 1 - Dữ liệu/adapter P0 | 07-13/12/2026 | Adapter Jaeger/OpenSearch/Prometheus/K8s; inject/export; 10 snapshot lần đầu + nhãn; test adapter trên snapshot | Đang làm: xong P0-S1 đọc/validate JSON Jaeger tổng hợp. Thiếu file thật, adapter các nguồn còn lại, inject/export và bộ dữ liệu; chưa chốt RVS-01/02/04 |
| G1 - Tương quan P0, tuần 2 | 14-20/12/2026 | Ghép log L1-L3, đồ thị, điểm, B0/B1, tính AC@1/AC@3; theo PDF B1 phải tốt hơn B0 trên 10 snapshot đầu | Chưa đạt; có S1–S4 và lõi B1/normalized metrics/events; G_log/Drain3 thật chưa kiểm chứng, chưa có dataset thật/AC@k; RVS-01 vẫn là đề xuất |
| Tuần 3 - Backend/LLM P0 | 21-27/12/2026 | API, PostgreSQL, hàng đợi/worker; Groq/OpenRouter, record/replay, token; B2 chạy snapshot và lưu LlmCall | Có mã API/SQL migration/worker B1, chưa chạy integration DB/API do blockers; chưa LangGraph/Groq. Chỉ Groq được phép tối đa 2 smoke miễn phí đã xác nhận khi sẵn sàng, không chuyển provider |
| G2 - Agent P0, tuần 4 | 28/12/2026-03/01/2027 | 4 vai trò, 9 công cụ, ngân sách, citation; Full/B3 đầu-cuối trên replay; F02, F05-F08 đạt theo PDF | Chưa làm; cần chốt RVS-03/05/07; đề xuất không dùng test cho phát triển |
| G3 - Sản phẩm cloud P0, tuần 5 | 04-10/01/2027 | Frontend P0; Helm/manifests; live qua port-forward; thu lần 2-3; F01, F09-F12 đạt | Chưa làm; kiểm thử live và quyền chỉ đọc bắt buộc |
| Tuần 6 - Thực nghiệm P0 | 11-17/01/2027 | Thu lần 4-5; đủ 50 snapshot, 10 dev/40 test; bảng vòng 1 của B0-B3/Full/A1-A3 | Chưa làm; RVS-01 đề xuất chỉ vòng phát triển trên dev trước khi khóa cấu hình |
| G4 - Khóa kết quả P0, tuần 7 | 18-24/01/2027 | Theo PDF: phân tích lỗi, chỉnh dev, vòng cuối, chấm cơ chế; kết quả và cassette đủ tái lập | Chưa làm; phải chốt quy trình không chỉnh theo test trước khi chạy test cuối |
| Tuần 8 - P1 có điều kiện | 25-31/01/2027 | Alertmanager, chống trùng, graph/timeline, phản hồi, phân quyền; F14-F17 đạt hoặc ghi rõ bỏ | Chưa làm; bỏ toàn bộ P1 nếu P0 chưa qua tuần 7 |
| G5 - Bàn giao, tuần 9 | 01-07/02/2027 | Runbook; F13 dựng lại dưới 2 giờ bởi người khác; tag/image digest; luận văn, slide, video dự phòng | Chưa làm; F03/F04 và mọi tiêu chí P0 còn lại cũng phải có bằng chứng trước bàn giao |
| Tuần 10 - Dự phòng | 08-14/02/2027 | Sửa góp ý, dự phòng lịch theo PDF | Chưa dùng |
| P2 | Chưa ấn định | Memory/F18, benchmark bổ sung, khôi phục checkpoint | Chưa làm; sau các ưu tiên trên |

Viết luận văn song song theo PDF: từ tuần 2, khoảng 4 giờ/tuần; chương 1-3 trước tuần 6, chương 4-5 trong tuần 7-9. Mốc calendar cần đối chiếu ngày bảo vệ thật, không tự lùi lịch vì repo chưa có code.

## Theo dõi nghiệm thu và đánh giá

- **F01-F13 (P0):** đã có kiểm chứng local cho luồng UI/API/report/evidence, thiếu dữ liệu, budget, hủy, worker restart và replay; chưa nghiệm thu toàn bộ P0. Phạm vi đạt/một phần/chưa đạt được ghi tại [acceptance.md](acceptance.md).
- **F14-F17 (P1), F18 (P2):** chưa chạy; chỉ nghiệm thu nếu thực hiện phạm vi tương ứng.
- **Đánh giá nghiên cứu:** chưa có snapshot, ground truth, cassette hoặc số đo AC@1/AC@3/Avg@5, điểm cơ chế, citation, phát biểu không căn cứ, chi phí, thời gian, partial/failed. Không có kết quả thực nghiệm để tuyên bố phương pháp tốt hơn baseline.
- **Hoàn thành P0:** cần cả F01-F13 và bộ thực nghiệm bắt buộc, kèm artifact/lệnh/kết quả; không dùng demo mock để đóng mốc.

## Bước tiếp theo

1. Mở demo local theo README, dùng tài khoản trong `.local/demo/login.json`; chọn sự cố “Người dùng báo checkout chậm và trả lỗi” để xem báo cáo replay thật, không gọi Groq mới. Metadata mẫu ở `.local/demo/demo-summary.json` không có credential.
2. Hoàn thiện vòng điều phối nhiều lượt/điều kiện dừng mục 7.1 và công cụ lấy dữ liệu live trên adapter, giữ ngân sách/validation hiện có. Không coi một vòng xác minh snapshot là đủ nghiệm thu toàn bộ Agent P0.
3. Trước triển khai cloud: chuẩn bị cấu hình tối thiểu, dự toán/khả năng tắt và xin duyệt trước scale/bật thêm; kiểm RBAC của worker ServiceAccount thật. GKE hiện có 2 node đã chạy trước lượt này, demo local không tự tắt cụm.
4. Chốt các quyết định RVS liên quan dataset/ground truth/citation/evaluator trước thực nghiệm; chưa có AC@k hoặc dữ liệu nghiên cứu để kết luận phương pháp tốt hơn baseline.


## Nhật ký triển khai P0-S1 - 01/12/2026

**Phạm vi đã hoàn thành:** nền tảng đọc/kiểm tra một file JSON response Jaeger, là một lát cắt P0 của mục 5/10.1. Người dùng yêu cầu làm một mốc kiểm chứng cục bộ trước khi cụm chạy; G0 chưa qua. Chưa tạo backend/frontend/worker, live adapter hay bộ tương quan.

Kiểm tra đầu lượt: repo vẫn chỉ có PDF và tài liệu, chưa có mã nguồn/caller/fixture cũ để tái sử dụng; Git chưa có commit. Đã đọc AGENTS, PLAN và RVS-01 đến RVS-08. Python runtime Codex 3.12.14 có Pydantic **2.14.3**, không có pytest; không có `python` trên PATH. Dùng `unittest` có sẵn, không cài dependency và không thử sửa Docker. Các quan sát Docker bị Access denied được giữ như kết quả phiên trước, không khẳng định đã kiểm tra lại daemon trong lượt này.

File đã thêm/sửa:

- `shared/telemetry.py`: schema Pydantic cho Jaeger process/span/trace/response. ID hex và không toàn 0; tên không trống; số nguyên microsecond không âm; không ép boolean/float/chuỗi số. Kiểm tra span thuộc trace, process tồn tại và ID không trùng.
- `shared/snapshot.py`: đọc một file UTF-8/BOM; từ chối JSON hỏng, khóa trùng, NaN/Infinity và response có errors; giữ nguyên trường chưa mô hình hóa. CLI trả số đếm hoặc mã lỗi 2, lỗi schema không in payload. Chỉ đọc file được chỉ định; không quét nhãn hay kết nối mạng.
- `tests/fixtures/synthetic_jaeger.json`: **fixture viết tay hoàn toàn tổng hợp**, 1 trace/2 span/2 service, không thu từ cluster, không phải dữ liệu nghiên cứu.
- `tests/test_snapshot.py`: 9 test methods, có subtest cho đầu vào sai; gồm giữ trường/đơn vị, trace ID 64/128-bit, dữ liệu rỗng, ID/process sai, JSON lỗi, BOM, file thiếu, CLI và việc không in giá trị đầu vào lỗi.
- `requirements.txt`: pin dependency trực tiếp đang dùng `pydantic==2.14.3`; chưa phải lockfile đầy đủ.
- `.gitignore`: bỏ qua bytecode Python và `.venv/`.
- `docs/SNAPSHOTS.md`: định dạng hỗ trợ, giới hạn, cách chạy CLI/thư viện/test. `AGENTS.md` được cập nhật theo phạm vi mới và ràng buộc hạ tầng người dùng vừa cung cấp. PLAN và PDF không sửa.

Kiểm tra đã chạy từ gốc Git (PowerShell):

```powershell
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s tests -v
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json
```

Kết quả: **9 tests OK**, mã thoát 0. CLI trả `{"trace_count": 1, "span_count": 2, "services": ["checkout", "payment"]}`, mã thoát 0. Test CLI lỗi xác nhận mã 2, không có traceback/payload; các test parser lỗi không sửa nội dung file đầu vào. Đây là kiểm thử phần mềm, không phải dùng tập test nghiên cứu để hiệu chỉnh phương pháp. Không tính AC@k hoặc tạo kết quả thực nghiệm.

**Còn thiếu/giới hạn:** chưa có snapshot thật, chưa kiểm chứng format/phiên bản export Jaeger của `depgraph-pilot`. Chỉ kiểm các trường cốt lõi; tags/references/logs trong span được giữ nhưng chưa kiểm ngữ nghĩa hay dùng để dựng đồ thị. Reader tải một file vào bộ nhớ. Chưa đọc OpenSearch/Prometheus/K8s, chưa có manifest, W/B, nhãn, lấy mẫu, citation hay RCA. Không đạt thay F01-F13, G0/G1 hoặc mốc tuần 1 đầy đủ. Không gọi cloud/LLM, sửa tài nguyên hoặc thay số node; trạng thái 0 node có chủ đích được giữ nguyên.

## Kiểm tra truy cập Google Cloud trước P0-S2 - 01/12/2026

**Phạm vi lượt này:** đọc tài liệu, kiểm tra công cụ/cấu hình cục bộ, tìm snapshot và cập nhật tiến độ. Không sửa mã nguồn hoặc chạy P0-S2. Thông tin cluster/0 node vẫn có nguồn là người dùng kiểm tra Console; không phải kết quả live từ CLI của Codex.

| Câu hỏi | Đã kiểm chứng trong môi trường Codex hiện tại | Điều chưa thể kết luận |
| --- | --- | --- |
| Có gcloud không? | `Get-Command gcloud,gcloud.cmd -All` không tìm thấy; không có `gcloud.cmd` tại ba thư mục SDK phổ biến dưới Program Files, Program Files (x86), AppData Local của Phuong Thao | Không khẳng định máy không có bản SDK ở đường dẫn tùy chỉnh chưa được cung cấp |
| Có kubectl không? | Có `C:\Program Files\Docker\Docker\resources\bin\kubectl.exe`; `kubectl version --client -o json` trả **v1.34.1**, windows/amd64, Kustomize v5.7.1 | Chỉ xác nhận client; chưa kiểm tra tương thích với phiên bản API server |
| Có plugin GKE không? | Không tìm thấy `gke-gcloud-auth-plugin`/`.exe` trên PATH hoặc trong ba thư mục SDK nêu trên | Chưa có plugin khả dụng để xác thực GKE từ phiên này |
| Tài khoản gcloud có đọc được cụm không? | Chưa chạy được `gcloud auth list` hay `gcloud container clusters describe` do không có CLI khả dụng | **Chưa xác định tài khoản, trạng thái đăng nhập hoặc quyền IAM; không có bằng chứng bị từ chối quyền.** Cũng chưa kiểm chứng đường mạng tới GKE API |
| Context có đúng cụm không? | `kubectl config current-context` báo `current-context is not set`; `kubectl config get-contexts` không có dòng context. `KUBECONFIG` chưa được đặt; không thấy file mặc định `C:\Users\Phuong Thao\.kube\config` trong phiên này | Chưa có context để đối chiếu với `depgraph-pilot`; không phải bằng chứng cluster lỗi |
| Có snapshot Jaeger thật trong repo không? | Quét file ẩn và file không được Git track, loại `.git`/bytecode. File JSON trace duy nhất là `tests/fixtures/synthetic_jaeger.json`, đã xác nhận là tổng hợp ở P0-S1; không có file JSON/archive snapshot khác | Chưa có snapshot thật trong repo; không suy ra ngoài repo hoặc storage trên cloud cũng không có |

Không in token/API key, không đọc file credentials, không gọi plugin để in token, không in kubeconfig đầy đủ. Không dùng `gcloud config set`, `kubectl config use-context`, `get-credentials`, resize/create/apply hoặc lệnh triển khai. Không đăng nhập tự động. Không thực hiện API call tới project vì thiếu CLI/cấu hình, nên không gán nguyên nhân cho IAM, network hoặc 0 node. Không cần bật node để thử lệnh đọc metadata cụm khi đã có gcloud.

### Người dùng cần làm để kiểm tra tiếp

1. Nếu SDK đã cài ở chỗ khác, cung cấp **đường dẫn gcloud.cmd**, không gửi credentials. Nếu chưa cài, dùng [trình cài Google Cloud CLI cho Windows](https://docs.cloud.google.com/sdk/docs/install-sdk#windows), thêm CLI vào PATH; chưa cần chạy `gcloud init` hay chọn/đổi project. Mở terminal mới và khởi chạy lại Codex CLI từ terminal đó để nhận PATH mới.
2. Sau khi có gcloud, cài plugin nếu thiếu theo [hướng dẫn GKE chính thức](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl#install_plugin). Các lệnh dưới đây là **hướng dẫn cho người dùng, chưa chạy trong lượt kiểm tra này**:

```powershell
gcloud --version
gcloud components install gke-gcloud-auth-plugin
gke-gcloud-auth-plugin --version
gcloud auth list --filter='status:ACTIVE' --format='value(account)'
```

3. Nếu chưa có tài khoản hoặc phiên đã hết hạn, người dùng chạy `gcloud auth login` và tự hoàn tất đăng nhập trên trình duyệt bằng tài khoản có quyền project; không gửi mã đăng nhập/token vào chat. Đăng nhập Console không tự chứng minh CLI đã được đăng nhập. Xem [tài liệu đăng nhập gcloud](https://docs.cloud.google.com/sdk/gcloud/reference/auth/login).
4. Sau đó kiểm tra đọc đúng cụm bằng lệnh giới hạn trường trả về, không đổi project mặc định và không xuất certificate/credentials:

```powershell
gcloud container clusters describe depgraph-pilot --project=vivid-cache-514312-p2 --zone=us-central1-a --format='yaml(name,location,status,autopilot.enabled,currentNodeCount)'
```

Đây là [lệnh describe chỉ đọc](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/describe). Thành công chỉ chứng minh đọc được metadata cụm, không chứng minh có quyền đọc workload/port-forward hay telemetry chạy. Nếu trả 403 thì mới ghi nhận quyền bị từ chối; quyền cần kiểm tra là `container.clusters.get`, tách biệt quyền Kubernetes đối với pods/services và `pods/portforward`. Chưa yêu cầu cấp thêm quyền khi chưa biết lỗi thật.

### Lấy một snapshot Jaeger thật khi người dùng bật cụm lần tới

**Chưa thực hiện các bước này.** Chờ người dùng chủ động bật node; không sửa manifest/triển khai lại chỉ để xuất trace. Sau khi workload có pod chạy, dùng context đã được đối chiếu đúng project/zone/cluster và chỉ định namespace `depgraph-lab` trong từng lệnh. Hiện chưa có kubeconfig: việc tạo entry cần làm ở lượt cấu hình riêng được người dùng cho phép. Theo [Google](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-access-for-kubectl#store_cluster_information_for_kubectl), `get-credentials` ghi kubeconfig và đổi current-context nên đã không chạy trong lượt chỉ đọc.

1. Xem service và pod thật; chọn **service Jaeger Query** cùng port HTTP query từ kết quả, không đoán tên service. Các biến `TEN_CONTEXT_DA_DOI_CHIEU`, `TEN_SERVICE_QUERY_THUC_TE`, `PORT_QUERY_THUC_TE` bên dưới cần được thay bằng giá trị đã kiểm tra:

```powershell
$ctx = 'TEN_CONTEXT_DA_DOI_CHIEU'
kubectl --context $ctx -n depgraph-lab get services,pods --request-timeout=15s
$jaegerService = 'TEN_SERVICE_QUERY_THUC_TE'
$queryPort = 'PORT_QUERY_THUC_TE'
kubectl --context $ctx -n depgraph-lab port-forward --address=127.0.0.1 "service/$jaegerService" "16686:$queryPort"
```

Port-forward cần quyền tương ứng và pod chạy; nó mở tunnel cục bộ, không tăng node hay triển khai workload. Giữ terminal này mở, truy cập `http://127.0.0.1:16686` trong trình duyệt khác, chọn service và tìm **một trace thật đang có dữ liệu**. Chưa thấy trace thì ghi nhận và kiểm tra đường telemetry ở lượt riêng; không coi snapshot rỗng là chứng minh pipeline hoạt động.

2. Với Jaeger có endpoint JSON query kiểu legacy phù hợp reader S1, lấy trace ID từ UI rồi dùng **GET** ở terminal khác. Ví dụ lấy một trace qua `/api/traces/<trace-id>` theo [Jaeger HTTP JSON API](https://www.jaegertracing.io/docs/1.76/architecture/apis/#http-json-internal). Endpoint là API nội bộ, có thể khác giữa phiên bản; nếu trả 404/JSON OTLP thì giữ kết quả và ghi rõ, không đổi payload để ép parser qua. Không dùng cổng collector hay POST ghi trace.

```powershell
$traceId = 'TRACE_ID_THAT_TU_UI'
$snapshotFile = Join-Path $env:TEMP ("jaeger-real-{0}-{1}.json" -f $traceId, (Get-Date -Format 'yyyyMMdd-HHmmss'))
curl.exe --fail --silent --show-error --max-time 30 --output "$snapshotFile" "http://127.0.0.1:16686/api/traces/$traceId"
if ($LASTEXITCODE -ne 0) { throw 'Chua tai duoc snapshot Jaeger; dung tai day.' }
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot "$snapshotFile"
```

Lưu file ở thư mục tạm cá nhân trước, không tự commit dữ liệu thô. Chỉ công nhận mẫu đọc thành công khi reader trả mã 0 và có ít nhất 1 trace/span. Sau đó ghi lại đường dẫn, SHA-256, thời điểm UTC, nguồn project/zone/cluster/namespace, service query và phiên bản/image Jaeger nếu xác định được; không lưu key/kubeconfig. Giữ bản gốc và tách mọi bản che dữ liệu nhạy cảm. Một trace này là **mẫu thật để kiểm tra tương thích parser**, chưa phải một ca thực nghiệm có đủ B/W/ground truth, không tính AC@k. Dừng port-forward bằng Ctrl+C sau khi lấy xong; việc tắt node vẫn do người dùng quyết định.

**Kết thúc lượt:** chỉ cập nhật PROGRESS, giữ nguyên source/test/PLAN/PDF và không triển khai P0-S2. Không chạy lại test ứng dụng vì không sửa code; các kiểm tra ở lượt này là công cụ/config/file và đối chiếu hướng dẫn chính thức.

## Tiếp tục cấu hình GKE sau khi người dùng đăng nhập - 02/12/2026

**Nguồn người dùng cung cấp:** đã cài Google Cloud CLI, plugin GKE và đăng nhập thành công bằng `23020645@vnu.edu.vn`. Codex chưa xác minh độc lập được phiên đăng nhập. Người dùng đã cho phép chạy `gcloud container clusters get-credentials depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2` và cập nhật kubeconfig/context local. Quyền này vẫn được ghi nhận, không cần hỏi lại ở lượt tiếp theo.

**Kết quả kiểm chứng trực tiếp trong terminal Codex:**

| Kiểm tra | Kết quả thực tế |
| --- | --- |
| Danh tính tiến trình Windows | `whoami` trả `laptop-haufbkv1\codexsandboxoffline`; đây là tài khoản Windows, khác tài khoản Google mà người dùng đã đăng nhập |
| Tìm công cụ trên PATH | `Get-Command ... -All` chỉ tìm thấy kubectl kèm Docker; chưa có gcloud/plugin GKE trong PATH tiến trình này |
| SDK ở AppData | `Test-Path` tới `C:\Users\Phuong Thao\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd` báo **Access is denied**. Giá trị False đi kèm lỗi quyền không chứng minh file không tồn tại |
| Chạy trực tiếp CLI/plugin ở đường dẫn đó | Cả hai lệnh `--version` đều không chạy được, trả `CommandNotFoundException`; chưa xác minh được phiên bản công cụ |
| SDK ở Program Files / Program Files (x86) | Không thấy tại hai vị trí mặc định đã kiểm tra. User PATH/registry SDK mà tiến trình này nhìn thấy không cung cấp thêm đường dẫn |
| kubectl client | `kubectl version --client -o json`: **v1.34.1**, windows/amd64, Kustomize v5.7.1 |
| Context hiện tại | `kubectl config current-context`: **current-context is not set**; `kubectl config get-contexts`: danh sách rỗng |
| Cấu hình kubeconfig đã được cho phép | **Chưa chạy được get-credentials**, vì chưa gọi được gcloud. Không báo đã cấu hình hoặc kết nối thành công |
| Namespace/workload/server version | Chưa truy vấn được, do chưa có CLI/context khả dụng; không gửi kubectl tới một server mặc định không xác định |

**Kết luận:** kết nối GKE từ môi trường Codex hiện tại **chưa thành công**. Có khác biệt môi trường/PATH và lỗi truy cập đường dẫn cục bộ; không có bằng chứng phiên Google login hết hạn, tài khoản thiếu IAM hoặc cluster lỗi. Không hiển thị token, không đọc nội dung credentials/kubeconfig và không sao chép kho credentials sang workspace để né lỗi quyền. Không thay ACL, không nâng quyền Windows và không sử dụng UI terminal để chạy lệnh thay thế.

### Các lệnh người dùng có thể chạy trong PowerShell thông thường đã đăng nhập

Các lệnh sau **chưa được Codex thực thi thành công**; đây là cách tiếp tục từ tài khoản Windows có SDK khả dụng. Không cần tăng node. Nếu gcloud ở đường dẫn cài tùy chỉnh, chỉ cần cung cấp đường dẫn executable để kiểm tra tiếp, không cung cấp file credentials.

```powershell
gcloud --version
gke-gcloud-auth-plugin --version
gcloud auth list --filter='status:ACTIVE' --format='value(account)'
gcloud container clusters get-credentials depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2
```

Kiểm tra tài khoản hiển thị đúng `23020645@vnu.edu.vn`; chỉ tiếp tục sau khi get-credentials thành công. Lệnh này cập nhật cấu hình local theo [hành vi Google công bố](https://docs.cloud.google.com/sdk/gcloud/reference/container/clusters/get-credentials); không đổi số node hay tạo workload. Không chạy `gcloud config set project` vì đã truyền project rõ ràng.

```powershell
kubectl config current-context
gcloud container clusters describe depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2 --format='yaml(name,location,currentMasterVersion,autopilot.enabled,currentNodeCount)'
kubectl --context=gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot get namespaces --request-timeout=15s
kubectl --context=gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot -n depgraph-lab get deployments,statefulsets,daemonsets,replicasets,jobs,cronjobs,pods,services --request-timeout=15s
kubectl --context=gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot version -o json --request-timeout=15s
```

Tên context trong ví dụ là tên GKE thường tạo cho đúng project/zone/cluster; cần đối chiếu kết quả thực của get-credentials/current-context trước khi dùng, không tự sửa một context khác cho khớp tên. Chỉ gửi lại phiên bản, tên context và kết quả/lỗi đọc không chứa credential; không gửi `kubectl config view --raw`, token hoặc file kubeconfig. Nếu bị 403/timeout, ghi đúng lỗi đó thay vì bật node để thử chữa.

### Tương thích phiên bản và giới hạn kết quả

Chưa biết `currentMasterVersion`/phiên bản API server nên **chưa thể kết luận kubectl v1.34.1 phù hợp với cụm**. Theo [Kubernetes Version Skew Policy](https://kubernetes.io/releases/version-skew-policy/#kubectl), client được lệch tối đa một minor so với API server. Xét riêng quy tắc này, client 1.34 cần server 1.33/1.34/1.35; nếu có nhiều API server khác minor thì phải thỏa với tất cả. Đây chưa phải xác nhận vòng đời hỗ trợ hoặc đầy đủ tính năng. Chưa nâng/hạ kubectl khi chưa có phiên bản cụm thực.

**Phạm vi đã giữ:** 0 node là người dùng chủ động tắt để tiết kiệm, không được coi là lỗi cần sửa. Không tăng node, tạo/xóa tài nguyên, bật cụm, triển khai hoặc phát triển P0-S2. Không sửa source/test/PLAN/PDF. Chỉ cập nhật tiến độ; không chạy lại test parser vì không thay đổi code. Namespace/workload và telemetry vẫn chưa được kiểm chứng live.

## Đối chiếu cơ chế phê duyệt chạy ngoài sandbox - 02/12/2026

**Yêu cầu và quyền người dùng đã cấp:** kiểm tra CLI/plugin ở `C:\Users\Phuong Thao\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin`, chỉ đọc tên tài khoản gcloud active, chạy get-credentials cho project `vivid-cache-514312-p2`/zone `us-central1-a`/cluster `depgraph-pilot`, cập nhật kubeconfig/context local và đọc namespace/workload `depgraph-lab` trong cùng môi trường người dùng Windows. Không cài lại, không sao chép credentials vào repo, không sửa quyền thư mục, không tăng node hoặc thay đổi tài nguyên cloud.

**Nguồn kiểm tra:** cấu hình quyền được cấp trực tiếp cho phiên Codex này, không phải suy đoán từ lỗi SDK và không phải kết quả đọc một file cấu hình của người dùng.

| Cấu hình phiên | Giá trị / hệ quả |
| --- | --- |
| Sandbox | `workspace-write`; profile filesystem managed/restricted, cho phép ghi workspace `E:\CloudRCA-Agent` và vùng tạm được cấp; không phải phiên thực thi toàn quyền tài khoản Windows |
| Network | `restricted` |
| Approval policy | `granular` |
| `sandbox_approval` | **false**: yêu cầu chạy lệnh ngoài sandbox tự động bị từ chối, không hiện hộp hỏi người dùng |
| `rules` | **false**: yêu cầu thuộc nhóm phê duyệt quy tắc cũng bị từ chối tự động |
| `skill_approval` | **false**: không có kênh phê duyệt skill để thay thế |
| `mcp_elicitations` | Là nhóm duy nhất có thể hỏi người dùng trong cấu hình này; không cấp quyền chạy shell ngoài sandbox |

Tool chạy lệnh có tham số `sandbox_permissions="require_escalated"`, nhưng chính sách trên không cho phép yêu cầu đó. **Không gửi yêu cầu escalation chắc chắn bị chặn và không báo đã có một hộp phê duyệt hay một lần chạy ngoài sandbox.** Sự đồng ý của người dùng về tác vụ đã được ghi nhận; nó không tự thay đổi cấu hình quyền managed của phiên.

**Đã thực hiện trong lượt:** đọc lại AGENTS/PROGRESS, đối chiếu cấu hình quyền phiên và cập nhật tài liệu. Không chạy lại Test-Path/CLI/plugin ở vị trí bị Access denied, không truy vấn kho credentials, không chạy lại get-credentials/kubectl, không sử dụng UI hay tài khoản khác để vượt giới hạn. Không sửa cấu hình approval, ACL, SDK, kubeconfig hoặc tài nguyên cloud.

**Kết quả thực tế:** chưa có lần thực thi ngoài sandbox; chưa xác minh được SDK/plugin, tài khoản active, context, namespace/workload hoặc phiên bản cụm từ môi trường người dùng. Các kết quả client kubectl và lỗi local ở nhật ký trước vẫn là kết quả cũ, không được ghi thành kiểm chứng mới. Cụm 0 node tiếp tục được ghi là người dùng chủ động tắt; không coi là lỗi. P0-S2 chưa triển khai.

**Bước tiếp theo:** tiếp tục cùng phạm vi đã được phép khi có môi trường thực thi cho phép yêu cầu ngoài sandbox và truy cập SDK/phiên đăng nhập Windows, hoặc dùng PowerShell thông thường của người dùng. Không yêu cầu gửi token, mật khẩu, mã xác thực hay file credentials. Không cần tái xin phép phạm vi get-credentials/context đã được chấp thuận.

### Kiểm tra lại sau yêu cầu dùng phiên mới - 02/12/2026

Đã đọc AGENTS/PROGRESS và đối chiếu **cấu hình được cấp cho lượt hiện tại**, không chỉ dựa vào nhật ký cũ. Chính sách vẫn là `approval_policy=granular`, với `sandbox_approval=false`, `rules=false`, `skill_approval=false`; chỉ nhóm `mcp_elicitations` có thể hỏi người dùng và không cấp quyền shell ngoài sandbox.

Vì vậy lượt hiện tại **vẫn không được gửi yêu cầu phê duyệt chạy gcloud/kubectl ngoài sandbox**. Không gọi `require_escalated`, không có hộp phê duyệt hoặc lần chạy ngoài sandbox mới. Đã dừng phần kết nối cloud theo yêu cầu; không thử lại lệnh Access denied, không đọc token/credentials, không cập nhật kubeconfig và không tạo/sửa/xóa tài nguyên. Không tác động số node; thông tin 0 node vẫn là trạng thái người dùng cung cấp, chưa xác minh live. P0-S2 chưa triển khai.

## Nhật ký triển khai P0-S2 offline - 02/12/2026

**Phạm vi người dùng giao:** tiếp tục offline độc lập quyền cloud; chỉ dựng đồ thị gọi service từ snapshot Jaeger qua schema/reader P0-S1, CLI JSON và kiểm thử. Cho phép dùng fixture tổng hợp nếu repo chưa có snapshot thật. Không scoring, LLM, frontend, bật GKE hay API trả phí. Phạm vi này thay chỉ dẫn chờ cloud trước P0-S2 trong các nhật ký cũ; các kết quả cloud cũ vẫn được giữ nguyên.

**Kiểm tra đầu lượt:** đã đọc AGENTS, PLAN và PROGRESS, tìm caller trong `shared/`/`tests/`, quét cây file (kể cả file ẩn, bỏ `.git`/bytecode). JSON Jaeger duy nhất là `tests/fixtures/synthetic_jaeger.json` tổng hợp từ P0-S1. Working tree đã có phần S2 viết dở ở `shared/telemetry.py`, `shared/snapshot.py`, `shared/service_graph.py`, cùng thay đổi PROGRESS từ trước; tiếp tục từ đó và giữ lịch sử cũ. 9 tests reader hiện có chạy đạt trước khi bổ sung kiểm thử S2. Không thêm dependency; dùng Pydantic có sẵn và `unittest` chuẩn.

File/đầu ra của mốc:

- `shared/telemetry.py`: mở rộng schema S1 bằng `JaegerReference` và `JaegerSpan.references`. Reference có kiểu/ID hợp lệ, giữ trường thêm; thiếu/null không chặn đọc mà được ghi gap. Reference sai cấu trúc bị từ chối, kể cả CLI mặc định đếm số liệu. Khi cần giữ nguyên trường tùy chọn vắng mặt, dùng `model_dump(by_alias=True, exclude_unset=True)`.
- `shared/service_graph.py`: `build_service_graph(snapshot)` trả `nodes`, `edges`, `gaps`. Nút chỉ từ process của span có mặt. Cạnh `caller → callee` chỉ từ `CHILD_OF` có parent cùng trace và khác service. Gom theo cặp service, giữ `trace_id`, `span_id` child và `parent_span_id`; reference lặp được loại trùng, không mất bằng chứng từ các lời gọi/trace khác. Sắp đầu ra theo service/ID để lặp lại được.
- Gap có trace/span của child và lý do `missing_parent`, `missing_references`, `cross_trace_parent` hoặc `self_parent`; khi có reference thì giữ thêm ID parent. Không tìm parent ở trace khác, không đoán service/cạnh từ tags hoặc thời gian, không tạo cạnh nội service. `references: []` không mặc nhiên là thiếu parent; không suy ra snapshot đầy đủ từ `gaps: []`.
- `shared/snapshot.py`: thêm `--graph` để xuất JSON qua stdout bằng chính reader S1; mặc định giữ CLI đếm trace/span/service. Lỗi schema/file vẫn trả mã 2, không in payload/traceback. CLI không tự ghi đè input, không kết nối mạng.
- `tests/test_service_graph.py`: 14 test methods cùng subtests cho chiều cạnh/evidence, nội service qua process khác, span nội bộ xen giữa, thiếu parent/reference, `FOLLOWS_FROM`, cách ly trace, gom nhiều lời gọi và thứ tự đầu vào, reference lặp/nhiều parent, self-parent, snapshot rỗng, schema reference sai/giữ metadata và CLI Unicode/lỗi/không sửa input. Kiểm tra riêng rằng thay tag lỗi không thay đồ thị hay tạo kết luận lan truyền. Tái sử dụng fixture S1 và tạo biến thể tổng hợp trong bộ nhớ; không tạo dữ liệu nghiên cứu hoặc đọc nhãn.
- `docs/SNAPSHOTS.md`: cập nhật schema/reference, cách gọi Python/CLI và lưu JSON UTF-8, ý nghĩa evidence/gaps và giới hạn. PROGRESS cập nhật trạng thái/nhật ký thực tế; PLAN/PDF, fixture S1 và dependency không sửa.

Kiểm tra đã chạy từ gốc Git (PowerShell):

```powershell
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s tests -v
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json --graph
& 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m shared.snapshot tests/fixtures/synthetic_jaeger.json
```

**Kết quả:** 23 tests OK (9 S1 + 14 S2), mã thoát 0. CLI `--graph` trả hai nút `checkout`, `payment`, một cạnh `checkout → payment`, bằng chứng trace `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`, child `2222222222222222`, parent `1111111111111111`, `gaps: []`; mã thoát 0. CLI mặc định vẫn trả `{"trace_count": 1, "span_count": 2, "services": ["checkout", "payment"]}`. Kiểm thử subprocess xác nhận JSON parse được, reference sai/file thiếu trả mã 2 và không lộ giá trị đầu vào sai. Đây là kiểm thử phần mềm tổng hợp, không phải hiệu chỉnh theo tập test nghiên cứu hay kết quả AC@k.

Sau gián đoạn máy chủ, đã đọc lại trạng thái file và chạy lại toàn bộ 23 tests cùng hai lệnh CLI trên: đều đạt, mã 0. Lệnh `git -c safe.directory=E:/CloudRCA-Agent/CloudRCA-Agent diff --check` đạt; chỉ có cảnh báo chuyển LF/CRLF của Git. Giữ nguyên các thay đổi tài liệu từ trước và không chạy lại cloud.

**Giới hạn/còn thiếu:** chưa có snapshot thật, chưa kiểm chứng format Jaeger trên cụm/live; chưa kiểm tra chu trình span nhiều bước. Chỉ quan sát topology, không suy ra nguyên nhân/lỗi lan truyền từ quan hệ gọi hoặc tag lỗi. Chưa làm thống kê W/B, số RPC, latency, self-time, scoring, ghép logs, LLM, frontend hoặc toàn bộ mục 6.3/G1. Reader vẫn nạp một file vào bộ nhớ. Không gọi gcloud/kubectl/network/API trả phí, không tác động cụm hay credentials. G0 và F01-F13 chưa nghiệm thu.

**Bước tiếp theo:** khi được cung cấp snapshot thật, đối chiếu reader/đồ thị/bằng chứng trên file đó; phát triển mốc khác chỉ khi được giao. Không chờ quyền cloud để xác nhận kết quả offline đã có, không tự bật cụm.

## Nhật ký triển khai P0-S3 offline - 02/12/2026

**Phạm vi:** theo chỉ đạo mới, kiểm tra lại S2 rồi thêm thống kê span/service trong W và B0 mục 11.1 PLAN. Tiếp tục offline, không cần quyền cloud. Không làm B1/self-time/ghép logs/LangGraph/frontend hoặc hiệu chỉnh trên test nghiên cứu; PLAN/PDF và các RVS giữ nguyên trạng thái.

**Đầu lượt:** đọc AGENTS, PLAN (W/B, B0, loại flagd/load generator và RVS liên quan), PROGRESS, schema/reader/đồ thị, fixture và các test/caller. Working tree đã có phần S2 và nhật ký trước đó; giữ nguyên các thay đổi này. 23 tests S1/S2 chạy lại đạt trước khi phát triển S3. Repo chưa có snapshot Jaeger thật. Tái sử dụng model/reader và quy ước ánh xạ process sang service của S2; không dùng cạnh đồ thị để gán lỗi hoặc suy ra lan truyền.

File thêm/sửa cho S3:

- `shared/trace_stats.py`: `analyze_snapshot(snapshot, window, baseline=None)` nhận cặp W/B Unix microsecond tường minh, chọn từng span theo startTime trong `[start, end)`. Trả số span/lỗi, tỷ lệ lỗi, p95 microsecond và trace/span ID lỗi. Chỉ nhận marker span `error` bool true hoặc `otel.status_code` string ERROR; không suy từ log hay mã HTTP. Marker sai kiểu trong W/B báo lỗi, không chuyển sang latency bằng cách bỏ qua dữ liệu sai.
- B0 ưu tiên số span lỗi giảm dần, không cần B ở nhánh này. Nếu ứng viên W không có lỗi, dùng hiệu tuyệt đối `p95(W) - p95(B)` và xếp mức tăng dương. p95 nearest-rank, phần tử thứ `ceil(0.95*n)` sau khi sắp duration; n = 0 trả null, n = 1 tính được nhưng chưa ổn định thống kê. Thiếu B/mẫu B của bất kỳ ứng viên nào: `insufficient_data`, ranking rỗng và gap; không xếp từ phần dữ liệu còn lại. Không tăng dương: `no_increase`, không tự chọn service. Đồng điểm cùng hạng cạnh tranh `1,1,3`, tên chỉ để sắp hiển thị.
- Theo PLAN 10.2, giữ các tên chính xác `flagd`/`loadgenerator` trong thống kê nhưng loại khỏi ứng viên B0, ghi tên đã loại. Chưa tự đoán alias/vai trò trên dữ liệu thật. B có span lỗi được ghi warning riêng. Đây chỉ là baseline quan sát, không phải kết luận RCA và không phê duyệt evaluator/RVS-05.
- `shared/snapshot.py`: thêm `--stats --window START_US END_US [--baseline START_US END_US]` trả JSON thống kê cùng B0; cửa sổ không được suy ra tự động. `--stats`/`--graph` loại trừ nhau. CLI mặc định và `--graph` giữ nguyên; dữ liệu không đủ là JSON mã 0, đầu vào sai là mã 2 không lộ payload/traceback. Không thêm dependency hoặc sửa schema S1/S2 trong lượt này.
- `tests/fixtures/synthetic_statistics.json`: **fixture viết tay hoàn toàn tổng hợp**, 2 trace/7 span/3 service ở đầu Unix epoch, không có nhãn/ground truth, không phải dữ liệu cloud hoặc test nghiên cứu. `tests/test_trace_stats.py`: 15 test methods cùng subtests cho số lỗi/evidence, nhận diện tag, latency, đồng hạng, p95 20/1/0 mẫu, biên cửa sổ, thiếu B/mẫu, rỗng, không tăng, B lỗi, service bị loại, thứ tự và input/CLI sai.
- `docs/SNAPSHOTS.md`: [hướng dẫn S3](SNAPSHOTS.md#p0-s3-thống-kê-theo-service-và-phương-pháp-nền-b0), định nghĩa cửa sổ/tag/p95/mức tăng/đồng hạng và giới hạn. `docs/PROGRESS.md`: cập nhật trạng thái/lệnh/kết quả này. Giữ nguyên PLAN/PDF, dependency và fixture S1.

Lệnh đã chạy từ gốc Git (PowerShell):

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m unittest discover -s tests -v
& $pythonExe -m shared.snapshot tests/fixtures/synthetic_statistics.json --stats --window 3000000 4000000 --baseline 1000000 2000000
```

**Kết quả thực tế:** 38 tests OK (23 S1/S2 + 15 S3), mã thoát 0. Đã chạy CLI, lưu JSON UTF-8 qua `Set-Content` vào file tạm, đọc lại bằng `ConvertFrom-Json` và kiểm tra đủ 3 dòng thống kê W, payment đứng đầu; kiểm tra thành công mã 0 và xóa file tạm đã tạo. B0 trả payment hạng 1 với 2 span lỗi, checkout hạng 2 với 1 span lỗi. Payment W có error_rate = 1.0, p95 = 400 microseconds; evidence trace `dddddddddddddddddddddddddddddddd`, spans `2222222222222222` và `3333333333333333`. Test subprocess xác nhận JSON CLI bằng kết quả Python, lỗi input không in payload/traceback; CLI S1/S2 vẫn qua hồi quy. Nhánh latency và các trường hợp thiếu dữ liệu/đồng hạng được kiểm bằng biến thể fixture tổng hợp. Không tính AC@k hoặc dùng test nghiên cứu để chọn tham số.

**Giới hạn/còn thiếu:** chưa có snapshot thật/live hoặc kiểm chứng tag/tên service trên Jaeger cụm. Vắng marker không chứng minh service khỏe; số span không phải số RPC; p95 mẫu nhỏ không bảo đảm ổn định, chưa đánh giá sampling/độ đầy đủ hoặc mức tải B/W. Chưa làm phần còn lại của mục 6.3, B1, self-time, ghép logs, evaluator/AC@k, LangGraph/LLM/frontend. Reader vẫn nạp một file vào bộ nhớ. G0/G1, F01-F13 chưa nghiệm thu; không bật GKE, gọi cloud/API trả phí hay truy cập credentials.

**Bước tiếp theo:** khi được cung cấp snapshot thật cùng W/B, đối chiếu marker lỗi, mẫu, evidence và p95/B0 trên file đó; phát triển mốc khác khi được giao. Quyền cloud được theo dõi riêng, không chặn kết quả offline này. Không tự bật cụm hoặc coi các đề xuất RVS đã duyệt.

## Các mốc tích hợp theo chỉ đạo mới - 02/12/2026

| Mốc | Đầu ra chạy được và cổng kiểm tra | Hiện trạng |
| --- | --- | --- |
| P0-S4 - Tương quan snapshot ban đầu | Reader log chuẩn hóa, L1/L2/L3/unmatched, observed self-time W/B, evidence và CLI tích hợp S1–S3; kiểm thử hồi quy | Đã chạy offline với fixture tổng hợp, 55 tests OK; chi tiết dưới đây |
| P0-S5 - B1 có bằng chứng | Template logs, các thành phần điểm/chuẩn hóa theo PLAN, nguồn metrics/events cục bộ và trạng thái partial khi thiếu, evidence lineage; kiểm thử không hiệu chỉnh theo test nghiên cứu | Đã thêm lõi B1/CLI/schema tín hiệu/adapter Drain3 và ca tính tay; miner thật skip do dependency thiếu, chưa nghiệm thu đầy đủ |
| P0-S6 - Luồng backend/worker | FastAPI tạo/xem phiên, PostgreSQL lưu bền, worker LangGraph, công cụ đọc snapshot/evidence, Groq và record/replay an toàn, báo cáo partial; kiểm thử đầu-cuối | S6a có mã API/PostgreSQL và deterministic B1 worker, integration chưa kiểm chứng; chưa LangGraph/Groq. Env nạp tường minh, không copy key; Groq vẫn 0/2 |
| P0-S7 - Giao diện tối thiểu | Next.js: tạo sự cố, theo dõi tiến trình, xem báo cáo và mở evidence qua backend | Chưa triển khai; làm sau API/worker chạy được |

Đây là phân chia công việc tích hợp theo yêu cầu mới, không thay lịch/nghiệm thu gốc hoặc phê duyệt RVS. Hoàn thành lần lượt từng mốc chạy được trước khi mở rộng. Giữ GKE tắt đến khi người dùng cho phép; phát triển cục bộ không chờ quyền cloud.

## Nhật ký P0-S4 và kiểm tra `.env` - 02/12/2026

**An toàn cấu hình trước khi phát triển:** quét **tên file** ẩn trong workspace, không xuất nội dung `.env`. Chỉ tìm thấy `E:\CloudRCA-Agent\.env`, ở ngoài gốc Git `E:\CloudRCA-Agent\CloudRCA-Agent`; Git repo này không thể track file bên ngoài cây của nó. Đã sửa `.gitignore` trước khi làm tiếp, thêm `.env` và `.env.*`. `git check-ignore --no-index -v` xác nhận các đường `.env`, `.env.local`, `shared/.env` trong repo khớp quy tắc; `git ls-files` với cả mẫu root/nested env không trả file. Không staging/commit/push, sao chép key vào repo hoặc sửa global Git config.

Kiểm tra cấu hình qua tiến trình cục bộ chỉ in JSON boolean: `env_file_found=true`, `groq_key_present_in_file=true`, `groq_key_present_in_process=false`. Chưa xác minh key hoạt động/quota/model; có key không chứng minh được miễn phí. Không in độ dài/hash/giá trị, không đọc key vào context, cassette hay báo cáo. Offline CLI không nạp `.env`; chưa có Groq client. Không mở rộng quyền, tắt sandbox, đổi ACL hoặc dùng cơ chế vượt giới hạn. Không gặp chặn quyền với các file cần cho mốc offline này.

**Kiểm tra trước khi sửa:** đọc AGENTS/PLAN/PROGRESS, schema/reader/đồ thị/thống kê và tìm callers. S1–S3 đã có, chỉ phần ghép logs/self-time chưa có. Giữ mọi thay đổi chưa commit trước lượt; không dựng lại parser/B0 hoặc thay các quyết định nghiên cứu. Đã dùng skill Ponytail để giới hạn mốc đầu vào phần tương quan snapshot còn thiếu. Phạm vi mới cho phép các mốc kế tiếp ở trên, không còn bị giới hạn bởi câu “chưa thêm ghép logs/self-time” của lượt S3 cũ.

File thêm/sửa:

- `.gitignore`: bảo vệ env trong repo. `shared/json_input.py`: chuyển nguyên quy tắc từ chối khóa trùng/NaN/Infinity từ reader S1 thành hook dùng chung, giữ kiểm tra/ngoại lệ cũ.
- `shared/logs.py`: schema `LogRecord` và reader NDJSON chuẩn hóa cục bộ có index/doc_id, timestamp microsecond, service, body, pod/trace/span/severity tùy chọn; giữ trường thêm, từ chối sai kiểu/ID/JSON hoặc ID log lặp. Chưa tự hiểu raw export OpenSearch. Evidence ID log dùng percent-encode index/doc_id để tránh va chạm.
- `shared/service_graph.py`: tách `trace_parent_links()` dùng chung cho đồ thị/self-time/L2, giữ nguyên đầu ra `--graph` S2. `shared/trace_stats.py`: tái sử dụng công thức p95 S3 qua `nearest_rank_p95()`, không đổi cách tính B0.
- `shared/correlation.py`: L1 theo đúng trace/span và service; L2 chỉ gốc service duy nhất có parentage xác định; L3 cùng service/pod trong 2 giây quanh khoảng chạy, giữ mọi ứng viên và nhãn `time_only_hint/low`. ID không tìm thấy không hạ độ tin cậy để đoán cạnh/ghép khác. Log chưa ghép được giữ theo service với ID/lý do.
- Self-time trừ hợp khoảng chạy của các con trực tiếp liên/nội service, không đếm chồng lấn hai lần hay trừ cháu thêm. Con vượt thời gian cha/self-parent cho null; chu trình span cho null toàn trace. Phạm vi luôn là observed children, không khẳng định đủ telemetry. Tổng hợp W/B dùng p95 và số mẫu hợp lệ; registry giữ metadata và ID con để đối chiếu.
- `shared/snapshot.py`: thêm `--correlate --logs ... --window ... --baseline ...`, tích hợp nguyên thống kê/B0, đồ thị và nguồn mới thành JSON `kind=offline_correlation`. W/B tường minh; log chọn theo timestamp `[start,end)`, span để ghép tra toàn file với scope W/B/context. Đồ thị có scope whole-snapshot rõ ràng. `gaps` giữ nguồn logs/baseline thiếu, metrics/K8s Events chưa có, W rỗng, parent/time/cycle sai và log chưa ghép. Không tính B1 thiếu nguồn, tạo kết luận RCA hoặc chép body/key vào báo cáo.
- `tests/fixtures/synthetic_correlation.json`, `synthetic_logs.ndjson`: **viết tay hoàn toàn tổng hợp**, 2 trace/8 span và 8 log; không phải snapshot thật, dữ liệu LLM hoặc tập nghiên cứu. `tests/test_correlation.py`: 17 test methods/subtests cho L1/L2/L3, ambiguity, không fallback khi ID sai, pod/thời gian, union/self-time/chu trình, rỗng/thiếu, NDJSON/BOM/JSON lỗi/ID trùng, evidence, thứ tự và CLI. Không thêm dependency. `docs/SNAPSHOTS.md` mô tả định dạng, lệnh, quy tắc/giới hạn và trạng thái key chỉ có/không; PLAN/PDF giữ nguyên.

Lệnh đã chạy từ gốc Git (PowerShell):

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m unittest discover -s tests -v
& $pythonExe -m shared.snapshot tests/fixtures/synthetic_correlation.json --correlate --logs tests/fixtures/synthetic_logs.ndjson --window 10000000 11000000 --baseline 1000000 2000000
```

**Kết quả:** 55 tests OK (38 S1–S3 + 17 S4), mã thoát 0. Đã chạy CLI, xuất JSON UTF-8 qua `Set-Content` vào file tạm rồi đọc lại `ConvertFrom-Json`; kiểm tra status partial, 7 log được chọn, 4 ghép được, 1 ngoài khoảng thành công mã 0; đã xóa file tạm. 4 ghép gồm L1: 2, L2: 1, L3: 1; 3 log trong W/B chưa ghép vẫn có evidence/lý do. Self-time root checkout W = 5.000 µs, payment W = 3.000 µs; p95 self-time payment B = 1.500 µs. Mọi ID ghép và ID con trong self-time tra được trong registry. CLI S1–S3 qua hồi quy, không làm lại B0 hoặc dùng nhãn nghiên cứu. Kiểm tra Git whitespace đã đạt; chỉ có thông báo LF/CRLF theo cấu hình hiện tại.

**Phần chưa làm/giới hạn:** report partial vì metrics/K8s Events chưa được cung cấp; chưa có template logs/Drain3, B1 hoặc raw/live adapter. Self-time chỉ dựa trên con quan sát được; L3 không phải bằng chứng nhân quả. Registry là metadata đối chiếu file, chưa phải endpoint mở evidence/kho lưu bền hoặc validator báo cáo LLM. Chưa có API/PostgreSQL/LangGraph/Next.js, snapshot thật hay RCA/LLM thật. **Groq: 0/2 smoke; chưa gọi vì tích hợp chưa sẵn sàng và điều kiện miễn phí chưa được xác minh.** Không billing/nạp tiền/chuyển provider, không bật GKE/truy vấn cloud. G0/G1/F01-F13 vẫn chưa nghiệm thu.

**Bước tiếp theo:** P0-S5 hoàn thiện template/thành phần B1 và evidence với nguồn thiếu được biểu diễn rõ; sau đó P0-S6 nối lưu bền/API/worker/Groq, rồi P0-S7 frontend. Khi đến Groq, kiểm chứng điều kiện miễn phí trong tài khoản trước khi gọi; nếu chưa xác nhận được thì tiếp tục kiểm thử offline/replay, không tiêu lượt gọi thật. Không cần người dùng chuyển file key vào repo hoặc gửi key qua chat. Quyền cloud được xử lý riêng khi có nhu cầu được cho phép, không chặn các phần offline.

## Nhật ký B1 và API/PostgreSQL snapshot - 02/12/2026

**Phạm vi theo yêu cầu mới:** hoàn thiện logic B1 có bằng chứng, sau đó nối API/lưu trữ snapshot theo PLAN; không frontend/Groq. Nếu database bị chặn thì làm phần độc lập và ghi rõ thiếu integration thật. Đã đọc AGENTS, PLAN 6.2–6.5/8.1–8.3, PROGRESS và code/caller `--correlate`. Giữ nguyên thay đổi chưa commit S1–S4 và công thức/validation hiện có; không dựng lại đồ thị, self-time, B0 hoặc dùng nhãn nghiên cứu.

**Đầu ra thêm/sửa:**

- `shared/b1.py`: tái sử dụng report/evidence S4, p95 và marker lỗi S3, parent links S2. Giữ 5 trọng số 0,2, lambda 0,5. Mỗi component có raw/normalized/weighted value, missing reason, numerator/denominator/phép tính, số mẫu và evidence ID nguồn. P_prop chỉ đếm đồng xuất hiện lỗi ở parent–child liên service, không khẳng định nhân quả. Registry không dùng điểm B1 tự làm bằng chứng.
- Quy ước cụ thể được ghi tại [B1_API.md](B1_API.md): E_own chia số lỗi tự sinh quan sát được cho tất cả span W; L_self là hiệu p95 self-time dương tuyệt đối; G_log dùng Drain3 theo service, template hash và log lineage; K_k8s đếm UID event bất thường; M_res lấy max positive z-score CPU/memory với mean W và mean/population SD B. Không nhận diện lỗi bằng chữ error trong body. Log schema thêm `exception_type` tùy chọn có kiểu rõ ràng.
- Chuẩn hóa cột bằng chia max quan sát được, cột toàn 0 cho 0, null giữ nguyên/cờ thiếu population. Không đổi trọng số khi thiếu; chỉ có `partial_score`/available_weight, full score null và ranking rỗng nếu bất kỳ service thiếu component/P_prop. SD baseline bằng 0 nhưng thay đổi mean cho null; SD=0 không đổi cho 0. P_prop không có span lỗi cho 0. Đồng điểm cùng hạng, top-5 giữ cờ hòa ở biên; làm tròn 12 chữ số để so score. Mẫu nhỏ ghi warning/số đếm, không hiệu chỉnh theo test.
- `shared/signals.py`, `tests/fixtures/synthetic_signals.json`: schema/reader JSON normalized CPU cores/memory bytes và K8s event có ID/timestamp/service/loại. Từ chối unit sai, ID trùng, giá trị không hữu hạn. Fixture **viết tay hoàn toàn tổng hợp**, không phải metric/event từ cloud. Không bịa nguồn thiếu thành 0.
- `shared/snapshot.py`: thêm `--b1 --signals ...` cùng W/B/logs rõ ràng; các CLI cũ giữ nguyên. Thiếu Drain3 được ghi `G_log=null`, `drain3_not_installed`, không fallback parser khác rồi gọi đó là B1 đầy đủ.
- `backend/config.py`, `backend/schemas.py`, `backend/analysis.py`: env file đường dẫn tường minh, SecretStr và boolean presence; process env ưu tiên cao hơn file, không nội suy/copy key. API nhận inline snapshot model, không nhận đường dẫn file máy chủ; strict window/ID/finite JSON. Source origin được khai báo synthetic/user_provided_snapshot, không tự xác minh thật; `llm_used=false`.
- `backend/app.py`, `backend/database.py`, `backend/worker.py`, `backend/migrations/0001_snapshot.sql`: mã FastAPI/SQLAlchemy/PostgreSQL có Incident/Investigation/Events/CorrelationResult/Evidence; queue durable dự kiến dùng `FOR UPDATE SKIP LOCKED`, một phiên active/incident, lưu kết quả/evidence/trạng thái cuối trong transaction và đọc evidence theo investigation_id. Worker deterministic B1 tách process; chưa LangGraph/LLM. Lỗi trả cố định không raw credentials/input, JSON duplicate/nonfinite bị từ chối. Schema là bootstrap SQL version 1, chưa Alembic upgrades. **Các đường API/DB này chưa chạy thật ở môi trường hiện tại.**
- `scripts/demo_request.py`, `scripts/smoke_postgres.py`: tạo request chỉ từ fixture và smoke riêng kiểm tra native PostgreSQL hoặc luồng API/worker thật khi có `--api`. Script dùng cluster mới trong `.local/`, password ngẫu nhiên/SCRAM, loopback/cổng trống, không dùng database hiện có hay in credential; dừng server của chính nó trong finally. Không có mock/SQLite substitute. `.local/` được Git ignore trước khi tạo dữ liệu; key Groq không được sao chép vào đây.
- `requirements-api.txt`: dependency bổ sung chỉ cho B1 miner/API, chưa lock version thực do chưa cài được. `.venv` system-site-packages đã tạo trong repo để dùng Pydantic có sẵn; không cài vào runtime chung. `tests/test_b1.py` có 13 methods gồm một miner test có skip nếu thiếu dependency; `tests/test_backend.py` có 4 ca độc lập và 1 test framework có skip. `docs/B1_API.md`, SNAPSHOTS và PROGRESS cập nhật; PLAN/PDF không đổi.

**Blocker đã xác minh, không suy đoán:**

1. Không có FastAPI, SQLAlchemy, psycopg, uvicorn, httpx, Drain3 trong Python runtime. Pip trong `.venv` hoạt động nhưng cài package báo `No matching distribution found for fastapi`; thử package index công khai trong cùng quyền mặc định vẫn thất bại. Kiểm tra HTTP PyPI trả URLError, cache không có wheel tương ứng. Không escalation hoặc đi vòng network restriction. Vì vậy test miner/API thật phải skip, không được tính là đã đạt.
2. Docker báo Access denied với config/named pipe; không mở Docker bằng quyền khác. Tìm được native PostgreSQL 17.9 trong `C:\Program Files\PostgreSQL\17\bin`. `initdb` thành công trong thư mục thử được tạo riêng, nhưng `pg_ctl start` báo restricted-token error 87 rồi start error 3. Không chạy vòng qua cơ chế restricted token. `pg_ctl status` đã xác nhận không có server thử nghiệm đang chạy; script sau sửa cleanup báo đúng `stage=start_private_cluster, reason=restricted_token`, exit 1. **Migration/lưu–đọc PostgreSQL và API integration chưa được kiểm chứng.**
3. Kiểm tra `.env` hiện trạng khác lượt S4: đường dẫn `E:\CloudRCA-Agent\.env` không còn file; chỉ tìm thấy `E:\CloudRCA-Agent\CloudRCA-Agent\.env`. Codex không tạo/di chuyển/copy file. Git check-ignore thực tế khớp `.gitignore:4`, git ls-files `.env` rỗng. Loader đọc đường dẫn hiện tại chỉ in `database_url_present=false`, `groq_api_key_present=true`; không in giá trị, không nạp key vào báo cáo/log/cassette/commit. Cấu hình nạp từ file ngoài repo vẫn được hỗ trợ bằng CLOUDRCA_ENV_FILE, không cần copy key vào repo để chạy.

**Lệnh/kết quả đã chạy:**

```powershell
$pythonExe = 'C:\Users\Phuong Thao\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $pythonExe -m unittest discover -s tests -v
& $pythonExe -m compileall -q shared backend scripts tests
& $pythonExe -m backend.config --env-file 'E:\CloudRCA-Agent\CloudRCA-Agent\.env'
& $pythonExe -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin'
```

Bộ test sau cùng: **73 ca, 71 đạt và 2 skip**, exit 0; không gọi 2 ca skip là pass. Compile Python đạt; không thay cho import/chạy framework thật. Đã phát hiện và sửa bug combine thiếu trường normalized/weighted khi raw null, thêm kiểm tra numeric range/finite JSON và hồi quy thứ tự input. Ca số học đầy đủ 5 giá trị tính tay cho checkout 0,3, payment 0,4 (checkout P_prop=1), đúng trọng số/hệ số; ca pipeline không có G_log cho partial_score 0,4 mỗi service, full score null. Các ca lỗi tự sinh, downstream, tăng latency, nguồn/B thiếu, metric variance 0, đồng hạng và evidence đều đạt trên fixture. Không có kết quả AC@k hay hiệu chỉnh nghiên cứu.

Đã chạy business pipeline `analyze_input(demo_request())` độc lập và lưu **[.local/synthetic-b1-partial.json](../.local/synthetic-b1-partial.json)** (Git ignore): data_origin synthetic, llm_used false, checkout/payment partial_score 0,4, available_weight 0,8, full score null, G_log thiếu Drain3. Đầu ra này là kết quả tính toán thật trên **fixture tổng hợp**, không phải B1 đầy đủ, snapshot thật, LLM thật hoặc dữ liệu đã lưu qua PostgreSQL.

**Việc người dùng cần làm để tiếp tục kiểm chứng:** trong PowerShell người dùng thông thường có package index và khả năng chạy PostgreSQL local, dùng `.venv\Scripts\python.exe -m pip install -r requirements-api.txt`, rồi chạy lại tests và `-m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api` theo [hướng dẫn](B1_API.md#bước-người-dùng-thực-hiện-để-gỡ-chặn-kiểm-chứng). Không cần tắt sandbox, thay ACL hoặc cấp key cho Codex. Chỉ khi smoke API thật đạt mới công nhận lưu trạng thái/kết quả/evidence đọc lại. Sau đó đặt DATABASE_URL local riêng vào env đang chọn, bootstrap schema, chạy API/worker loopback theo tài liệu. Chưa có frontend/auth/session/lease/recovery job đang chạy khi crash; chưa đạt F01–F13.

**Phạm vi đã giữ:** không gọi Groq/API trả phí, không dùng key trong inference/cassette, không bật GKE hoặc chuyển provider. Groq vẫn 0/2 lượt smoke được phép ở mốc sau khi xác nhận miễn phí; mốc này không cần gọi. Không dùng mock database để tuyên bố hoàn thành, không tự coi RVS đã duyệt. Phần còn thiếu được để mở, không chuyển S5/S6 sang hoàn thành do đã viết code.

## Sửa ba lỗi review độc lập - 02/12/2026

**Phạm vi và bảo toàn thay đổi:** đã đọc AGENTS, PLAN (đặc biệt 6.2–6.5, 8.1–8.3, F09), PROGRESS và caller của B1/correlation/schema/error marker/database/API. Giữ các thay đổi S1–S6 đang có, không reset/checkout/commit; không sửa PLAN/PDF, trọng số hoặc dependency. Không frontend, LangGraph, worker recovery, GKE/Groq, đổi quyền Windows hay tắt sandbox.

**Tái hiện trước khi sửa:**

- Test `cart BackOff` ở W, không có cart span (kể cả snapshot trace rỗng), cho thấy service bị mất khỏi candidates. Ca log-only/metric-only và service chỉ có dữ liệu B cũng bị mất. Ca kiểm tra phạm vi loại context ngoài `[start,end)` và hai helper service được giữ.
- Test đọc registry gặp `KeyError: body`; span cũng không có operation/tags để xác minh nguồn.
- Input với `{"key":"error","type":"string","value":"true"}` được `SnapshotAnalysisInput.model_validate` chấp nhận, rồi `analyze_input` ném `ValueError: Jaeger error tags require type bool and a boolean value`. Kiểm thử mới trước sửa chạy 4 methods: 23 failure ở assertions/subtests, 1 error, 0 skip (không coi số subtest failure là số methods).

**Sửa và file thay đổi trong lượt này:**

- `shared/b1.py`, `tests/test_b1.py`: candidates là hợp service có span/log/metric/event hợp lệ trong **W hoặc B**; B là phạm vi tham chiếu, context ngoài W/B không sinh ứng viên. Giữ loại `flagd`/`loadgenerator`. Với service không có span W, `E_own`, `L_self`, `P_prop` là null, lý do `no_spans_in_analysis_window`; ghi gap cả P_prop, không chia cho 0 hoặc coi thiếu span là 0 lỗi. Các thành phần log/event/metric vẫn tính theo dữ liệu riêng. Giữ nguyên trọng số/lambda và full ranking rỗng khi thiếu thành phần; partial_score null khi P_prop chưa biết. Regression bao gồm trace rỗng, trace của service khác, log-only/metric-only/event-only, biên W/B/context.
- `shared/correlation.py`, `shared/redaction.py` (mới), `backend/database.py`, `tests/test_correlation.py`, `tests/test_redaction.py` (mới): registry giữ body/exception_type của log, operation_name/tags/process_tags của span, source, timestamp, scope và ID hiện có. Che credential theo khóa có cấu trúc (kể cả tag key/value lồng nhau), assignment trong chuỗi, Bearer/Basic, cookie header, URL user/password, email và PEM private key. Không sửa dữ liệu đầu vào; redaction lặp lại không làm đổi kết quả. `Database.finish` ghi snapshot đã che; `result` và `evidence` che lại nội dung khi đọc, kể cả bản ghi cũ có các trường này. Giữ nguyên transaction, khóa `(investigation_id,evidence_id)` và điều kiện đọc theo phiên; không đổi schema SQL. Dữ liệu evidence cũ chỉ có metadata không tự khôi phục được body/tags đã mất.
- `shared/telemetry.py`, `shared/trace_stats.py`, `tests/test_backend.py`: chuyển quy tắc error tag đang dùng sang hàm chung `span_tags_have_error`, gọi ngay khi validate mỗi JaegerSpan và tái sử dụng khi tính toán. Chấp nhận `error` kiểu bool/giá trị boolean và `otel.status_code` kiểu string, một trong UNSET/OK/ERROR; tag khác giữ nguyên. Từ chối sai list/object/key/type/value cả W/B/context trước queue. Test HTTP thật không cấu hình DB xác nhận trả 422; input hợp lệ và extra tag lồng nhau vẫn phân tích được.
- `scripts/smoke_postgres.py`, `tests/test_backend.py`: kiểm thử tích hợp thật (opt-in) so toàn bộ registry sau persistence, mở từng evidence qua API, xác minh body/operation/tags đã che và timestamp/source/scope. Tạo **hai investigation thật dùng lại cùng source ID nhưng nội dung khác**, kiểm tra không đọc lẫn, ID chỉ có ở phiên đầu trả 404 ở phiên sau, và đọc lại sau khi tạo app mới. Kiểm tra tag sai trả 422 trước enqueue. Native psql smoke so nội dung snapshot, không chỉ đếm ID. Không mock/SQLite thay PostgreSQL.
- `docs/PROGRESS.md`, `docs/B1_API.md`, `docs/SNAPSHOTS.md`: cập nhật hành vi evidence/candidates/validation, hiện trạng dependency, giới hạn và lệnh kiểm tra. Không ghi lại key hoặc raw exception có credential.

**Kết quả kiểm tra tách riêng** (counts là test methods của lần chạy cuối, không cộng dồn các lần chạy):

| Lệnh / phạm vi | Đạt | Thất bại | Bỏ qua | Kết quả khác |
| --- | ---: | ---: | ---: | --- |
| Relevant suite bằng `.venv` (B1, correlation, trace_stats, backend, redaction) | 59 | 0 | 1 | 60 ca, exit 0; miner và HTTP validation thật đã chạy |
| Full offline suite bằng `.venv` | 82 | 0 | 1 | 83 ca, exit 0; skip duy nhất là API/PostgreSQL opt-in không có database thử riêng |
| Relevant suite bằng runtime mặc định (kiểm tra tương thích môi trường thiếu package) | 56 | 0 | 4 | 60 ca, exit 0; không dùng kết quả này thay `.venv` |
| Compileall | — | — | — | Exit 0 |
| Git whitespace (`diff --check`) | — | — | — | Exit 0; chỉ cảnh báo LF/CRLF sẵn có |
| Smoke PostgreSQL/API `--api` | 0 | 1 | 0 | Exit 1, `stage=start_private_cluster`, `reason=restricted_token`; chưa chạy tới kiểm tra persistence/API |

Relevant suite được chạy trước full suite; full suite cũng chạy lại các ca vừa bổ sung sau cùng. Có một lần chạy trung gian lỗi indentation trong file test khi chèn ca mới; đã sửa và toàn bộ suite cuối đạt như trên. FastAPI/Starlette có cảnh báo deprecation TestClient/httpx; không thay dependency ngoài phạm vi. Không tuyên bố PostgreSQL/API integration hoặc cách ly dữ liệu thật đã đạt từ test registry/HTTP validation.

**Lệnh PowerShell chính xác đã chạy / để kiểm tra lại**, từ gốc Git:

```powershell
Set-Location 'E:\CloudRCA-Agent\CloudRCA-Agent'
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest tests.test_b1 tests.test_correlation tests.test_trace_stats tests.test_backend tests.test_redaction -v
& $py -m unittest discover -s tests -v
& $py -m compileall -q shared backend scripts tests
git -c safe.directory=E:/CloudRCA-Agent/CloudRCA-Agent diff --check
# Cluster PostgreSQL mới, riêng, loopback; gồm migration/native persistence và API/worker thật:
& $py -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
```

Để chạy riêng test integration nếu người dùng đã có **database thử PostgreSQL local riêng**, lấy URL từ biến DATABASE_URL đã cấu hình cho database thử trong terminal đó; không in/gõ credential vào tài liệu hay Git:

```powershell
Set-Location 'E:\CloudRCA-Agent\CloudRCA-Agent'
$py = '.\.venv\Scripts\python.exe'
if (-not $env:DATABASE_URL) { throw 'Configure DATABASE_URL for a dedicated local test database first.' }
$env:CLOUDRCA_TEST_DATABASE_URL = $env:DATABASE_URL
try {
    & $py -m unittest tests.test_backend.ApiPostgresIntegrationTests -v
} finally {
    Remove-Item Env:\CLOUDRCA_TEST_DATABASE_URL -ErrorAction SilentlyContinue
}
```

Lệnh opt-in này tạo schema/incident/investigation thử trong database được chọn và giữ dữ liệu thử; chỉ dùng database thử riêng. Chưa thực thi vì chưa có database local truy cập được. Smoke tự khởi tạo cluster vẫn bị restricted token; kiểm tra `pg_ctl status` trên thư mục data vừa thử trả exit 3, xác nhận `no server running`. Không thử bỏ restricted-token, đổi tài khoản/quyền hoặc mở rộng sandbox để vượt lỗi. Dependency không còn là blocker trong `.venv`, nhưng runtime mặc định vẫn thiếu package.

**Giới hạn/blocker còn lại:** phải chạy thành công kiểm tra PostgreSQL/API thật để xác nhận persistence và cách ly evidence end-to-end. Redaction dựa trên các mẫu/khóa đã nêu, chưa là bộ phát hiện mọi PII/secret không nhãn; identity/service/source/timestamp/scope được giữ để truy vết. Input snapshot gốc vẫn lưu riêng cho worker như thiết kế cũ, không được trả qua endpoint evidence; redaction trong lượt này áp dụng cho evidence snapshot/nội dung trả về. **F09 chưa đạt:** worker crash khi job đang running chưa chuyển thành interrupted, chưa lease/recovery/chống hai báo cáo cuối qua restart; không triển khai recovery trong lượt này. Chưa frontend/LangGraph/LLM, snapshot thật hoặc nghiệm thu F01–F13. GKE không bật, Groq không gọi, không đọc/in secret.

## 03/12/2026 — Sửa smoke PostgreSQL treo khi tiến trình con giữ pipe trên Windows

- Phạm vi: `scripts/smoke_postgres.py`, `tests/test_smoke_postgres.py` và nhật ký này; giữ nguyên thay đổi có sẵn, không commit.
- Nguyên nhân: `subprocess.run(capture_output=True)` phải đợi EOF trên pipe. Trên Windows, PostgreSQL con có thể giữ handle sau khi `pg_ctl` đã kết thúc; nhánh xử lý timeout của Python còn thu output nên có thể tiếp tục đợi dù đã kill tiến trình cha. `pg_isready` nhận kết nối chưa chứng minh Python đã trở về từ lệnh start.
- Sửa tối thiểu: helper `_run` dùng file tạm cho stdout/stderr của mọi lệnh native, giữ timeout 40 giây (status 15 giây), đọc output sau khi tiến trình cha kết thúc. Không cần đợi EOF từ tiến trình con. Giữ nhận diện restricted-token và che raw output; timeout được báo riêng `command_timeout`. Mỗi stage in JSON với `flush=True`, không có command/URL/password. Cleanup vẫn trong `finally`; chỉ in kết quả roundtrip thành công sau khi cleanup xác nhận được.
- Hồi quy: dùng Python con thật giữ cả stdout/stderr 15 giây, xác nhận cha thoát vẫn trả output ngay và cha treo vẫn báo timeout 2 giây (mỗi trường hợp dưới 5 giây); dừng đúng tiến trình con của test trong `finally`. Test lỗi start giả lập xác nhận luôn thử stop đúng data directory riêng, exit 1, không lộ chuỗi credential giả, cả khi stop thất bại.

Lệnh và kết quả trong `.venv`:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_smoke_postgres -v
# 2 tests OK, gồm các subtest thoát/timeout và cleanup thành công/thất bại.
.\.venv\Scripts\python.exe -c "import os, unittest; os.environ.pop('CLOUDRCA_TEST_DATABASE_URL', None); os.environ.pop('CLOUDRCA_ENV_FILE', None); suite = unittest.defaultTestLoader.discover('tests'); result = unittest.TextTestRunner(verbosity=1).run(suite); raise SystemExit(not result.wasSuccessful())"
# 85 tests, 84 đạt, 1 bỏ qua, exit 0; 19,578 giây.
.\.venv\Scripts\python.exe -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
# initialize_private_cluster -> start_private_cluster
# verification=failed, stage=start_private_cluster, reason=restricted_token
# stop_private_cluster -> private_postgresql_stop=verified; exit 1.
git -c safe.directory=E:/CloudRCA-Agent/CloudRCA-Agent diff --check
# exit 0.
```

Smoke thật đã dùng cluster UUID mới trong `.local/pg-smoke`, không dùng cluster PostgreSQL hiện có. Lượt này không tái hiện trạng thái accepting connections: start bị restricted token trong môi trường hiện tại; chưa tới `synthetic-roundtrip.sql`, migration hay API/worker. Hồi quy tiến trình thật kiểm chứng cách sửa pipe/timeout, không thay cho tích hợp PostgreSQL thành công. Không đọc `.env`/key, không gọi Groq/GKE, không đổi token/quyền/sandbox. Full suite chủ động bỏ biến opt-in database để không chạm database có sẵn; chỉ các test config tự tạo dữ liệu giả mới đọc file fixture `.env` của chính chúng. Có cảnh báo deprecation Starlette/httpx từ dependency hiện có, không đổi dependency trong lượt này.

**Còn thiếu:** chạy lại cùng lệnh smoke `--api` khi môi trường cho phép PostgreSQL khởi động bình thường; chỉ công nhận roundtrip khi exit 0 và báo verified sau cleanup. Không sửa API/schema/worker hay triển khai recovery job trong phạm vi sửa treo này.

## 03/12/2026 — Xác minh cùng mốc ba lỗi review và tích hợp local

Đọc lại AGENTS/PLAN/PROGRESS và dò mọi caller của B1/correlation/schema/error marker/redaction/database/API/worker trong source, script và test. Ba bản sửa gốc đã có trước lượt này: hành vi lỗi cũ không còn tái hiện trên working tree hiện tại. Không nhận thay đổi có sẵn là bản sửa mới; giữ toàn bộ thay đổi chưa commit và PLAN/PDF/trọng số/lambda.

1. **Service không có span:** chạy lại ca cart BackOff, event-only/log-only/metric-only, trace rỗng và trace có service khác. W/B sinh ứng viên, context/helper không sinh ứng viên. E_own/L_self/P_prop null với no_spans_in_analysis_window. Thêm hồi quy metric-only đủ CPU/memory B=(1,3), W=4 cho M_res=2; nguồn thiếu và điểm khi chưa biết P_prop vẫn null, ranking rỗng. Không sửa lại B1 đang đúng.
2. **Evidence:** hồi quy registry hiện có xác nhận body/exception_type, operation/tags/process_tags và source/time/scope/ID. Tái hiện thêm thiếu che IP nội bộ theo PLAN: test mới trước sửa fail ở 9 subtest IPv4/IPv6. Sửa shared/redaction.py bằng stdlib ipaddress cho private/loopback/link-local trong nội dung; giữ IP public, chuỗi không phải IP, identity và input. Tăng test registry/smoke với IP tổng hợp. Các test sau sửa đạt, API đọc lại không lộ IP/password/token. Đây vẫn là quy tắc theo mẫu đã biết, không bảo đảm phát hiện mọi PII/secret không nhãn.
3. **Error tag:** schema/HTTP hiện từ chối error type=string/value="true" bằng ValidationError/422 trước queue/database. Test W/B/context, bool/status hợp lệ và tag vendor không liên quan đều đạt. Không sửa lại helper/schema đã đồng bộ.

**File sửa thêm trong lượt:** shared/redaction.py, tests/test_redaction.py, tests/test_b1.py, tests/test_correlation.py, scripts/smoke_postgres.py, docs/B1_API.md, docs/PROGRESS.md. Không đổi API/SQL schema, frontend, LangGraph hoặc recovery.

| Kiểm tra bản cuối | Pass | Fail | Skip | Kết quả |
| --- | ---: | ---: | ---: | --- |
| Relevant suite | 61 | 0 | 1 | 62 methods, exit 0 |
| Full offline suite | 86 | 0 | 1 | 87 methods, exit 0 |
| Smoke PostgreSQL + API/worker | 1 | 0 | 0 | Exit 0, 35 evidence, roundtrip/cleanup verified |

Skip duy nhất: unittest PostgreSQL opt-in không cấp CLOUDRCA_TEST_DATABASE_URL; không tính skip là pass. Cùng đường _api_roundtrip đã chạy thật bằng smoke tạo cluster UUID riêng/loopback, không mock/SQLite. Smoke chạy migration hai lần, commit/đọc bằng kết nối psql khác, mở từng evidence, hai investigation dùng lại source ID nhưng nội dung khác không đọc lẫn, sai phiên/ID trả 404 và đọc lại sau khi tạo app mới. Hai lần smoke trong lượt đều exit 0; lần cuối có kiểm tra IP nội bộ. Không chứng minh restart PostgreSQL/worker hoặc down/up cloud. Có deprecation warning Starlette/httpx; không đổi dependency.

Lệnh đã chạy và để người dùng chạy lại trong PowerShell:

```powershell
Set-Location 'E:\CloudRCA-Agent\CloudRCA-Agent'
$py = '.\.venv\Scripts\python.exe'
& $py -B -m unittest tests.test_b1 tests.test_correlation tests.test_trace_stats tests.test_backend tests.test_redaction -q
& $py -B -m unittest discover -s tests -q
& $py -B -m scripts.smoke_postgres --pg-bin 'C:\Program Files\PostgreSQL\17\bin' --api
```

Smoke cần exit 0 và native_postgresql_persistence=verified, api_worker_roundtrip=verified, private_postgresql_stop=verified. Không cần .env/key thật hoặc cài lại dependency. **Không có phần bị chặn bởi PostgreSQL/dependency trong smoke cuối. F09 vẫn chưa đạt:** job running khi worker chết chưa chuyển interrupted; không triển khai recovery. Evidence cũ chỉ metadata không tự khôi phục nội dung; input snapshot riêng cho worker vẫn theo thiết kế cũ, không trả từ API evidence.

## 03/12/2026 — Demo Next.js, LangGraph/Groq, session và F09

**Ủy quyền/phạm vi mới:** user giao triển khai từ prompt đính kèm, cho phép nạp Groq key từ `.env` qua loader và đọc GKE; quyền này thay giới hạn không Groq/GKE của mốc cũ. Không bật/scale cloud khi chưa trình cấu hình/chi phí để duyệt. Đã đọc AGENTS/PLAN/PROGRESS và caller/API/schema/DB/worker/test. Không commit/reset hoặc sửa AGENTS/PLAN/PDF; giữ thay đổi trước đó.

**Đã triển khai:**
- Migration 0002 (idempotent bootstrap nối 0001) thêm mode snapshot/record/replay, replay_of, rca_report, llm_call, app_user/session. Không xóa incident/evidence cũ. Database finish chỉ ghi khi investigation vẫn running, terminal call lặp không tạo kết quả mới.
- Một worker active bằng PostgreSQL session advisory lock. Chỉ worker giữ lock được recover running cũ sang interrupted; process còn sống giữ lock không bị worker thứ hai làm gián đoạn. Không checkpoint/resume. Cancel dùng cùng advisory transaction gate với tool/LLM: có thể đợi request đang chạy, sau ack không khởi động request mới.
- LangGraph bốn vai trò, một vòng xác minh có một lần sửa report khi schema/citation sai. Runtime cấp chín công cụ đọc theo role, giới hạn scope/window/candidate/namespace/count và cờ truncated. Không shell, ghi tài nguyên hay đọc Secret cho agent. K8s context trả gap vì chưa có pod specs normalized. Chưa vòng điều phối lặp đầy đủ mục 7.1/B3 ReAct.
- Groq GPT-OSS 120B dùng HTTPX hiện có, không thêm SDK. Nạp key qua loader/SecretStr; chỉ authorization header mang key. Che dữ liệu credential/email/IP và tên cờ/nhãn trước gửi, giữ citation identity kể cả ID có chuỗi giống IP. Check key hiện có không xuất hiện trong request body. Deadline HTTP tuyệt đối tối đa 30 giây, trần 5 phút/12 LLM/20 tools/60.000 input bytes bảo thủ; retry có tính vào ngân sách, tôn trọng Retry-After khi còn thời gian. Không đổi provider/billing. Lưu message/usage/hash request đã che, không authorization hoặc reasoning.
- Replay kiểm request hash/role/thứ tự và snapshot, chỉ nhận nguồn mode record. Chạy được khi không nạp key và network bị chặn. Text report/citation/budget giống record; mode/usage là metadata thực thi khác nhau. Không giả cassette.
- Session password PBKDF2 600.000 vòng, session token random chỉ lưu hash, cookie HttpOnly/SameSite=Strict/8 giờ; reject Origin ngoài local và rate-limit login sai. Demo account/password random ở `.local/demo/login.json`, không in giá trị. Auth mặc định bật; smoke snapshot cũ chủ động opt-out trong app nội bộ của test.
- Next.js 16.5/React/TypeScript: login/logout, incident, upload normalized snapshot, enqueue/cancel, polling tiến trình, lịch sử investigation, B1/null/gaps, RCA/citation drawer, record/replay labels/token usage, keyboard Escape/focus trap, desktop/mobile. Sửa cột B1 dùng thứ tự tên cố định thay Object.entries(JSONB) để không đảo giá trị.
- Launcher `scripts/demo.ps1` / `python -m scripts.demo`: PostgreSQL riêng persistent, API/worker/web loopback, password ngẫu nhiên/SCRAM, file log riêng; kiểm cổng trước khởi động, cleanup khi lỗi/Ctrl+C/--stop. Stop đã kiểm tra, giữ data, start lại đọc được báo cáo. Không can thiệp service/database khác.

**Bằng chứng chạy thật:**

| Phạm vi cuối | Pass | Fail | Skip | Ghi chú |
| --- | ---: | ---: | ---: | --- |
| Full Python suite | 97 | 0 | 1 | 98 methods, exit 0; skip PostgreSQL opt-in, không tính pass |
| Native PostgreSQL/API smoke | 1 | 0 | 0 | 35 evidence, migration/persistence/API/worker/cleanup verified |
| Real-process demo smoke --groq | 1 | 0 | 0 | F09/worker sống/retry/double-finish, running cancel, session, record/replay verified |
| Next production build | 1 | 0 | 0 | TypeScript/build/static generation đạt |
| Playwright Edge record → replay | 1 | 0 | 0 | 39,1 giây; browser/auth/worker/report/evidence/reload/mobile/logout thật |
| Playwright Edge snapshot bản cuối | 1 | 0 | 0 | 7,5 giây; không gọi Groq |
| Replay mã cuối sau restart DB | 1 | 0 | 0 | Không key, _request bị chặn, cùng nội dung report, usage mới 0 |
| npm audit --omit=dev | — | — | — | 0 vulnerability tại thời điểm chạy |

Một test Python mới kiểm deadline tuyệt đối, các test khác kiểm tool allowlist/scope, budget trước call, redaction/ID, invalid agent JSON, validator/root service null, password, retry/cassette. Script F09 dùng process worker thật bị force-kill (barrier kiểm thử), không lấy mock làm bằng chứng PostgreSQL. Offline LLM fixture được ghi rõ là fixture, tách với các lượt Groq thật.

Smoke Groq ban đầu HTTP 200, 129 token. Smoke demo record thành công riêng dùng 11.025 token; record từ browser mẫu trong DB persistent dùng 10.923 token (9.336 input + 1.587 output). Replay có 0 token mới. Các lượt chẩn đoán trước cũng tiêu quota; các số này **không phải tổng toàn tài khoản/phiên**. Từng llm_call của các phiên record lưu usage riêng; một số smoke chẩn đoán in-process không tổng hợp usage.

Lỗi trung gian đã xử lý: initdb của smoke cũ timeout 40 giây trong lúc cài/build (sau đó pg_ctl xác nhận không server); launcher mới cho initdb 120 giây. Native tool parser/JSON sinh ra của Groq có HTTP 400; đã chuyển về code cấp tool theo role, JSON output gọn, một vòng kiểm chứng. Có 429 thật và partial quota; không tự chuyển provider. Một assertion ban đầu buộc có root cause đã bỏ vì dữ liệu thiếu phải cho root_cause=null. Test UI đầu chờ locator select sai và phát hiện logout mobile bị ẩn; sửa locator/timeout và CSS. Launcher đầu dùng sai cwd Next; sửa project path và rollback con khi lỗi. Không gộp các lần fail trung gian thành pass cuối.

**GKE chỉ đọc:** gcloud describe xác nhận depgraph-pilot RUNNING, 2 node, us-central1-a; kubectl context đúng project/cluster, namespace depgraph-lab có Jaeger/OpenSearch/Prometheus và nhiều demo workload Running, một collector Pending. Không đọc Secret, không đổi kubeconfig/quyền, deploy/scale/tắt/tạo cluster. Đây chưa chứng minh truy vấn telemetry live, RBAC worker cloud hoặc F11.

**File thêm/sửa chính:** backend/{app,config,database,schemas,worker,auth,agents,llm}.py; migrations/0002_demo.sql; frontend app/config/package-lock/Playwright; scripts/{demo.py,demo.ps1,smoke_demo.py,smoke_postgres.py}; tests/test_agents.py và test_backend.py tương thích auth; requirements-demo.txt, .gitignore, README.md, docs/{PROGRESS,B1_API,acceptance}.md. Source B1/scoring cũ không viết lại/trọng số không đổi. node_modules/.next/.local đều ignore.

**Bàn giao:** demo local đang chạy tại http://127.0.0.1:3000. Tài khoản demo@localhost, password chỉ trong `.local/demo/login.json`. Sự cố mẫu “Người dùng báo checkout chậm và trả lỗi” là replay của record thật trên fixture synthetic; metadata ID/usage không credential ở `.local/demo/demo-summary.json`. Cách start/stop và kịch bản 5 phút trong README. Stop bằng `python -m scripts.demo --stop`, giữ data.

**Còn thiếu:** live adapters/telemetry health; agent điều phối nhiều lượt đầy đủ; OpenRouter fallback; F11/deployment/RBAC/NetworkPolicy/cloud down-up/F13 người độc lập; dữ liệu/evaluator/thực nghiệm và P1/P2. F09 đã đạt local theo process test, không còn ghi là chưa làm trong trạng thái hiện tại. Không lấy kết quả demo làm nghiệm thu toàn bộ PLAN.

## 03/12/2026 — OpenRouter Synthesizer và kiểm thử hybrid

User đã chọn `nvidia/nemotron-3.5-super-vl:free`, key sẵn trong .env và yêu cầu sửa/test. Đã đọc lại AGENTS/PLAN/PROGRESS và mọi caller của config, client LLM, save_call/calls/report, worker, smoke/tests/frontend. Không đọc/in key vào hội thoại; loader SecretStr chỉ xuất presence. Không sửa PLAN/PDF/trọng số, không cài dependency/SDK mới, không thay GKE.

**Thay đổi:**
- config.py nạp OPENROUTER_API_KEY tường minh và process-env ưu tiên như hai biến cũ; thêm boolean presence. ModelCalls thay tên GroqCalls nội bộ, sửa tất cả caller/tests. Ba role dùng Groq; synthesizer và synthesizer_repair dùng OpenRouter cùng model :free cố định. Không cấu hình random router hoặc paid fallback.
- OpenRouter request dùng max_tokens, JSON object, reasoning disabled, provider max_price prompt/completion=0, allow_fallbacks=false, require_parameters=true. Giữ deadline/redaction/cancellation/global budget; bảo vệ cả hai key không xuất hiện trong request body. Mỗi investigation có tối đa 2 OpenRouter attempts tổng cộng (retry/repair tính chung); 429 sau lượt cuối giữ quota_exhausted. Không tự fallback provider nếu thiếu key/auth/quota. Client bỏ reasoning_details; usage giữ response_model/upstream_provider khi có.
- Migration 0003 thêm provider/model cho llm_call, default/backfill Groq/GPT-OSS cho cassette cũ. Hash body Groq giữ tương thích; replay chọn provider/model đã record thay routing hiện tại, không cần key/mạng. Database.report thêm models theo role từ bảng calls, UI hiển thị trong details. Không đổi report claims/scoring để làm đẹp test.
- UI đổi nhãn thành LLM thật + record, replay không gọi API LLM mới. Sửa chuyển investigation: clear report/correlation/evidence/events cùng lúc với ID mới, tránh thoáng hiển thị dữ liệu phiên cũ. E2E chờ ID replay mới rồi so claims thay vì đọc DOM quá sớm. Launcher báo demo=ready sau probe loopback API/web; E2E đợi health trước mở trang để tránh startup race.
- Smoke --llm (giữ alias --groq) xác minh route từng role, synth OpenRouter thật, schema/citation và replay không hai key. Native PG child env bỏ cả hai API key. Frontend test thêm DEMO_TEST_LLM (giữ biến cũ tương thích).

**Kiểm chứng:**

| Kiểm tra | Kết quả |
| --- | --- |
| Public OpenRouter models API | ID đúng, prompt/completion pricing=0, có response_format/reasoning/structured_outputs |
| Test liên quan ban đầu | 23 methods: 22 pass, 0 fail, 1 skip |
| Full suite cuối sau quota test | 102 methods: 101 pass, 0 fail, 1 skip, exit 0 |
| Smoke --llm | Exit 0; F09/F08/session/persistence/hybrid record/replay/cleanup verified; 3 Groq + 1 OpenRouter; 10.743 token tổng, trong đó OR 3.588 |
| Replay Groq cũ trên DB persistent sau migration | Verified, không key và _request bị chặn; cùng report/model cũ, 0 token mới |
| Browser Edge record→replay→evidence→reload/mobile/logout | 1 pass, 38,1 giây; kiểm provider OpenRouter trong report và không có lỗi synthesis nội bộ |
| Frontend build | TypeScript/production build đạt |

Skip vẫn là unittest PostgreSQL opt-in không cấp URL; integration thật đã chạy riêng, không tính skip thành pass. Test mới bao gồm routing/headers/param theo provider, free guards, cap 2 attempts, 429 không chuyển provider, thiếu OR key, SecretStr/process-env và legacy cassette. Không dùng test fixture làm kết quả LLM thật.

Trong lượt này có 3 OpenRouter completion requests thật: smoke (3.588 token), browser lần đầu (4.170), browser cuối (3.894). Các lượt GET models/health không được tính là completion. Đây không phải quota còn lại toàn tài khoản nếu key còn dùng nơi khác. Lần browser đầu bắt được race khi chuyển phiên (record/replay backend vẫn chạy), đã sửa; một lần browser mở trước server ready bị connection refused, đã thêm readiness probe. Không gộp fail trung gian thành pass cuối.

Demo persistent hiện có mẫu “Checkout chậm và trả lỗi · Groq + OpenRouter”; .local/demo/demo-summary.json chứa ID/model/usage, không credential. Mẫu cuối: Groq 3 requests/6.976 token, OpenRouter 1 request/3.894 token; replay 0 token mới. Báo cáo partial vì fixture có gaps, không ép nguyên nhân và không suy số liệu tích hợp thành chất lượng RCA.

**File sửa:** backend/{config,llm,database,worker}.py, migrations/0003_call_provider.sql; tests/test_agents.py/test_backend.py; scripts/{demo,smoke_demo,smoke_postgres}.py; frontend/app/page.tsx và tests/demo.spec.ts; README/acceptance/PROGRESS. Không thay .env hoặc key; giữ các thay đổi chưa commit.

Lệnh chạy lại:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m scripts.smoke_demo --llm
# smoke --llm gọi API thật; replay không gọi thêm API.
Set-Location frontend
npm.cmd run build
$env:DEMO_TEST_LLM = '1'
npm.cmd run test:e2e
Remove-Item Env:\DEMO_TEST_LLM
```

Chưa benchmark độ chính xác/latency dài hạn của model; chưa triển khai live/cloud hoặc fallback theo F05. Cấu hình hybrid phải được khóa/ghi riêng khi làm thực nghiệm; cassette cũ giữ model cũ, record mới dùng routing mới.

## 03/12/2026 — Dừng ngay khi hết quota hoặc yêu cầu thanh toán

User yêu cầu hết lượt miễn phí thì dừng, không phát sinh phí. Áp dụng ponytail full, giữ thay đổi hiện có; đọc lại AGENTS/PLAN/PROGRESS, client/caller worker/LangGraph/tests và đối chiếu tài liệu billing/quota chính thức. Không nạp/in key, không gọi LLM thật hoặc đổi billing/GKE.

- `backend/llm.py`: HTTP 429 -> `quota_exhausted`, HTTP 402 -> `payment_required`; cả hai không retry/đợi/fallback. `investigate` hiện có bắt lỗi và dừng graph, trả partial/gaps thay vì chạy role tiếp theo. Giữ retry 5xx/network và Groq JSON-validation có ngân sách. Giữ đường replay cũ để cassette đã record retry 429 vẫn phát lại offline.
- `tests/test_agents.py`: chuyển ca retry sang 503; sửa kỳ vọng OpenRouter 429 thành một request; thêm graph test Groq/OpenRouter x 429/402 xác minh chỉ gọi đến role lỗi, không sleep/repair/provider khác; thêm legacy 429→success replay không mạng.
- `README.md`, `docs/acceptance.md`: ghi rõ chính sách dừng, điều kiện giữ tài khoản miễn phí và giới hạn app. Không có bộ đếm quota toàn tài khoản hoặc khóa quota bền qua các investigation; người dùng tạo record mới vẫn gửi request mới.
- Kiểm tra: `python -B -m unittest discover -s tests -p test_agents.py -q`: **16 pass, 0 fail, 0 skip**. Full `python -B -m unittest discover -s tests -q`: **104 methods, 103 pass, 0 fail, 1 skip**, exit 0, 80,620 giây. Skip DB opt-in vì không cấp CLOUDRCA_TEST_DATABASE_URL. `git diff --check` đạt (cảnh báo CRLF hiện có). Không chạy lại smoke LLM thật hoặc browser record để tránh tiêu quota; không thay DB/schema/frontend.
- Áp dụng runtime: API xác nhận 0 investigation queued/running; dừng launcher đúng quy trình, giữ data, khởi động lại với code mới. Launcher báo `demo=ready` sau khi API/database/web probe đạt; URL http://127.0.0.1:3000. Không enqueue record hoặc tiêu lượt LLM để kiểm tra restart.

**Giới hạn chống phí:** code không biết billing tier của key Groq/Gemini và không nhìn thấy usage từ ứng dụng khác; key paid có thể tính phí trước khi trả quota error. Giữ Groq Free Plan, Gemini project Free Tier riêng chưa liên kết billing; không tắt billing project GKE dùng chung. OpenRouter vẫn `:free`, max_price prompt/completion=0, không paid fallback. Gemini chưa nối vào code; không tuyên bố đã bảo vệ/test Gemini. Nguồn: [Gemini billing](https://aistudio.google.com/docs/billing), [Groq rate limits](https://console.groq.com/docs/rate-limits), [OpenRouter free variant](https://openrouter.ai/docs/guides/routing/model-variants/free).

## 03/12/2026 — Gemini Coordinator qua GOOGLE_API_KEY/GEMINI_MODEL

User yêu cầu Ponytail full nối Gemini đã thêm vào .env để làm Coordinator. Đọc skill plugin/AGENTS/PLAN/PROGRESS và kiểm tra caller/config/client/worker/DB/smoke/tests/UI; giữ thay đổi trước đó, không sửa PLAN/PDF/trọng số, không cài SDK/dependency. Tài liệu đối chiếu: [OpenAI compatibility](https://aistudio.google.com/docs/openai), [Hydrogen](https://aistudio.google.com/docs/models/gemini-4-hydrogen), [thinking/token cutoff](https://aistudio.google.com/docs/thinking#token-limits).

**Triển khai:**
- Config thêm GEMINI_API_KEY (SecretStr), alias GOOGLE_API_KEY và GEMINI_MODEL (mã model có validation). Environment tiến trình ưu tiên hơn file, canonical GEMINI_API_KEY ưu tiên alias trong cùng lớp. Health/config chỉ thêm boolean presence. Pydantic ẩn input trong lỗi cấu hình, tránh in nhầm secret đặt sai trường.
- ModelCalls định tuyến coordinator -> Gemini qua `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`; trace/logs_context -> Groq; synthesis/repair -> OpenRouter. Dùng HTTPX sẵn có, Bearer header, JSON object, reasoning_effort=low; không Google grounding/tool trả phí. Giữ redaction, secret-in-input guard cho cả ba key, cancellation/deadline/budget và dừng 429/402, không provider fallback.
- Gemini không tắt được thinking; cap token bao gồm cả thinking. Adapter dùng max(role limit, 4096) làm trần tổng và ghi request_max_tokens/finish_reason vào usage; finish_reason=length dừng với gemini_output_truncated, không retry/sửa JSON cắt dở. Đây là sửa semantics adapter theo tài liệu nhà cung cấp, không chỉnh prompt/trọng số/threshold nghiên cứu theo test.
- Replay Gemini dùng model/cap đã lưu, không cần key/model hiện tại hoặc mạng. Giữ hash request Groq/OpenRouter cũ. Cassette Gemini ban đầu thiếu cap được đối chiếu hash với hai cap thực tế đã từng dùng, không đoán nội dung. Replay cassette quota kết thúc giữ lỗi quota gốc, không biến thành cassette_exhausted; retry cũ chỉ phát lại khi còn bản ghi.
- PostgreSQL native child env loại cả GEMINI_API_KEY/GOOGLE_API_KEY; replay child loại ba provider key, alias, model và env-file pointer. Sửa smoke/browser assertions/nhãn UI/README/B1_API/acceptance theo ba provider; không cần migration mới vì provider/model đã là text.

**Cấu hình thật:** sau user lưu file, thấy key mang tên GOOGLE_API_KEY và model gemini-4-hydro. Chỉ nạp key qua loader; không in key hoặc copy file. GET metadata tên cũ trả 404, tên gemini-4-hydrogen trả 200 và có generateContent. Sửa riêng assignment GEMINI_MODEL trong .env sang tên đã xác minh, giữ bytes/key khác nguyên vẹn. Không đổi billing/GKE hoặc dùng model trả phí.

**Kiểm tra:**
- Related tests ban đầu: agents 18 pass; backend 10 pass, 1 skip. Full suite cuối: **110 methods, 109 pass, 0 fail, 1 skip**, exit 0, 15,968 giây. Skip DB opt-in do không cấp CLOUDRCA_TEST_DATABASE_URL, không tính pass. Test mới gồm config/alias/env priority/masking, routing/header/params, missing config không fallback, cả ba provider 429/402 dừng graph, Gemini model/cap/error replay, cutoff không retry, legacy Groq/old Gemini.
- PostgreSQL riêng UUID thật + API/TestClient + worker in-process, LLM responses là fixture: record gemini/groq/groq/openrouter, metadata đọc lại qua API đúng, replay không key/mạng, 0 token mới, report giống trừ mode/usage. Private DB xác nhận đã stop; không dùng fixture làm bằng chứng live LLM.
- Smoke Gemini thật, tối đa một HTTP completion request: JSON hypotheses hợp lệ, 174 prompt / 29 completion / 326 total token (total gồm suy luận provider). Metadata không credential tại .local/gemini-connection.json. GET model metadata không phải completion.
- Frontend production build/TypeScript đạt. Browser lượt đầu phát hiện Gemini JSON bị cắt ở cap 800, trả partial agent_output_invalid; đã sửa adapter cap/cutoff. Browser lượt sau gặp Gemini HTTP 503 qua retry có ngân sách, trả partial, chưa đến Trace/Synthesizer; không coi lượt này là pass. Test mới ban đầu phát hiện replay terminal quota bị đổi mã lỗi; đã sửa và full suite cuối đạt.
- Browser LLM thật cuối cùng **fail**, 1,8 phút: Gemini timeout qua 3 attempts, partial `gemini_connection_or_timeout`; chưa chạy tới Trace/Synthesizer/replay. Không đổi timeout để né lỗi, không chuyển provider và không tiếp tục gọi thử thật. Browser **snapshot không LLM** cuối cùng **1 pass**, test 5,7 giây (7,2 giây toàn lệnh), session → incident → worker → evidence → reload/mobile/logout; không lấy ca này thay thế live LLM.
- Tổng mốc: **8 HTTP completion attempts Gemini** = smoke nhỏ 1 (326 total token) + browser cutoff 1 (2.698 token) + 503 3 + timeout 3. Không gọi Groq/OpenRouter mới trong mốc Gemini này vì browser chưa qua Coordinator. Usage ứng dụng đọc được là 3.024 total token; các attempts lỗi không có usage trả về, **không chứng minh provider không tiêu token/quota**, đặc biệt timeout. Không biết quota toàn tài khoản hoặc usage từ ứng dụng khác. GET metadata không tính vào 8 attempts này.
- Artifact fail còn trong DB persistent: cutoff `6a91fef2-2cfc-4c9a-98db-b23e4f7175d6`, 503 `64c46cd5-450b-459c-a39b-59890cf4c4d2`, timeout `99e69aab-c68a-4acf-b85a-384d3b537583`; giữ cassette/thất bại, không sửa thành kết quả thành công. Không thay demo-summary hybrid cũ bằng báo cáo Gemini chưa đầy đủ.
- Runtime cuối đã restart với code mới, launcher `demo=ready`; snapshot browser đạt trên runtime này. URL http://127.0.0.1:3000; phiên record mới dùng Coordinator Gemini, phiên cũ/replay giữ provider/model gốc. Muốn kiểm lại live khi dịch vụ ổn định: `DEMO_TEST_LLM=1 npm run test:e2e` (PowerShell dùng `$env:DEMO_TEST_LLM='1'`), có tiêu quota cả ba provider; không tự chạy lại tiếp trong mốc này.
- Không đọc/in key, git-visible source scan không chứa giá trị ba provider key; .env/.local vẫn ignore. Không đổi quyền Windows/sandbox, cài công cụ hoặc tạo/scale/deploy GKE.

**File thay đổi:** backend/config.py, backend/llm.py, tests/test_backend.py, tests/test_agents.py, scripts/demo.py, scripts/smoke_postgres.py, scripts/smoke_demo.py, frontend/app/page.tsx, frontend/tests/demo.spec.ts, README.md, docs/B1_API.md, docs/acceptance.md, docs/PROGRESS.md; .env chỉ sửa đúng tên model, không sửa key. Database/worker/agents/scoring không cần đổi.

**Giới hạn:** Free Tier vẫn cần đúng billing project/key; app không biết quota dùng nơi khác hoặc có thể chứng minh tài khoản không bị tính phí. API Gemini free có thể trả 503; 429/402 dừng ngay, 5xx/network retry có trần. Dữ liệu demo là synthetic, chưa benchmark chất lượng RCA, chưa adapter live/vòng điều phối nhiều lượt/cloud/P0 đầy đủ. Model và phân vai phải khóa riêng trước thực nghiệm.

## 03/12/2026 — Thiết kế live telemetry, chờ duyệt

User dùng `$brainstorming`, chọn worker local truy vấn GKE trực tiếp và hỏi có xung đột PLAN không. Đã đối chiếu code schema/worker/storage với PLAN mục 4–6, 10–11 và F10/F12. Hướng live phù hợp mục 5 nhưng không thay thế snapshot/replay, bằng chứng bền, bộ 50 snapshot nghiên cứu hoặc nghiệm thu triển khai cloud.

Đã viết `docs/superpowers/specs/2026-12-03-live-telemetry-design.md`, trạng thái **đề xuất chờ duyệt**, commit riêng `749c523`. Không sửa PLAN/PDF hoặc code sản phẩm. Rút đề xuất tự xóa evidence sau 7 ngày vì mục 6.5 yêu cầu mở được bằng chứng sau khi nguồn telemetry đã xóa. Trần thu demo 10 MB, giữ/bỏ trace nguyên vẹn và chạy lại B1 khác replay LLM là lựa chọn kỹ thuật đề xuất, chưa coi user đã đồng ý.

Reviewer độc lập đọc thiết kế/code/PLAN, nêu 3 điểm cần rõ: mỗi nguồn có cặp live/snapshot cùng interface; trace vượt cap/ngoài namespace; B1 chạy lại có cần cassette không. Đã làm rõ trong thiết kế: từng nguồn có cặp adapter, trace không hợp lệ bị bỏ nguyên vẹn và ghi gap, mode=snapshot không cần cassette còn replay LLM vẫn cần record. Kiểm tra cấu trúc tài liệu đạt; không chạy lại suite ứng dụng vì chưa đổi code, không gọi GKE/LLM hoặc đo workload thật. PLAN ước tính 50–200 MB/snapshot nén (50 ca khoảng 2,5–10 GB); chưa dùng ước tính này làm số đo thực tế.

Bước tiếp theo: user duyệt thiết kế cụ thể, rồi `$writing-plans` viết kế hoạch triển khai/TDD. Chưa dùng `$executing-plans` hoặc bắt đầu cài dependency/triển khai cloud. Các thay đổi chưa commit khác được giữ nguyên.

## 03/12/2026 — Đã chốt thiết kế, lập implementation plan live telemetry

User nói “oke chốt dự án” và gọi `$writing-plans` sau khi làm rõ W/B, B1, live/snapshot. Đã đánh dấu bản thiết kế live telemetry được chốt để lập kế hoạch; không coi đây là nghiệm thu toàn bộ P0. Giữ PLAN/PDF gốc và thay đổi code đang có.

Đã viết `docs/superpowers/plans/2026-12-03-live-telemetry.md`: 11 task với file/interface, ví dụ assertion, bước RED→GREEN, command/Expected, commit và gate tích hợp. Phạm vi gồm contract capture + bốn snapshot adapters, HTTP/config có giới hạn, bốn live adapters, freeze/quality B1, PostgreSQL capture dùng chung, API/worker, UI và smoke/runbook. Chỉ đọc source/tài liệu chính thức để lập kế hoạch, không gọi GKE hoặc LLM, không đọc/in key, không sửa code sản phẩm hoặc cài dependency.

Tự rà spec coverage/type/interface/Review Focus và tính khả thi: chọn OpenSearch Scroll có frozen query và không retry mù trang timeout; absolute HTTP deadline bao stream; Events retention không rõ phải partial thay vì 0; nhánh legacy/cassette giữ nguyên; worktree phải mang baseline source untracked an toàn, không tạo checkout chỉ có HEAD rồi mất backend/frontend. Plan ưu tiên B1 không LLM; live nguồn và LLM thật có opt-in riêng. Có giới hạn 10 MB/capture demo, giữ trace nguyên vẹn, source coverage và evidence bền; không TTL 7 ngày, không bỏ bộ 50 snapshot nghiên cứu.

Đã kiểm tra cấu trúc task/checkbox, Python assertion examples và liên kết spec. Không chạy lại suite/build/smoke của app vì chưa đổi code; số tests/runtime trong các mốc trước vẫn chỉ là bằng chứng của các mốc đó. Kế hoạch chưa được triển khai; hướng đề xuất Native/inline với một reviewer cuối để giảm context lặp, chờ user xem kế hoạch/chọn cách thực hiện trước khi dùng implementation skill. Không commit các thay đổi code cũ hoặc sửa main bằng implementation mới ở lượt này.

## 07/12/2026 — Sửa lỗi sau review toàn dự án

Theo yêu cầu “với các lỗi bạn tìm ra hãy fix lại theo phương án tốt nhất”. Bối cảnh: sản phẩm chưa lên cloud. Các quyết định mặc định cần giảng viên xác nhận được ghi ở PLAN phần C (D-01 đến D-06).

**Đã sửa:**
- **B1 (D-01, D-05):** Top-5 không còn rỗng khi một service thiếu thành phần. Xếp tạm theo `partial_score`, có `ranking_basis`, `missing_components` và `unranked`. Loại thêm `load-generator` và `flagd-ui`. UI hiện điểm tạm.
- **LLM:** body 2xx không có message hợp lệ được ghi `<provider>_malformed_response` và trả báo cáo partial; trước đây lỗi `IndexError` làm cả phiên `failed` và không lưu llm_call. Content không phải chuỗi cũng thành partial.
- **Cấu hình LLM (D-02):** thêm `CLOUDRCA_LLM_PROFILE` (`demo_mixed` hoặc `single_groq`). `/api/health` trả `llm_profile`.
- **Worker (D-06):** mã lỗi nội bộ, ví dụ `replay_snapshot_mismatch`, được lưu vào `error_code` và event thay vì `analysis_failed` chung. Trạng thái partial theo D-06.
- **Agent:**
  - Coordinator đánh `hypothesis_id` H1–H3.
  - Trace agent tìm trace lỗi của giả thuyết đầu tiên còn trong phạm vi; trước đây lấy trace đầu theo thứ tự trace_id. `find_traces` xếp trace lỗi lên trước.
  - Synthesizer không vượt trần 20 tool.
  - Validator: cảnh báo “ít hơn 2 loại nguồn” không còn kích hoạt lượt repair; root cause chỉ có bằng chứng ở B bị loại.
- **Bảo mật:**
  - Rate-limit đăng nhập theo (địa chỉ, email): qua proxy Next.js, 5 lần sai của một tài khoản không còn khóa mọi người. Bảng đếm có giới hạn kích thước.
  - Email không tồn tại chỉ tốn một PBKDF2 nhờ hash giả tính sẵn; trước đây tốn hai lần, đo được 0,08 giây so với 0,17 giây.
  - Từ chối `Content-Length` lớn hơn 10 MB trước khi đọc body.
- **DB:** migration chỉ chạy file có version chưa áp dụng, dưới advisory lock. Hai request tạo investigation đồng thời trả 409 thay vì 503.
- **Chuẩn bị cloud (chưa triển khai):**
  - `DATABASE_URL` nhận thêm host được khai báo rõ trong `CLOUDRCA_DATABASE_HOSTS`, mặc định vẫn chỉ loopback.
  - Next.js đọc `API_ORIGIN`.
  - `scripts/demo.py` chạy được ngoài Windows (`CLOUDRCA_PG_BIN`, không gắn cứng `pg_ctl.exe`).

**File thay đổi:**
- backend: agents.py, app.py, auth.py, config.py, database.py, llm.py, worker.py
- shared: b1.py, trace_stats.py
- scripts: demo.py
- frontend: app/page.tsx, next.config.mjs
- tests: test_b1.py (cập nhật 3 test theo D-01, thêm 1 regression), tests/test_review_fixes.py (mới, 10 test)
- docs: PLAN.md (phần C), README.md, acceptance.md, PROGRESS.md

**Kiểm tra** (Linux, Python 3.13, PostgreSQL 16, bản sao tạm của dự án):
- `python -B -m unittest discover -s tests`: 121 test đạt, 1 bỏ qua.
- Thêm `CLOUDRCA_TEST_DATABASE_URL` trỏ PostgreSQL thật: 121 đạt, 0 bỏ qua.
- `python -B -m scripts.smoke_demo --pg-bin /usr/lib/postgresql/16/bin`: `demo_smoke=verified` (F08, F09, session). Bản gốc không chạy được trên Linux vì gắn cứng `pg_ctl.exe`.
- `_api_roundtrip` của `smoke_postgres` trên PostgreSQL thật: đạt.
- Script riêng: migration chạy 2 lần giữ version [1,2,3]; 6 request enqueue đồng thời cho 1 ok, 5 lỗi 409; `finish` ghi `replay_snapshot_mismatch`.
- `npm ci && npm run build`: đạt.

**Giới hạn:**
- Chưa chạy trên Windows/PostgreSQL 17 của máy người dùng.
- Chưa chạy Playwright, LLM thật hay GKE.
- Prompt của Coordinator/Trace/Logs đã đổi (hypothesis_id, chọn trace theo giả thuyết), nên **cassette record trước ngày 07/12 sẽ báo `replay_request_mismatch`**. Cần record lại phiên demo.
- Vòng điều phối nhiều lượt và điều kiện dừng (PDF 7.1 bước 5) vẫn chưa có. Lấy mẫu 500 trace, thống kê cạnh W/B và nút “callee không phản hồi” cũng chưa có.

**Bước tiếp theo:** G0 và adapter live theo kế hoạch `docs/superpowers/plans/2026-12-03-live-telemetry.md`, sau đó `eval/run.py` cho B0/B1.

## Cách cập nhật ở các phiên sau

Mỗi lần ghi: ngày, mốc, file thay đổi, kiểm tra đã chạy và kết quả thực tế, giới hạn/chưa kiểm tra, việc còn thiếu và bước tiếp theo. Chỉ đổi trạng thái sang hoàn thành khi đáp ứng tiêu chí và có bằng chứng. Không ghi đè kết quả thất bại cũ bằng một tuyên bố thành công không có kiểm chứng.

## 08/12/2026: Công cụ thực nghiệm A, chế độ live GKE, trang kết quả

Kế hoạch: [plans/2026-12-08-experiment-live-results.md](superpowers/plans/2026-12-08-experiment-live-results.md). Thiết kế: [specs/2026-12-07-experiment-a-design.md](superpowers/specs/2026-12-07-experiment-a-design.md). Cách chạy: [experiment-runbook.md](experiment-runbook.md).

**Đã làm xong:**

- **Thu dữ liệu:** module `shared/capture.py` thu dữ liệu chỉ đọc từ Jaeger, OpenSearch, Prometheus và Kubernetes events.
  - Nguồn nào lỗi thì nguồn đó thành gap; lần thu không bị hủy.
  - Log được chia cap theo lát thời gian trong W và B.
  - Trace được giữ hoặc bỏ nguyên vẹn, không cắt span.
  - Tên cờ và khóa `feature_flag.*` bị che trước khi lưu.
- **Script thực nghiệm:** `scripts/experiment/` gồm discover, inject và export (có manifest `valid` cùng tỉ lệ lấy mẫu). Danh mục 6 ca nằm trong `eval/cases.py` (2 dev, 4 test).
- **Đánh giá:** `eval/run.py` chạy B0, B1, B2 và Full. Chỉ số gồm AC@1, AC@3, Avg@5, citation hợp lệ (đo trên bản nháp chưa lọc), token, thời gian và tỉ lệ partial. Có thêm ô điểm cơ chế chấm tay cho Full.
- **B2:** module `eval/b2.py` gọi LLM 1 lượt trên bản tóm tắt cố định, không có điểm B1. Vai trò `b2` dùng cùng route với Synthesizer.
- **Thu gọn payload gửi LLM:** `get_trace` chỉ trả span lỗi cùng đường đi của chúng, tối đa 50 span. Bỏ `process_tags`. Overview giới hạn Top-10. Lượt repair chỉ nhận các ID đã trích hoặc đã kiểm.
- **App:**
  - **Live GKE:** nguồn mới `source="gke_live"`. Worker thu dữ liệu rồi đóng băng thành input; replay dùng lại input đã đóng băng.
  - **Health:** `/api/health?probe_sources=true` báo trạng thái từng nguồn.
  - **Trang kết quả:** `/results`, đọc qua `GET /api/experiments/results`.
  - **Sơ đồ:** sơ đồ gọi service bằng SVG.
- **Kiểm tra:**
  - Python: 183 test (2 skip vì cần DB test riêng).
  - Khi bật `CLOUDRCA_TEST_DATABASE_URL`: test PostgreSQL thật đạt.
  - Frontend: unit 5/5 đạt, `next build` đạt.
  - Đã chụp màn hình giao diện trên stack thật (PostgreSQL, API, worker, Next.js).
  - Có một lượt review độc lập: 1 lỗi Critical và 6 lỗi Important đều đã sửa kèm test.

**Chưa làm (cần cụm và quyền của bạn):** discover, 6 lần bơm lỗi và export, chạy dev, khóa cấu hình, chạy test, chấm điểm cơ chế. Chưa có số liệu thực nghiệm thật. Bảng trên trang `/results` chỉ xuất hiện sau khi chạy `eval.run`.

## 08/12/2026: Chạy thử trên GKE và các lỗi tìm ra

**Chuẩn bị (mục 0 runbook):**
- Service thật là `jaeger`, `opensearch`, `prometheus` (runbook ghi `jaeger-query`). Jaeger dùng `/jaeger/ui`. flagd: ConfigMap `flagd-config`, key `demo.flagd.json`.
- `kubectl` trả UTF-8 nhưng Python trên Windows giải mã bằng cp1258, làm discover chết. Đã thêm `encoding="utf-8"` cho discover, inject, export và worker.
- `experiment-config.json`: CPU đổi `rate(...[1m])` thành `[3m]`, vì cadvisor scrape khoảng 60 giây nên `[1m]` trả về rỗng. `eval/cases.py`: `cartFailure` trên cụm chỉ có variant phần trăm, nên đổi thành `100%`.
- Capture khô, không bơm lỗi: 889 trace, 4924 log, 6720 metric, 0 event, 9,87 MB, gap `logs_truncated`.

**Lần chạy 03:20–04:05 (giờ VN) KHÔNG có lỗi thật, đã loại bỏ:**
- paymentFailure bật 03:20:13, tắt 03:31:26. adHighCpu bật 03:54:04, tắt 04:04:59. Cả hai export đều ra `valid=true`.
- Tuy vậy, trong W không có lỗi nào: payment `Charge` trả về OK cả 6/6, và CPU của ad trong W chỉ bằng 1,37 lần B.
- Nguyên nhân: chart OTel Demo chép ConfigMap vào một emptyDir (`config-rw`) bằng init container. flagd đọc `/etc/flagd/demo.flagd.json` trong emptyDir đó, nên sửa ConfigMap không tới được flagd.
- Snapshot, nhãn và kết quả của lần này đã đổi tên thành `*_invalid_20261208*`, không dùng.

**Đã sửa:**
- `inject` ghi thẳng file cờ trong pod flagd (`kubectl exec -c flagd-ui`, file `/app/data/demo.flagd.json`), đọc lại để xác nhận, rồi mới cập nhật ConfigMap cho khớp. Trước khi ghi, sao lưu file sang `datasets/labels/flagd-backup-*.json`. `t_on`/`t_off` là lúc file trong pod được xác nhận.
- `export.validate_capture` thêm kiểm tra `no_fault_signal_in_W`:
  - Ca lỗi: root service phải có ít nhất 3 span lỗi trong W và nhiều hơn B.
  - `adHighCpu`: CPU trung bình của container trong W phải gấp ít nhất 1,5 lần B.
  - Hai snapshot cũ đều bị kiểm tra mới này loại.
- B1: span con lệch ra ngoài span cha tối đa 15 ms được coi là lệch đồng hồ và kẹp lại. Lệch hơn 15 ms thì chỉ bỏ self-time của span đó, không loại cả service.
  - Trên dữ liệu thật có 298 span con lệch (trung vị 0,2 ms, lớn nhất khoảng 10 ms) khiến payment, checkout và frontend bị đưa vào `unranked`.
  - Trọng số, λ và ngưỡng giữ nguyên. Chưa kiểm chứng trên lỗi thật.
- Test: 189 đạt, 2 bỏ qua.

**Bước tiếp theo:** chạy lại 2 ca dev bằng inject mới. Ca sau cách lúc tắt ca trước ít nhất 22 phút. Sau đó chạy `eval.run --split dev`.

## 08/12/2026: 2 ca dev có lỗi thật; Full chưa chạy được trên Groq miễn phí

**Thu dữ liệu (inject ghi file cờ trong pod, đã xác nhận lỗi có thật):**
- paymentFailure: bật 04:46:37, tắt 04:57:48 (giờ VN).
  - Sau 3 phút thấy 6 span lỗi ở payment. Toàn bộ W có 18 span lỗi ở payment, B có 0.
  - `valid=true`. Có 860 trace, 4883 log, 6720 điểm metric. Gap `logs_truncated`.
- adHighCpu: bật 11:35:27, tắt 11:46:35. Lần hẹn 05:20 không chạy vì tác vụ nền bị dừng, nhiều khả năng do máy ngủ; cờ vẫn off suốt lúc đó.
  - CPU của ad tăng từ 0,002 lên 1,73 core.
  - `valid=true`, có cảnh báo `baseline_contains_errors` (ad có 1 span lỗi trong B). Có 880 trace, 4828 log, 6720 điểm metric.
- Sau mỗi ca đều đọc lại file cờ trong pod và ConfigMap: cả 6 cờ off.

**Đánh giá dev** (`single_groq`, openai/gpt-oss-120b, CLOUDRCA_ENV_FILE=.env):

| Cấu hình | paymentFailure | adHighCpu |
|---|---|---|
| B0 | hạng 3 (top-3: checkout, frontend, payment) | hạng 3 (top-3: email, shipping, ad) |
| B1 | hạng 1 (top-3: payment, shipping, product-catalog) | hạng 1 (top-3: ad, email, shipping) |
| B2 | hạng 3 (top-3: kafka, checkout, payment), root = kafka, độ tin cậy thấp, 6968 token | hạng 2 (top-3: kafka, ad, otel-collector), 5587 token |

- B2 không ổn định giữa các lần chạy. Ở lượt trước, paymentFailure ra hạng 1 và adHighCpu ra hạng 5, dù temperature = 0.
- Full KHÔNG có kết quả thật. Hàng Full trong `datasets/results` là thứ hạng B1 lấy làm dự phòng (`full_fallback=true`), không được dùng.

**Vì sao Full không chạy được:**
- paymentFailure: coordinator thành công (7386 token prompt, 426 token trả lời, 17,5 KB). Trace agent gọi 3 tool xong, nhưng request của nó vượt phần còn lại của trần 60 KB, nên dừng với `llm_or_input_budget_exhausted`.
- adHighCpu: request của coordinator khoảng 17,9 KB, tức khoảng 7,5k token prompt cộng 800 token trả lời, vượt giới hạn 8.000 token/phút của Groq miễn phí. Groq trả 413 cho riêng request này. Chờ khi gặp 429 không giải quyết được trường hợp này.
- Đã sửa trước đó: danh sách gap gửi cho coordinator nặng 546 KB, nay đã thu gọn thành bảng đếm. Groq 429 nay tự chờ. Trần thời gian của eval là 900 giây.

**Cần quyết định trước khi chạy Full (chưa freeze):** hoặc thu gọn dữ liệu gửi cho từng agent (overview hiện là 10 service × 5 thành phần, kèm evidence ID; quan sát của trace), hoặc nâng trần 60 KB, hoặc dùng Groq gói trả phí. Cả ba đều là thay đổi cấu hình, phải chốt trên dev trước khi freeze.


### 08/12 — Cách 1: thu nhỏ dữ liệu gửi agent (commit ffd7d13)

- `backend/agents.py`: overview top-5 service, ≤2 evidence ID/thành phần, ranking top-5; trace agent nhận 5 trace × 2 ID, ≤15 span (lỗi trước, chỉ tag error/status), cạnh gọi của service giả thuyết; logs agent: log/metric giới hạn theo service giả thuyết đứng đầu, ≤12 log giống lỗi (cắt 200 ký tự), metric tóm tắt mean/max B vs W, template/event có giới hạn. Không đổi prompt/trọng số/ngưỡng. Test kích thước `RequestSizeTests` (RED→GREEN); suite 197 OK (2 skip).
- Đo bằng mô hình giả: paymentFailure 263 KB → 19,2 KB/phiên (coordinator 6,4 / trace 6,4 / logs 3,1 / synthesizer 3,2 KB); adHighCpu 16,1 KB.
- Chạy lại dev B2,Full (single_groq, 900 s), không còn 413/429:
  - paymentFailure B2: hạng 1 (payment, checkout, frontend), 6947 token, 9 s. Full: 5 lần gọi, 12635 token, 93 s; root_cause bị loại (synthesizer để null, bản repair trích dẫn rỗng) → fallback xếp hạng B1 (hạng 1 nhưng không tính là kết quả agent).
  - adHighCpu B2: hạng 5 (kafka). Full: root=ad, confidence low, hạng 1, 11825 token, 99 s, citation 1.0.
- Giới hạn: mỗi ca chạy 1 lần; Full paymentFailure vẫn dựa vào fallback; chưa freeze, chưa chạy test.

### 08/12 — demo_mixed: key OpenRouter thứ 2 và Nemotron 3 Ultra

- `backend/config.py`: thêm `OPENROUTER_API_KEY_2` (SecretStr, health chỉ báo present), `OPENROUTER_MODEL`, `OPENROUTER_MODEL_2` (chỉ ID model, có kiểm tra định dạng).
- `backend/llm.py` (chỉ profile demo_mixed; single_groq giữ nguyên): coordinator → Gemini; trace → Groq gpt-oss-120b; logs_context → OpenRouter key 1 `nvidia/nemotron-3.5-super-vl:free` (JSON mode); synthesizer/repair/b2 → OpenRouter key 2 `nvidia/nemotron-3-ultra-550b-a55b:free` (không hỗ trợ response_format: bỏ JSON mode, bật reasoning effort low, max_tokens +4000, timeout 90 s, tự tách JSON từ nội dung; không tách được → lỗi `openrouter_2_json_unparseable`). Trần 2 lượt/phiên tính riêng cho từng key. Provider/model thực tế ghi vào cassette.
- Không thêm tự chuyển provider khi lỗi: giữ D-03 (dừng và trả partial) cho tới khi thống nhất lại.
- Test: 199 OK (2 skip). Gọi thử live 1 request ngắn: key 1 super-vl OK 1,6 s, JSON parse được; key 2 Ultra OK 3,0 s, JSON parse được (55 token suy luận).

### 08/12 — demo_mixed: fallback về Groq (D-03 sửa đổi)

- `backend/llm.py`: `ModelCalls.ask` bọc `_ask`; lỗi của Gemini/OpenRouter 1/OpenRouter 2 trong demo_mixed → gọi lại vai trò đó bằng Groq một lần. Không fallback: single_groq, lỗi Groq, lỗi an ninh, hết trần phiên, lỗi replay. Ghi `fallback_from` vào cassette, `Budget.fallbacks`.
- `backend/agents.py`: báo cáo thêm gap `llm_fallback:<role>:<provider>->groq` và `budget.llm_fallbacks`. `eval/run.py`: cột `llm_fallbacks`.
- `docs/PLAN.md`: ghi D-03 sửa đổi 08/12.
- Test: fallback cho từng provider (503 Gemini, 402 OpenRouter 1, JSON hỏng OpenRouter 2, hết trần key 2, thiếu cấu hình Gemini), single_groq không fallback, lỗi an ninh không fallback, gap/budget trong báo cáo. Suite 202 OK (2 skip).

### 08/12 — Full: vòng phản hồi + bằng chứng lỗi + chấm cơ chế (dev)

- Commit 5efead1 (vòng phản hồi 1 lần, `strongest_errors`, prompt coordinator xét cả lỗi lẫn độ trễ/tài nguyên), 6287c0a (điểm cơ chế theo config + rubric trong runbook), acd98d6 (sửa CSV khi có cột mới). Suite 210 OK (2 skip).
- Chạy dev B2,Full single_groq, 900 s (lượt 1 hỏng ở bước ghi CSV; báo cáo lượt 1 lưu ở scratchpad, dùng để so sánh dao động):
  - paymentFailure Full: vòng phản hồi CÓ chạy; root=payment, mechanism "invalid authentication token leads to request failure", confidence medium; trích span lỗi PaymentService/Charge ("Invalid token") + log warn payment cùng nội dung. 8 lượt LLM, 22.601 token, 261 s, tool 20/20, input 59.220/60.000 byte (sát trần). Lượt 1: root=payment, cơ chế đúng, không dùng vòng phản hồi.
  - adHighCpu Full: vòng phản hồi KHÔNG chạy (có finding "supports"); root=null; summary nêu CPU ad tăng + log "High CPU-Load…" kèm metric CPU W. 4 lượt, 9.349 token, 95 s. Lượt 1 cũng root=null.
  - B2: paymentFailure root=payment (template log invalid token, span lỗi PlaceOrder) hạng 1; adHighCpu root=kafka, hạng 2.
- Chấm cơ chế (Claude chấm theo rubric runbook §3, 08/12, chờ thao xác nhận): paymentFailure B2=2, Full=2; adHighCpu B2=0 (sai service: kafka), Full=1 (root null, cơ chế CPU đúng ở summary kèm metric W).
- Bảng dev: B2 AC@1 0.50 / AC@3 1.00 / Avg@5 0.90 / citation 1.00 / mechanism 1.0; Full 1.00 / 1.00 / 1.00 / 1.00 / 1.5 (Full adHighCpu hạng 1 đến từ fallback B1 vì root null).
- Lưu ý hiệu lực: log ứng dụng demo "High CPU-Load problempattern enabled" tự lộ sự cố trong telemetry; ca paymentFailure dùng gần hết trần tool và input.

### 08/12 — Thiết kế lại giao diện web (frontend)

- `frontend/app/page.tsx`, `globals.css`, `ServiceGraph.tsx`, `results/page.tsx`; thêm `icons.tsx` (icon SVG thay ký tự/emoji). Không đổi API, logic gọi, state hay luồng dữ liệu.
- Bố cục app shell: sidebar tối có lọc sự cố, nút "Sự cố mới"; topbar có tình trạng nguồn telemetry; các bước đánh số (1 Tạo sự cố → 2 Cấu hình phiên); dải KPI của phiên (trạng thái, chế độ, nguồn, service điểm B1 cao nhất, ngân sách); báo cáo RCA đặt trước bảng B1, tiến trình cố định ở cột phải.
- Bảng B1: thanh điểm tương đối, tô hàng điểm cao nhất, chú giải 5 thành phần, ô "thiếu" in nghiêng xám. Trang kết quả: thẻ AC@1 tập test, thanh % cho AC@1/AC@3, số căn phải.
- Chữ IBM Plex Sans/Mono (hỗ trợ tiếng Việt), cỡ chữ tối thiểu 12px (trước đây nhiều chỗ 9–11px), focus rõ, tôn trọng prefers-reduced-motion.
- Kiểm tra (cloud, không dùng backend thật): `tsc --noEmit` OK; `npm run test:unit` 5/5; `npm run build` OK; chụp màn hình với API giả lập (desktop 1440, mobile 390, drawer bằng chứng, trang kết quả, đăng nhập), giá trị L_self payment = 1500 đúng vị trí cột như e2e. Chưa chạy `npm run test:e2e` với backend thật trên máy.
- Cập nhật cùng ngày theo yêu cầu của thao: đổi sang bảng màu Sage Grey #abb09f / Dusty Lavender #d7c4d7 / Vanilla Beige #fbeedd; font Yeseva One (tiêu đề) + Lora (nội dung) + IBM Plex Mono (ID), tự host qua `next/font/google` trong `layout.tsx` (tải lúc build, không gọi Google Fonts khi chạy). Build, tsc, unit 5/5 OK; chụp lại với API giả lập.
- Cập nhật lần 2 theo yêu cầu của thao: đổi bảng màu sang Cream #FFFDF6 / Lilac #E2D4E0 / Slate #949AB1 / Dusk #7C7E9D / Indigo #4C5372 (sidebar indigo, trang đăng nhập có khối màu bo cong); giữ font. Build, tsc, unit 5/5 OK; chụp lại với API giả lập.
- Thay logo 3 hình tròn bằng logo SVG `Logo` trong `icons.tsx`: khối bo cong chứa sơ đồ gọi nhỏ, nút gốc được khoanh (ý "tìm ra nguyên nhân gốc").

## 08/12 – Tắt cụm GKE để tiết kiệm

Theo yêu cầu của thao (19:27 giờ VN), node pool `default-pool` của cụm `depgraph-pilot` đã được resize về 0 node. Cụm và node pool vẫn giữ nguyên, không đổi cấu hình khác. Trước khi resize đã kiểm tra: mọi flag lỗi trong `flagd-config` đều off. Hai snapshot dev đã nằm trên máy, nên lượt dev chiều 09/12 không cần cụm. Dữ liệu Jaeger (memory), OpenSearch và Prometheus (emptyDir) sẽ mất khi node về 0. Khi cần thu ca mới, chạy lệnh dưới để bật lại 2 node, rồi chờ pod Ready và mở lại port-forward:

`gcloud container clusters resize depgraph-pilot --node-pool default-pool --num-nodes 2 --zone us-central1-a`
