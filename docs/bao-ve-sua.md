# Chuẩn bị bảo vệ (bản sửa 12/12/2026): dàn ý slide và câu hỏi hội đồng

Bản gốc: `docs/bao-ve.md` (giữ nguyên). Cập nhật tối 12/12: thêm test4. Số liệu đối chiếu với `datasets/results/summary.md` và `docs/PROGRESS.md`.

**Thông điệp chính cần giữ suốt buổi bảo vệ:** đóng góp của đề tài là *đường ống telemetry + Validator + khung đánh giá*. Câu hỏi "multi-agent có tốt hơn LLM một lượt không" đã được kiểm một cách trung thực: bản đầu thua B2; v3 có **xu hướng** tốt hơn B2 trên 7 ca mới (6/7 so với 3/7) nhưng **chưa có ý nghĩa thống kê** (p = 0,25) và ưu thế chủ yếu nhờ phần tất định. Mọi số liệu chỉ mang tính chỉ báo (13 ca kiểm thử, 1 lần chạy).

## A. Dàn ý 14 slide (khoảng 15 phút)

1. **Đề tài.** CloudRCA-Agent: phân tích nguyên nhân gốc sự cố microservice trên GKE, với bằng chứng kiểm chứng được.
   - Dòng phụ: "Đường ống telemetry, Validator tất định và khung đánh giá cho RCA dùng LLM".
2. **Bài toán.**
   - Một sự cố lan qua nhiều service; service báo lỗi nhiều nhất thường *không* phải gốc.
   - Service gốc có thể im lặng (crash, scale về 0) hoặc chỉ chậm đi.
   - LLM viết lời giải thích hay nhưng dễ đưa ra phát biểu không có căn cứ.
3. **Câu hỏi nghiên cứu (chốt từ khi lập kế hoạch).**
   - RQ1: heuristic đồ thị B1 có định vị tốt hơn đếm span lỗi B0?
   - RQ2: multi-agent Full-Routed có định vị tốt hơn LLM một lượt B2?
   - RQ3: báo cáo có bám bằng chứng không?
4. **Đóng góp (nói trước kết quả để hội đồng biết em nhận gì).**
   - Đường ống telemetry: 4 nguồn → snapshot đóng băng, che nhãn, mọi quan sát có evidence ID; chạy trên GKE, quyền chỉ đọc 17/17.
   - Validator tất định: dùng được cho cả agent lẫn B2.
   - Khung đánh giá chốt trước: tiêu chí hợp lệ, tag đóng băng, mỗi tập test chạy 1 lần, báo cáo cả kết quả thua.
   - Multi-agent (RQ2): đã kiểm, chưa xác nhận.
5. **Kiến trúc.** Snapshot → B1 + đồ thị gọi → agent (coordinator → router → trace / log-context → synthesizer) → Validator → báo cáo. Hình `hinh/kien-truc.png`.
6. **Snapshot và bằng chứng.** Cửa sổ W (lúc lỗi) và B (bình thường trước đó); `ev:span`, `ev:log`, `ev:k8s`, `ev:metric`; đáp án không bao giờ vào đầu vào của LLM.
7. **B1 và Validator.**
   - B1: 5 thành phần × (1 − 0,5·P_prop). Ví dụ paymentUnreachable: B0 chọn frontend, B1 chọn đúng checkout.
   - Validator: ID có thật, trong W/B, metric thật sự tăng, bước lan truyền có cạnh gọi. Không dùng LLM.
8. **Thiết kế thực nghiệm.** OpenTelemetry Demo trên GKE; lỗi qua flagd và kubectl; 20 ca thu, 5 ca bị loại theo tiêu chí đã chốt; 15 ca hợp lệ = 2 dev + 2 test + 4 test2 + 3 test3 + 4 test4. Tag `experiment-a/b/c/d-freeze`.
9. **Kết quả test + test2 (6 ca).**

   | Cấu hình | AC@1 | AC@3 | Token/ca |
   |---|---|---|---|
   | B0 | 0,17 | 0,33 | 0 |
   | B1 | 0,50 | 0,67 | 0 |
   | B2 (LLM 1 lượt) | **0,67** | **1,00** | 5.970 |
   | Full-Routed | 0,33 | 0,67 | 19.542 |

   Nói thẳng: agent thua B2 và tốn khoảng 3,3 lần token.
10. **Vì sao thua → v3.** Agent chỉ kiểm giả thuyết lấy từ Top-5 của B1, nên khi gốc im lặng (email crash, ad về 0 bản sao) agent không bao giờ xét tới. v3 thêm nghi phạm từ bất thường (im lặng, Warning, RAM/CPU, độ trễ tự thân). v3 được thiết kế *sau khi xem test2*, đóng băng trước khi thu test3.
11. **Kết quả test3 (3 ca mới).** AC@1: B0 0,00 · B1 0,33 · B2 0,67 · v3 0,67 (2 lần, giống nhau). AC@3: B2 = v3 = 1,00. Token/ca: B2 6.569, v3 18.365 (khoảng 2,8 lần). v3 tìm được recommendation bị scale về 0 mà B1 bỏ sót, nhưng chỉ *ngang* B2.
11b. **Kết quả test4 (4 ca mới, thu 12/12, tag `experiment-d-freeze`, v3 giữ nguyên).** AC@1: B0 0,25 · B1 0,25 · B2 0,25 · **v3 1,00**. Token/ca: B2 6.860, v3 23.678 (khoảng 3,5 lần).
    - Gộp 7 ca sau khi đóng băng v3: v3 6/7 [0,49; 0,97], B2 3/7 [0,16; 0,75], B1 2/7. McNemar v3 vs B2: 3–0, p = 0,25.
    - Nói thẳng: ở 3/4 ca test4, thứ hạng đúng đến từ danh sách ứng viên bất thường và luật xếp hạng tất định; lời giải thích của LLM chỉ khớp hạng 1 ở 1/4 ca. Và 3/4 ca test4 thuộc loại lỗi v3 được thiết kế để bắt.
12. **Validator: hữu ích, nhưng hiểu đúng.**
    - Gỡ 46% phát biểu trong bản nháp của agent (8/8 bản nháp có phát biểu bị gỡ).
    - Gỡ 39–50% phát biểu của B2 trên các tập test → giá trị không phụ thuộc vào agent.
    - 46% → 0% là do xoá: chỉ chứng minh phát biểu còn lại có căn cứ, **không** chứng minh nguyên nhân đúng (AC@1 bản nháp 0,62, bản cuối 0,50).
13. **Các mối đe doạ tính hợp lệ.**
    - *Rò đáp án:* log tự lộ lỗi (adHighCpu ghi "High CPU-Load problempattern enabled"); OTel Demo công khai, LLM có thể đã biết.
    - *Hiệu chỉnh sau khi xem:* v3 thiết kế sau test2; có 7 ca kiểm thử sau đóng băng (test3 + test4), nhưng test4 nghiêng về loại lỗi v3 giỏi.
    - *Thống kê:* 13 ca, mỗi ca 1 lần; McNemar B2 vs Full-Routed p = 0,5; v3 vs B2 p = 0,25. Cần khoảng 40 ca mới đủ để kết luận ở mức 0,05.
    - *Tổng quát:* 1 hệ thống, 1 kiểu gây lỗi (flagd/kubectl), 1 mô hình LLM.
    - → Kết quả **chỉ mang tính chỉ báo**.
14. **Kết luận và hướng phát triển.**
    - Đóng góp: đường ống telemetry, Validator, khung đánh giá; RQ2: bản đầu thua B2, v3 có xu hướng thắng B2 trên 7 ca mới, chưa xác nhận.
    - Phát hiện: heuristic đồ thị và LLM mạnh ở hai nhóm lỗi ngược nhau.
    - Hướng tiếp: chạy trên **OpenRCA** (ICLR 2025; 335 sự cố, 3 hệ thống doanh nghiệp; RCA-agent tốt nhất chỉ đúng 11,34%) và RCAEval; chạy lặp 3–5 lần; nhiều mô hình; đưa tín hiệu "service im lặng" vào B1.
    - Demo: GKE, image v0.2.0 có 15 ca đã thu và trang Kết quả thực nghiệm; dữ liệu và bản sao lưu DB trong bucket GCS riêng tư.

## B. Câu hỏi hội đồng hay hỏi (đã sửa)

1. **Sao không dùng luôn B2, rẻ hơn và đúng hơn?**
   Trên dữ liệu này, đó là kết luận đúng, và em báo cáo nó. B2 trong đề tài không phải "hỏi ChatGPT": nó đọc bản tóm tắt do đường ống của em tạo ra (snapshot, evidence ID, cạnh gọi, so sánh W/B) và đi qua cùng Validator, nên B2 cũng hưởng đóng góp chính. Lợi thế có thể có của agent là trên hệ thống lớn, khi bản tóm tắt cố định (20 span, 20 mẫu log) không đủ chứa; đó là giả thuyết chưa kiểm, cần OpenRCA.
2. **Vậy multi-agent có đóng góp gì?**
   Là một kết quả âm có phân tích: agent kiểm giả thuyết của heuristic sẽ thừa hưởng điểm mù của heuristic. v3 sửa được điểm mù này: trên 7 ca thu sau khi đóng băng, v3 đúng 6/7, B2 đúng 3/7. Nhưng p = 0,25 và phần lớn ưu thế đến từ danh sách ứng viên bất thường tất định, nên em xếp nó là "có xu hướng, chưa xác nhận", không phải đóng góp chính.
3. **Dữ liệu ít ca thế thì kết luận được gì?**
   Không có kết luận thống kê nào. McNemar B2 so với Full-Routed trên 6 ca cho p = 0,5; v3 so với B2 trên 7 ca cho p = 0,25 (3 ca khác biệt, cùng chiều). McNemar chính xác cần ít nhất 6 ca khác biệt cùng chiều mới có p < 0,05; với tỉ lệ khác biệt hiện tại cần khoảng 40 ca. Em chỉ nói về *hướng* và về các ca cụ thể. Điều em bảo đảm được là kết quả không bị thổi phồng: tiêu chí chốt trước, cấu hình đóng băng, mỗi tập test chạy một lần.
4. **Có rò đáp án vào LLM không?**
   Đáp án không đi vào LLM: nó chỉ ở phía đánh giá, tên cờ bị che bằng `scrub_labels`, có kiểm thử. Nhưng có rò *gián tiếp*: một số cờ làm ứng dụng ghi log mô tả thẳng lỗi (adHighCpu có "High CPU-Load problempattern enabled"), và OTel Demo là dự án công khai. Hai điều này làm bài toán dễ hơn thực tế cho cả B2 lẫn agent; em ghi rõ ở mục 5.11.1.
5. **Validator 46% → 0% có ý nghĩa gì? Có phải hiển nhiên?**
   0% là hiển nhiên vì validator xoá phát biểu không qua luật. Con số có thông tin là 46%: LLM thường xuyên viết phát biểu thiếu căn cứ, và B2 cũng vậy (39–50%). Validator chỉ chứng minh trích dẫn hợp lệ và phát biểu không mâu thuẫn với đồ thị gọi, không chứng minh nguyên nhân đúng; AC@1 sau validator còn giảm từ 0,62 xuống 0,50.
6. **Sao chỉnh v3 sau khi xem test2 mà vẫn công bằng?**
   8 ca cũ được coi là dev của v3. v3 được đóng băng bằng tag `experiment-c-freeze` (commit b8f77b5) trước khi thu test3; chỉ test3 tính là kết quả test của v3. Vì test3 chỉ có 3 ca, em thu thêm test4 (4 ca) với ca và tiêu chí chốt bằng tag `experiment-d-freeze` trước khi bật cụm, v3 không sửa gì. Điểm yếu còn lại: test4 được chọn khi đã biết v3 mạnh ở service im lặng; em chọn theo số span đủ để kiểm tiêu chí, nhưng 3/4 ca vẫn là loại v3 giỏi.
7. **AC@k tính thế nào?** Tỉ lệ ca có đáp án trong Top-k; Avg@5 là trung bình AC@1..5 (theo RCAEval).
8. **Đồ thị gọi đóng vai trò gì?** Tạo cạnh cho P_prop của B1; cho manh mối để đặt giả thuyết; giúp Validator kiểm bước lan truyền; quyết định ứng viên "phía dưới" của v3.
9. **Vì sao Full-Routed đôi khi kém B1?** Giả thuyết bị neo vào B1, và synthesizer đôi khi đọc "không gọi được X" thành "X hỏng" (paymentUnreachable). Chi tiết ở mục 5.6 của báo cáo.
10. **Tốn bao nhiêu, chạy thực tế được không?** Full-Routed khoảng 19.500 token và 150–175 giây mỗi ca; v3 khoảng 18.400–23.700 token và 170–210 giây; B2 khoảng 6.000 token và 22–39 giây; B1 không tốn token. Thực tế nên chạy B1 và B2 trước, agent chỉ khi cần điều tra sâu.
11. **Agent có sửa được hệ thống không?** Không. Mọi công cụ chỉ đọc; worker chỉ có `get/list/watch` trên pods, services, events, deployments và `get` pods/log; không đọc Secret, không exec. Script kiểm 17 trường hợp được/bị cấm, 17/17 đúng kỳ vọng.
12. **Ca bị loại thì sao?** Loại theo tiêu chí đã commit, không nới ngưỡng: 5/20 ca, ví dụ recommendationOOM không gây OOMKill, failedReadinessProbe không có hiệu ứng. Snapshot của chúng vẫn được giữ và báo cáo.
13. **Khác gì OpenRCA, RCAEval, RCAgent?** Đó là benchmark và agent trên dữ liệu offline. Đề tài chạy trên K8s thật, có validator tất định và đánh giá chốt trước, nhưng chưa so sánh định lượng được với họ. OpenRCA cho thấy agent tốt nhất chỉ đúng 11,34% trên 335 sự cố doanh nghiệp, nên AC@1 0,67 của em trên một demo nhỏ không thể so trực tiếp. Chạy trên OpenRCA là hướng tiếp theo ưu tiên.
14. **Tại sao không chạy OpenRCA luôn?** Giới hạn thời gian và quota LLM miễn phí (khoảng 200.000 token/ngày, mỗi ca agent khoảng 20.000 token), và cần viết bộ chuyển đổi định dạng sang snapshot. Em chọn làm kỹ đánh giá trên hệ thống chạy thật trước.
15. **Tại sao chỉ một mô hình LLM?** Quota miễn phí. Kiến trúc tách hồ sơ LLM (`backend/llm.py`), đổi mô hình chỉ cần đổi cấu hình.
16. **Dữ liệu thực nghiệm lưu ở đâu, kiểm lại được không?** Code ở Git với các tag đóng băng; `datasets/` (snapshot, nhãn, lượt gọi LLM đã ghi, kết quả) ở máy và trong một bucket GCS riêng tư (có versioning, chặn truy cập công khai, vì chứa đáp án); cơ sở dữ liệu có bản sao lưu `pg_dump` trên GCS đã kiểm bằng `pg_restore -l`.
17. **Demo trên GKE có gì?** Image v0.2.0 có snapshot của 15 ca đã thu và trang Kết quả thực nghiệm; có thể tạo sự cố từ một ca thật, chạy B1 hoặc LLM, rồi so với đáp án hiện ra sau khi điều tra xong.
18. **Nếu làm lại, em làm gì khác?** Dùng benchmark công khai ngay từ đầu, chạy mỗi cấu hình 3–5 lần, đưa tín hiệu "service im lặng" vào B1 sớm hơn, và so agent với B2 trên hệ thống lớn hơn.
19. **v3 thắng nhờ LLM hay nhờ luật?**
   Chủ yếu nhờ luật. Ở test4, chỉ ca cartScaleZero có lời giải thích của LLM nêu đúng service hạng 1; ba ca còn lại thứ hạng đúng do danh sách ứng viên bất thường (service im lặng, độ trễ tự thân) và luật đẩy ứng viên phía dưới hạng 1 của B1. Em chưa chạy cấu hình "B1 + ứng viên, không LLM" để tách hai phần; đây là việc tiếp theo. Bài học: đưa tín hiệu bất thường vào phần tất định có thể quan trọng hơn thêm vòng LLM.
