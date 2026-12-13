# Thay đổi trong bản sửa báo cáo và slide (12/12/2026)

Bản gốc giữ nguyên: `docs/bao-cao/` và `docs/bao-ve.md`. Bản sửa: `docs/bao-cao-sua/` (Markdown, `bao-cao-sua.docx`, `bao-cao-sua.pdf`), `docs/bao-ve-sua.md` (dàn ý + câu hỏi) và `docs/slide-bao-ve-sua.pptx` (14 slide, có ghi chú người nói).

Số liệu trong các bảng Chương 5 không đổi; đã chạy lại `kiem-so-lieu.py` trên bản sửa: 111 ô, 0 chỗ lệch. Các số mới thêm (B2 bị gỡ 39–50%, khoảng tin cậy Wilson, McNemar) tính từ `datasets/results/summary.md` và `results.json`.

## 1. Định vị lại đóng góp (Tóm tắt, 1.6, 6.1, 6.4)

- Đóng góp chính đổi thành: (i) đường ống telemetry + triển khai an toàn, (ii) Validator, (iii) khung đánh giá chốt trước.
- Bỏ câu "v3 nâng AC@1 từ 0,33 (B1) lên 0,67" khỏi danh sách đóng góp: so với B1 là so với đối thủ yếu hơn, trong khi B2 cũng đạt 0,67 với khoảng 1/3 token.
- RQ2 ghi là **"đã kiểm, chưa xác nhận"** (5.10, 6.1), không còn "Không" đơn thuần và không còn "v3 sửa đúng điểm mù".
- Thêm: Validator cũng áp lên B2 và gỡ 0,50 / 0,39 / 0,48 phát biểu của B2 (test / test2 / test3), nên giá trị của nó không phụ thuộc agent (5.8).

## 2. Bằng chứng mỏng: nói rõ (1.5, 5.11.4, 6.2)

- Thêm khoảng tin cậy 95% (Wilson): B2 4/6 [0,30; 0,90], Full-Routed 2/6 [0,10; 0,70].
- Thêm kiểm định McNemar chính xác: B2 so với Full-Routed 2 ca khác biệt cùng chiều, p = 0,5; B1 so với B0 p = 0,5; test3 B2 và v3 không có ca khác biệt.
- Nêu rõ v3 thiết kế sau khi xem test2 và chỉ có 3 ca test3.

## 3. Rò đáp án và ý nghĩa của Validator (5.8, 5.11.1, 5.11.3)

- Mục 5.11 viết lại thành 5 tiểu mục: rò đáp án, hiệu chỉnh sau khi xem, Validator, thống kê, tính tổng quát.
- Rò gián tiếp: log tự lộ lỗi (adHighCpu "High CPU-Load problempattern enabled", paymentFailure "Invalid token"); OTel Demo công khai.
- "46% → 0%" giải thích lại: 0% là do xoá, chỉ chứng minh phát biểu còn lại có căn cứ, không chứng minh nguyên nhân đúng (AC@1 nháp 0,62, cuối 0,50).

## 4. OpenRCA (2.6, 6.2, 6.3)

- OpenRCA [15] (ICLR 2025): 335 sự cố, 3 hệ thống doanh nghiệp, hơn 68 GB telemetry; RCA-agent tốt nhất (Claude 3.5) đúng 11,34%. Đã đối chiếu với trang tóm tắt bài báo.
- Hướng phát triển số 1 đổi thành "Đánh giá trên OpenRCA và RCAEval", giải thích vì sao nó giải quyết cả ba điểm yếu.

## 5. Triển khai (4.2, 4.6 mới, 6.1)

- 4.2: image v0.2.0 có snapshot của 15 ca đã thu (11 hợp lệ + 4 bị loại có snapshot) và trang Kết quả thực nghiệm; không đóng gói thư mục `labels/`.
- 4.6 mới "Lưu trữ dữ liệu thực nghiệm và sao lưu": bucket GCS riêng tư (public access prevention, versioning, uniform access), 151/151 file khoảng 147 MB, bản `pg_dump` 11/12/2026 đã kiểm bằng `pg_restore -l`. Mục cũ 4.6, 4.7 thành 4.7, 4.8.

## 6. Sửa lỗi nhỏ

- Số kiểm thử không thống nhất (319 ở 1.6/6.1/Tóm tắt, 320 ở Phụ lục A, PROGRESS ngày 12/12 ghi 316 sau khi xoá test chấm tay). Đã đổi thành "hơn 300 kiểm thử tự động" và bỏ số ở Phụ lục A. **Cần làm:** chạy `python -B -m unittest discover -s tests` và điền số chính xác nếu muốn nêu con số.

## 7. Dàn ý slide và câu hỏi (`docs/bao-ve-sua.md`) — các lỗi đã sửa trong bản gốc

- Slide 12 cũ ghi "Validator đáng tin: 46%..." → slide 12 mới giải thích đúng ý nghĩa; thêm slide 4 (đóng góp) và slide 13 (đe doạ tính hợp lệ).
- Câu 10 cũ ghi agent chạy "dưới 1 phút": sai, thực tế Full-Routed 150–175 giây/ca, v3 khoảng 170 giây.
- Câu 11 cũ ghi worker "chỉ `list`" và "17/17 quyền bị từ chối": thực tế worker có get/list/watch, và 17 trường hợp gồm cả được phép lẫn bị cấm, 17/17 đúng kỳ vọng.
- Câu 3 cũ trả lời "Không" rò đáp án: đổi thành "không rò trực tiếp, có rò gián tiếp" kèm ví dụ.
- Câu 9 cũ dẫn "phân tích lỗi (6.2)": đúng là mục 5.6.
- Thêm câu 2, 14, 16, 17 (multi-agent đóng góp gì; sao không chạy OpenRCA; dữ liệu lưu ở đâu; demo GKE có gì).

## 8. Chưa sửa (cần thao quyết định)

- Tên đề tài vẫn nhấn "hệ multi-agent LLM dẫn hướng theo đồ thị". Nếu tên đã đăng ký thì giữ; phần nội dung đã nói rõ multi-agent chưa được xác nhận.
- Trang bìa, lời cam đoan, lời cảm ơn vẫn còn chỗ trống [TÊN TRƯỜNG], [GVHD]...

## Cập nhật tối 12/12/2026: tập test4

- Thu thêm 4 ca test4 (checkoutCpuThrottle, cartScaleZero, adNetworkDeny, frontendCpuThrottle); ca, tiêu chí và cách gây lỗi chốt bằng tag `experiment-d-freeze` (8d2b8f5) trước khi bật cụm, v3 không đổi. Cả 4 ca hợp lệ. Kết quả commit cdeb3a0.
- Chương 5: thêm 4 dòng vào Bảng 5.1, mục 5.7.3 (Bảng 5.11, 5.12), 5.7.4 (Bảng 5.13, gộp 7 ca, Wilson, McNemar); bảng ablation đổi số thành 5.14; sửa RQ2, 5.11.2, 5.11.4, 5.12. Đã đối chiếu bằng kiem-so-lieu (thêm bảng 5.11): 133 ô, 0 lệch.
- Chương 0, 1, 6 và bao-ve-sua.md: cập nhật số ca (15 hợp lệ, 13 kiểm thử, 5/20 bị loại) và kết luận RQ2.
- Vẽ lại Hình 5.1 (thêm mốc 9, 10) và Hình 5.2 (thêm nhóm test4). Slide: thêm slide 12 (test4), sửa slide 4, 8, 14, 15 và ghi chú slide 1, 8.
