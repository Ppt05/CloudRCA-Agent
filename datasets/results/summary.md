# Kết quả thực nghiệm A

2 ca có kết quả hiện hành (2 dev, 0 test; danh mục có 6 ca), mỗi ca chạy 1 lần; kết quả chỉ mang tính chỉ báo, không kiểm định thống kê.

Cột: AC@k = tỉ lệ ca có đáp án trong Top-k; Avg@5 = trung bình AC@1..5; Citation = tỉ lệ evidence ID hợp lệ trong bản nháp; Partial = tỉ lệ báo cáo chưa đủ bằng chứng để kết luận; Removed = tỉ lệ phát biểu bị validator gỡ; Root types = số loại dữ liệu dẫn cho nguyên nhân gốc; Propagation = tỉ lệ bước lan truyền khớp cạnh gọi; Fallback B1 = tỉ lệ ca agent không tự kết luận nên dùng Top-5 của B1; AC@1 self (n) = AC@1 trên các ca agent tự kết luận.

n = số dòng (ca × lần chạy); Lần = số lần chạy.

| Cấu hình | Tập | n | Lần | AC@1 | AC@3 | Avg@5 | Citation | Token | Giây | Partial | Cơ chế | Removed | Root types | Propagation | AC@1/1K tok | Fallback B1 | AC@1 self (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | dev | 2 | 1 | 0.00 | 1.00 | 0.60 | - | 0 | 17.7 | 0.00 | - | - | - | - | - | - | - |
| B1 | dev | 2 | 1 | 1.00 | 1.00 | 1.00 | - | 0 | 17.7 | 1.00 | - | - | - | - | - | - | - |
| B2 | dev | 2 | 1 | 0.00 | 0.50 | 0.40 | 0.96 | 6343 | 31.02 | 1.00 | 1 | 0.58 | 1 | 0.00 | 0.00 | - | - |
| Full-Routed | dev | 2 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 19326.5 | 161.12 | 0.50 | - | 0.25 | 0.50 | 0.50 | 0.05 | 0.50 | 1.00 (1) |
