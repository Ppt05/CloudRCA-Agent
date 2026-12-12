# Kết quả thực nghiệm A

13 ca có kết quả hiện hành (2 dev, 2 test, 4 test bổ sung, 3 test3, 2 test4; danh mục có 20 ca), cấu hình có LLM chạy tới 2 lần trên cùng snapshot, AC@k ghi trung bình ± độ lệch chuẩn giữa các lần chạy; B0/B1 tất định nên chạy 1 lần; kết quả chỉ mang tính chỉ báo, không kiểm định thống kê.

Cột: AC@k = tỉ lệ ca có đáp án trong Top-k; Avg@5 = trung bình AC@1..5; Citation = tỉ lệ evidence ID hợp lệ trong bản nháp; Partial = tỉ lệ báo cáo chưa đủ bằng chứng để kết luận; Removed = tỉ lệ phát biểu bị validator gỡ; Root types = số loại dữ liệu dẫn cho nguyên nhân gốc; Propagation = tỉ lệ bước lan truyền khớp cạnh gọi; Fallback B1 = tỉ lệ ca agent không tự kết luận nên dùng Top-5 của B1; AC@1 self (n) = AC@1 trên các ca agent tự kết luận.

n = số dòng (ca × lần chạy); Lần = số lần chạy.

| Cấu hình | Tập | n | Lần | AC@1 | AC@3 | Avg@5 | Citation | Token | Giây | Partial | Removed | Root types | Propagation | Loại lỗi | AC@1/1K tok | Fallback B1 | AC@1 self (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | dev | 2 | 1 | 0.00 | 1.00 | 0.60 | - | 0 | 17.7 | 0.00 | - | - | - | - | - | - | - |
| B1 | dev | 2 | 1 | 1.00 | 1.00 | 1.00 | - | 0 | 17.7 | 1.00 | - | - | - | - | - | - | - |
| B2 | dev | 2 | 1 | 0.00 | 0.50 | 0.40 | 0.96 | 6343 | 31.02 | 1.00 | 0.58 | 1 | 0.00 | 0.50 | 0.00 | - | - |
| Full-Routed | dev | 2 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 24327.5 | 155.52 | 0.00 | 0.38 | 1.50 | 0.25 | 0.50 | 0.04 | 0.00 | 1.00 (2) |
| B0 | test | 2 | 1 | 0.50 | 1.00 | 0.90 | - | 0 | 13.93 | 0.00 | - | - | - | - | - | - | - |
| B1 | test | 2 | 1 | 1.00 | 1.00 | 1.00 | - | 0 | 13.93 | 1.00 | - | - | - | - | - | - | - |
| B2 | test | 2 | 1 | 0.50 | 1.00 | 0.90 | 0.94 | 5493.5 | 22.32 | 0.50 | 0.50 | 1.50 | 0.00 | 0.50 | 0.09 | - | - |
| Full-Routed | test | 2 | 1 | 0.50 | 1.00 | 0.90 | 1.00 | 21929.5 | 174.51 | 0.00 | 0.50 | 1 | 0.00 | 1 | 0.02 | 0.00 | 0.50 (2) |
| B0 | test2 | 4 | 1 | 0.00 | 0.00 | 0.10 | - | 0 | 4.67 | 0.00 | - | - | - | - | - | - | - |
| B1 | test2 | 4 | 1 | 0.25 | 0.50 | 0.45 | - | 0 | 4.67 | 1.00 | - | - | - | - | - | - | - |
| B2 | test2 | 4 | 1 | 0.75 | 1.00 | 0.90 | 1.00 | 6208 | 38.83 | 0.25 | 0.39 | 1.25 | 0.00 | 0.25 | 0.12 | - | - |
| Full-Routed | test2 | 4 | 1 | 0.25 | 0.50 | 0.45 | 1.00 | 18349 | 149.02 | 0.00 | 0.47 | 1.75 | 0.00 | 0 | 0.01 | 0.00 | 0.25 (4) |
| Full-Routed-v2 | test2 | 4 | 1 | 0.25 | 0.50 | 0.45 | 1.00 | 18349 | 149.02 | 0.00 | 0.47 | 1.75 | 0.00 | 0 | 0.01 | - | - |
| B0 | test3 | 3 | 1 | 0.00 | 0.00 | 0.00 | - | 0 | 6.72 | 0.00 | - | - | - | - | - | - | - |
| B1 | test3 | 3 | 1 | 0.33 | 0.67 | 0.60 | - | 0 | 6.72 | 1.00 | - | - | - | - | - | - | - |
| B2 | test3 | 3 | 1 | 0.67 | 1.00 | 0.87 | 1.00 | 6569.3 | 32.17 | 0.33 | 0.48 | 1.67 | 0.00 | 0.67 | 0.10 | - | - |
| Full-Routed-v3 | test3 | 6 | 2 | 0.67 ± 0.00 | 1.00 ± 0.00 | 0.93 ± 0.00 | 1.00 | 18365.3 | 169.65 | 0.33 | 0.43 | 1 | 0.00 | 0.17 | 0.04 | 0.00 | 0.67 (6) |
| B0 | test4 | 2 | 1 | 0.50 | 0.50 | 0.50 | - | 0 | 10.42 | 0.00 | - | - | - | - | - | - | - |
| B1 | test4 | 2 | 1 | 0.50 | 0.50 | 0.50 | - | 0 | 10.42 | 1.00 | - | - | - | - | - | - | - |
| B2 | test4 | 2 | 1 | 0.00 | 0.50 | 0.60 | 1.00 | 6659 | 28.95 | 0.00 | 0.20 | 1 | 0.00 | 0 | 0.00 | - | - |
| Full-Routed-v3 | test4 | 2 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 22705.5 | 202.42 | 0.50 | 0.33 | 1 | 0.00 | 0.50 | 0.04 | 0.00 | 1.00 (2) |
| Full-Routed-v2 | v2-dev | 4 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 23128.5 | 165.02 | 0.00 | 0.44 | 1.25 | 0.12 | 0.50 | 0.04 | - | - |

> adNetworkDeny: no snapshot exported

> frontendCpuThrottle: no snapshot exported
