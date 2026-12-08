# Kế hoạch CloudRCA-Agent

Ngày chuyển đổi và rà soát: 01/12/2026.

## Nguồn và mức độ trung thành

- PDF gốc: [CloudRCA-Agent - Kế hoạch đề tài và triển khai (bản sửa đổi).pdf](<../CloudRCA-Agent - Kế hoạch đề tài và triển khai (bản sửa đổi).pdf>). Đường dẫn tuyệt đối: `E:\CloudRCA-Agent\CloudRCA-Agent\CloudRCA-Agent - Kế hoạch đề tài và triển khai (bản sửa đổi).pdf`.
- Bản gốc ghi ngày 27/11/2026, tác giả @Thao; 28 trang. SHA-256: `80dc041952144f1ebb5609d0c3f21af32118e75839c929e62811bd54bc2990f1`. PDF được giữ nguyên.
- **Đây là bản chuyển đổi còn lỗi định dạng**, không phải bản kế hoạch đã sửa yêu cầu. Phần A lưu đầy đủ văn bản theo 28 trang; bảng được giữ ở dạng văn bản căn cột, có thể lệch cột và xuống dòng khi xem trên màn hình hẹp. Dấu tiếng Việt được chuẩn hóa Unicode NFC; khoảng trắng tách giữa một từ chỉ được nối khi đối chiếu thấy đúng từ đó trong bản trích pdfplumber. Khoảng trắng căn cột và xuống dòng vẫn có thể khác bản gốc. Công thức LaTeX được giữ như bản gốc.
- Đã trích xuất bằng pypdf, đối chiếu pdfplumber và ảnh render bằng pypdfium2 của toàn bộ 28 trang; sơ đồ ảnh trang 6 được đọc riêng và chép nội dung bằng chữ. Bỏ header/footer lặp và giảm dòng trắng; không bỏ nội dung yêu cầu.
- Ba lỗi ánh xạ ký tự NUL được khôi phục sau đối chiếu ảnh: “Tóm tắt” (trang 1), “nhắm tới” (trang 4), “Tắt” (trang 18). Không còn phần nội dung chưa đọc được sau đối chiếu; hình không được tái tạo nguyên bố cục. Khi cần kiểm tra bố cục/cột bảng, mở PDF gốc.
- Các URL gốc được khôi phục từ annotation ở cuối phần A. Chưa xác minh bên ngoài các công trình, giá cloud, quota, model, feature flag hay chính sách được nêu trong PDF; chúng được lưu như nội dung nguồn.
- **Phần B là đề xuất rà soát riêng, chưa được thống nhất và chưa thay thế yêu cầu phần A.** Tiến độ thực hiện nằm tại [PROGRESS.md](PROGRESS.md).

## Tra cứu nhanh

| Nội dung trong PDF | Trang |
| --- | --- |
| Thông tin, bối cảnh, mục tiêu, RQ1-RQ4, đóng góp | [1](#trang-01)-[3](#trang-03) |
| Công trình liên quan | [3](#trang-03)-[4](#trang-04) |
| Phạm vi P0/P1/P2 và ngoài phạm vi | [4](#trang-04)-[5](#trang-05) |
| Kiến trúc, sơ đồ, công nghệ | [5](#trang-05)-[7](#trang-07) |
| W/B, ghép log, đồ thị, điểm, evidence ID, đầu ra Top-5 | [7](#trang-07)-[9](#trang-09) |
| Agent, 9 công cụ, ngân sách, LLM, record/replay | [10](#trang-10)-[13](#trang-13) |
| Dữ liệu, JSON báo cáo, API, giao diện | [13](#trang-13)-[15](#trang-15) |
| GKE, chi phí, credit, RBAC, mạng, bật/tắt | [15](#trang-15)-[18](#trang-18) |
| 10 kịch bản, ground truth, thu dữ liệu và chống lộ đáp án | [18](#trang-18)-[20](#trang-20) |
| B0-B3, Full, A1-A3, AC@k và các chỉ số, thống kê | [20](#trang-20)-[22](#trang-22) |
| Nghiệm thu F01-F18 | [22](#trang-22)-[23](#trang-23) |
| Lịch tuần 0-10, cổng G0-G5 | [23](#trang-23)-[25](#trang-25) |
| Rủi ro R1-R12 | [25](#trang-25)-[26](#trang-26) |
| Bàn giao, luận văn, việc tuần 0, tham khảo | [26](#trang-26)-[28](#trang-28) |
| Đề xuất sửa trước triển khai | [Phần B](#ra-soat) |
| Quyết định mặc định đang áp dụng (D-01 đến D-06) | [Phần C](#quyet-dinh) |

## A. Toàn văn kế hoạch gốc theo trang

Các tiêu đề mô tả trang và đoạn chép sơ đồ là hỗ trợ tra cứu do phiên chuyển đổi thêm; nội dung trong khối văn bản là từ PDF.

<a id="trang-01"></a>

### Trang 01 - Thông tin chung; bảng thay đổi

```text
CloudRCA-Agent – Kế  hoạch đề  tài và triển
khai (bản sửa đổi)

  Nov 27, 2026     ·  @Thao

0. Thông tin chung

Tên đề  tài: CloudRCA-Agent: Hệ  thống đa tác nhân phân tích nguyên nhân gốc sự cố  ứng
dụng Cloud dựa trên tương quan Logs và Traces.

Tên tiếng Anh: CloudRCA-Agent: A Multi-Agent System for Log-Trace Correlation and
Root Cause Analysis of Cloud Applications.

Loại đồ  án: sản phẩm phần mềm kèm thực nghiệm đánh giá. Thời lượng dự kiến: 10 tuần
cộng 1 tuần dự phòng, bắt đầu từ 30/11/2026.

Tóm tắt. Hệ  thống nhận sự cố  thủ công hoặc từ cảnh báo, rồi thu traces, logs, metrics và
Kubernetes Events của ứng dụng OpenTelemetry Demo chạy trên GKE Autopilot. Một bộ
tương quan tất định ghép logs vào spans và xếp hạng các service nghi vấn. Sau đó nhóm
agent LangGraph dùng công cụ chỉ đọc để kiểm chứng giả thuyết và viết báo cáo RCA.
Mọi phát biểu trong báo cáo đều kèm ID bằng chứng, và ID được kiểm tra bằng code. Hệ
thống được đánh giá trên 10 kịch bản bơm lỗi, mỗi kịch bản lặp 5 lần, so với 4 phương pháp
nền.

Những gì thay đổi so với bản 27/11/2026

  Nội dung              Bản cũ                                        Bản sửa đổi

  Đóng góp                Chưa nêu rõ                                   Thuật toán tương quan logs–
                                                                        traces, kiến trúc agent kiểm chứng
                                                                        giả thuyết, bộ  dữ liệu replay, kết
                                                                        quả so sánh

  Tương quan              Một câu "ghép theo Trace ID"                Mục 6: ghép 3 mức tin cậy, đồ  thị
  logs–traces                                                           gọi động, công thức chấm điểm
                                                                        nghi vấn

  Đánh giá                Làm sau                                       Bắt buộc, nằm trong lịch (mục 11)

  Kịch bản lỗi          3 kịch bản, 2 về  Payment                    10 kịch bản, chia tập dev/test, có ca
                                                                        khó và ca nhiễu

  Tiến độ              6 ngày + 2 ngày dự phòng                      10 tuần + 1 tuần dự phòng, có cổng
                                                                        kiểm tra
```

<a id="trang-02"></a>

### Trang 02 - Bảng thay đổi; bối cảnh; mục tiêu

```text
Nội dung               Bản cũ                                          Bản sửa đổi

  Quan trắc              Namespace riêng 5 thành phần                  Dùng Collector, Jaeger,
                                                                           Prometheus, OpenSearch đi kèm
                                                                           chart OTel Demo

  LLM                      Groq + OpenRouter, chưa tính                    Thêm chế  độ  ghi/phát lại, ngân
                           quota cho đánh giá                              sách lượt gọi cho thực nghiệm

  Phạm vi                  Mọi chức năng cùng ưu tiên                      Chia P0 (bắt buộc), P1 (mở rộng),
                                                                           ngoài phạm vi

  Chi phí                  Chưa có số                                     Dự toán theo giá Autopilot, kiểm
                                                                           tra loại credit

1. Bối cảnh và lý do chọn đề  tài

Ở hệ  thống microservices, một lỗi thường lan qua nhiều dịch vụ, và service báo lỗi nhiều
nhất thường không phải nguồn lỗi. Kỹ  sư vận hành phải tự chuyển qua lại giữa giao diện
trace, kho log, biểu đồ  metrics và trạng thái Kubernetes để ghép lại diễn biến. Việc này làm
kéo dài thời gian khắc phục (MTTR).

Có ba vấn đề  cụ thể:

     Dữ liệu rời rạc. Traces, logs, metrics và Events nằm ở các kho khác nhau. Không phải
     log nào cũng mang trace_id.
     Lỗi lan truyền. Service ở phía trên chuỗi gọi nhận lỗi từ service phía dưới, nên đếm lỗi
     đơn thuần dễ  chỉ sai nguồn.
     LLM suy luận tốt nhưng dễ  bịa. Nếu không bị ràng buộc bằng dữ liệu thật, LLM có thể
     đưa ra kết luận nghe hợp lý mà không có căn cứ.

Đề  tài chọn cách kết hợp: phương pháp tất định làm phần ghép và xếp hạng, vì nó chính
xác, lặp lại được và giải thích được. LLM agent làm phần kiểm chứng giả thuyết và diễn
giải, vì nó linh hoạt với dữ liệu không cấu trúc. Mọi kết luận buộc phải trỏ về  bằng chứng
gốc.

2. Mục tiêu, câu hỏi nghiên cứu và đóng góp

Mục tiêu tổng quát: xây dựng và đánh giá một hệ  thống RCA có bằng chứng cho
microservices trên Kubernetes. Hệ  thống kết hợp tương quan logs–traces tất định với
agent LLM.

Mục tiêu cụ thể:
```

<a id="trang-03"></a>

### Trang 03 - Mục tiêu, RQ1-RQ4, đóng góp; liên quan

```text
1. Thiết kế  bộ  tương quan ghép logs vào spans và xếp hạng service nghi vấn từ traces,
     logs, metrics và Kubernetes Events.
  2. Xây dựng quy trình đa tác nhân kiểm chứng giả thuyết bằng công cụ chỉ đọc, với ngân
     sách lượt gọi cố  định và kiểm tra citation bằng code.
  3. Tạo bộ  kịch bản bơm lỗi có nhãn đáp án và bộ  dữ liệu replay để đánh giá lặp lại được.
  4. Đánh giá định lượng so với các phương pháp nền và các biến thể cắt bớt thành phần.
  5. Triển khai sản phẩm web chạy được trên GKE Autopilot cho kỹ  sư vận hành.

Câu hỏi nghiên cứu

     RQ1. Bộ  tương quan tất định (không dùng LLM) xác định đúng service gốc ở Top-1 và
     Top-3 với tỉ lệ  bao nhiêu?
     RQ2. Thêm agent LLM kiểm chứng giả thuyết có cải thiện độ  chính xác và chất lượng
     giải thích cơ chế  lỗi không? So sánh với chỉ dùng bộ  tương quan, và với gọi LLM một
     lượt.
     RQ3. Với cùng công cụ và ngân sách, nhiều vai trò agent có tốt hơn một agent duy
     nhất không? Đo bằng độ  chính xác, số  token và thời gian.
     RQ4. Ràng buộc citation cùng bước kiểm tra bằng code làm giảm tỉ lệ  phát biểu không
     có căn cứ đến mức nào?

Đóng góp dự kiến

  1. Một thuật toán tương quan logs–traces. Thuật toán ghép theo 3 mức tin cậy và chấm
     điểm nghi vấn có phân biệt nguồn lỗi với service bị lan truyền lỗi.
  2. Một kiến trúc agent "giả thuyết → kiểm chứng → báo cáo". Kết quả của bộ  tương quan
     là giả thuyết đầu vào, và code kiểm tra citation.
  3. Một bộ  10 kịch bản trên OpenTelemetry Demo, mỗi kịch bản 5 lần chạy, kèm snapshot
     telemetry và nhãn đáp án.
  4. Kết quả thực nghiệm so sánh với 4 phương pháp nền và 3 biến thể cắt bớt thành phần.
  5. Sản phẩm web triển khai trên GKE Autopilot, có runbook bật/tắt và triển khai lại.

3. Tổng quan công trình liên quan

Các nghiên cứu RCA chia làm hai nhóm. Nhóm thứ nhất dùng phương pháp thống kê hoặc
đồ  thị trên metrics, traces và logs. Nhóm thứ hai, mới hơn, dùng LLM hoặc agent. Đề  tài
nằm giữa hai nhóm: phương pháp tất định sinh giả thuyết, agent kiểm chứng.
```

<a id="trang-04"></a>

### Trang 04 - Công trình liên quan; phạm vi P0

```text
Công trình                          Ý tưởng chính                               Khác biệt với đề  tài

  MicroRCA (2020)                     Đồ  thị thuộc tính từ metrics,           Chỉ dùng metrics, không có
                                      xếp hạng bằng random walk               logs và giải thích

  MicroRank, TraceRCA                 Phân tích phổ trên traces bình              Chỉ dùng traces; đề  tài dùng
                                      thường/bất thường                         ý tưởng "lỗi tự sinh" tương tự
                                                                                  làm một thành phần điểm

  Nezha (FSE 2023), Eadro             RCA đa nguồn dữ liệu (metrics,          Không sinh báo cáo ngôn ngữ
  (ICSE 2023)                         logs, traces)                               tự nhiên có bằng chứng

  RCACopilot (Microsoft,              Thu thập chẩn đoán theo                   Dựa vào kho sự cố  nội bộ  lớn;
  EuroSys 2024)                       handler, LLM phân loại nguyên               đề  tài không có dữ liệu lịch sử
                                      nhân

  RCAgent (CIKM 2024)                 Agent LLM tự trị dùng công cụ               Không có bộ  tương quan tất
                                      trên cloud                                  định làm giả thuyết đầu vào

  OpenRCA (ICLR 2025),                Benchmark RCA công khai cho                 Có thể dùng một phần để
  RCAEval (2025)                      LLM và phương pháp truyền                 đánh giá bổ sung (mục P2)
                                      thống

Khoảng trống đề  tài nhắm tới: ít công trình kết hợp đủ ba điều. Một là tương quan logs–
traces tất định làm công cụ cho agent. Hai là kiểm tra citation bằng code. Ba là một sản
phẩm chạy trực tiếp trên Kubernetes, được đánh giá bằng bơm lỗi có kiểm soát.

Cần làm: đọc bản gốc và kiểm tra lại năm, nơi công bố  của từng công trình trước khi trích
dẫn vào luận văn. Bảng này được lập theo hiểu biết sẵn có, chưa tra cứu lại.

4. Phạm vi

Mức P0 phải xong mới được bảo vệ . Mức P1 chỉ làm khi P0 đã qua cổng tuần 7. Mức P2 là
hướng phát triển, có thời gian mới làm.

  Mức                           Hạng mục

  P0 – Bắt buộc             Adapter đọc Jaeger, OpenSearch, Prometheus,
                                Kubernetes API

  P0                            Xuất snapshot telemetry và chạy lại (replay) để
                                đánh giá offline

  P0                            Bộ  tương quan logs–traces và xếp hạng nghi vấn
                                (mục 6)
```

<a id="trang-05"></a>

### Trang 05 - P0/P1/P2, ngoài phạm vi; kiến trúc

```text
Mức                            Hạng mục

  P0                             Quy trình LangGraph 4 vai trò, 9 công cụ chỉ đọc,
                                 ngân sách, kiểm tra citation

  P0                             Lớp LLM: Groq chính, OpenRouter dự phòng,
                                 ghi/phát lại, đếm token

  P0                             Web: đăng nhập, tạo sự cố  thủ công, theo dõi tiến
                                 trình, báo cáo RCA có ô mở bằng chứng

  P0                             Triển khai trên GKE Autopilot; script bật/tắt; truy
                                 cập bằng port-forward

  P0                             10 kịch bản × 5 lần chạy; 4 phương pháp nền; 3 biến
                                 thể cắt bớt; bảng kết quả

  P1 – Mở rộng                 Tạo sự cố  tự động từ Alertmanager, chống trùng
                                 cảnh báo

  P1                             Graph dịch vụ và timeline tương tác (React Flow)

  P1                             Phản hồi của kỹ  sư, báo cáo theo phiên bản

  P1                             Hai vai trò Admin và Kỹ  sư vận hành

  P2 – Nếu có thời gian        Memory sự cố  tương tự (pgvector + multilingual-
                                 e5-small)

  P2                             Đánh giá thêm trên một phần bộ  RCAEval hoặc
                                 OpenRCA

  P2                             Khôi phục phiên điều tra từ checkpoint sau khi
                                 worker khởi động lại

Ngoài phạm vi: tự động khắc phục sự cố ; agent có quyền ghi hay shell; tự host LLM; triển
khai nhiều cluster; endpoint web công khai; lỗi cấp node/cluster; ứng dụng thật ngoài OTel
Demo.

Nếu P0 chưa xong ở tuần 7 thì bỏ toàn bộ  P1. Khi đó đồ  án chỉ trình diễn luồng tạo sự cố  thủ
công.

5. Kiến trúc tổng thể

Hệ  thống có 2 namespace trên một cụm GKE Autopilot. Worker là nơi duy nhất đọc
telemetry và gọi LLM, và chỉ có quyền đọc.
```

<a id="trang-06"></a>

### Trang 06 - Sơ đồ kiến trúc; nguyên tắc thiết kế

```text
kiến trúc logic · 2 namespace, 2 dịch vụ LLM bên ngoài

Luồng chính: kỹ  sư tạo sự cố  qua Next.js, FastAPI xếp phiên vào PostgreSQL. Worker nhận
phiên, chạy bộ  tương quan và các agent trên dữ liệu đọc từ Jaeger, OpenSearch,
Prometheus và Kubernetes API, rồi lưu bằng chứng và báo cáo. Khi đánh giá offline,
adapter đọc từ snapshot thay cho kho telemetry, còn phần code phía sau giữ nguyên.

Nguyên tắc thiết kế

     Agent không có shell, không có quyền ghi tài nguyên, không đọc Secret.
     Mọi adapter có hai bản cài đặt,           live    và  snapshot      , cùng một interface. Nhờ vậy bộ
     tương quan và agent không biết mình đang chạy trên cluster hay trên dữ liệu ghi lại.
     Quan hệ  gọi dịch vụ không tự động được coi là bằng chứng lỗi lan truyền; cần span lỗi
     hoặc log cụ thể.
     Trạng thái, bằng chứng và báo cáo nằm trong PostgreSQL, không nằm trong bộ  nhớ
     tiến trình.
```

Nội dung hình trang 6, chép từ ảnh đã đối chiếu (bổ sung phần không có trong text layer):

```text
Agent chỉ đọc telemetry; mọi kết luận trỏ về bằng chứng gốc
Kỹ sư vận hành: trình duyệt localhost, truy cập qua kubectl port-forward.
GKE Autopilot: một cụm, hai namespace.

cloudrca-app:
  Next.js (giao diện web, proxy /api) -> FastAPI (API, xác thực, xếp hàng phiên)
  FastAPI -> PostgreSQL (sự cố, bằng chứng, báo cáo, cassette)
  Worker (bộ tương quan; LangGraph 4 vai trò) lưu vào PostgreSQL.

cloudrca-lab - ứng dụng được điều tra:
  Load generator (tạo tải liên tục) -> OTel Demo (~15 microservice, flagd bật cờ lỗi)
  OTel Demo -> OTel Collector (nhận OTLP).
  Collector đưa traces/logs/metrics tới kho đi kèm chart OTel Demo:
    Jaeger (traces), OpenSearch (logs), Prometheus (metrics).

Worker truy vấn chỉ đọc Jaeger/OpenSearch/Prometheus và Kubernetes API
(Events, trạng thái pod; chỉ đọc).
Worker gọi hai dịch vụ bên ngoài:
  Groq API: chính, GPT-OSS 120B.
  OpenRouter: dự phòng, miễn phí.
```

<a id="trang-07"></a>

### Trang 07 - Công nghệ; cửa sổ phân tích W/B

```text
Ứng dụng được điều tra và hệ  thống điều tra là hai đối tượng riêng, nằm ở hai
     namespace riêng.

Công nghệ

  Thành phần         Công nghệ

  Backend              Python 3.12, FastAPI, Pydantic, SQLAlchemy,
                       Alembic

  Agent runtime        LangGraph

  Tương quan           NetworkX, Drain3, pandas

  LLM                  Groq API, OpenRouter API (OpenAI-compatible
                       client)

  Database             PostgreSQL (hàng đợi bằng SKIP LOCKED);
                       pgvector chỉ khi làm P2

  Frontend             Next.js, TypeScript; React Flow khi làm P1

  Telemetry            OpenTelemetry Demo + Collector, Jaeger,
                       OpenSearch, Prometheus

  Triển khai           Docker, Artifact Registry, Helm, Kubernetes
                       manifests, GKE Autopilot

  Đánh giá             pytest, script    eval/  , notebook Jupyter

Tổ chức mã nguồn giữ như bản cũ và thêm thư mục                  eval/    (chạy thực nghiệm) cùng
datasets/       (snapshot và nhãn, không commit vào Git nếu quá lớn).

6. Phương pháp tương quan logs–traces và xếp hạng nghi vấn

Bộ  tương quan là code Python tất định, không dùng LLM. Nó nhận phạm vi sự cố  và trả về
danh sách service xếp hạng, mỗi service kèm ID bằng chứng cho từng thành phần điểm.
Kết quả này vừa là giả thuyết đầu vào cho agent, vừa là phương pháp nền B1 khi đánh giá.

6.1. Cửa sổ phân tích

     Cửa sổ sự cố  W: từ 15 phút trước thời điểm cảnh báo/báo cáo đến 5 phút sau; người
     dùng có thể nhập khoảng khác.
     Cửa sổ tham chiếu B: cùng độ  dài, kết thúc 10 phút trước khi W bắt đầu, dùng làm
     trạng thái "bình thường". Nếu B cũng có lỗi thì ghi cảnh báo vào kết quả.
```

<a id="trang-08"></a>

### Trang 08 - Lấy mẫu, ghép L1-L3; đồ thị; điểm

```text
Lấy mẫu traces: tối đa 500 traces trong W. Ưu tiên mọi trace có lỗi và trace vượt p95
     của B, phần còn lại lấy ngẫu nhiên từ traces bình thường. Ghi lại tỉ lệ  lấy mẫu.

6.2. Ghép log vào span theo 3 mức tin cậy

  Mức       Điều kiện ghép                                 Độ  tin       Cách dùng
                                                               cậy

  L1        Trùng cả trace_id và span_id                       Cao            Dùng trực tiếp làm bằng chứng

  L2        Trùng trace_id, không có span_id                   Trung          Gắn vào span gốc của service đó
                                                               bình           trong trace

  L3        Không có trace_id; cùng service và                 Thấp         Chỉ là gợi ý; báo cáo phải ghi
            pod; lệch thời gian tối đa 2 giây so                          "ghép theo thời gian"
            với một span đang chạy

Log không ghép được vẫn được giữ, nhóm theo service. Log được rút thành mẫu
(template) bằng thư viện Drain3. Nhờ vậy có thể đếm mẫu lỗi mới xuất hiện trong W mà
không có trong B, và không phải gửi hàng nghìn dòng log giống nhau cho LLM.

6.3. Đồ   thị gọi động

Từ các spans, dựng đồ  thị có hướng G bằng NetworkX. Nút là service, cạnh là quan hệ
caller → callee. Mỗi cạnh lưu số  lời gọi, tỉ lệ  lỗi và p95 latency trong W và trong B. Mỗi nút
lưu self-time, tức thời gian của span trừ thời gian các span con.

Trường hợp đặc biệt: span client báo lỗi nhưng không có span server tương ứng phía callee
(ví dụ sai địa chỉ hoặc callee không chạy). Khi đó tạo nút "callee không phản hồi" và đưa cả
hai khả năng vào giả thuyết: lỗi ở callee, hoặc lỗi cấu hình ở caller.

6.4. Điểm nghi vấn

Với mỗi service s, tính 5 thành phần và chuẩn hóa về  khoảng [0, 1] trong phạm vi các
service của sự cố :

  Ký           Tín hiệu                                                Ý nghĩa
  hiệu

  E_own        Tỉ lệ  span lỗi tự sinh ở s: span lỗi không có       Tín hiệu nguồn lỗi mạnh nhất
               span con nào lỗi

  L_self       Mức tăng p95 self-time trong W so với B                   Phát hiện chậm do chính service,
                                                                         không do service phía dưới
```

<a id="trang-09"></a>

### Trang 09 - Công thức điểm; evidence ID; Top-5

```text
Ký           Tín hiệu                                              Ý nghĩa
  hiệu

  G_log        Số  mẫu log ERROR/exception mới xuất               Phát hiện lỗi không lộ  ra trong span
               hiện trong W

  K_k8s        Sự kiện bất thường của pod: restart,                Phát hiện lỗi hạ tầng
               readiness thất bại, OOMKilled

  M_res        Độ  lệch CPU/bộ  nhớ so với B (z-score)             Phát hiện quá tải, rò bộ  nhớ

  \mathrm{score}(s) = \big(w_1 E_{own} + w_2 L_{self} + w_3 G_{log} + w_4
  K_{k8s} + w_5 M_{res}\big) \cdot (1 - \lambda\, P_{prop}(s))

P_prop(s) là tỉ lệ  span lỗi của s có span con lỗi nằm ở service khác, tức lỗi do lan truyền. Hệ
số  này hạ điểm những service chỉ là "nạn nhân". Mặc định các trọng số  w bằng nhau và λ =
0,5. Các giá trị này chỉ được hiệu chỉnh trên 2 kịch bản thuộc tập dev (mục 10), không bao
giờ trên tập test.

6.5. Định dạng ID bằng chứng

  Nguồn          Định dạng ID                                  Ví dụ

  Span             ev:span:<trace_id>/<span_id>                  ev:span:4bf9…/00f0…

  Log              ev:log:<index>/<doc_id>                       ev:log:otel-logs-2026.12.10/AbC12

  Mẫu log        ev:tpl:<service>/<template_id>                ev:tpl:payment/17

  Metric           ev:metric:                                    ev:metric:rpc_error_rate@1733800000-
                   <query_key>@<start>-<end>                     1733800900

  K8s Event        ev:k8s:<event_uid>                            ev:k8s:9d1e…

  Điểm             ev:corr:                                      ev:corr:42/checkout
  tương            <investigation_id>/<service>
  quan

Mọi bằng chứng được chụp lại (snapshot) vào PostgreSQL tại thời điểm truy vấn. Nhờ đó
báo cáo vẫn mở được bằng chứng sau khi telemetry 7 ngày đã bị xóa.

6.6. Đầu ra

Danh sách Top-5 service, mỗi service gồm điểm tổng, điểm từng thành phần, ID bằng
chứng cho từng thành phần và cờ chất lượng dữ liệu. Cờ chất lượng cho biết có thiếu logs
không, tỉ lệ  lấy mẫu bao nhiêu, nguồn dữ liệu nào đang mất kết nối.
```

<a id="trang-10"></a>

### Trang 10 - Luồng điều tra; vai trò agent

```text
7. Hệ  thống đa tác nhân

Bốn vai trò agent cùng chạy trong một worker Python, dùng chung một lớp gọi LLM.
Chúng làm việc theo vòng "giả thuyết → kiểm chứng → kết luận". Bước kiểm tra cuối do
code thực hiện, không do LLM.

7.1. Luồng điều tra

  1. Chuẩn hóa phạm vi (code): xác định W, B, namespace, Trace ID nếu có; kiểm tra từng
     nguồn dữ liệu còn kết nối không.
  2. Tương quan (code): chạy bộ  tương quan ở mục 6, lưu Top-5 và bằng chứng.
  3. Điều phối (LLM): chọn tối đa 3 giả thuyết, mỗi giả thuyết gồm service và cơ chế  dự
     đoán. Giao nhiệm vụ kiểm chứng cho agent Trace hoặc agent Logs/ngữ cảnh.
  4. Kiểm chứng (LLM + công cụ): mỗi agent trả về  phát hiện dạng                    {hypothesis_id,
     verdict: supports | refutes | inconclusive, evidence_ids, note}                                    .
  5. Quyết định (LLM điều phối): dừng khi có một giả thuyết được ủng hộ  bởi ít nhất 2
     bằng chứng từ 2 loại nguồn khác nhau và không bị phản bác, hoặc khi hết ngân sách.
     Nếu chưa đủ, quay lại bước 3.
  6. Tổng hợp (LLM): viết báo cáo theo JSON schema cố  định.
  7. Kiểm tra (code): xác thực schema; mọi evidence ID phải tồn tại, thuộc phiên này và
     nằm trong cửa sổ thời gian. Nếu sai, cho agent Tổng hợp sửa 1 lần. Nếu vẫn sai, xóa
     phát biểu không hợp lệ  và đánh dấu báo cáo là "đã lược bớt".

7.2. Vai trò

  Vai trò          Đầu vào         Công cụ được dùng                          Đầu ra                     Trần
                                                                                                             output

  Điều phối    Phạm vi,          Không gọi trực tiếp                      Giả thuyết, nhiệm        800
                   Top-5, phát                                                  vụ, quyết định dừng        token
                   hiện hiện
                   có

  Trace            Nhiệm vụ,       find_traces, get_trace,                    Phát hiện + span           1.000
                   tóm tắt đồ     get_service_dependencies                   IDs                          token
                   thị gọi

  Logs/ngữ         Nhiệm vụ,       search_logs,                               Phát hiện +                1.000
  cảnh             danh sách         get_log_templates,                         log/metric/event             token
                   mẫu log         query_metric,                              IDs
                                     get_k8s_context,
                                     get_k8s_events
```

<a id="trang-11"></a>

### Trang 11 - Vai trò Tổng hợp; 9 công cụ chỉ đọc

```text
Vai trò          Đầu vào          Công cụ được dùng                           Đầu ra                      Trần
                                                                                                                output

  Tổng hợp         Giả thuyết,      get_evidence                                Báo cáo JSON                  2.000
                   phát hiện,                                                                                 token
                   bằng
                   chứng

Mỗi agent chỉ nhận phát hiện đã rút gọn của bước trước, không nhận toàn bộ  hội thoại.
Điều này giúp tiết kiệm token và là lý do kỹ  thuật cho việc tách vai trò. RQ3 sẽ  kiểm chứng
lý do này.

7.3. Công cụ chỉ đọc

  Công cụ                                Tham số                                            Giới hạn kết quả

  find_traces                            service, start, end, only_errors                    50 traces, trả tóm tắt

  get_trace                              trace_id                                            200 spans; phần thừa
                                                                                             được gộp

  get_service_dependencies               start, end                                          Toàn bộ  cạnh, kèm số
                                                                                             liệu W/B

  search_logs                            service, start, end, trace_id, level                50 dòng, sau khi gộp
                                                                                             trùng

  get_log_templates                      service, start, end                                 30 mẫu, đánh dấu mẫu
                                                                                             mới

  query_metric                           metric_key (danh sách cố  định),                   120 điểm
                                         service, start, end

  get_k8s_context                        namespace, resource_ref                             Spec rút gọn, không
                                                                                             đọc Secret

  get_k8s_events                         namespace, resource_uid, start, end                 50 events

  get_evidence                           evidence_id                                         1 bản ghi gốc

Công cụ kiểm tra namespace (chỉ cloudrca-lab), độ  dài cửa sổ (tối đa 2 giờ) và tham số  hợp
lệ . Mọi kết quả bị cắt đều có trường      truncated: true           và tổng số  bản ghi thật. Khi đọc
logs, code che địa chỉ email, token, IP nội bộ  trước khi gửi cho LLM.
```

<a id="trang-12"></a>

### Trang 12 - Ngân sách, xử lý lỗi; lớp LLM

```text
7.4. Ngân sách và xử lý lỗi

     Tối đa mỗi phiên: 5 phút, 12 lượt gọi LLM (đã tính retry và chuyển nhà cung cấp), 20
     lượt gọi công cụ, 60.000 token input. Đạt bất kỳ giới hạn nào là dừng.
     Mỗi lần chỉ chạy một phiên; các phiên khác xếp hàng trong PostgreSQL (                      SELECT …
     FOR UPDATE SKIP LOCKED              ).
     Khi hết ngân sách hoặc thiếu dữ liệu, lưu báo cáo một phần với trạng thái               partial      và
     lý do cụ thể.
     Worker khởi động lại giữa chừng: phiên đang chạy chuyển sang                          interrupted       , người
     dùng bấm chạy lại. Khôi phục từ checkpoint thuộc P2.
     Có hủy phiên: worker kiểm tra cờ hủy trước mỗi lượt gọi LLM hoặc công cụ.

7.5. Lớp gọi LLM

  Hạng mục                     Thiết kế

  Nhà cung cấp chính         Groq, model      openai/gpt-oss-120b

  Dự phòng                     OpenRouter, một model         :free    cố  định, chỉ chọn
                               sau khi qua bài thử tool calling + JSON schema

  Khi nào chuyển               429, 5xx, timeout, sau tối đa 2 lần retry có backoff;
                               không chuyển khi gặp lỗi xác thực hoặc tham số  sai

  Tham số  sinh               temperature 0; seed cố  định nếu API hỗ  trợ

  Chế  độ  chạy               live   (gọi thật) · record     (gọi thật và lưu cặp
                               request/response) ·        replay     (trả lại response đã
                               lưu, không tốn quota)

  Ghi nhận                   Provider, model thực tế , agent, token
                               input/output/reasoning, thời gian, lỗi, lần chuyển;
                               không ghi API key

Chế  độ  replay     giải quyết hai việc. Buổi bảo vệ  không phụ thuộc vào quota. Code UI và
báo cáo cũng được kiểm thử mà không tốn lượt gọi. Khi dùng replay trong demo, giao diện
phải ghi rõ "đang phát lại".

7.6. Ngân sách lượt gọi cho thực nghiệm

  Hạng mục                                                            Số  phiên              Lượt LLM ước tính

  6 cấu hình có LLM (B2, B3, Full, A1–A3) × 40 ca test              6 × 40 = 240            ~ 2.400
```

<a id="trang-13"></a>

### Trang 13 - Ngân sách thực nghiệm; thực thể dữ liệu

```text
Hạng mục                                                            Số  phiên             Lượt LLM ước tính

  Chạy lặp 3 lần để đo độ  dao động (chỉ Full và B3)           2 × 40 × 2 = 160       ~ 1.600

  Thử nghiệm, sửa prompt trên tập dev                             ~ 100                  ~ 1.000

  Tổng                                                                ~ 500                  ~ 5.000

Với giới hạn 50 request/ngày của model miễn phí OpenRouter (nếu chưa nạp 10 USD),
OpenRouter chỉ đóng vai trò dự phòng, không gánh được thực nghiệm. Thực nghiệm phải
dựa vào Groq, chia ra khoảng 10 ngày, tức ~ 500 lượt/ngày. Tuần 0 phải đo giới hạn thật của
Groq cho model này, gồm request/phút, token/phút và token/ngày. Giới hạn token/phút
nhiều khả năng là nút thắt. Nếu không đủ, có hai lựa chọn: nạp 10 USD cho OpenRouter để
có 1.000 request/ngày, hoặc giảm số  lần lặp.

8. Dữ liệu, API và giao diện

8.1. Thực thể chính (PostgreSQL)

  Thực thể                    Trường chính                                                         Mức

  User                        email, role (admin/engineer), trạng thái                             P0 (role: P1)

  Incident                    mô tả, nguồn tạo (manual/alert), service, thời gian,               P0
                              trạng thái, alert fingerprint

  Investigation               incident_id, trạng thái, mode (live/replay), cấu hình              P0
                              agent, ngân sách, usage

  InvestigationEvent          thời điểm, agent, hành động, tóm tắt, lỗi                      P0

  CorrelationResult           Top-5, điểm thành phần, cờ chất lượng dữ liệu                  P0

  Evidence                    evidence_id, nguồn, snapshot nội dung, event time,               P0
                              query time

  Report                      phiên bản, JSON báo cáo, kết quả kiểm tra citation                 P0

  LlmCall                     provider, model, agent, token, thời gian, lỗi,                     P0
                              cassette_id

  ExperimentRun               kịch bản, lần lặp, cấu hình, kết quả so với nhãn             P0

  Feedback                    xác nhận / sửa / yêu cầu bổ sung                                 P1

  MemoryEntry                 tóm tắt đã xác nhận, embedding 384 chiều                       P2
```

<a id="trang-14"></a>

### Trang 14 - Trạng thái; schema báo cáo; API

```text
Trạng thái Investigation gồm: queued, running, completed, partial, failed, interrupted,
cancelled. Thời gian lưu theo UTC và hiển thị theo Asia/Ho_Chi_Minh.

8.2. Cấu trúc báo cáo RCA (JSON schema)

      summary    : biểu hiện, phạm vi, thời gian.
      root_cause      : service/tài nguyên, cơ chế , mức tin cậy (high/medium/low), danh sách
     evidence_ids.
      propagation       : các bước lan truyền qua service, mỗi bước có evidence_ids.
      alternatives       : các giả thuyết đã loại và bằng chứng phản bác.

      gaps   : dữ liệu còn thiếu, giới hạn của kết luận.
      next_steps      : việc cần kiểm tra hoặc xử lý.

Mỗi phát biểu là một object       {text, evidence_ids[]}             . Code từ chối phát biểu trong
root_cause        và  propagation        nếu không có evidence_ids.

8.3. API

  Endpoint                                                Chức năng                                              Mức

  POST /api/auth/login, /logout, GET /me                  Đăng nhập bằng session, cookie                     P0
                                                          HttpOnly

  GET, POST /api/incidents                                Liệt kê, tạo sự cố                                  P0

  POST /api/incidents/{id}/investigations                 Xếp hàng một phiên, trả về  ID ngay               P0

  GET /api/investigations/{id} · POST                     Trạng thái, hủy                                        P0
  …/cancel

  GET /api/investigations/{id}/events                     Tiến trình (giao diện hỏi lại mỗi 2 giây)        P0

  GET /api/evidence/{evidence_id}                         Bản ghi gốc của bằng chứng                         P0

  GET /api/incidents/{id}/reports                         Báo cáo, phiên bản, xuất JSON                        P0

  GET /api/health                                         API, worker, từng nguồn dữ liệu, quota             P0
                                                          LLM còn lại

  POST /api/integrations/alertmanager                     Webhook cảnh báo                                       P1

  POST /api/incidents/{id}/feedback                       Phản hồi                                             P1

  GET /api/memory/search                                  Sự cố  tương tự                                       P2
```

<a id="trang-15"></a>

### Trang 15 - Màn hình; hạ tầng; namespace/workload

```text
8.4. Màn hình

  1. Đăng nhập (P0).
  2. Danh sách sự cố : nguồn tạo, thời gian, service, trạng thái (P0).
  3. Tạo sự cố : mô tả, service, khoảng thời gian, Trace ID (P0).
  4. Chi tiết điều tra: tiến trình từng agent, bảng Top-5 của bộ  tương quan, trạng thái
     nguồn dữ liệu, token đã dùng (P0).
  5. Báo cáo RCA: mỗi phát biểu có chip bằng chứng, bấm vào mở ngăn kéo hiển thị bản
     ghi gốc (P0).
  6. Graph dịch vụ + timeline tương tác (P1).
  7. Phản hồi, lịch sử phiên bản (P1); sự cố  tương tự (P2).
  8. Trang kết quả thực nghiệm: bảng AC@k theo cấu hình (P0, chỉ đọc, dùng khi bảo vệ ).

9. Hạ tầng GKE Autopilot và chi phí

Dự toán sơ bộ  cho 10 tuần là khoảng 130 USD, tức chưa đến một nửa số  credit 7 triệu đồng.
Điều kiện là bật theo phiên và đánh giá trên dữ liệu replay. Rủi ro lớn nhất không phải số
tiền mà là loại credit (xem 9.4).

9.1. Namespace và workload

  Namespace          Thành phần                                       Loại workload

  cloudrca-          Next.js (web + proxy /api), FastAPI,               Deployment; PostgreSQL là
  app                worker LangGraph, PostgreSQL                       StatefulSet + PVC 5 GiB

  cloudrca-lab       OpenTelemetry Demo (các                            Chart OpenTelemetry Demo, khóa
                     microservice, flagd, Kafka, Valkey,                phiên bản
                     load generator)

  cloudrca-lab       Collector, Jaeger, Prometheus,                     Giữ từ chart, chỉnh values: bật lưu
                     OpenSearch đi kèm chart demo                       bền, retention 7 ngày

Thay đổi so với bản cũ là bỏ namespace                cloudrca-observability              riêng. Chart
OpenTelemetry Demo đã cài sẵn Collector, Jaeger, Prometheus và OpenSearch được nối
với nhau. Việc cần làm là bật lưu trữ bền và xác nhận định dạng dữ liệu xuất ra. Jaeger nên
lưu traces vào chính OpenSearch thay vì bộ  nhớ trong tiến trình. Grafana và Alertmanager
chỉ bật khi làm P1. Cần kiểm tra ở tuần 0: phiên bản chart đã khóa có đúng các thành phần
này và các cờ lỗi ở mục 10 hay không.
```

<a id="trang-16"></a>

### Trang 16 - Ràng buộc Autopilot; dự toán chi phí

```text
9.2. Ràng buộc của Autopilot cần xử lý

     OpenSearch: cần       vm.max_map_count          hoặc initContainer privileged. Autopilot chặn
     cả hai. Cách xử lý: đặt    node.store.allow_mmap: false                và chạy single-node với heap
     1 GiB. Thử ngay ngày đầu của tuần 0.
     Collector: không dùng receiver đọc hostPath (filelog trên node). Logs đi qua OTLP từ
     SDK của OTel Demo.
     Kubernetes Events: worker đọc trực tiếp qua API bằng ServiceAccount chỉ đọc,
     không cần receiver riêng.
     Requests nhỏ nhất: Autopilot làm tròn requests của pod. Sau khi triển khai, chạy
      kubectl get pods -o yaml             để lấy requests thật, rồi cập nhật bảng 9.3.

9.3. Dự toán chi phí

Giá Autopilot general-purpose tại us-central1 là 0,0445 USD/vCPU-giờ và 0,0049225
USD/GiB-giờ (GKE pricing). Phí quản lý cụm 0,10 USD/giờ được bù bởi mức miễn phí 74,40
USD/tháng cho một cụm Autopilot. Requests trong bảng dưới là số  ước lượng, chưa đo.

  Nhóm                                        vCPU           RAM GiB          USD/giờ
                                              (ước)          (ước)

  OTel Demo (~20 pod)                         5              9                0,27

  Collector, Jaeger, Prometheus,              2              6                0,12
  OpenSearch

  Web, API, worker (có model                  1,5            4                0,09
  embedding), PostgreSQL

  Tổng                                        8,5            19               ~ 0,47 (us-central1); ~ 0,58
                                                                              nếu chạy Singapore

  Khoản                                            Cách tính                  USD

  Phát triển trên cloud                            9 tuần × 15 giờ ×        ~ 78
                                                   0,58

  Thu snapshot 10 kịch bản × 5 lần               ~ 25 giờ × 0,58            ~ 15

  Demo, kiểm tra triển khai lại                    ~ 20 giờ × 0,58            ~ 12

  Đĩa PVC 40 GiB, Artifact Registry,               3 tháng                    ~ 20
  mạng
```

<a id="trang-17"></a>

### Trang 17 - Chi phí; credit; quyền và mạng; bật/tắt

```text
Khoản                                            Cách tính                   USD

  Tổng                                                                         ~ 125–135 (~ 3,3–3,5 triệu
                                                                               đồng)

Thực nghiệm chạy trên snapshot replay, nên không cần bật cụm. Đây là lý do chính khiến
chi phí thấp. Có thể giảm thêm bằng Spot Pod cho namespace cloudrca-lab, vì giá vCPU
Spot thấp hơn khoảng 70%. Phí LLM Groq/OpenRouter không được trả bằng Google
Cloud credit.

9.4. Kiểm tra loại credit trước khi tạo cụm

7 triệu đồng gần bằng mức 300 USD của gói dùng thử Google Cloud. Nếu đúng là gói này
thì cần kiểm tra trong Billing:

     Hạn sử dụng: credit dùng thử thường hết sau 90 ngày. Nếu đã kích hoạt từ trước, có
     thể hết trước ngày bảo vệ .
     Giới hạn tài nguyên: tài khoản dùng thử bị giới hạn số  vCPU chạy đồng thời, theo hiểu
     biết của tôi là khoảng 8 vCPU. Con số  này sát với mức 8,5 vCPU ước tính ở trên.
     Cách xử lý: nâng lên tài khoản trả phí (credit còn lại vẫn dùng được), hoặc giảm
     requests của OTel Demo, hoặc tắt các service không dùng trong kịch bản.
     Cảnh báo ngân sách: đặt ở mức 25%, 50%, 75% và 90%. Cảnh báo không tự chặn chi
     tiêu.

9.5. Quyền và mạng

     Mọi Service là ClusterIP. Không tạo LoadBalancer hay Ingress. Truy cập bằng                      kubectl
     port-forward       , dùng script tự kết nối lại khi tunnel rớt.
     Worker có ServiceAccount riêng. Role chỉ gồm get/list/watch trên pods, deployments,
     replicasets, services, events trong cloudrca-lab. Không có quyền đọc Secret.
     NetworkPolicy: cloudrca-app chỉ được gọi Jaeger, OpenSearch, Prometheus trong
     cloudrca-lab, DNS, Kubernetes API, api.groq.com và openrouter.ai. Autopilot cần bật
     Dataplane V2 để NetworkPolicy có hiệu lực.
     API key LLM nằm trong Kubernetes Secret, không đưa vào Git. Hệ  thống điều tra
     không có quyền đổi cờ lỗi trong flagd.

9.6. Bật và tắt phiên làm việc

Bật (scripts/up.sh       ):

  1. Kiểm tra billing và tài nguyên còn tồn tại.
  2. Tăng replica PostgreSQL, OpenSearch, Prometheus, Jaeger, Collector; đợi Ready.
```

<a id="trang-18"></a>

### Trang 18 - Bật/tắt; kịch bản 1-4

```text
3. Tăng replica API, worker, web.
  4. Bật OTel Demo và load generator; đợi 5 phút để có dữ liệu bình thường.
  5. Chạy     scripts/smoke.sh           : truy vấn được trace, log, metric mới trong 5 phút gần nhất.
  6. Mở port-forward.

Tắt (scripts/down.sh          ):

  1. Dừng tạo sự cố  tự động và load generator; tắt mọi cờ lỗi.
  2. Đợi hoặc hủy phiên đang chạy.
  3. Xuất snapshot nếu cần.
  4. Đưa replica về  0 theo thứ tự: OTel Demo → web/API/worker → quan trắc →
     PostgreSQL.
  5. Giữ PVC. In ra danh sách tài nguyên còn tính phí.

Khi đã xong hẳn đồ  án,         scripts/destroy.sh             sao lưu database và snapshot rồi xóa cụm.
Script này phải xác nhận thủ công trước khi chạy.

10. Kịch bản lỗi và bộ   dữ liệu thực nghiệm

Có 10 kịch bản. Hai kịch bản dành cho tập dev để hiệu chỉnh, tám kịch bản dành cho tập
test. Mỗi kịch bản chạy 5 lần, nên tập test có 40 ca. Tất cả dùng cờ lỗi (feature flag) có sẵn
của OpenTelemetry Demo qua flagd. Tên cờ và hành vi phải xác nhận lại trên đúng phiên
bản chart đã khóa.

 #        Cờ lỗi                               Nguồn gốc (nhãn      Biểu hiện       Tín hiệu then   Độ      Tập
                                                 đáp án)                  chính             chốt            khó

 1        paymentFailure                         payment: lỗi ứng       Checkout lỗi    Span lỗi tự     Dễ      Dev
                                                 dụng khi charge                            sinh ở
                                                                                            payment

 2        adHighCpu                              ad: CPU cao              Chậm,           Self-time +       Khó      Dev
                                                                          không lỗi       CPU, không
                                                                                            có span lỗi

 3        paymentUnreachable                     checkout: cấu hình     Checkout lỗi    Span client       Trung    Test
                                                 địa chỉ payment sai                        lỗi, không có   bình
                                                                                            span server
                                                                                            ở payment

 4        productCatalogFailure                  product-catalog:         Frontend lỗi    Lỗi lan lên     Trung    Test
                                                 lỗi với một product  rải rác           frontend;         bình
                                                 ID                                         cần hệ  số  lan
                                                                                            truyền
```

<a id="trang-19"></a>

### Trang 19 - Kịch bản 5-10; quy trình thu một ca

```text
#        Cờ lỗi                                Nguồn gốc (nhãn       Biểu hiện       Tín hiệu then    Độ       Tập
                                                  đáp án)                   chính             chốt             khó

 5        cartFailure                             cart: lỗi khi làm       Lỗi sau         Span lỗi ở       Dễ       Test
                                                  trống giỏ               checkout          cart + log
                                                                                              exception

 6        adFailure                               ad: trả lỗi             Quảng cáo         Span lỗi ở ad;   Dễ       Test
                                                                            không hiện,     frontend
                                                                            luồng chính     không lỗi
                                                                            vẫn chạy

 7        recommendationCacheFailure              recommendation:           Latency           Bộ  nhớ +         Khó       Test
                                                  rò bộ  nhớ do cache      tăng dần        self-time
                                                                                              tăng theo
                                                                                              thời gian

 8        kafkaQueueProblems                      Kafka/consumer:           Consumer          Span               Khó       Test
                                                  quá tải hàng đợi          xử lý chậm,     consumer
                                                                            xảy ra bất      chậm, lag; có
                                                                            đồng bộ        thể không
                                                                                              chung trace

 9        failedReadinessProbe                    cart: pod không           Lỗi kết nối K8s Events,        Khó       Test
                                                  sẵn sàng                tới cart          không có
                                                                                              span lỗi rõ ở
                                                                                              cart

 10       loadGeneratorFloodHomepage              Không có service          Chậm diện     Request rate       Nhiễu   Test
                                                  lỗi; tải tăng đột     rộng            tăng; kiểm
                                                  biến                                      tra hệ  thống
                                                                                              có nói "quá
                                                                                              tải, không có
                                                                                              lỗi service"
                                                                                              không

Nếu một cờ không có trong phiên bản đã khóa, hoặc không sinh biểu hiện đo được, thay
bằng cờ khác cùng loại tín hiệu (ví dụ emailMemoryLeak thay cho số  7). Ghi lại lý do thay.

10.1. Quy trình thu một ca

  1. Chạy hệ  thống bình thường ít nhất 20 phút có load generator. Đoạn này là cửa sổ B.
  2. Bật cờ lỗi bằng script     scripts/inject.sh <flag>                 . Ghi thời điểm bật vào file nhãn.
  3. Giữ lỗi 10 phút, sau đó tắt cờ và đợi 10 phút hồi phục.
  4. Xuất snapshot cho toàn bộ  khoảng: traces (JSON từ Jaeger), logs (NDJSON từ
      OpenSearch), metrics (kết quả truy vấn Prometheus theo danh sách metric_key),
      Kubernetes Events.
  5. Nén snapshot. Lưu file nhãn                ground_truth.json             (service gốc, cơ chế , thời điểm) ở
      thư mục riêng. Công cụ của agent không truy cập được thư mục này.
```

<a id="trang-20"></a>

### Trang 20 - Thu dữ liệu; chống lộ đáp án; baseline

```text
6. 5 lần lặp của cùng một kịch bản chạy vào các thời điểm khác nhau, có mức tải khác
     nhau (ít nhất 2 mức).

10.2. Chống lộ   đáp án

     Không đưa tên cờ, tên kịch bản hay nhãn vào prompt hoặc mô tả sự cố . Mô tả sự cố
     dùng mẫu chung, ví dụ "Người dùng báo checkout lỗi từ 14:05".
     Quét snapshot tìm chuỗi lộ  đáp án, như tên cờ,              flagd   , feature_flag        , thuộc tính
     span    feature_flag.*         . Thay các chuỗi này bằng      [REDACTED]       trước khi đánh giá. Ghi
     danh sách chuỗi đã che vào luận văn.
     Loại flagd và load generator khỏi danh sách service ứng viên.

10.3. Bộ   dữ liệu bàn giao

50 snapshot (10 kịch bản × 5 lần), mỗi snapshot kèm file nhãn, file mô tả sự cố  và manifest
phiên bản (chart, image digest, thời điểm). Dung lượng ước tính 50–200 MB mỗi snapshot
sau nén, cần đo lại ở tuần 1.

11. Phương pháp đánh giá

Mọi cấu hình chạy trên cùng 40 snapshot của tập test, với cùng mô tả sự cố , cùng model
và cùng ngân sách. Hai đại lượng thay đổi duy nhất là phương pháp và các thành phần
được bật.

11.1. Cấu hình so sánh

  Mã      Cấu hình                                                 Dùng            Trả lời câu hỏi
                                                                     LLM

  B0      Chọn service có nhiều span lỗi nhất (nếu           Không           Mốc sàn
          không có lỗi thì chọn p95 tăng nhiều nhất)

  B1      Chỉ bộ  tương quan (mục 6)                                Không           RQ1

  B2      LLM một lượt: tóm tắt telemetry cố  định              Có              RQ2
          (Top-20 lỗi, Top-20 mẫu log, đồ  thị gọi)
          trong một prompt

  B3      Một agent ReAct, cùng 9 công cụ và cùng                  Có              RQ3
          ngân sách, có công cụ gọi bộ  tương quan

  Full    CloudRCA-Agent đầy đủ                                    Có              RQ2, RQ3
```

<a id="trang-21"></a>

### Trang 21 - Ablation; định nghĩa chỉ số

```text
Mã       Cấu hình                                                     Dùng             Trả lời câu hỏi
                                                                          LLM

  A1       Full bỏ bộ  tương quan (agent tự tìm từ đầu)                Có               Đóng góp của bộ  tương
                                                                                           quan

  A2       Full chỉ dùng traces (bỏ logs, metrics, K8s)                   Có               Giá trị của tương quan đa
                                                                                           nguồn

  A3       Full bỏ bước kiểm tra citation bằng code                     Có               RQ4

11.2. Chỉ số

  Chỉ số                       Định nghĩa                                         Cách đo

  AC@1, AC@3                    Tỉ lệ  ca có service gốc đúng nằm ở           Tự động, so với file nhãn
                                vị trí 1 / trong Top-3

  Avg@5                         Trung bình AC@1 đến AC@5                         Tự động

  Điểm cơ chế                  2 = đúng service và đúng cơ chế ; 1               Chấm tay theo rubric. Người
                                = đúng service, cơ chế  thiếu hoặc            chấm không biết báo cáo thuộc
                                sai; 0 = sai service                               cấu hình nào. Nếu được, nhờ
                                                                                   thêm một người chấm độc lập
                                                                                   20% số  ca

  Tỉ lệ  citation hợp lệ      Số  evidence ID tồn tại và đúng                 Tự động
                                phạm vi / tổng số  ID được trích

  Tỉ lệ  phát biểu             Phát biểu mà bằng chứng được                     Chấm tay trên mẫu 10 báo cáo
  không căn cứ                  trích không hỗ  trợ nội dung                    mỗi cấu hình

  Chi phí                       Token input/output, số  lượt LLM,                 Tự động, từ bảng LlmCall
                                số  lượt công cụ

  Thời gian                     Từ lúc xếp hàng đến lúc có báo cáo             Tự động

  Tỉ lệ  kết quả một       Số  phiên partial hoặc failed                   Tự động
  phần

Với kịch bản 10, câu trả lời đúng là "không có service lỗi, nguyên nhân là quá tải". AC@k
tính đúng khi hệ  thống nêu được điều đó.
```

<a id="trang-22"></a>

### Trang 22 - Quy trình đánh giá; nghiệm thu F01-F07

```text
11.3. Quy trình và thống kê

     Script    eval/run.py --config <mã> --split test                        chạy lần lượt qua các snapshot và
     ghi mỗi ca vào bảng ExperimentRun. Các cấu hình có LLM chạy ở chế  độ                        record     , để
     có thể tái lập kết quả mà không tốn quota.
     Full và B3 chạy 3 lần mỗi ca để đo độ  dao động của LLM; báo cáo trung bình ± độ  lệch
     chuẩn.
     So sánh từng cặp Full với B1, B2, B3 bằng kiểm định McNemar trên AC@1 (dữ liệu ghép
     cặp theo ca). Với 40 ca, kết quả chỉ có tính chỉ báo; luận văn phải nêu rõ điều này.
     Báo cáo thêm kết quả theo độ  khó (dễ  / trung bình / khó) và phân tích từng ca sai.
     Chỉ được sửa prompt, trọng số  và ngưỡng trước khi khóa kết quả ở tuần 7. Mọi thay
     đổi sau đó phải chạy lại toàn bộ  và ghi vào luận văn.

11.4. Cách đọc kết quả

Có thể Full không vượt B1 về  AC@1. Khi đó đóng góp của agent nằm ở điểm cơ chế , khả
năng giải thích và các ca khó (7, 8, 9). Luận văn trình bày đúng như vậy, không chọn lọc chỉ
số  có lợi.

12. Nghiệm thu chức năng

Mỗi ca có một test tự động (pytest hoặc script) hoặc một bước kiểm tra tay ghi trong
docs/acceptance.md            . Nghiệm thu chức năng tách biệt với đánh giá ở mục 11.

  ID       Ca                                  Yêu cầu đạt                                                       Mức

  F01      Tạo sự cố  thủ công                API trả ID phiên trong dưới 1 giây; UI hiển thị tiến              P0
                                               trình và báo cáo

  F02      Citation                            100% evidence ID trong báo cáo đã lưu tồn tại,                    P0
                                               đúng phiên, mở được bản ghi gốc

  F03      Thiếu logs hoặc span            Báo cáo có mục gaps nêu rõ dữ liệu thiếu; không                 P0
                                               bịa bản ghi

  F04      Nguồn dữ liệu mất kết       /api/health và UI báo degraded; không coi mất kết               P0
           nối                               nối là bằng chứng lỗi ứng dụng

  F05      Groq 429 hoặc timeout             Retry rồi chuyển OpenRouter; LlmCall ghi đúng                     P0
                                               provider/model; không chạy lại công cụ đã chạy

  F06      Cả hai hết quota                  Phiên chuyển sang partial với lý do                                 P0
                                               quota_exhausted; không gọi model trả phí

  F07      Hết ngân sách phiên               Dừng đúng giới hạn; lưu báo cáo một phần                        P0
```

<a id="trang-23"></a>

### Trang 23 - Nghiệm thu F08-F18; tiến độ

```text
ID       Ca                                  Yêu cầu đạt                                                         Mức

  F08      Hủy phiên                           Không có lượt gọi LLM/công cụ nào sau khi ghi                         P0
                                               nhận hủy

  F09      Worker khởi động lại              Phiên đang chạy thành interrupted; không tạo 2                        P0
                                               báo cáo cuối

  F10      Chế  độ  replay                   Cùng snapshot + cassette cho ra cùng báo cáo; UI                      P0
                                               ghi "đang phát lại"

  F11      Quyền của worker                   kubectl auth can-i           xác nhận không đọc được               P0
                                               Secret, không sửa được tài nguyên

  F12      Lưu trữ bền                       Chạy down.sh rồi up.sh vẫn còn sự cố , báo cáo và                P0
                                               bằng chứng cũ

  F13      Triển khai lại từ đầu             Người khác làm theo runbook dựng lại được trong                       P0
                                               dưới 2 giờ

  F14      Cảnh báo tạo sự cố                 Alert firing tạo 1 sự cố  và 1 phiên                                 P1

  F15      Cảnh báo lặp                      Cập nhật sự cố  đang mở; không tạo phiên trùng                   P1

  F16      Graph/timeline                      Bấm nút/cạnh/sự kiện mở được bằng chứng liên                    P1
                                               quan

  F17      Phân quyền                        Kỹ  sư không sửa được người dùng; Admin sửa                          P1
                                               được

  F18      Memory                              Chỉ hồ  sơ đã xác nhận mới vào kho; tìm lại được                   P2

13. Tiến độ   theo tuần

Thực nghiệm phải có kết quả khóa vào tuần 7 (24/01/2027). Các tính năng P1 để sau mốc
này, nên nếu trễ  thì chỉ mất phần mở rộng. Lịch giả định làm khoảng 30 giờ/tuần và bắt đầu
từ 30/11/2026. Ngày bảo vệ  thật chưa biết, cần điền để lùi hoặc nén lịch. Lưu ý kỳ nghỉ Tết
Nguyên đán rơi vào đầu tháng 2/2027.
```

<a id="trang-24"></a>

### Trang 24 - Lịch tuần 0-7, G0-G4

```text
Tuần    Thời        Công việc                                            Đầu ra kiểm chứng          Cổng
            gian                                                               được

  0         30/11–      Kiểm tra credit/quota; đo giới hạn                     Truy vấn được              G0 – Hạ
            06/12       Groq; dựng cụm; cài OTel Demo; thử                     trace/log/metric;            tầng:
                        OpenSearch trên Autopilot; xác nhận                  bật 10 cờ thấy biểu      không qua
                        10 cờ lỗi                                            hiện; bảng                 thì xử lý
                                                                               requests thật              trước khi
                                                                                                            viết code

  1         07–         Adapter                                                10 snapshot + file
            13/12       Jaeger/OpenSearch/Prometheus/K8s;                      nhãn; adapter có
                        script inject + export snapshot; thu lần             test với snapshot
                        1 của 10 kịch bản

  2         14–         Bộ  tương quan (ghép log, đồ  thị, điểm);            AC@1/AC@3 của                G1 –
            20/12       B0; script đánh giá AC@k                               B0, B1 trên 10               Phương
                                                                               snapshot đầu               pháp: B1
                                                                                                            phải tốt
                                                                                                            hơn B0;
                                                                                                            nếu không
                                                                                                            thì xem lại
                                                                                                            điểm

  3         21–         FastAPI, PostgreSQL, hàng đợi, worker;                 Tạo sự cố  qua API,
            27/12       lớp LLM (Groq, OpenRouter,                             worker chạy B2
                        record/replay, đếm token); B2                        trên snapshot, lưu
                                                                               LlmCall

  4         28/12–      LangGraph 4 vai trò, 9 công cụ, ngân                   Full và B3 chạy hết        G2 –
            03/01       sách, kiểm tra citation; B3                            10 snapshot đầu;           Agent:
                                                                               F02, F05–F08 đạt             luồng đầu–
                                                                                                            cuối trên
                                                                                                            replay

  5         04–         Frontend P0; Helm/manifests; triển                     Điều tra trực tiếp       G3 – Sản
            10/01       khai lên GKE; thu tiếp lần 2–3 của các             trên cluster qua             phẩm trên
                        kịch bản                                               port-forward; F01,           cloud
                                                                               F09–F12 đạt

  6         11–         Thu lần 4–5; chạy đánh giá vòng 1 cho                Bảng kết quả vòng
            17/01       mọi cấu hình                                         1; danh sách ca sai

  7         18–         Phân tích lỗi; chỉnh trên tập dev; chạy            Kết quả khóa,              G4 – Khóa
            24/01       vòng cuối; chấm tay điểm cơ chế                   cassette lưu đủ để           kết quả
                                                                               tái lập
```

<a id="trang-25"></a>

### Trang 25 - Lịch tuần 8-10; rủi ro R1-R6

```text
Tuần     Thời         Công việc                                              Đầu ra kiểm chứng            Cổng
             gian                                                                  được

  8          25–          P1: Alertmanager, chống trùng,                         F14–F17 đạt (hoặc
             31/01        graph/timeline, phản hồi, phân quyền                 ghi rõ phần bỏ)

  9          01–          Runbook; kiểm tra triển khai lại (F13);                  Bản phát hành                  G5 – Bàn
             07/02        viết chương kết quả; slide; quay video               được khóa (tag                 giao
                          demo dự phòng                                            Git, image digest)

  10         08–          Dự phòng: sửa theo góp ý, nghỉ Tết
             14/02

Viết luận văn chạy song song từ tuần 2, khoảng 4 giờ/tuần. Chương 1–3 xong trước tuần 6,
chương 4–5 viết trong tuần 7–9.

14. Rủi ro và phương án dự phòng

Ba rủi ro đầu tiên (R1–R3) đều kiểm tra được ngay trong tuần 0, trước khi viết code.

 ID       Rủi ro                         Khả        Ảnh           Giảm thiểu                          Dự phòng
                                         năng       hưởng

 R1       Credit là gói dùng thử:        Trung      Cao           Kiểm tra Billing ở tuần 0         Nâng lên tài khoản trả
          hết hạn 90 ngày hoặc       bình                                                         phí; giảm service OTel
          giới hạn vCPU                                                                               Demo; dựa vào replay

 R2       OpenSearch không               Trung      Cao           allow_mmap=false, single-           Logs đưa sang Loki
          chạy được trên                 bình                     node                                hoặc ghi file qua
          Autopilot                                                                                   Collector; adapter đổi
                                                                                                      theo

 R3       Quota Groq không đủ            Cao        Cao           Đo giới hạn thật;                 Nạp 10 USD cho
          cho ~ 5.000 lượt gọi                                    record/replay; rải thực             OpenRouter; giảm số
                                                                  nghiệm ra nhiều ngày            lần lặp từ 3 xuống 1

 R4       Cờ lỗi không có hoặc       Trung      Trung         Xác nhận ở tuần 0               Thay bằng cờ cùng loại
          khác mô tả trong phiên         bình       bình                                              tín hiệu
          bản đã khóa

 R5       Dữ liệu lộ  đáp án (tên     Cao        Cao           Quét và che chuỗi (10.2)          Ghi rõ trong luận văn;
          cờ trong log hoặc                                                                         loại ca không che được
          thuộc tính span)

 R6       Model miễn phí của           Trung      Thấp        Bài thử tích hợp trước khi          Chỉ dùng Groq; khi hết
          OpenRouter không               bình                     chọn                                quota thì phiên thành
          tuân tool calling/JSON                                                                      partial
          schema
```

<a id="trang-26"></a>

### Trang 26 - Rủi ro R7-R12; bàn giao; luận văn

```text
ID       Rủi ro                       Khả        Ảnh           Giảm thiểu                        Dự phòng
                                       năng       hưởng

 R7       Full không tốt hơn B1      Trung      Trung         Phân tích theo độ  khó, điểm     Trình bày trung thực;
                                       bình       bình          cơ chế                           đóng góp chuyển sang
                                                                                                  giải thích và các ca khó

 R8       Trễ  tiến độ             Cao        Cao           Cổng tuần; P1 để sau G4         Bỏ P1; dùng tuần 10

 R9       Quên tắt cụm, phát         Trung      Trung         down.sh in tài nguyên còn         Cloud Scheduler tự
          sinh phí                     bình       bình          tính phí; cảnh báo ngân           scale về  0 lúc 23:00
                                                                sách                              (tùy chọn)

 R10      Demo trực tiếp lỗi       Trung      Cao           Chế  độ  replay; bật cụm      Video demo quay sẵn
          mạng hoặc hết quota      bình                     trước 1 giờ
          lúc bảo vệ

 R11      Docker không chạy            Thấp     Trung         Kiểm tra tuần 0                 Build bằng Cloud Build
          trên máy cá nhân                        bình

 R12      Dữ liệu gửi lên LLM        Chắc     Thấp (dữ    Che thông tin nhạy cảm            Nêu trong phần giới
          miễn phí bị nhà cung       chắn     liệu                                          hạn của luận văn
          cấp lưu lại                           demo)

15. Sản phẩm bàn giao và cấu trúc luận văn

15.1. Sản phẩm bàn giao

     Mã nguồn:     frontend/       , backend/      , worker/     , shared/      (schema, adapter, bộ  tương
     quan, xử lý bằng chứng),          eval/     (chạy và chấm thực nghiệm).
     Hạ tầng: Dockerfile, dependencies đã khóa, Helm values cho OTel Demo, manifests
     cho cloudrca-app, RBAC, NetworkPolicy, Job migration.
     Script:    up.sh    , down.sh     , destroy.sh       , smoke.sh      , inject.sh       , export_snapshot.sh            ,
      backup.sh      .
     Dữ liệu: 50 snapshot + file nhãn + cassette LLM của vòng đánh giá cuối.
     Tài liệu: hướng dẫn chạy local, runbook GKE, danh sách nghiệm thu F01–F18 kèm kết
     quả, kịch bản demo.
     Bảng kết quả thực nghiệm và notebook phân tích.

15.2. Cấu trúc luận văn đề  xuất

  1. Giới thiệu: bối cảnh, vấn đề , mục tiêu, RQ1–RQ4, đóng góp, phạm vi.
  2. Cơ sở lý thuyết và công trình liên quan: observability (traces, logs, metrics,
     OpenTelemetry), RCA truyền thống, LLM agent và tool calling, RCA dùng LLM.
  3. Phương pháp đề  xuất: bộ  tương quan (mục 6), kiến trúc đa tác nhân (mục 7), cơ chế
     bằng chứng và kiểm tra citation.
```

<a id="trang-27"></a>

### Trang 27 - Luận văn; việc cần làm tuần 0

```text
4. Thiết kế  và triển khai hệ  thống: kiến trúc, dữ liệu, API, giao diện, GKE, bảo mật, chi phí,
     nghiệm thu chức năng.
  5. Thực nghiệm và đánh giá: kịch bản, giao thức đánh giá, kết quả RQ1–RQ4, phân tích
     ca sai, mối đe dọa đến tính hợp lệ .
  6. Kết luận và hướng phát triển.

Phần mối đe dọa đến tính hợp lệ cần nêu: chỉ có một ứng dụng demo; lỗi được bơm nhân
tạo; số  ca nhỏ; LLM không tất định; người chấm cơ chế  cũng là tác giả.

16. Việc cần làm ngay – tuần 0 (30/11–06/12/2026)

Mọi việc dưới đây đều kiểm tra giả định. Nếu một việc thất bại thì sửa kế  hoạch trước khi
viết code.

     Mở Billing: ghi loại credit, số  dư, ngày hết hạn, dịch vụ được áp dụng, quota vCPU của
     region.
     Đặt budget alert 25/50/75/90%.
     Chọn region (asia-southeast1 gần hơn, us-central1 rẻ hơn khoảng 20%); tạo cụm
     Autopilot có Dataplane V2.
     Cài chart OpenTelemetry Demo, khóa phiên bản; ghi lại requests thật của mọi pod sau
     admission.
     Thử OpenSearch với allow_mmap=false; xác nhận logs và traces đều vào được và truy
     vấn được.
     Kiểm tra tỉ lệ  log có trace_id/span_id theo từng service. Số  này quyết định mức
     L1/L2/L3 dùng nhiều hay ít.
     Bật lần lượt 10 cờ lỗi; ghi biểu hiện thấy được trong trace/log/metric/events.
     Quét dữ liệu tìm chuỗi lộ  tên cờ.
     Tạo API key Groq và OpenRouter; gọi thử tool calling với                    openai/gpt-oss-120b            ; ghi
     giới hạn request/phút, token/phút, token/ngày thấy được trong console.
     Thử 2–3 model        :free     của OpenRouter với cùng bài test tool calling + JSON schema;
     chọn một model.
     Kiểm tra Docker trên máy; nếu không được thì cấu hình Cloud Build + Artifact
     Registry.
     Hỏi thầy hướng dẫn: ngày nộp, ngày bảo vệ , yêu cầu về  phần thực nghiệm; cập nhật lại
     lịch mục 13.
     Xem pilot DepGraph-RCA-thuc-nghiem: liệt kê adapter/parser tái dùng được và các
     giả định riêng cho Payment cần bỏ.
```

<a id="trang-28"></a>

### Trang 28 - Tài liệu tham khảo

```text
17. Tài liệu tham khảo

Tài liệu kỹ  thuật (giữ từ bản cũ; giá GKE đã tra lại ngày 27/11/2026):

     GKE pricing
     GKE Autopilot overview
     Autopilot security constraints
     OpenTelemetry Demo Helm chart
     OpenTelemetry Demo feature flags
     Kubernetes port-forward
     LangGraph
     Groq tool use · Groq models · Groq rate limits
     OpenRouter limits · OpenRouter free router
     pgvector · multilingual-e5-small
     Drain3 (log template mining)
     Alertmanager configuration

Công trình nghiên cứu cần tìm bản gốc và kiểm tra trước khi trích dẫn: MicroRCA
(2020); MicroRank (2021); TraceRCA (2021); Eadro (ICSE 2023); Nezha (ESEC/FSE 2023);
RCACopilot (EuroSys 2024); RCAgent (CIKM 2024); OpenRCA (ICLR 2025); RCAEval
(2025).
```


### Liên kết gốc trong PDF

Các liên kết dưới đây được lấy từ annotation trang 16/28, chưa mở để xác minh nội dung:

- [GKE pricing](https://cloud.google.com/kubernetes-engine/pricing)
- [GKE Autopilot overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview)
- [Autopilot security constraints](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-security)
- [OpenTelemetry Demo Helm chart](https://opentelemetry.io/docs/platforms/kubernetes/helm/demo/)
- [OpenTelemetry Demo feature flags](https://opentelemetry.io/docs/demo/feature-flags/)
- [Kubernetes port-forward](https://kubernetes.io/docs/tasks/access-application-cluster/port-forward-access-application-cluster/)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [Groq tool use](https://console.groq.com/docs/tool-use/overview)
- [Groq models](https://console.groq.com/docs/models)
- [Groq rate limits](https://console.groq.com/docs/rate-limits)
- [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits)
- [OpenRouter free router](https://openrouter.ai/docs/guides/routing/routers/free-router)
- [pgvector](https://github.com/pgvector/pgvector)
- [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small)
- [Drain3](https://github.com/logpai/Drain3)
- [Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/)

<a id="ra-soat"></a>

## B. Đề xuất rà soát trước triển khai

**Trạng thái: đề xuất, chưa được thống nhất.** Phần A vẫn giữ yêu cầu gốc, kể cả các điểm mâu thuẫn. Các nhận xét dưới đây dựa trên PDF và môi trường cục bộ; không phải kết quả thực nghiệm hoặc xác minh dịch vụ bên ngoài. Thứ tự RVS là mã theo dõi, không thay thế các mã R1-R12 của PDF.

### RVS-01 - Tách phát triển khỏi test, không chỉnh theo kết quả test

**Nội dung gốc:** mục 6.4 chỉ cho chỉnh trọng số trên hai kịch bản dev; mục 10 chia kịch bản 1-2 vào dev, 3-10 vào test. Tuy nhiên, lịch tuần 2 dùng cả 10 snapshot đầu để so B1/B0 rồi “xem lại điểm”; tuần 4 chạy Full/B3 trên cả 10 snapshot; tuần 6 chạy vòng 1 và tuần 7 phân tích ca sai, sửa dev rồi chạy vòng cuối. Mục 11.3 chỉ giới hạn thời điểm chỉnh trước khóa tuần 7, chưa cấm dùng thông tin thu từ test trước mốc đó.

**Rủi ro:** dù chỉ sửa file/prompt bằng dữ liệu dev, quyết định sửa dựa trên việc xem lỗi hay điểm test vẫn làm rò rỉ test. Năm lần chạy cùng kịch bản không được chia một phần vào dev và phần còn lại vào test.

**Đề xuất:** giữ split theo kịch bản: 10 ca dev, 40 ca test; tất cả phiên bản/thời điểm của một kịch bản theo cùng split. Chuyển các vòng hiệu chỉnh, chọn prompt, trọng số, ngưỡng, model, cấu hình và tiêu chí G1/G2 sang dev. B1 tốt hơn B0 trên dev là mục tiêu kiểm tra, không phải lý do sửa theo điểm test. Không mở nhãn, đọc báo cáo lỗi hay xem điểm test trong phát triển. Đóng băng phiên bản code, prompt, schema, công thức, ngưỡng, rubric, model, sampling seed và cách chấm trước lần đánh giá test cuối. Chạy mọi cấu hình trên cùng 40 ca test với manifest đã khóa; sau đó chỉ phân tích và báo cáo trung thực.

Nếu phát hiện lỗi thực thi cần sửa sau khi mở test, ghi rõ lỗi và mọi thay đổi, giữ kết quả cũ và chạy lại đầy đủ. Việc chạy lại không khiến test đã lộ trở lại thành tập độc lập: kết quả sau sửa phải ghi là thăm dò hoặc dùng một tập giữ lại độc lập mới. Không dùng test để chỉnh prompt/trọng số/ngưỡng ở bất kỳ thời điểm nào.

**Chốt trước:** thu dữ liệu/thiết kế eval và cổng G1. Cần sửa riêng mục 11.3 và lịch tuần 2/4/6/7 nếu đề xuất được chấp nhận.

### RVS-02 - Đồng bộ cửa sổ B/W với quy trình thu ca

**Nội dung gốc:** mục 6.1 đặt W = [thời điểm cảnh báo/báo cáo - 15 phút, + 5 phút], dài 20 phút; B cùng độ dài và kết thúc 10 phút trước khi W bắt đầu. Mục 10.1 chỉ yêu cầu ít nhất 20 phút bình thường, bật lỗi 10 phút, hồi phục 10 phút. Script up ở mục 9.6 chỉ đợi 5 phút trước smoke.

**Rủi ro:** nếu mốc báo cáo trùng lúc bật lỗi t0, W = [t0-15, t0+5] còn B = [t0-45, t0-25]. Thu 20 phút trước lỗi không có đủ B, W cũng chứa 15 phút bình thường và chỉ 5 phút lỗi. Smoke sau 5 phút không đủ điều kiện thu một ca đánh giá.

**Đề xuất nhỏ nhất cho bộ thí nghiệm:** tận dụng khả năng nhập khoảng khác trong mục 6.1; đặt W = [t0, t0+10 phút], B = [t0-20 phút, t0-10 phút]. B/W đều dài 10 phút, cách nhau 10 phút, phù hợp yêu cầu chạy bình thường tối thiểu 20 phút và lỗi 10 phút hiện có. Giữ hồi phục [t0+10, t0+20]; xuất cả khoảng [t0-20, t0+20] cho mọi nguồn. Thời gian hồi phục không dùng để thay đổi đáp án hay bổ sung dữ liệu ngoài phạm vi mà phương pháp được phép xem. Đây là cấu hình thí nghiệm đề xuất, không âm thầm sửa cửa sổ mặc định của sản phẩm.

Nếu giữ W mặc định và báo cáo tại t0 thì phải thu ít nhất 45 phút trước t0. Cần chọn một phương án trước thu dữ liệu, lưu t0, thời điểm báo cáo, W/B, UTC, biên khoảng [start,end), độ trễ nạp dữ liệu và sampling seed trong manifest. Kiểm tra đủ traces/logs/metrics/events cho cả B và W; B có bất thường phải có cờ cảnh báo, không coi dữ liệu thiếu là giá trị 0. Tối đa 500 traces cần quy tắc chọn xác định khi số trace ưu tiên cũng vượt trần. Phải reset cờ/trạng thái cache, tải và xác nhận hệ thống hồi phục giữa các ca, nhất là ca rò bộ nhớ/hàng đợi.

**Chốt trước:** inject/export snapshot và test adapter.

### RVS-03 - ID hợp lệ khác với bằng chứng hỗ trợ kết luận

**Nội dung gốc:** mục 7.1 kiểm schema, ID tồn tại, đúng phiên và cửa sổ; mục 8.2 yêu cầu root_cause/propagation có evidence_ids; F02 kiểm ID mở được. Mục 11.2 đã tách citation hợp lệ (tự động) và phát biểu không căn cứ (chấm tay). Hai chỉ số này cần được giữ riêng.

**Đề xuất:** gọi bước code là kiểm tính toàn vẹn citation, không tuyên bố nó chứng minh đúng nguyên nhân. Kiểm tra dữ liệu gốc có thực sự ủng hộ từng phát biểu bằng rubric supports/refutes/inconclusive, chấm mù theo mẫu đã chọn trước; một ID tồn tại nhưng không liên quan vẫn là phát biểu không căn cứ. Quy tắc hai bằng chứng từ hai nguồn phải truy về hai nguồn telemetry thực: một log và template của chính log đó, hoặc ev:corr và span đã dùng để tính điểm, không mặc nhiên là hai chứng cứ độc lập. Ghi lineage từ template/metric/corr về dữ liệu và truy vấn gốc.

Làm rõ “trong cửa sổ”: bằng chứng đối chiếu baseline phải được phép thuộc B; bằng chứng sự cố thuộc W; metric có khoảng truy vấn, context có query time, corr là dữ liệu suy ra nên không thể ép mọi ID có một event time trong W. Lưu phạm vi và thời gian theo loại; thiếu dữ liệu/không đủ chứng cứ thì ghi gaps/partial, không ép kết luận. L3 chỉ là gợi ý theo thời gian; đồ thị lời gọi và kho telemetry mất kết nối không tự chứng minh lỗi ứng dụng.

**Chốt trước:** schema Evidence/Report, validator, F02 và rubric RQ4. A3 bỏ validator nhưng vẫn cần lưu báo cáo thô và đánh giá cả ID sai lẫn phát biểu không được hỗ trợ; tỷ lệ ID hợp lệ phải quy định trường hợp không có ID, không tự tính thành 100%.

### RVS-04 - Nhãn ground truth phải xác định trước và tách khỏi agent

**Nội dung gốc:** mục 10.1 ghi ground_truth.json gồm service, cơ chế, thời điểm ở thư mục agent không truy cập. Kịch bản 3 nhãn là checkout do địa chỉ payment sai; kịch bản 8 ghi “Kafka/consumer”; kịch bản 9 là cart không sẵn sàng; kịch bản 10 không có service lỗi, nguyên nhân là tải tăng.

**Đề xuất:** trước thu dữ liệu, định nghĩa nhãn có case ID, scenario ID/split, lần lặp, mức tải, nguyên nhân/cơ chế, service chuẩn hoặc loại nguyên nhân không thuộc một service, resource nếu có, thời điểm bật/tắt, W/B, chart/image digest và bằng chứng xác nhận lỗi đã bơm có hiệu lực. Lưu manifest kiểm soát bơm lỗi riêng; dữ liệu đưa cho phương pháp được che tên cờ/nhãn như mục 10.2. Không đổi nhãn sau khi xem dự đoán; ca lỗi bơm không hiệu lực phải được loại/thu lại theo quy tắc định trước và có nhật ký.

Chốt cụ thể service nào là ground truth của ca 8 trên phiên bản đã khóa, không để chuỗi “Kafka/consumer” mơ hồ; nếu cho tập nhiều đáp án hợp lệ thì định nghĩa tập trước. Chuẩn hóa alias product-catalog/productcatalog và tên service thực của telemetry. Giữ distinction của ca 3: checkout là nguồn cấu hình sai, payment là đích bị gọi không tới. Ca 9 cần ánh xạ pod/resource về cart. Ca 10 là “quá tải, không có service lỗi”, khác với “không biết nguyên nhân” hoặc “không có sự cố”; không gán load generator thành service đáp án vì nó đã bị loại khỏi ứng viên.

**Chốt trước:** dữ liệu và evaluator, không chỉ trước khi chấm kết quả cuối.

### RVS-05 - Đầu ra chung đủ để tính AC@1/AC@3/Avg@5

**Nội dung gốc:** tương quan trả Top-5, nhưng schema báo cáo mục 8.2 chỉ có root_cause đơn lẻ và alternatives là giả thuyết đã loại. B0 mô tả chọn một service; các cấu hình có LLM chưa có danh sách dự đoán xếp hạng. Vì vậy không thể suy AC@3 hoặc Avg@5 một cách công bằng từ báo cáo hiện tại.

**Đề xuất:** thống nhất đầu ra đánh giá của mọi cấu hình, gồm case/config/run ID, phiên bản, trạng thái và danh sách tối đa 5 ứng viên nguyên nhân theo thứ tự; mỗi ứng viên có service ID chuẩn hoặc loại không có service lỗi, cơ chế, evidence_ids khi phương pháp sinh bằng chứng. root_cause khớp ứng viên hạng 1. Định nghĩa tie-break xác định cho B0/B1; B0 xuất thứ tự theo cùng luật đếm lỗi/p95 đã mô tả. Không lấy alternatives đã bác bỏ làm Top-3 và không mượn Top-5 của B1 thay cho dự đoán cuối của agent.

Evaluator chuẩn hóa alias, bỏ trùng ứng viên, kiểm tra thứ tự và lấy hit@k = 1 khi nhãn đúng nằm trong k ứng viên đầu. AC@k là tổng hit@k chia tổng số ca định trước; Avg@5 là trung bình AC@1 đến AC@5. Nếu chỉ trả một ứng viên thì dùng danh sách dài 1, không tự điền ứng viên từ nhãn. Chốt cách tính failed/partial/empty trước; đề xuất giữ mọi ca trong mẫu số, failed/empty là miss, partial vẫn chấm theo đầu ra hợp lệ đã có và báo tỷ lệ riêng.

Ca 10 cần biểu diễn riêng ứng viên “không có service lỗi” kèm cơ chế “quá tải”; chỉ hit khi đúng cả loại và cơ chế, tại thứ hạng tương ứng. Quy tắc này phải áp dụng nhất quán cho B0-B3, Full, A1-A3; ghi rõ giới hạn nếu baseline hiện tại không thể trả loại này. Giữ nguyên định nghĩa gốc ở phần A cho tới khi thống nhất schema và quy tắc chấm bổ sung.

**Chốt trước:** schema Report/ExperimentRun, baseline, script AC@k và thiết kế bảng kết quả.

### RVS-06 - Thống kê, độ lặp và báo cáo lỗi không được chọn sau khi xem test

**Nội dung gốc:** 40 ca test từ 8 kịch bản, mỗi kịch bản 5 lần thu; Full/B3 lại gọi LLM 3 lần trên mỗi ca. McNemar dùng dữ liệu ghép cặp theo ca; chấm mù cơ chế, nếu được chấm độc lập 20%; phát biểu không căn cứ chấm 10 báo cáo mỗi cấu hình.

**Đề xuất:** tách lần thu telemetry khỏi lần chạy LLM trên cùng snapshot. Không xem ba lần LLM là ba ca độc lập và không chọn lần đúng nhất. Quy định trước cách tổng hợp ba lần và lần/luật dùng cho so sánh ghép cặp. Báo cáo độ dao động như PDF, đồng thời nêu sự phụ thuộc giữa năm ca cùng kịch bản và giới hạn chỉ có tám kịch bản test; p-value trên 40 ca không chứng minh khả năng tổng quát hóa rộng.

Khóa rubric 0/1/2, cách làm mù, cách chọn 10 báo cáo/cấu hình, mẫu 20% chấm độc lập và sampling seed trước khi mở test. Ghi cả failed/partial/cancelled/interrupted, dữ liệu thiếu và các ca thay/thu lại, không bỏ ca sai để làm tăng AC. Báo kết quả toàn bộ cấu hình và độ khó, kể cả ca nhiễu. Tách thời gian suy luận live/record khỏi thời gian chạy replay và thời gian xếp hàng; token/chi phí thực tế thuộc lượt record gốc, không coi replay là chi phí suy luận bằng 0 của phương pháp.

**Chốt trước:** chạy đánh giá cuối và chuẩn bị rubric chấm.

### RVS-07 - Làm rõ B3, ngân sách và tính tương đương giữa cấu hình

**Nội dung gốc:** mục 7.3 liệt kê đúng 9 công cụ, không có công cụ gọi tương quan. B3 ở mục 11.1 lại có “cùng 9 công cụ” và “có công cụ gọi bộ tương quan”. Mục 11 yêu cầu cùng model/ngân sách, nhưng lớp LLM cho phép fallback sang model khác và các vai trò có trần output khác nhau.

**Đề xuất:** chọn rõ B3 được nhận cùng Top-5 đầu vào như Full, hoặc được cấp thêm công cụ tương quan và công bố tổng số công cụ thực. Không tự thêm công cụ thứ 10 mà vẫn ghi 9. Chốt cách tính chi phí/lượt công cụ của bước tương quan, retry, fallback và lần sửa báo cáo trong cùng trần 12 LLM/20 tool/60.000 input/5 phút. “Cùng ngân sách” là cùng mức trần tài nguyên thích hợp, không ép B2 một lượt phải gọi đủ 12 lần.

Khóa provider/model thực dùng khi đánh giá; nếu fallback đổi model thì ghi riêng/đánh dấu và dùng quy tắc định trước để giữ so sánh công bằng. Mọi lần lặp LLM phải là lượt record độc lập; replay cassette cũ không đo được độ dao động. Thiếu quota thì báo partial như F06, không tự gọi model trả phí. Tránh gọi lại công cụ đã hoàn tất sau fallback như F05 yêu cầu.

**Chốt trước:** B3, wrapper LLM và mọi so sánh RQ2/RQ3.

### RVS-08 - Tách giả định hạ tầng khỏi điều đã kiểm chứng

**Nội dung gốc:** PDF đã yêu cầu kiểm tra lại chart/cờ lỗi, requests thực, credit/quota, OpenSearch và tool calling ở tuần 0; công trình liên quan cũng ghi chưa tra bản gốc. Các dự toán giá/quota/model trong PDF không phải số đo môi trường hiện tại.

**Đề xuất:** giữ các mục này là điều kiện G0 chưa đạt; không tuyên bố sẵn sàng triển khai chỉ vì có Docker CLI hoặc đã viết tài liệu. Kết quả cục bộ cụ thể ở PROGRESS: có Python trong runtime Codex, chưa có môi trường repo; Docker daemon bị Access denied trong sandbox; chưa có gcloud/helm trên PATH. Chưa thấy pilot cũ trong cây dự án để kết luận khả năng tái sử dụng.

Trước phiên triển khai cần xác nhận ngày nộp/bảo vệ, đường dẫn pilot nếu có, phương án môi trường và các quyết định RVS liên quan. Trước khi tạo cloud/gọi API ở phiên được giao triển khai, kiểm tra nguồn chính thức và trạng thái tài khoản thật cho giá, quota, credit, chart/model; không đưa số dự toán cũ thành cam kết chi phí. Với quy tắc mạng, cần làm rõ cơ chế thực thi allowlist hai hostname LLM thay vì giả định một NetworkPolicy chuẩn tự hiểu tên miền. Không tự nâng billing, nạp tiền, đổi phạm vi hay bật hạ tầng trong phiên chuẩn bị tài liệu.

**Chốt trước:** G0; việc nghiên cứu tài liệu gốc thực hiện trước khi trích dẫn vào luận văn.

<a id="quyet-dinh"></a>
## C. Quyết định mặc định đang áp dụng (07/12/2026)

Các quyết định dưới đây được chọn làm mặc định khi sửa lỗi sau review ngày 07/12/2026, **trước khi có dữ liệu test**, để code chạy nhất quán. Chúng **chưa được giảng viên xác nhận** và không sửa PDF gốc. Mỗi mục ghi nơi đổi trong code; nếu giảng viên chọn khác, đổi tại đó, ghi lại vào PROGRESS và chạy lại toàn bộ thực nghiệm đã chạy.

### D-01 - B1 khi thiếu thành phần

**Vấn đề:** trước đây chỉ cần một service thiếu một thành phần (ví dụ không có span trong W, metric phương sai 0) là cả Top-5 rỗng. Ngay fixture demo cũng cho `ranking=[]`, nên AC@k của B1 sẽ bằng 0 và G1 không qua được.

**Mặc định:** khi đủ mọi thành phần, xếp theo `score` như cũ (`ranking_basis=all_components`). Khi thiếu, xếp tạm theo `partial_score` (`ranking_basis=available_components_only`):
- `partial_score` = tổng w_i × chuẩn hóa_i chỉ trên thành phần có dữ liệu, nhân (1 − λ·P_prop).
- Thành phần thiếu không được điền 0 và trọng số không bị chia lại.
- Mỗi mục trong ranking ghi `missing_components`.
- Service không có `partial_score` (không có span trong W nên thiếu E_own/P_prop) được đưa vào `unranked` kèm lý do.
- `score` của từng service vẫn là `null` khi thiếu, giữ đúng nguyên tắc không bịa dữ liệu.

Khi đánh giá, AC@k của B1 tính trên `ranking` và báo kèm tỉ lệ ca có `ranking_basis=available_components_only`.

**Đổi ở:** `shared/b1.py`, hàm `combine_components`.

### D-02 - Phân vai model và tính so sánh khi thực nghiệm

**Thiết kế hiện tại (nguồn sự thật là code, PDF 27/11 đã cũ ở điểm này):** Coordinator dùng Gemini, Trace Analyst và Logs/Context Analyst dùng Groq `openai/gpt-oss-120b`, Synthesizer dùng OpenRouter `nvidia/nemotron-3.5-super-vl:free`. Đây là mặc định `demo_mixed`.

**Điểm cần chốt trước thực nghiệm:** nếu Full dùng ba model còn B2/B3 dùng một model, khác biệt kết quả có thể do model chứ không do kiến trúc. Có thể chọn một trong hai cách:
- B2/B3 dùng cùng phân vai provider như Full; hoặc
- mọi cấu hình cùng chạy `CLOUDRCA_LLM_PROFILE=single_groq` (mọi vai trò dùng Groq `openai/gpt-oss-120b`).

Phân vai hiện tại vẫn là mặc định của hệ thống. `/api/health` trả `llm_profile` để biết phiên đang dùng cấu hình nào.

**Đổi ở:** `backend/config.py` (trường `llm_profile`), `backend/llm.py` (`ModelCalls.ask`).

### D-03 - F05: không tự chuyển provider

**Thiết kế hiện tại:** giữ chính sách đã có từ 03/12/2026: retry cùng provider khi gặp 5xx/timeout (tối đa 2 lần), dừng ngay khi 429/402 và trả partial (F06). Không tự chuyển sang OpenRouter, để tránh phí và tránh đổi model giữa phiên làm hỏng D-02.

F05 trong PDF cũ yêu cầu chuyển OpenRouter; acceptance cần ghi F05 theo chính sách hiện tại. Nếu bắt buộc fallback, phải ghi rõ trong ExperimentRun những ca có đổi model và loại hoặc tách các ca đó khi so sánh.

**Đổi ở:** `backend/llm.py`, nhánh xử lý mã lỗi trong `ModelCalls.ask`.

**Sửa đổi 08/12/2026 (theo yêu cầu của thao):** chỉ trong profile `demo_mixed`, khi vai trò chạy trên Gemini / OpenRouter key 1 / OpenRouter key 2 lỗi (5xx, timeout, 429, 402, thiếu key/model, hết trần 2 lượt của key, JSON không tách được) thì gọi lại đúng vai trò đó một lần bằng Groq `openai/gpt-oss-120b`, vẫn qua lớp che dữ liệu/chặn nhãn và vẫn tính trần 12 lượt/60 KB. Không fallback khi lỗi an ninh (lộ key, lộ nhãn), hết trần phiên (lượt/byte/thời gian/tool) hoặc lỗi Groq. Mỗi lần fallback ghi `fallback_from` trong usage/cassette, `budget.llm_fallbacks` và gap `llm_fallback:<role>:<provider>->groq` trong báo cáo; hàng eval có cột `llm_fallbacks`. Profile `single_groq` (thực nghiệm) giữ nguyên chính sách cũ: không fallback.

### D-04 - Hạ tầng

**Mặc định:** dùng cụm hiện có GKE Standard `depgraph-pilot`, namespace ứng dụng được điều tra là `depgraph-lab`, thay cho Autopilot/`cloudrca-lab` trong PDF. Hệ thống điều tra triển khai vào namespace riêng `cloudrca-app` khi lên cloud.

Ràng buộc 9.2 (OpenSearch mmap) không còn bắt buộc trên Standard. Chi phí mục 9.3 phải tính lại theo giá node Standard. NetworkPolicy chỉ có hiệu lực khi cụm bật network policy hoặc Dataplane V2. Nếu giữ Gemini cho demo, egress cần thêm `generativelanguage.googleapis.com`.

**Đổi ở:** `backend/agents.py` (`ToolInput.namespace`). Khi triển khai: values Helm và cấu hình `CLOUDRCA_DATABASE_HOSTS`.

### D-05 - Service bị loại khỏi danh sách ứng viên

**Mặc định:** loại `flagd`, `flagd-ui`, `loadgenerator` và `load-generator`. Tài liệu OTel Demo hiện gọi dịch vụ này là `load-generator`, còn bản cũ dùng `loadgenerator`. Cần đối chiếu với chart đã khóa ở G0.

**Đổi ở:** `shared/trace_stats.py`, hằng `EXCLUDED_SERVICES`.

### D-06 - Trạng thái completed/partial của phiên có LLM

**Mặc định:** phiên có LLM là `partial` khi:
- `root_cause` là null; hoặc
- agent dừng giữa chừng (`incomplete_reason`: quota, ngân sách, lỗi provider); hoặc
- validator đã xóa phát biểu do citation sai (`validation.claims_removed`).

Các gap chỉ mang tính thông tin (log không ghép được, chưa có thống kê cạnh W/B) vẫn hiện trong báo cáo nhưng không tự làm phiên thành partial. Phiên chỉ B1 giữ trạng thái theo `analyze_b1` như cũ.

**Đổi ở:** `backend/worker.py`, hàm `run_once`.

