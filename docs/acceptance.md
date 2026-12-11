# Nghiệm thu demo local — 03/12/2026

Không thay thế nghiệm thu đầy đủ PLAN. Dữ liệu hiện là fixture tổng hợp; Groq/OpenRouter, PostgreSQL, process worker và browser đã có kiểm chứng thật ở mốc trước. Gemini mới đạt smoke JSON nhỏ; browser LLM ba provider chưa đạt vì Gemini 503/timeout; routing/DB/API/replay ba provider đã đạt với phản hồi LLM giả lập. Báo cáo partial/null root cause được phép khi không đủ bằng chứng, không dùng partial do lỗi provider để tuyên bố tích hợp live thành công.

| Tiêu chí | Kết quả và phạm vi | Bằng chứng |
| --- | --- | --- |
| F01 tạo sự cố | Đạt luồng UI/API/worker/báo cáo local; chưa đo SLA dưới 1 giây hoặc live cloud | Playwright opt-in Groq, screenshot desktop/mobile |
| F02 citation | Đạt kiểm ID/scope/phiên và mở evidence local; không phải kiểm chứng ngữ nghĩa nhân quả | Smoke API hai investigation dùng chung source ID, validator + browser evidence |
| F03 thiếu dữ liệu | Đạt trên fixture: null/gaps, không tự điền 0 hoặc bắt buộc kết luận | B1 unit tests, report Groq partial |
| F04 nguồn mất kết nối | Một phần: DB health/degraded và lỗi provider; chưa có live telemetry source health | API tests; chưa nghiệm thu đủ F04 |
| F05 retry/fallback | Theo chính sách hiện tại (PLAN D-03): không tự chuyển provider khi lỗi; phân vai provider theo D-02. Một phần: retry có ngân sách; Coordinator Gemini, Trace/Logs Groq, Synthesizer OpenRouter; không fallback provider theo yêu cầu tránh phí | Offline provider fixtures và kiểm chứng thật trong nhật ký |
| F06 hết quota | Một phần: Gemini/Groq/OpenRouter 429/402 dừng ngay, không retry/fallback/agent tiếp theo, trả partial trong test; chưa kiểm ca provider thật cùng hết quota hoặc billing tài khoản | Groq quota gặp thật ở mốc cũ; offline graph/provider/replay tests cho chính sách dừng mới |
| F07 ngân sách | Đạt giới hạn runtime trong tests; chưa có thực nghiệm tải lớn | Unit limits/cancellation/deadline, report counters |
| F08 hủy | Đạt local: cancel running khi worker ở barrier thật, sau ack không có LLM call; gate cho cả tool/LLM | scripts.smoke_demo; tests.test_agents |
| F09 worker restart | Đạt local một active worker: giữ worker còn sống, force-kill process, interrupted, retry mới, không ghi terminal result lần hai | scripts.smoke_demo, PostgreSQL thật |
| F10 replay | Đạt snapshot/cassette Groq và hybrid Groq/OpenRouter thật, báo cáo nội dung giống nhau; usage mới 0 và UI ghi replay | Smoke replay không key, Playwright record → replay |
| F11 quyền worker | **Đạt trên GKE 08/12/2026.** ServiceAccount `cloudrca-worker` (namespace `cloudrca-app`): 17/17 kiểm tra `kubectl auth can-i --as` đúng kỳ vọng. Được get/list pods, get pods/log, list events, list deployments trong `depgraph-lab`; không get/list Secret (cả `depgraph-lab`, `cloudrca-app`, toàn cụm), không list ConfigMap, không exec/port-forward, không tạo/xóa/sửa pods, deployments, configmaps, không đọc `kube-system` | `deploy/scripts/check-rbac.ps1` (impersonate ServiceAccount, không dùng quyền CLI của người dùng làm bằng chứng) |
| F12 lưu bền | **Đạt trên GKE 08/12/2026.** Tạo sự cố + 1 phiên live record (thu từ Jaeger/OpenSearch/Prometheus/Kubernetes events trong cụm, có gọi LLM, kết quả `partial` vì cụm vừa bật, không có lỗi và không có baseline). Chạy `down.ps1` (CloudRCA về 0, node pool về 0 node) rồi `up.ps1 -Nodes 2` (5,5 phút): cùng PVC `data-cloudrca-postgres-0` `Bound`; sự cố, báo cáo (usage 15 308 token), 23 sự kiện và 4 409 bằng chứng còn nguyên, mở được qua `/api/evidence` | Lệnh và kết quả trong `docs/k8s-runbook.md`; trước đó đã đạt restart local launcher |
| F13 dựng lại | **Đạt một phần.** Dựng lần đầu trên cụm theo runbook: tạo Artifact Registry, build + đẩy 3 image, tạo Secret, `helm install` khoảng 20 phút (chưa tính cài công cụ); bật lại từ 0 node 5,5 phút. Chưa có người độc lập làm theo runbook và đo dưới 2 giờ | `docs/k8s-runbook.md`, `deploy/scripts/` |
| F14–F18 | Chưa triển khai | P1/P2 ngoài mốc demo |

Kiểm tra cuối trong mốc: xem nhật ký PROGRESS để có số pass/fail/skip và lệnh chính xác. Các lần lỗi trung gian được giữ, không tính chúng thành pass. Native smoke/real-process tests không bị thay bằng mock/SQLite.

Giới hạn quan trọng: một vòng xác minh LangGraph, chưa có vòng điều phối lặp đầy đủ; chưa adapter/live source, dataset nghiên cứu/evaluator, chart/manifests triển khai sản phẩm hoặc nghiệm thu toàn bộ P0.
