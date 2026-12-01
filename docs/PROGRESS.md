# Tiến độ CloudRCA-Agent

Cập nhật: 01/12/2026, múi giờ Asia/Ho_Chi_Minh. Đã xong phiên tài liệu và **P0-S1: schema/reader JSON trace Jaeger cục bộ**. Đã kiểm tra khả năng truy cập cloud từ môi trường CLI hiện tại: có kubectl, chưa tìm thấy gcloud/plugin GKE, không có context; chưa kiểm chứng được tài khoản/quyền đọc cụm. **Chưa triển khai P0-S2; G0 chưa được nghiệm thu; telemetry thật chưa được kiểm chứng.**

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

Lịch dưới đây giữ theo mục 13 của PDF, không phải cam kết đã thực hiện. Ngày nộp/bảo vệ chưa được xác nhận. Đã hoàn thành lát cắt cục bộ P0-S1 của phần dữ liệu/adapter; các mốc G0-G5 và phần còn lại chưa đạt. Các đề xuất rà soát vẫn cần được thống nhất trước khi thiết kế phần phụ thuộc vào chúng.

| Mốc | Thời gian gốc | Đầu ra và tiêu chí hoàn thành | Trạng thái / còn thiếu |
| --- | --- | --- | --- |
| D0 - Chuẩn bị tài liệu | 01/12/2026 | Đủ ba tài liệu; đọc đủ PDF; rà soát riêng; kiểm tra môi trường; PDF nguyên vẹn | Đã hoàn thành phạm vi tài liệu; không thay cho G0 |
| P0-S1 - Reader Jaeger cục bộ | 01/12/2026 (mốc nhỏ bổ sung theo chỉ đạo người dùng) | Schema trace/span/process; đọc JSON; từ chối đầu vào sai; giữ trường gốc; CLI chạy được; test tự động đạt | Đã hoàn thành phần parser với fixture tổng hợp; không thay cho nghiệm thu tích hợp/live |
| G0 - Hạ tầng, tuần 0 | 30/11-06/12/2026 | Xác nhận credit/quota, chart/model; truy vấn trace/log/metric; 10 cờ có biểu hiện; bảng requests thực sau admission; Docker dùng được | Chưa đạt; đã có thông tin Console do người dùng cung cấp về cụm Standard/workload, chưa kiểm chứng telemetry/quota/LLM; giữ 0 node |
| Tuần 1 - Dữ liệu/adapter P0 | 07-13/12/2026 | Adapter Jaeger/OpenSearch/Prometheus/K8s; inject/export; 10 snapshot lần đầu + nhãn; test adapter trên snapshot | Đang làm: xong P0-S1 đọc/validate JSON Jaeger tổng hợp. Thiếu file thật, adapter các nguồn còn lại, inject/export và bộ dữ liệu; chưa chốt RVS-01/02/04 |
| G1 - Tương quan P0, tuần 2 | 14-20/12/2026 | Ghép log L1-L3, đồ thị, điểm, B0/B1, tính AC@1/AC@3; theo PDF B1 phải tốt hơn B0 trên 10 snapshot đầu | Chưa làm; đề xuất RVS-01 chuyển cổng hiệu chỉnh sang dev để tránh rò rỉ test |
| Tuần 3 - Backend/LLM P0 | 21-27/12/2026 | API, PostgreSQL, hàng đợi/worker; Groq/OpenRouter, record/replay, token; B2 chạy snapshot và lưu LlmCall | Chưa làm; chưa có key/model đã kiểm chứng; chưa gọi API |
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

- **F01-F13 (P0):** tất cả chưa chạy/chưa đạt. Bao gồm luồng tạo sự cố, citation, thiếu dữ liệu, degraded, retry/fallback, quota, ngân sách, hủy, worker restart, replay, RBAC, lưu bền và triển khai lại. Chưa tạo `docs/acceptance.md` vì chưa có thực thi để ghi kết quả.
- **F14-F17 (P1), F18 (P2):** chưa chạy; chỉ nghiệm thu nếu thực hiện phạm vi tương ứng.
- **Đánh giá nghiên cứu:** chưa có snapshot, ground truth, cassette hoặc số đo AC@1/AC@3/Avg@5, điểm cơ chế, citation, phát biểu không căn cứ, chi phí, thời gian, partial/failed. Không có kết quả thực nghiệm để tuyên bố phương pháp tốt hơn baseline.
- **Hoàn thành P0:** cần cả F01-F13 và bộ thực nghiệm bắt buộc, kèm artifact/lệnh/kết quả; không dùng demo mock để đóng mốc.

## Bước tiếp theo

1. Theo chỉ đạo mới nhất, chưa triển khai P0-S2. Người dùng cần làm cho gcloud/plugin xác thực khả dụng trong terminal Codex, đăng nhập nếu cần, rồi kiểm tra lại quyền đọc bằng lệnh describe chỉ đọc ở nhật ký bên dưới. Không tự bật cluster hoặc đổi project/context.
2. Repo chưa có JSON Jaeger thật đã lưu sẵn. Lần người dùng chủ động bật cụm tiếp theo, lấy một trace thật theo quy trình bên dưới để đối chiếu reader. Fixture tổng hợp không được đổi tên/coi thành dữ liệu thật.
3. Trước thu dữ liệu nghiên cứu/hiệu chỉnh: thống nhất RVS-01/02/04; trước schema Evidence/Report/evaluator: thống nhất phần liên quan RVS-03/05; trước so sánh cấu hình: RVS-06/07. Mốc P0-S1 không quyết định các nội dung đó và không coi đề xuất đã được duyệt.
4. Người dùng xác nhận ngày nộp/bảo vệ và cung cấp đường dẫn pilot cũ nếu có để tái sử dụng code. Không cần API key cho mốc hiện tại. Docker không phải điều kiện kiểm tra reader.
5. Với hạ tầng, tiếp tục ưu tiên cụm Standard/workload sẵn có, đối chiếu khác biệt Autopilot, namespace và cấu hình thực. Không tự bật cụm, tăng node, tạo cụm mới hoặc triển khai lại.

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

## Cách cập nhật ở các phiên sau

Mỗi lần ghi: ngày, mốc, file thay đổi, kiểm tra đã chạy và kết quả thực tế, giới hạn/chưa kiểm tra, việc còn thiếu và bước tiếp theo. Chỉ đổi trạng thái sang hoàn thành khi đáp ứng tiêu chí và có bằng chứng. Không ghi đè kết quả thất bại cũ bằng một tuyên bố thành công không có kiểm chứng.
