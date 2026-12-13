::: cover
[TÊN TRƯỜNG]
[TÊN KHOA]

BÁO CÁO THỰC TẬP TỐT NGHIỆP

PHÂN TÍCH NGUYÊN NHÂN GỐC SỰ CỐ BẰNG HỆ MULTI-AGENT LLM DẪN HƯỚNG THEO ĐỒ THỊ PHỤ THUỘC DỊCH VỤ CHO ỨNG DỤNG MICROSERVICES TRÊN GOOGLE KUBERNETES ENGINE

Sinh viên thực hiện: Phạm Phương Thảo
Mã số sinh viên: 23020645
Giảng viên hướng dẫn: [Học hàm, học vị, họ và tên]
Ngành: [Tên ngành]

[Thành phố], tháng 12 năm 2026
:::

# LỜI CAM ĐOAN {-}

Tôi xin cam đoan báo cáo thực tập tốt nghiệp "Phân tích nguyên nhân gốc sự cố bằng hệ multi-agent LLM dẫn hướng theo đồ thị phụ thuộc dịch vụ cho ứng dụng microservices trên Google Kubernetes Engine" là kết quả nghiên cứu của tôi dưới sự hướng dẫn của [GVHD]. Các số liệu và kết quả trong báo cáo được tạo ra từ hệ thống và các lần chạy thực nghiệm do tôi thực hiện; mã nguồn, dữ liệu đã đóng băng và nhật ký chạy được lưu trong kho mã của đề tài để có thể kiểm tra lại. Các tài liệu tham khảo được trích dẫn đầy đủ.

**Khai báo sử dụng công cụ AI.** Trong quá trình thực hiện, tôi có sử dụng trợ lý AI (Claude, Anthropic) để hỗ trợ lập trình, rà soát mã, soạn thảo và biên tập văn bản. Tôi chịu trách nhiệm về thiết kế hệ thống, quyết định thực nghiệm, việc kiểm tra kết quả và toàn bộ nội dung báo cáo. Mô hình LLM được đánh giá trong đề tài (gpt-oss-120b qua Groq) là đối tượng nghiên cứu, khác với công cụ hỗ trợ nêu trên.

[Thành phố], ngày ... tháng ... năm 2026

Sinh viên thực hiện

[Ký và ghi rõ họ tên]

# LỜI CẢM ƠN {-}

[Phần này do sinh viên tự viết. Gợi ý: cảm ơn giảng viên hướng dẫn, khoa, gia đình, bạn bè, và các dự án mã nguồn mở được sử dụng như OpenTelemetry Demo, Jaeger, OpenSearch, Prometheus, Kubernetes.]

# TÓM TẮT {-}

Khi một hệ thống microservice gặp sự cố, lỗi lan theo các lời gọi giữa các service, và service báo nhiều lỗi nhất thường không phải là nơi lỗi bắt đầu. Kỹ sư vận hành phải đối chiếu trace phân tán, log, metric và sự kiện Kubernetes trong thời gian ngắn. Mô hình ngôn ngữ lớn (LLM) có thể viết lời giải thích tự nhiên, nhưng dễ đưa ra kết luận nghe hợp lý mà không có căn cứ.

Đề tài xây dựng **CloudRCA-Agent**, một hệ thống phân tích nguyên nhân gốc (RCA) chạy trên Google Kubernetes Engine, gồm bốn thành phần: (1) bộ thu đóng băng dữ liệu sự cố thành *snapshot* đã che nhãn, mỗi quan sát mang một mã bằng chứng (evidence ID); (2) heuristic xếp hạng tất định B1 trên đồ thị phụ thuộc dịch vụ (đồ thị gọi: đỉnh là dịch vụ, cạnh là quan hệ gọi lấy từ trace); (3) hệ multi-agent (đa tác tử) LLM chỉ đọc có bộ định tuyến (Full-Routed) dùng B1 và các manh mối đồ thị để chọn bước điều tra; (4) validator tất định gỡ mọi phát biểu không có bằng chứng hợp lệ. Ứng dụng được triển khai bằng Helm với quyền Kubernetes chỉ đọc (17/17 trường hợp kiểm quyền đúng kỳ vọng) và NetworkPolicy chặn mặc định.

Hệ thống được đánh giá trên OpenTelemetry Demo với sự cố được gây có kiểm soát (cờ lỗi flagd và lệnh kubectl), theo quy trình chốt trước: tách tập phát triển và tập kiểm thử, tiêu chí hợp lệ của dữ liệu được chốt trước khi thu, cấu hình được đóng băng bằng tag Git trước khi chạy kiểm thử, và mỗi tập kiểm thử chỉ chạy một lần. Trên 6 ca kiểm thử hợp lệ đầu tiên, AC@1 của LLM một lượt (B2) là 0,67, của B1 là 0,50, của Full-Routed là 0,33 và của đếm span lỗi (B0) là 0,17; Full-Routed tốn khoảng 3,3 lần token của B2. Phân tích lỗi cho thấy agent bị neo vào danh sách của B1 nên thừa hưởng điểm mù của B1 với các service "im lặng" (crash, scale về 0) và lỗi tài nguyên. Phiên bản Full-Routed-v3, thiết kế sau khi xem kết quả test2 và đóng băng trước khi thu tập test3 (3 ca), đạt AC@1 0,67 và AC@3 1,00 ở cả hai lần chạy, ngang B2; trên tập test4 (4 ca thu sau một lần đóng băng nữa), v3 đúng hạng 1 cả 4 ca, B2 đúng 1 ca. Gộp 7 ca mới, AC@1 của v3 là 6/7 so với 3/7 của B2 (McNemar p = 0,25), với khoảng 3 lần token, và ưu thế chủ yếu đến từ danh sách ứng viên bất thường tất định. Validator gỡ trung bình 46% phát biểu trong bản nháp của agent và cũng gỡ 39–50% phát biểu của B2 trên các tập kiểm thử; báo cáo cuối có tỉ lệ trích dẫn hợp lệ 1,00.

Vì vậy, đóng góp của đề tài được xác định là: (i) **đường ống telemetry** thu và đóng băng snapshot đã che nhãn với evidence ID, chạy an toàn trên GKE với quyền chỉ đọc đã kiểm; (ii) **Validator tất định**, độc lập với cách sinh báo cáo, áp dụng được cho cả agent lẫn LLM một lượt; (iii) **khung đánh giá** chốt trước, có baseline, ablation và báo cáo cả kết quả thua. Câu hỏi nghiên cứu về hệ multi-agent (RQ2) **đã được kiểm, có xu hướng nhưng chưa được xác nhận**: phiên bản agent ban đầu thua một lượt gọi LLM, phiên bản v3 có xu hướng tốt hơn trên 7 ca mới nhưng chưa có ý nghĩa thống kê. Với 13 ca kiểm thử trên một hệ thống, mỗi ca chạy một lần và không có kiểm định thống kê có ý nghĩa, mọi kết quả chỉ mang tính chỉ báo.

**Từ khoá:** phân tích nguyên nhân gốc, microservice, agent LLM, observability, ràng buộc bằng chứng, Kubernetes.

::: toc
:::

::: lists
:::

# DANH MỤC TỪ VIẾT TẮT {-}

| Từ viết tắt | Nghĩa |
|---|---|
| AC@k | Accuracy at k: tỉ lệ ca có đáp án nằm trong k hạng đầu |
| AIOps | Artificial Intelligence for IT Operations |
| API | Application Programming Interface |
| B | Cửa sổ baseline (bình thường) trước sự cố |
| B0, B1, B2 | Ba cấu hình so sánh: đếm span lỗi, heuristic đồ thị, LLM một lượt |
| GKE | Google Kubernetes Engine |
| K8s | Kubernetes |
| LLM | Large Language Model, mô hình ngôn ngữ lớn |
| NetworkPolicy | Chính sách mạng của Kubernetes |
| OTel | OpenTelemetry |
| p95 | Phân vị 95 |
| PVC | PersistentVolumeClaim, ổ đĩa bền của Kubernetes |
| RBAC | Role-Based Access Control |
| RCA | Root Cause Analysis, phân tích nguyên nhân gốc |
| RQ | Research Question, câu hỏi nghiên cứu |
| SRE | Site Reliability Engineering |
| W | Cửa sổ sự cố |
