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

Có hai hướng tự động hoá RCA chính, với điểm yếu ngược nhau. Các phương pháp **thống kê trên đồ thị gọi** (ví dụ MicroRank, TraceRCA) rẻ, tất định, cho thứ hạng nghi vấn, nhưng chỉ trả về một danh sách tên service, không giải thích cơ chế. Các mô hình **ngôn ngữ lớn** (LLM) có thể đọc log và viết lời giải thích tự nhiên như một kỹ sư, nhưng dễ "bịa" bằng chứng, nhầm tương quan với nhân quả, và tốn chi phí khi phải đọc toàn bộ telemetry.

Câu hỏi đặt ra cho khoá luận: liệu có thể kết hợp hai hướng, để heuristic đồ thị dẫn đường cho một agent LLM, và ép mọi kết luận của agent phải có bằng chứng kiểm chứng được, nhằm có kết quả tốt hơn từng hướng riêng lẻ hay không?

## 1.3. Mục tiêu

Khoá luận đặt ba mục tiêu:

1. **Xây dựng hệ thống** CloudRCA-Agent chạy được trên Kubernetes thật (GKE), gồm: bộ thu và đóng băng dữ liệu sự cố, heuristic xếp hạng trên đồ thị gọi, hệ multi-agent LLM chỉ đọc, validator bằng chứng, giao diện web và cơ sở dữ liệu lưu báo cáo.
2. **Đảm bảo an toàn và kiểm chứng được:** agent chỉ có công cụ đọc, không có quyền sửa tài nguyên, không đọc Secret; mỗi phát biểu trong báo cáo phải gắn mã bằng chứng tồn tại thật.
3. **Đánh giá trung thực** hệ thống so với các baseline, bằng một quy trình thực nghiệm chốt trước (tiêu chí dữ liệu, cấu hình, tập kiểm thử) để kết quả không bị thổi phồng.

## 1.4. Câu hỏi nghiên cứu

Ba câu hỏi nghiên cứu được đặt từ khi lập kế hoạch, trước khi có kết quả thực nghiệm, và được giữ nguyên:

- **RQ1.** Heuristic xếp hạng tất định trên đồ thị gọi (B1) có định vị service gốc tốt hơn cách đếm span lỗi đơn giản (B0) không?
- **RQ2.** Một hệ multi-agent LLM có bộ định tuyến, dẫn đường bởi đồ thị và có kiểm chứng (Full-Routed), có định vị tốt hơn việc gọi LLM một lượt trên bản tóm tắt telemetry (B2) không?
- **RQ3.** Báo cáo của agent có bám bằng chứng không: bao nhiêu phát biểu bị validator gỡ, trích dẫn có hợp lệ không, và chuỗi lan truyền có khớp cạnh gọi thật không?

Vì Full-Routed dùng B1 làm điểm xuất phát, khoá luận cũng báo cáo so sánh Full-Routed với B1.

## 1.5. Phạm vi và giới hạn

- **Hệ thống đích:** OpenTelemetry Demo, một ứng dụng thương mại điện tử mẫu khoảng 15 service, chạy trên một cụm GKE Standard 2 node.
- **Loại sự cố:** lỗi được gây có chủ đích qua cờ tính năng (feature flag) của demo và qua lệnh kubectl (thu nhỏ về 0 bản sao, giới hạn CPU, giới hạn bộ nhớ). Không xét lỗi mạng giữa các node, lỗi phần cứng hay sự cố nhiều nguyên nhân đồng thời.
- **Đầu ra:** service gốc (thứ hạng Top-5), cơ chế, chuỗi lan truyền, giả thuyết thay thế, khoảng trống dữ liệu và bước tiếp theo. Không tự động khắc phục.
- **LLM:** một mô hình (`openai/gpt-oss-120b` qua Groq, gói miễn phí giới hạn khoảng 200.000 token/ngày). Giới hạn quota quyết định số lần chạy.
- **Quy mô đánh giá:** 9 ca kiểm thử hợp lệ chia thành ba tập (test, test2, test3) cùng 2 ca phát triển. Kết quả mang tính chỉ báo, không có kiểm định thống kê.

## 1.6. Đóng góp

1. Một hệ thống RCA chạy trên Kubernetes thật, với quy trình gây lỗi, thu và đóng băng dữ liệu có thể tái lập.
2. Một kiến trúc trong đó LLM chỉ đọc snapshot đóng băng qua 10 công cụ chỉ đọc, được dẫn đường bởi heuristic đồ thị, và mọi kết luận phải trích evidence ID.
3. Một validator tất định (không dùng LLM) kiểm trích dẫn, cửa sổ thời gian, chiều của metric so với baseline, và sự nhất quán của chuỗi lan truyền với đồ thị gọi quan sát được.
4. Một đánh giá có kiểm soát trên nhiều nhóm lỗi, cho thấy ưu thế của heuristic đồ thị và của LLM đảo chiều theo loại lỗi, và agent dẫn đường bởi heuristic thừa hưởng điểm mù của heuristic; cùng một ablation không tốn token về vai trò của validator.
5. Một phiên bản cải tiến (Full-Routed-v3) xuất phát từ phân tích lỗi, được đóng băng trước khi thu dữ liệu kiểm thử mới.

## 1.7. Bố cục khoá luận

- **Chương 2** trình bày cơ sở lý thuyết: microservice, observability, Kubernetes, các phương pháp RCA truyền thống, LLM và agent cho RCA, và các bộ đánh giá.
- **Chương 3** mô tả thiết kế hệ thống: kiến trúc, snapshot và bằng chứng, các cấu hình B0, B1, B2, agent Full-Routed, validator, các phiên bản v2 và v3.
- **Chương 4** trình bày triển khai trên Google Cloud: đóng gói, Helm, bảo mật, vận hành.
- **Chương 5** mô tả phương pháp thực nghiệm và trình bày kết quả, trả lời các câu hỏi nghiên cứu, phân tích lỗi và các mối đe doạ tính hợp lệ.
- **Chương 6** kết luận và nêu hướng phát triển.
