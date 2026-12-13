# CHƯƠNG 6. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 6.1. Kết quả đạt được

Đề tài đã xây dựng và đánh giá CloudRCA-Agent, một hệ thống phân tích nguyên nhân gốc sự cố microservice kết hợp heuristic đồ thị và agent LLM, chạy trên Kubernetes thật. Xếp theo mức độ được dữ liệu ủng hộ, có ba đóng góp:

1. **Đường ống telemetry và hệ thống chạy an toàn trên GKE:** thu và đóng băng telemetry từ bốn nguồn thành snapshot có evidence ID, xếp hạng tất định B1, hệ multi-agent chỉ đọc, API, worker, web và cơ sở dữ liệu, với hơn 300 kiểm thử tự động. Ứng dụng được cài bằng Helm (image v0.2.0 có sẵn snapshot của 15 ca đã thu và trang kết quả thực nghiệm); quyền Kubernetes chỉ đọc đã kiểm 17/17 trường hợp, NetworkPolicy chặn mặc định, container không chạy root, bí mật ngoài Git, dữ liệu còn nguyên qua việc tắt và bật lại cụm; dữ liệu thực nghiệm và bản sao lưu cơ sở dữ liệu nằm trong một bucket GCS riêng tư.
2. **Validator tất định, dùng được cho mọi cách sinh báo cáo.** Validator gỡ trung bình 46% phát biểu trong bản nháp của agent và 39–50% phát biểu của LLM một lượt; mọi bản nháp của agent đều có phát biểu bị gỡ. Báo cáo cuối có trích dẫn hợp lệ 1,00. Validator bảo đảm phát biểu có căn cứ, không bảo đảm nguyên nhân đúng.
3. **Một khung đánh giá chốt trước và trung thực:**
   - tiêu chí hợp lệ chốt trước khi thu;
   - cấu hình đóng băng bằng tag trước mỗi tập kiểm thử, mỗi tập chạy một lần;
   - 5/20 ca bị loại theo tiêu chí mà không nới ngưỡng;
   - ablation validator không tốn token;
   - mọi kết quả, kể cả kết quả thua, được báo cáo.

Phát hiện thực tiễn: ưu thế của heuristic đồ thị và của LLM đảo chiều theo loại lỗi. Heuristic đúng với lỗi lộ thành span lỗi tự sinh nhưng mù với service im lặng và lỗi tài nguyên; LLM đọc thẳng telemetry thì ngược lại. Một agent chỉ kiểm giả thuyết của heuristic sẽ thừa hưởng điểm mù của heuristic.

Về câu hỏi nghiên cứu: B1 tốt hơn B0 với một nhóm lỗi (RQ1, có xu hướng, chưa có ý nghĩa thống kê); hệ multi-agent định vị tốt hơn LLM một lượt (RQ2) **đã được kiểm, có xu hướng ủng hộ v3 nhưng chưa được xác nhận**: Full-Routed thua B2 trên 6 ca (AC@1 0,33 so với 0,67, khoảng 3,3 lần token); v3, thiết kế sau khi xem test2, ngang B2 trên 3 ca test3 và đúng 4/4 ca test4 so với 1/4 của B2, gộp 7 ca mới là 6/7 so với 3/7 (McNemar p = 0,25), với khoảng 3 lần token, và ưu thế chủ yếu đến từ danh sách ứng viên bất thường tất định; báo cáo bám bằng chứng khi có validator (RQ3, có, theo nghĩa trích dẫn hợp lệ).

## 6.2. Hạn chế

- **Quy mô nhỏ:** 15 ca hợp lệ (2 dev, 13 kiểm thử) trên một hệ thống, mỗi ca chạy một lần; kiểm định McNemar cho mọi so sánh cặp đều không có ý nghĩa (nhỏ nhất p = 0,125 cho v3 so với B1; v3 so với B2 p = 0,25). Cần khoảng 40 ca để phát hiện khác biệt cỡ đang thấy ở mức 0,05. Kết quả chỉ mang tính chỉ báo.
- **Rủi ro rò đáp án:** log của một số cờ lỗi mô tả thẳng lỗi, và OpenTelemetry Demo là hệ thống công khai mà LLM có thể đã biết.
- **v3 được thiết kế sau khi xem test2**, nên chỉ 7 ca test3 và test4 là kết quả kiểm thử của nó; test4 được chọn khi đã biết v3 mạnh ở service im lặng và 3/4 ca thuộc loại đó.
- **Chưa tách được phần đóng góp của LLM trong v3:** ở 3/4 ca test4, thứ hạng đúng do ứng viên bất thường và luật xếp hạng tất định; chưa chạy cấu hình "B1 + ứng viên bất thường, không LLM".
- **Một mô hình LLM, quota miễn phí:** chưa đo được độ dao động đầy đủ và chưa thử mô hình khác.
- **Loại lỗi hẹp:** lỗi do cờ của demo và vài lỗi hạ tầng; nhiều cờ không gây hiệu ứng đủ mạnh và bị loại.
- **Chưa dùng bộ đánh giá công khai** (OpenRCA, RCAEval), nên không so sánh định lượng được với các công trình khác.
- **Lời giải thích chưa theo kịp thứ hạng ở v3:** synthesizer có thể nêu nguyên nhân gốc khác với hạng 1 cuối cùng; ở test4 chỉ 1/4 ca khớp.
- **Chỉ số đúng loại lỗi thô**, dựa trên từ khoá; chất lượng lời giải thích chưa được người khác đánh giá.

## 6.3. Hướng phát triển

1. **Đánh giá trên OpenRCA và RCAEval.** OpenRCA [15] (ICLR 2025) có 335 sự cố trên ba hệ thống doanh nghiệp, và agent tốt nhất của nhóm tác giả (RCA-agent với Claude 3.5) chỉ giải đúng 11,34%. Đây là phép thử phù hợp nhất cho cả ba điểm yếu của đề tài: nhiều ca hơn để có kiểm định thống kê, telemetry của hệ thống doanh nghiệp thay vì một ứng dụng demo có cờ lỗi tự ghi log, và các ca do người khác gán nhãn. Cần viết bộ chuyển đổi từ định dạng của OpenRCA/RCAEval sang snapshot của CloudRCA, rồi chạy B1, B2 (cùng validator) và agent; câu hỏi chính là liệu agent có lợi thế khi bản tóm tắt cố định của B2 không còn chứa đủ thông tin.
2. **Chạy lặp và nhiều mô hình.** Mỗi cấu hình chạy 3–5 lần, báo cáo trung bình và độ lệch; so sánh với các mô hình khác (mô hình mở chạy cục bộ và mô hình thương mại).
3. **Đưa tín hiệu "service im lặng" vào B1.** Kết quả cho thấy đây là điểm mù lớn nhất của heuristic; bổ sung một thành phần về sự vắng mặt của span có thể nâng B1 mà không tốn token.
4. **Đồng bộ lời giải thích với thứ hạng.** Cho synthesizer biết thứ hạng cuối và buộc giải thích hạng 1, hoặc tách việc xếp hạng khỏi việc viết lời giải thích.
5. **Mở rộng loại lỗi:** trễ mạng, mất gói, node chết, xoá Service, sự cố nhiều nguyên nhân, dùng các công cụ gây lỗi như Chaos Mesh.
6. **Kiểm chứng lợi thế của agent trên hệ thống lớn.** Bản tóm tắt của B2 giới hạn 20 span lỗi và 20 mẫu log; trên hệ thống hàng trăm service, cần đo xem agent tra thêm bằng công cụ có vượt B2 hay không.
7. **Tích hợp vào quy trình vận hành:** kích hoạt điều tra tự động từ cảnh báo, gửi báo cáo vào kênh trao đổi của nhóm trực.

## 6.4. Lời kết

Đề tài cho thấy có thể đưa LLM vào phân tích sự cố mà vẫn giữ kỷ luật bằng chứng: agent chỉ đọc dữ liệu đã đóng băng, được dẫn đường bởi đồ thị phụ thuộc, và mọi phát biểu phải qua một validator tất định. Tuy nhiên, giả thuyết ban đầu rằng agent LLM *định vị* nguyên nhân gốc tốt hơn các cách đơn giản chưa được dữ liệu ủng hộ. Phần có giá trị nhất của đề tài nằm ở hạ tầng quanh agent: đường ống telemetry đóng băng có evidence ID, validator kiểm được báo cáo của bất kỳ cách dùng LLM nào, và khung đánh giá đủ chặt để phát hiện chính kết quả âm này. Kết quả âm tính được giữ nguyên và phân tích, vì nó chỉ ra một bài học thiết kế: một agent chỉ được phép nhìn qua lăng kính của heuristic sẽ không thể nhìn thấy những gì heuristic bỏ sót.
