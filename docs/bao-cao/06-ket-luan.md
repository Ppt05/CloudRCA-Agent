# CHƯƠNG 6. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 6.1. Kết quả đạt được

Đề tài đã xây dựng và đánh giá CloudRCA-Agent, một hệ thống phân tích nguyên nhân gốc sự cố microservice kết hợp heuristic đồ thị và agent LLM, chạy trên Kubernetes thật. Bốn đóng góp chính:

1. **Một hệ thống hoàn chỉnh, chạy an toàn trên GKE:** thu và đóng băng telemetry từ bốn nguồn, xếp hạng tất định, hệ multi-agent chỉ đọc, Validator, API, worker, web và cơ sở dữ liệu, với 319 kiểm thử tự động. Ứng dụng được cài bằng Helm; quyền Kubernetes chỉ đọc đã kiểm 17/17 trường hợp, NetworkPolicy chặn mặc định, container không chạy root, bí mật ngoài Git, và dữ liệu còn nguyên qua việc tắt và bật lại cụm.
2. **Ràng buộc bằng chứng hoạt động.** Validator tất định gỡ trung bình 46% phát biểu trong bản nháp của agent, mọi bản nháp đều có phát biểu bị gỡ, và báo cáo cuối có trích dẫn hợp lệ 1,00. Đây là đóng góp đáng tin cậy nhất: cần một lớp kiểm chứng không dùng LLM đứng giữa LLM và người đọc.
3. **Full-Routed-v3 sửa đúng điểm mù của B1.** Trên test3 thu sau khi đóng băng, v3 nâng AC@1 từ 0,33 (B1) lên 0,67, đạt AC@3 1,00, giống hệt nhau ở hai lần chạy, và tìm được service im lặng mà B1 bỏ sót; v3 ngang nhưng chưa vượt B2.
4. **Một quy trình đánh giá trung thực và một phát hiện thực tiễn:**
   - tiêu chí hợp lệ chốt trước khi thu;
   - cấu hình đóng băng bằng tag trước mỗi tập kiểm thử, mỗi tập chạy một lần;
   - 5/16 ca bị loại theo tiêu chí mà không nới ngưỡng;
   - mọi kết quả, kể cả kết quả thua, được báo cáo.

   Phát hiện: ưu thế của heuristic đồ thị và của LLM đảo chiều theo loại lỗi. Heuristic đúng với lỗi lộ thành span lỗi tự sinh nhưng mù với service im lặng và lỗi tài nguyên; LLM đọc thẳng telemetry thì ngược lại. Một agent chỉ kiểm giả thuyết của heuristic sẽ thừa hưởng điểm mù của heuristic.

Về câu hỏi nghiên cứu: B1 tốt hơn B0 (RQ1, có, nhưng chỉ với một nhóm lỗi); Full-Routed chưa tốt hơn LLM một lượt về định vị (RQ2, không, trên 6 ca test và test2); báo cáo của agent bám bằng chứng khi có validator (RQ3, có). Trên test3, Full-Routed-v3 ngang B2 (AC@1 0,67, AC@3 1,00 ở cả hai lần chạy) và tìm được service im lặng mà B1 bỏ sót, nhưng tốn khoảng 2,8 lần token và lời giải thích thường nêu sai loại lỗi.

## 6.2. Hạn chế

- **Quy mô nhỏ:** 11 ca hợp lệ (2 dev, 9 kiểm thử) trên một hệ thống; kết quả mang tính chỉ báo, không có kiểm định thống kê.
- **Một mô hình LLM, quota miễn phí:** chưa đo được độ dao động đầy đủ và chưa thử mô hình khác.
- **Loại lỗi hẹp:** lỗi do cờ của demo và vài lỗi hạ tầng; nhiều cờ không gây hiệu ứng đủ mạnh và bị loại.
- **Chưa dùng bộ đánh giá công khai** (RCAEval, OpenRCA), nên khó so sánh định lượng với các công trình khác.
- **Lời giải thích chưa theo kịp thứ hạng ở v3:** synthesizer có thể nêu nguyên nhân gốc khác với hạng 1 cuối cùng.
- **Chỉ số đúng loại lỗi thô**, dựa trên từ khoá; chất lượng lời giải thích chưa được người khác đánh giá.

## 6.3. Hướng phát triển

1. **Đánh giá trên bộ dữ liệu công khai.** Viết bộ chuyển đổi từ định dạng của RCAEval sang snapshot của CloudRCA để chạy B1, B2 và agent trên hàng trăm ca, có kiểm định thống kê.
2. **Chạy lặp và nhiều mô hình.** Mỗi cấu hình chạy 3–5 lần, báo cáo trung bình và độ lệch; so sánh với các mô hình khác (mô hình mở chạy cục bộ và mô hình thương mại).
3. **Đưa tín hiệu "service im lặng" vào B1.** Kết quả cho thấy đây là điểm mù lớn nhất của heuristic; bổ sung một thành phần về sự vắng mặt của span có thể nâng B1 mà không tốn token.
4. **Đồng bộ lời giải thích với thứ hạng.** Cho synthesizer biết thứ hạng cuối và buộc giải thích hạng 1, hoặc tách việc xếp hạng khỏi việc viết lời giải thích.
5. **Mở rộng loại lỗi:** trễ mạng, mất gói, node chết, xoá Service, sự cố nhiều nguyên nhân, dùng các công cụ gây lỗi như Chaos Mesh.
6. **Đánh giá chất lượng giải thích bởi người chấm**, tốt nhất là nhiều kỹ sư vận hành độc lập.
7. **Kiểm chứng lợi thế của agent trên hệ thống lớn.** Bản tóm tắt của B2 giới hạn 20 span lỗi và 20 mẫu log; trên hệ thống hàng trăm service, cần đo xem agent tra thêm bằng công cụ có vượt B2 hay không.
8. **Tích hợp vào quy trình vận hành:** kích hoạt điều tra tự động từ cảnh báo, gửi báo cáo vào kênh trao đổi của nhóm trực.

## 6.4. Lời kết

Đề tài cho thấy có thể đưa LLM vào phân tích sự cố mà vẫn giữ kỷ luật bằng chứng: agent chỉ đọc dữ liệu đã đóng băng, được dẫn đường bởi đồ thị phụ thuộc, và mọi phát biểu phải qua một validator tất định. Tuy nhiên, giả thuyết ban đầu rằng agent LLM *định vị* nguyên nhân gốc tốt hơn các cách đơn giản chưa được dữ liệu ủng hộ. Giá trị của agent nằm ở chỗ khác: báo cáo có cấu trúc, có thể kiểm chứng từng phát biểu, và an toàn khi chạy trên hệ thống thật. Kết quả âm tính được giữ nguyên và phân tích, vì nó chỉ ra một bài học thiết kế: một agent chỉ được phép nhìn qua lăng kính của heuristic sẽ không thể nhìn thấy những gì heuristic bỏ sót.
