# Chuẩn bị bảo vệ: dàn ý slide và 15 câu hỏi

Số liệu test3 đã điền (eval ngày 11/12/2026).

## A. Dàn ý 12 slide (khoảng 12–15 phút)

1. **Đề tài.** CloudRCA-Agent: tìm nguyên nhân gốc sự cố microservice bằng tác tử LLM chỉ đọc, dẫn đường bởi đồ thị gọi, ràng buộc bằng chứng.
2. **Bài toán.**
   - Một sự cố lan qua nhiều service.
   - Service báo lỗi nhiều nhất thường *không* phải gốc.
   - Kỹ sư phải lục trace, log, metric và sự kiện k8s.
   - Câu hỏi: tìm service gốc nhanh, có bằng chứng kiểm chứng được.
3. **Câu hỏi nghiên cứu.**
   - RQ1: độ chính xác (AC@1/3, Avg@5) so với các baseline.
   - RQ2: bằng chứng có hợp lệ không (citation validity, phần phát biểu bị gỡ).
   - RQ3: chi phí (token, số lượt gọi LLM).
4. **Kiến trúc.** Snapshot, rồi B1 cùng đồ thị gọi, rồi tác tử (coordinator → router → tác tử trace và log/context → synthesizer), rồi validator, rồi báo cáo. Chỉ đọc, chạy trên GKE.
5. **Snapshot và bằng chứng.**
   - Cửa sổ W là lúc có lỗi, B là lúc bình thường trước đó.
   - Mọi bằng chứng có ID (`ev:span`, `ev:log`, `ev:k8s`, `ev:metric`).
   - Đáp án không bao giờ vào đầu vào của tác tử.
6. **B1 (không dùng LLM).** 5 thành phần, nhân với (1 − 0,5·P_prop). Ví dụ paymentUnreachable: B0 chọn frontend, B1 chọn đúng checkout (điểm 0,42).
7. **Tác tử và validator.** Router chọn bước; một giả thuyết được xác nhận khi có ≥ 2 bằng chứng từ ≥ 2 loại nguồn. Validator gỡ phát biểu sai ID, ngoài cửa sổ, metric không tăng, hay lan truyền không có cạnh gọi.
8. **Thiết kế thực nghiệm.**
   - OpenTelemetry Demo trên GKE; lỗi tiêm qua flagd và kubectl.
   - Tiêu chí hợp lệ chốt trước khi thu.
   - Chia dev, test, test2, test3; mỗi bộ test chạy 1 lần.
   - Tag `experiment-a/b/c-freeze` để chứng minh không chỉnh sau khi xem test.
9. **Kết quả test và test2 (6 ca).**

   | Cấu hình | AC@1 | Token |
   |---|---|---|
   | B0 | 0,17 | – |
   | B1 | 0,50 | – |
   | B2 | 0,67 | 5,97K |
   | Full-Routed | 0,33 | 19,5K |

   Citation validity của tác tử là 1,00.
10. **Phân tích lỗi, sinh ra v3.**
    - Khi service gốc *im lặng* (crash, scale về 0), B1 xếp bên gọi lên đầu, và tác tử chỉ kiểm giả thuyết lấy từ B1.
    - v3 thêm nghi phạm từ bất thường (im lặng, Warning, RAM/CPU, độ trễ tự thân), kiểm mọi giả thuyết, rồi dùng đồ thị để chọn service phía dưới.
11. **Kết quả test3 (ca mới, sau tag c-freeze).** AC@1: B0 0,00 · B1 0,33 · B2 0,67 · v3 0,67 ± 0,00 (2 lần). AC@3: v3 1,00 bằng B2. Token/ca: B2 6.569, v3 18.365.
12. **Kết luận và giới hạn.**
    - Validator đáng tin: 46% phát biểu nháp bị gỡ.
    - B1 rẻ và mạnh khi có lỗi rõ.
    - Ít ca; chỉ một hệ thống demo; một mô hình LLM.
    - Hướng tiếp: RCAEval/OpenRCA, nhiều lần chạy hơn.

## B. 15 câu hỏi hội đồng hay hỏi

1. **Sao không dùng luôn B2 (LLM 1 lượt), rẻ hơn và đúng hơn?**
   - B2 đoán đúng service nhưng không đúng loại lỗi (đúng loại lỗi 0,33), và không có cơ chế chặn phát biểu sai.
   - Tác tử có citation 1,00, mỗi kết luận truy được về bằng chứng.
   - v3 nhắm vào điểm B1 yếu (service im lặng): trên test3, v3 xếp recommendation (thu về 0 bản sao) hạng 1 cả hai lần, B1 không có trong Top-5.
2. **Dữ liệu ít ca thế thì kết luận được gì?** Đây là nghiên cứu khả thi; mọi số liệu ghi rõ n. Tôi giữ kỷ luật (chốt trước, chạy test 1 lần) để kết quả không bị thổi phồng. Mở rộng lên RCAEval/OpenRCA là bước tiếp.
3. **Có rò đáp án vào LLM không?** Không: đáp án chỉ ở `eval/cases.py`; `scrub_labels` che tên cờ lỗi trong telemetry; có test kiểm.
4. **LLM có "biết sẵn" OpenTelemetry Demo không?** Có thể biết kiến trúc, nhưng không biết ca nào bị tiêm lỗi gì; mô tả triệu chứng trung tính. Đó là lý do có B2 làm mốc.
5. **Sao chỉnh v3 sau khi xem test2 mà vẫn công bằng?** 8 ca cũ được gọi lại là dev (v3-dev). v3 được chốt bằng tag `experiment-c-freeze` *trước* khi thu test3; chỉ test3 tính là kết quả test.
6. **AC@k tính thế nào?** Tỉ lệ ca có đáp án nằm trong Top-k; Avg@5 là trung bình AC@1..5 (theo RCAEval).
7. **Citation validity 1,00 có phải hiển nhiên?** Không: ID phải tồn tại và nằm trong W/B. Bản nháp trước validator vẫn có 46% phát biểu không đạt các kiểm tra khác (metric không tăng, lan truyền không có cạnh).
8. **Đồ thị gọi đóng vai trò gì?**
   - Tạo cạnh cho P_prop của B1;
   - cho manh mối `error_frontier` để đặt giả thuyết;
   - giúp validator kiểm lan truyền;
   - quyết định ứng viên "phía dưới" của v3.
9. **Vì sao Full-Routed đôi khi kém B1?** Giả thuyết bị neo vào B1, và synthesizer đôi khi chọn bên gọi. Chi tiết ở phân tích lỗi (6.2); v3 là cách sửa.
10. **Tốn bao nhiêu, chạy thực tế được không?** Khoảng 20K token/ca (Groq gpt-oss-120b), dưới 1 phút; B1 gần như miễn phí, nên có thể dùng B1 lọc trước.
11. **An toàn: agent có sửa được hệ thống không?** Không: mọi công cụ chỉ đọc; trên cụm, worker có Role chỉ `list`. F11 kiểm 17/17 quyền bị từ chối.
12. **Ca bị loại thì sao?** Bị loại theo tiêu chí đã commit, không nới ngưỡng. Ví dụ recommendationOOM không gây OOM, failedReadinessProbe không có hiệu ứng; tôi báo cáo cả hai.
13. **Khác gì RCAEval, OpenRCA, RCAgent?** Các bộ đó là benchmark và tác tử trên dữ liệu offline. Đề tài này bổ sung: hệ thống chạy thật trên K8s, ràng buộc bằng chứng có validator tất định, và đánh giá có chốt trước. OpenRCA cho thấy LLM còn yếu (độ chính xác thấp), khớp với quan sát của tôi.
14. **Tại sao chỉ một mô hình LLM?** Vì giới hạn quota miễn phí. Kiến trúc tách profile LLM (`backend/llm.py`), nên đổi mô hình chỉ cần đổi cấu hình. Đây là giới hạn đã ghi.
15. **Nếu làm lại, em làm gì khác?** Dùng benchmark công khai ngay từ đầu, chạy mỗi cấu hình 3–5 lần, và đưa tín hiệu "service im lặng" vào B1 sớm hơn.
