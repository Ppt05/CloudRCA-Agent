# Hướng dẫn làm việc với CloudRCA-Agent

- Trao đổi bằng tiếng Việt; giải thích ngắn gọn thao tác người dùng cần tự làm.
- Trước mỗi việc, đọc `docs/PLAN.md` và `docs/PROGRESS.md`, kiểm tra mã nguồn và thay đổi đang có. PDF là nguồn kế hoạch gốc; phần đề xuất rà soát trong PLAN chưa tự động thay thế yêu cầu gốc.
- Đây là gốc Git hiện có. Không tạo thêm thư mục `CloudRCA-Agent` lồng nhau.
- Ưu tiên P0, làm từng mốc và kiểm tra đầu ra của mốc trước khi chuyển tiếp. Chỉ làm P1 sau khi P0 qua cổng tuần 7; P2 làm sau.
- Tận dụng code, adapter, parser và quy ước hiện có; tìm nơi gọi và phần bị ảnh hưởng trước khi sửa. Không tạo sẵn ứng dụng, lớp trừu tượng hoặc thư viện chưa cần.
- Không dùng kết quả test để chỉnh prompt, trọng số, ngưỡng hoặc chọn cấu hình. Chỉ hiệu chỉnh trên dev; ground truth nằm ngoài công cụ agent. Chốt cửa sổ thu dữ liệu, nhãn và đầu ra xếp hạng trước thực nghiệm.
- Phân biệt evidence ID hợp lệ với bằng chứng thực sự hỗ trợ phát biểu. Không coi quan hệ gọi service hoặc mất kết nối telemetry là bằng chứng nguyên nhân.
- Kiểm tra đúng phần vừa làm; ghi lệnh, kết quả và giới hạn vào PROGRESS. Mock/fixture chỉ chứng minh phạm vi kiểm thử tương ứng, chưa chứng minh tích hợp live hoặc nghiệm thu sản phẩm.
- Không báo hoàn thành khi mới có mock, chưa kiểm thử hoặc còn tiêu chí bắt buộc chưa đạt. Cập nhật việc đã làm, còn thiếu và bước tiếp theo sau mỗi mốc.
- Không ghi key/Secret hay nhãn đáp án vào prompt, log hoặc Git. Agent chỉ đọc telemetry; không có shell, quyền sửa tài nguyên hoặc đọc Secret.
- Phạm vi hiện được giao là một mốc P0 cục bộ, không cần cluster/API key. Hạ tầng có sẵn: GKE Standard `depgraph-pilot`, namespace `depgraph-lab`; 0 node là người dùng chủ động tắt, không phải lỗi. Không bật cụm, tăng node, tạo cụm mới, triển khai lại hoặc gọi API trả phí trong phạm vi này. Ưu tiên tận dụng hạ tầng hiện có; giữ nguyên PDF và ghi riêng các khác biệt/yêu cầu chưa được thống nhất.
