# CHƯƠNG 1. GIỚI THIỆU

## 1.1. Bối cảnh

Kiến trúc microservice chia một ứng dụng thành nhiều service nhỏ, mỗi service được phát triển, triển khai và mở rộng độc lập, giao tiếp với nhau qua mạng bằng HTTP hoặc gRPC. Cách chia này giúp các nhóm phát triển làm việc song song và mở rộng từng phần theo tải, nhưng làm cho việc vận hành phức tạp hơn nhiều. Một yêu cầu của người dùng, chẳng hạn bấm nút "thanh toán" trên một trang thương mại điện tử, có thể đi qua frontend, dịch vụ giỏ hàng, dịch vụ thanh toán, dịch vụ vận chuyển và dịch vụ email. Khi một service trong chuỗi đó gặp sự cố, lỗi không dừng tại chỗ mà lan ngược lên các service gọi nó: bên gọi nhận lỗi, ghi log lỗi, trả lỗi cho bên gọi tiếp theo, và cuối cùng người dùng thấy một trang báo lỗi.

Các hệ thống hiện đại thường chạy trên Kubernetes, nơi mỗi service là một hoặc nhiều pod có thể bị khởi động lại, bị giới hạn CPU và bộ nhớ, hoặc bị thu nhỏ về 0 bản sao. Ngoài lỗi do mã nguồn, sự cố còn có thể đến từ cấu hình sai, thiếu tài nguyên, hoặc chính nền tảng điều phối.

Để quan sát hệ thống, người ta thu thập ba loại tín hiệu chính, thường gọi là ba trụ cột của observability: **trace phân tán** (đường đi của một yêu cầu qua các service), **log** (thông điệp do service ghi ra) và **metric** (chuỗi số đo theo thời gian như CPU, bộ nhớ, độ trễ). Trên Kubernetes còn có thêm **sự kiện** (event) như pod bị khởi động lại hay không đạt kiểm tra sức khoẻ. Dự án OpenTelemetry chuẩn hoá cách thu các tín hiệu này. Tuy nhiên, có đủ dữ liệu không có nghĩa là tìm ra nguyên nhân dễ dàng: lượng dữ liệu trong một sự cố rất lớn, và các tín hiệu thường mâu thuẫn hoặc gây hiểu lầm.

## 1.2. Vấn đề

**Phân tích nguyên nhân gốc** (Root Cause Analysis, RCA) là việc xác định service, và lý tưởng là cơ chế, đã gây ra sự cố. Trong thực tế, đây là bước tốn thời gian nhất của quá trình xử lý sự cố. Ba khó khăn chính là:

1. **Service báo nhiều lỗi nhất thường không phải gốc.** Lỗi lan ngược theo chuỗi gọi, nên frontend thường có nhiều span lỗi nhất dù bản thân nó hoàn toàn bình thường.
2. **Service gốc có thể "im lặng".** Một service bị crash hoặc bị thu nhỏ về 0 bản sao không ghi trace hay log nào trong lúc sự cố; chỉ bên gọi nó có lỗi.
3. **Lỗi không phải lúc nào cũng là lỗi trả về.** Bão hoà CPU, rò bộ nhớ hay tranh chấp khoá cơ sở dữ liệu làm service chậm đi mà không sinh span lỗi nào.

Có hai hướng tự động hoá RCA chính, với điểm yếu ngược nhau. Các phương pháp **thống kê trên đồ thị phụ thuộc** (ví dụ MicroRank, TraceRCA) rẻ, tất định, cho thứ hạng nghi vấn, nhưng chỉ trả về một danh sách tên service, không giải thích cơ chế. Các mô hình **ngôn ngữ lớn** (LLM) có thể đọc log và viết lời giải thích tự nhiên như một kỹ sư, nhưng dễ "bịa" bằng chứng, nhầm tương quan với nhân quả, và tốn chi phí khi phải đọc toàn bộ telemetry.

Câu hỏi đặt ra cho đề tài: liệu có thể kết hợp hai hướng, để heuristic đồ thị dẫn đường cho một agent LLM, và ép mọi kết luận của agent phải có bằng chứng kiểm chứng được, nhằm có kết quả tốt hơn từng hướng riêng lẻ hay không?

## 1.3. Mục tiêu

Đề tài đặt ba mục tiêu:

1. **Xây dựng hệ thống** CloudRCA-Agent chạy được trên Kubernetes thật (GKE), gồm: bộ thu và đóng băng dữ liệu sự cố, heuristic xếp hạng trên đồ thị phụ thuộc, hệ multi-agent LLM chỉ đọc, validator bằng chứng, giao diện web và cơ sở dữ liệu lưu báo cáo.
2. **Đảm bảo an toàn và kiểm chứng được:** agent chỉ có công cụ đọc, không có quyền sửa tài nguyên, không đọc Secret; mỗi phát biểu trong báo cáo phải gắn mã bằng chứng tồn tại thật.
3. **Đánh giá trung thực** hệ thống so với các baseline, bằng một quy trình thực nghiệm chốt trước (tiêu chí dữ liệu, cấu hình, tập kiểm thử) để kết quả không bị thổi phồng.

## 1.4. Câu hỏi nghiên cứu

Ba câu hỏi nghiên cứu được đặt từ khi lập kế hoạch, trước khi có kết quả thực nghiệm, và được giữ nguyên:

- **RQ1.** Heuristic xếp hạng tất định trên đồ thị phụ thuộc (B1) có định vị service gốc tốt hơn cách đếm span lỗi đơn giản (B0) không?
- **RQ2.** Một hệ multi-agent LLM có bộ định tuyến, dẫn đường bởi đồ thị và có kiểm chứng (Full-Routed), có định vị tốt hơn việc gọi LLM một lượt trên bản tóm tắt telemetry (B2) không?
- **RQ3.** Báo cáo của agent có bám bằng chứng không: bao nhiêu phát biểu bị validator gỡ, trích dẫn có hợp lệ không, và chuỗi lan truyền có khớp cạnh gọi thật không?

Vì Full-Routed dùng B1 làm điểm xuất phát, đề tài cũng báo cáo so sánh Full-Routed với B1.

## 1.5. Phạm vi và giới hạn

- **Hệ thống đích:** OpenTelemetry Demo, một ứng dụng thương mại điện tử mẫu khoảng 15 service, chạy trên một cụm GKE Standard 2 node.
- **Loại sự cố:** lỗi được gây có chủ đích qua cờ tính năng (feature flag) của demo và qua lệnh kubectl (thu nhỏ về 0 bản sao, giới hạn CPU, giới hạn bộ nhớ). Không xét lỗi mạng giữa các node, lỗi phần cứng hay sự cố nhiều nguyên nhân đồng thời.
- **Đầu ra:** service gốc (thứ hạng Top-5), cơ chế, chuỗi lan truyền, giả thuyết thay thế, khoảng trống dữ liệu và bước tiếp theo. Không tự động khắc phục.
- **LLM:** một mô hình (`openai/gpt-oss-120b` qua Groq, gói miễn phí giới hạn khoảng 200.000 token/ngày). Giới hạn quota quyết định số lần chạy.
- **Quy mô đánh giá:** 9 ca kiểm thử hợp lệ chia thành ba tập (test, test2, test3) cùng 2 ca phát triển. Kết quả mang tính chỉ báo, không có kiểm định thống kê.

## 1.6. Đóng góp của đề tài

**Phần kế thừa.** Đề tài dùng lại các thành phần có sẵn: ứng dụng OpenTelemetry Demo cùng bộ sinh tải và các cờ lỗi của nó; OpenTelemetry Collector, Jaeger, OpenSearch, Prometheus và Grafana đi kèm demo; nền tảng GKE; mô hình `openai/gpt-oss-120b` qua Groq; và các thư viện mã nguồn mở như Drain3, FastAPI, Next.js, Pydantic. Ý tưởng chấm điểm trên đồ thị phụ thuộc và dùng agent LLM cho RCA đã có trong các công trình ở Chương 2.

**Phần đề tài xây dựng**, kèm bằng chứng định lượng:

1. **Hệ thống CloudRCA-Agent hoàn chỉnh:** bộ thu và đóng băng snapshot với evidence ID, heuristic B1, hệ multi-agent chỉ đọc qua 10 công cụ, Validator, API, worker, giao diện web và bộ đánh giá. Mã nguồn có 319 kiểm thử tự động (317 đạt, 2 bỏ qua có chủ đích).
2. **Validator tất định, không dùng LLM:** trên 8 ca, tỉ lệ phát biểu thiếu căn cứ giảm từ 46% trong bản nháp xuống 0% trong báo cáo cuối; tỉ lệ trích dẫn hợp lệ 1,00 trên mọi tập.
3. **Full-Routed-v3 xuất phát từ phân tích lỗi:** trên tập test3 thu sau khi đóng băng, AC@1 tăng từ 0,33 (B1) lên 0,67 và AC@3 đạt 1,00, cho kết quả giống hệt nhau ở cả 2 lần chạy; v3 tìm được service im lặng mà B1 bỏ sót, nhưng mới ngang chứ chưa vượt LLM một lượt (B2).
4. **Khung thực nghiệm chốt trước:** tiêu chí hợp lệ commit trước khi thu, ba tag đóng băng, mỗi tập kiểm thử chạy một lần; 9 ca kiểm thử hợp lệ (cộng 2 ca phát triển), 4 ca bị loại công khai sau khi thu và 1 ca bị loại ở bước thử nhanh, không nới ngưỡng.
5. **Triển khai an toàn trên GKE:** quyền Kubernetes chỉ đọc kiểm tự động 17/17 trường hợp đúng kỳ vọng, NetworkPolicy chặn mặc định, container không root; bật lại cụm từ 0 node trong 5,5 phút mà dữ liệu còn nguyên.

Ngoài ra, đề tài báo cáo nguyên vẹn một kết quả âm: trên dữ liệu này, agent nhiều bước chưa định vị tốt hơn một lượt gọi LLM.

## 1.7. Bố cục báo cáo

- **Chương 2** trình bày cơ sở lý thuyết: microservice, observability, Kubernetes, các phương pháp RCA truyền thống, LLM và agent cho RCA, và các bộ đánh giá.
- **Chương 3** mô tả thiết kế hệ thống: kiến trúc, snapshot và bằng chứng, các cấu hình B0, B1, B2, agent Full-Routed, validator, các phiên bản v2 và v3.
- **Chương 4** trình bày triển khai trên Google Cloud: đóng gói, Helm, bảo mật, vận hành.
- **Chương 5** mô tả phương pháp thực nghiệm và trình bày kết quả, trả lời các câu hỏi nghiên cứu, phân tích lỗi và các mối đe doạ tính hợp lệ.
- **Chương 6** kết luận và nêu hướng phát triển.
