# Ablation: Full-Routed không validator

Tính từ bản nháp đầu tiên của synthesizer (trước `validate_report`) và báo cáo cuối đã lưu; không gọi LLM. "Không validator" = gửi thẳng bản nháp, bỏ cả bước kiểm tra lẫn bước sửa (`synthesizer_repair`) mà kiểm tra kích hoạt. Nháp không có gốc thì xếp hạng = B1, như `rank_full`. Lan truyền cuối "-" = validator đã gỡ hết bước lan truyền.

| Ca | Tập | Đúng | Gốc nháp | Gốc cuối | Hạng nháp | Hạng cuối | Citation nháp | Citation cuối | Phát biểu bị gỡ | Lan truyền nháp | Lan truyền cuối |
|---|---|---|---|---|---|---|---|---|---|---|---|
| paymentFailure | dev | payment | - | payment | 1 | 1 | 1.00 | 1.00 | 0.25 | 0.50 | - |
| adHighCpu | dev | ad | ad | ad | 1 | 1 | 1.00 | 1.00 | 0.50 | 0.00 | - |
| cartFailure | test | cart | cart | cart | 1 | 1 | 1.00 | 1.00 | 0.50 | 0.00 | - |
| paymentUnreachable | test | checkout | - | payment | 1 | 2 | 1.00 | 1.00 | 0.50 | 0.00 | - |
| emailMemoryLeak | test2 | email | checkout | checkout | - | - | 1.00 | 1.00 | 0.33 | 0.00 | - |
| productCatalogLockContention | test2 | product-catalog | frontend-proxy | frontend-proxy | 2 | 2 | 1.00 | 1.00 | 0.67 | - | - |
| adScaleZero | test2 | ad | frontend | frontend | - | - | 1.00 | 1.00 | 0.40 | 0.00 | - |
| cartCpuThrottle | test2 | cart | - | cart | 1 | 1 | 1.00 | 1.00 | 0.50 | 0.00 | - |

**Tổng (8 ca):** AC@1 nháp 0.62 / cuối 0.50; gốc bị đổi 3 (nháp không có gốc: 3, khi đó xếp hạng = B1); citation nháp 1.00 / cuối 1.00; tỉ lệ phát biểu bị gỡ trung bình 0.46 (8/8 báo cáo có phát biểu bị gỡ); lan truyền hợp lệ nháp 0.07 / cuối -.
