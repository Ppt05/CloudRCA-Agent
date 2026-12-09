# Kết quả thực nghiệm A

2 ca có kết quả hiện hành (2 dev, 0 test; danh mục có 6 ca), mỗi ca chạy 1 lần; kết quả chỉ mang tính chỉ báo, không kiểm định thống kê.

Cột: AC@k = tỉ lệ ca có đáp án trong Top-k; Avg@5 = trung bình AC@1..5; Citation = tỉ lệ evidence ID hợp lệ trong bản nháp; Partial = tỉ lệ báo cáo chưa đủ bằng chứng để kết luận; Removed = tỉ lệ phát biểu của bản nháp bị validator gỡ; Unsupported = tỉ lệ phát biểu trong báo cáo cuối mà validator sẽ gỡ (≈ 0 khi validator bật; NoValidator cho thấy bao nhiêu phát biểu không có căn cứ tới tay người đọc); Root types = số loại dữ liệu dẫn cho nguyên nhân gốc; Propagation = tỉ lệ bước lan truyền khớp cạnh gọi; Fallback B1 = tỉ lệ ca agent không tự kết luận nên dùng Top-5 của B1; AC@1 self (n) = AC@1 trên các ca agent tự kết luận.

n = số dòng (ca × lần chạy); Lần = số lần chạy.

| Cấu hình | Tập | n | Lần | AC@1 | AC@3 | Avg@5 | Citation | Token | Giây | Partial | Cơ chế | Removed | Unsupported | Root types | Propagation | AC@1/1K tok | Fallback B1 | AC@1 self (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | dev | 2 | 1 | 0.00 | 1.00 | 0.60 | - | 0 | 12.48 | 0.00 | - | - | - | - | - | - | - | - |
| B1 | dev | 2 | 1 | 1.00 | 1.00 | 1.00 | - | 0 | 12.48 | 1.00 | - | - | - | - | - | - | - | - |

## Kết quả cũ, không tính vào bảng trên

Các dòng dưới đây chạy bằng pipeline trước khi sửa (token không được ghi, báo cáo luôn partial), nên không dùng được để so sánh. Cần chạy lại:

- paymentFailure (dev) · B2: chạy bằng pipeline cũ, cần chạy lại
- paymentFailure (dev) · Full: chạy bằng pipeline cũ, cần chạy lại
- adHighCpu (dev) · B2: chạy bằng pipeline cũ, cần chạy lại
- adHighCpu (dev) · Full: chạy bằng pipeline cũ, cần chạy lại
