# Thiết kế đề xuất: thu telemetry live cho demo CloudRCA

Ngày: 03/12/2026, Asia/Ho_Chi_Minh. **Trạng thái: đã được người dùng chốt để lập kế hoạch triển khai.** Nguồn duyệt: sau khi làm rõ W/B, B1, live/snapshot và vai trò app, người dùng nói “oke chốt dự án” và gọi `$writing-plans`. Việc duyệt áp dụng cho mốc live telemetry bên dưới, không phải xác nhận toàn bộ P0 đã đạt. Tài liệu này bổ sung cách triển khai một mốc phát triển, không thay `docs/PLAN.md` hoặc PDF gốc.

## Mục đích và phạm vi

Người dùng bấm Điều tra trên giao diện local; worker tự lấy telemetry phục vụ sự cố từ hạ tầng GKE hiện có. Không yêu cầu người dùng xuất rồi tải file JSON thủ công cho mỗi lần demo. Giảm lưu trùng và giới hạn lượng dữ liệu thu, đồng thời vẫn mở được bằng chứng cũ và tái lập điều tra.

Mốc này gồm adapter live cho Jaeger, OpenSearch, Prometheus và Kubernetes Events; chuẩn hóa về dữ liệu tương quan hiện có; lưu một bản thu cố định và dùng lại khi phân tích/replay; giao diện chọn nguồn live hoặc snapshot. Chưa bao gồm triển khai toàn bộ ứng dụng lên GKE, vòng điều phối nhiều lượt mới, bơm lỗi, toàn bộ exporter/dataset nghiên cứu, evaluator hoặc thay provider/model.

## Đối chiếu với PLAN gốc

| Yêu cầu gốc | Thiết kế mốc này | Giới hạn cần giữ rõ |
| --- | --- | --- |
| Mục 4–5: adapter live và snapshot, cùng interface | Hai cách tạo dữ liệu chuẩn hóa; B1 và agent dùng cùng dữ liệu/logic phía sau | Không bỏ chế độ snapshot |
| Mục 5: worker là nơi đọc telemetry/gọi LLM; agent chỉ đọc | Worker thu qua adapter; UI/API chỉ nhận yêu cầu và trả kết quả | Không giao shell/kubectl hoặc quyền Secret cho LLM |
| Mục 6.1: W/B, giới hạn công cụ 2 giờ | Cố định W/B trong mỗi yêu cầu, cùng thời gian cho các nguồn | Không âm thầm áp dụng RVS-02 hoặc đổi công thức B1 |
| Mục 6.5: lưu snapshot bằng chứng trong PostgreSQL, mở sau khi nguồn xóa | Bằng chứng đã che được lưu bền, kèm nguồn/thời gian/phạm vi/lineage | **Không tự xóa evidence/báo cáo sau 7 ngày** |
| Mục 10.3: 50 snapshot có nhãn/manifest; mục 11: cùng dữ liệu so sánh | Giữ đường nghiên cứu offline riêng; mốc live không thay thế bộ dữ liệu | PLAN ước tính 50–200 MB/snapshot sau nén, tức khoảng 2,5–10 GB cho 50 ca; chưa đo thật |
| F10: cùng snapshot/cassette cho cùng báo cáo | Replay dùng bản thu và cassette đã lưu, không truy vấn GKE/LLM | Không coi truy vấn nguồn lần nữa là replay |
| F12: down/up giữ sự cố/báo cáo/evidence | Giữ PostgreSQL persistent và kiểm sau restart | Không có TTL phá bằng chứng |
| Mục 4–5, F11/F13: sản phẩm trên GKE và nghiệm thu quyền/dựng lại | UI/API/worker/DB local là mốc phát triển | Chưa đủ nghiệm thu cloud/P0 |

Các khác biệt đã tồn tại cần giữ riêng: hạ tầng Standard/namespace depgraph-lab khác Autopilot/cloudrca-lab trong PDF; cấu hình Gemini/Groq/OpenRouter hiện tại khác Groq chính/OpenRouter dự phòng. Mốc này không tự hợp thức hóa khác biệt hoặc sửa kế hoạch nghiên cứu.

## Các hướng đã cân nhắc

1. **Xuất snapshot có giới hạn rồi nhập thủ công:** tận dụng code hiện có, dễ tái lập; vẫn có bước xuất/tải và dễ lưu nhiều bản nếu không quản lý.
2. **Worker truy vấn trực tiếp và giữ bản thu cố định — người dùng đã chọn:** thao tác demo thuận tiện, chỉ thu phạm vi sự cố; cần adapter, giới hạn truy vấn và xử lý mất nguồn. Dữ liệu vẫn đi qua mạng/RAM; lưu ít hơn phụ thuộc phạm vi và cách lưu, không chỉ việc bỏ file tải xuống.

Không chọn truy vấn thuần live rồi chỉ lưu URL/ID: telemetry có thể hết hạn, không bảo đảm F02/F10/F12.

## Luồng xử lý đề xuất

1. Người dùng chọn nguồn `GKE live` hoặc `snapshot`, mô tả sự cố và W/B. Nguồn telemetry tách biệt với chế độ LLM `Chỉ B1` / `record` / `replay`; không dùng một cờ để mang cả hai ý nghĩa.
2. API xác thực, kiểm scope, xếp hàng; không chờ thu dữ liệu trong request tạo investigation.
3. Worker đọc cấu hình nguồn tin cậy và thu telemetry chỉ đọc. Port-forward tạo đường kết nối tới các kho; Kubernetes Events dùng client chỉ đọc. Không cho người dùng nhập URL/PromQL/OpenSearch DSL tùy ý qua API.
4. **Mỗi nguồn có cặp adapter live/snapshot cùng interface**, theo đúng mục 5 của PLAN: Jaeger, OpenSearch, Prometheus, Kubernetes Events. Chỉ có hai đường nhập cùng tạo được một bundle chưa đủ tiêu chí bàn giao. Các cặp tạo cùng loại dữ liệu chuẩn hóa gồm traces/processes/spans, logs, metrics và Events; giữ ID nguồn và đơn vị Unix microsecond như schema hiện có. Ghi nguồn, truy vấn đã loại credential, event/query time, W/B, lỗi và thông tin coverage. Implementation plan chốt tên/signature; kiểm tra hợp đồng từng cặp, không chỉ so kết quả B1 cuối.
5. Cố định bản thu trước khi chạy tương quan/LLM. Cùng một bản thu phục vụ B1 và chín công cụ hiện có; agent không nhìn thấy mỗi lần gọi là một trạng thái nguồn khác. Công cụ hỏi dữ liệu không được thu phải trả gap thay vì bịa hoặc đọc ngoài phạm vi.
6. Chạy B1 và tùy chọn agent bằng code hiện có. Thiếu nguồn/thành phần giữ null/gaps; không đổi trọng số hoặc biến thiếu dữ liệu thành 0. Service chỉ có logs/metrics/Events vẫn được xét.
7. Lưu báo cáo và bằng chứng, mở qua API evidence trong đúng investigation. Replay dùng dữ liệu/cassette cũ, không cần hạ tầng live hoặc key.

Lựa chọn kỹ thuật đề xuất: sau phiên **Chỉ B1**, hành động “Phân tích lại dữ liệu đã lưu” tạo investigation `mode=snapshot` tham chiếu capture cũ, không gọi GKE/LLM; kiểm cùng kết quả B1. Nút “Replay cassette” chỉ dùng cho phiên `record` có cassette, giữ điều kiện worker hiện tại. Không gắn nhãn replay LLM cho lần chạy lại B1 và không yêu cầu cassette cho mode=snapshot. Nguồn live mới có provenance riêng, không giả là synthetic hoặc file do người dùng tải lên.

## Phạm vi truy vấn và chất lượng dữ liệu

- Dùng namespace hiện có `depgraph-lab`; không sửa namespace PDF trong mốc này. Service được người dùng chọn là gợi ý điều tra, không làm mất dịch vụ liên quan hoặc ứng viên chỉ có logs/metrics/Events.
- Giao diện mốc đầu cho nhập W/B đã kết thúc. Nếu cửa sổ còn ở tương lai thì từ chối rõ; chưa xây chờ tự động đến cuối cửa sổ. Khi cung cấp mặc định theo thời điểm báo sự cố, giữ W/B mục 6.1 của PLAN, không áp dụng cấu hình thí nghiệm RVS-02 chưa duyệt.
- Dùng phân trang và truy vấn có giới hạn; giữ đủ context parent/child của trace được chọn để tính self-time/đồ thị, không chỉ giữ span lỗi. Sampling ưu tiên traces lỗi/chậm theo PLAN; không chỉ thu dữ liệu cho Top-5 B1 rồi loại ứng viên còn lại.
- **Lựa chọn kỹ thuật đề xuất:** trace là đơn vị giữ/bỏ nguyên vẹn. Nếu một trace không vừa ngân sách byte còn lại, chỉ riêng nó vượt 10 MB, hoặc chứa span đã xác định ngoài namespace được phép, bỏ trace khỏi dữ liệu tính toán và ghi gap/coverage; không cắt vài span rồi tính self-time như trace đầy đủ. Span ngoài W/B nhưng nằm trong trace hợp lệ và namespace được phép có thể giữ làm context, không đổi scope thành W/B. Không xác minh được phạm vi nguồn/namespace thì báo gap, không tự nhận là đã được phép. Đọc response cũng phải có giới hạn để không tải trace quá lớn vào RAM trước khi quyết định bỏ.
- PLAN giới hạn tối đa 500 traces trong W: khi số trace ưu tiên vượt giới hạn, ghi rõ bị cắt và tỷ lệ/độ phủ biết được, không tuyên bố đã thu mọi trace lỗi. Chọn mẫu tái lập được, không dựa vào nhãn hoặc kết quả xếp hạng. B và W ghi coverage riêng.
- CPU/memory và Events phải ánh xạ vào schema signals hiện có; không nhận metric tùy ý. Pod context chưa có trong snapshot hiện tại phải tiếp tục ghi gap; việc hoàn thiện công cụ pod context đầy đủ là đầu việc riêng, không báo đủ F11/chín công cụ live.
- Hết trang bị lỗi, giới hạn byte, mất tunnel, timeout hoặc telemetry hết retention đều được ghi theo nguồn. Nếu còn dữ liệu hợp lệ thì partial; nếu không có dữ liệu của nguồn nào thì failed, không gọi LLM.

## Lưu trữ tiết kiệm nhưng tái lập được

- Tạo một bản thu bất biến với capture ID và checksum; nhiều investigation có thể tham chiếu cùng bản thu thay vì sao chép toàn bộ input. Một lần thu lại sau đó là bản mới, kể cả W/B giống nhau, vì nguồn có thể thay đổi.
- Giữ liên kết evidence theo investigation; không cho capture ID hoặc ID nguồn vượt kiểm tra scope của API. Chỉ chia sẻ bản thu có quyền dùng trong ngữ cảnh hiện có; không nới quyền truy cập do thêm tham chiếu.
- PostgreSQL giữ bản thu chuẩn hóa và nội dung bằng chứng cần mở đối chiếu. Không ghi thêm file tạm mặc định; bản lưu trữ nghiên cứu có thể nén riêng. Tránh lưu lặp nguyên văn payload đầu vào cho từng replay; không giả định mọi phần evidence đều có thể xóa vì đã có bản thu.
- Migration phải additive, tương thích investigation/input_snapshot và cassette cũ; không tự rewrite/xóa dữ liệu của phiên trước. Không cần refactor toàn bộ database hoặc thêm object storage trong mốc đầu.
- **Lựa chọn kỹ thuật đề xuất:** giữ giới hạn upload JSON hiện tại 10.000.000 byte. Với bản thu live demo, cũng giới hạn tổng JSON chuẩn hóa 10.000.000 byte để worker không tải vô hạn; báo partial khi vượt và không công bố đó là dataset đầy đủ. Giới hạn này không áp cho exporter 50 snapshot nghiên cứu; mốc này chưa giải quyết nhập dataset lớn qua API upload.
- Không tự dọn investigation, báo cáo, bằng chứng hoặc bộ thực nghiệm. Chỉ dọn file tạm/cache tái tạo được khi không có tham chiếu cần bảo toàn. Chưa chốt TTL/xóa dữ liệu; số 7 ngày đã nêu trong hội thoại không phải thỏa thuận xóa evidence.
- Hiển thị/đo byte thu theo nguồn và byte lưu cho mỗi capture; không lấy kích thước thư mục PostgreSQL hoặc file WAL làm kích thước telemetry. Chưa cam kết mức tiết kiệm khi chưa đo dữ liệu live.

## An toàn vận hành và chi phí

- Chỉ cấu hình endpoint/metric allowlist ở server; không cho agent hoặc người dùng vượt scope, thực thi shell, ghi tài nguyên hay đọc Secret. Tái dùng validation/redaction hiện có trước lưu evidence, trước trả API và trước gửi LLM.
- Không tự bật/scale/deploy/tắt cụm hoặc đổi billing. Mốc thiết kế hiện tại không gọi GKE hay API LLM. Khảo sát endpoint/schema/RBAC phải là thao tác chỉ đọc trong mốc được giao tiếp theo; không dùng quyền CLI người dùng để tuyên bố worker cloud đã đạt F11.
- Không sửa provider/model, không thêm paid fallback; giữ dừng 429/402 và budget/cancellation hiện có. Kiểm B1 live trước, opt-in LLM thật riêng khi sẵn sàng; Gemini 503/timeout là giới hạn live đã biết, không đánh đồng với lỗi adapter.
- Builder chọn timeout/giới hạn HTTP hữu hạn, cách phân trang, thư viện đã cài phù hợp phiên bản kho thực tế và cách đóng gói endpoint config; ghi lựa chọn trong implementation plan. Không cài lại công cụ, đổi quyền Windows hoặc tắt sandbox.

## Cổng kiểm chứng cho kế hoạch triển khai

1. Contract live/snapshot **cho từng nguồn**, rồi qua cùng core: dữ liệu tương đương cho kết quả B1/evidence tương đương; kiểm scope W/B/namespace, đơn vị thời gian và schema trước xử lý. Trace quá lớn/ngoài quyền bị bỏ nguyên vẹn và có gap; trace context ngoài W/B hợp lệ được giữ đúng nhãn.
2. Adapter test từ phản hồi nguồn được kiểm soát: phân trang, trace context, event-only, nguồn rỗng/mất kết nối, lỗi giữa chừng, cắt giới hạn và redaction. Test không dựa vào ground truth được chuyển cho agent.
3. PostgreSQL/API/worker: một capture dùng cho nhiều investigation, scope evidence không rò, migration/cassette cũ, restart giữ nội dung và replay không mạng/key. Test hủy/recovery phải giữ hành vi hiện có, không phát sinh request sau cancel ack.
4. B1 live chỉ đọc trên một sự cố đã biết: chứng minh đúng nguồn/thời gian, đọc được evidence đã lưu sau khi ngắt kết nối. Ghi pass/fail/skip và lượng byte thực, không lấy fixture thay bằng chứng live.
5. Browser nguồn live + Chỉ B1 → queued/running → tương quan/gaps → evidence → phân tích lại capture cũ, không GKE/LLM và không cần cassette. Browser record → báo cáo → replay cassette là kiểm tra opt-in LLM riêng; không dùng kết quả B1 thay nó. F01–F13/cloud/nghiên cứu chưa kiểm thì vẫn ghi chưa đạt.

Builder check bằng reviewer độc lập đã nêu ba điểm: cặp adapter cho từng nguồn; trace vượt cap/namespace; B1 chạy lại khác replay cassette. Điểm đầu đã có câu trả lời trong PLAN; hai điểm sau là lựa chọn kỹ thuật do người viết đề xuất ở trên, được đưa ra trong bản thiết kế trước khi người dùng chốt chuyển sang lập kế hoạch. Không có thay đổi code từ lần kiểm tra thiết kế này.

## Bước tiếp theo và quyết định cần duyệt

Đã chốt để lập kế hoạch: app vẫn local trong giai đoạn phát triển; live thu theo W/B rồi cố định dữ liệu; giữ evidence bền, không TTL 7 ngày; trần thu demo 10 MB có partial, còn dataset nghiên cứu giữ riêng. Bước hiện tại dùng `$writing-plans` viết các task, interface, test RED→GREEN và lệnh kiểm tra cụ thể; chưa chạy `$executing-plans` hoặc viết code sản phẩm.
