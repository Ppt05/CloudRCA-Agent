# CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÔNG TRÌNH LIÊN QUAN

## 2.1. Kiến trúc microservice và sự lan truyền lỗi

Trong kiến trúc microservice, mỗi service đảm nhận một chức năng nghiệp vụ hẹp và giao tiếp với các service khác qua lời gọi mạng đồng bộ (HTTP, gRPC) hoặc bất đồng bộ (hàng đợi thông điệp như Kafka). Tập các lời gọi tạo thành một **đồ thị phụ thuộc dịch vụ** (đồ thị gọi): đỉnh là dịch vụ, cạnh có hướng từ bên gọi (caller) tới bên bị gọi (callee), và trong đề tài này cạnh được lấy từ quan hệ cha–con của span trong trace. Từ đây báo cáo gọi tắt là *đồ thị phụ thuộc*.

Khi một callee gặp sự cố, mọi caller trực tiếp và gián tiếp của nó đều có thể bị ảnh hưởng. Có bốn dạng ảnh hưởng thường gặp:

- **Lỗi trả về:** callee trả mã lỗi, caller ghi nhận lỗi và thường trả lỗi tiếp lên trên.
- **Hết thời gian chờ (timeout):** callee chậm, caller chờ quá hạn và báo lỗi.
- **Không kết nối được:** callee không tồn tại hoặc không nhận kết nối; caller báo lỗi kết nối.
- **Suy giảm hiệu năng:** callee chậm nhưng chưa quá hạn; caller chậm theo.

Hệ quả quan trọng cho RCA là: *số lượng lỗi quan sát được ở một service không phản ánh việc nó có phải nguồn gốc hay không*. Frontend, nằm ở gốc mọi chuỗi gọi, thường có nhiều lỗi nhất. Ngược lại, chiều suy luận cũng có thể bị đảo: khi caller có cấu hình sai (ví dụ sai địa chỉ của callee), thông điệp lỗi "không kết nối được callee" dễ khiến người đọc kết luận callee hỏng, trong khi lỗi nằm ở caller. Đề tài gặp đúng trường hợp này ở ca paymentUnreachable (mục 5.6).

## 2.2. Observability và OpenTelemetry

**Trace phân tán.** Mỗi yêu cầu được gán một *trace ID*; mỗi đoạn xử lý trong một service là một *span*, có thời điểm bắt đầu, thời lượng, tên thao tác, thẻ (tag) và span cha. Cây span của một trace cho biết yêu cầu đi qua những service nào, theo thứ tự nào, mất bao lâu ở mỗi nơi và lỗi phát sinh ở đâu. Ý tưởng này được phổ biến bởi Dapper của Google [1]. Từ quan hệ cha–con giữa các span thuộc hai service khác nhau, có thể dựng đồ thị phụ thuộc quan sát được. Đề tài dùng Jaeger làm kho trace.

**Thời gian tự thân (self-time).** Thời lượng của một span bao gồm cả thời gian chờ các span con. Thời gian tự thân là phần còn lại sau khi trừ thời gian của các span con, phản ánh thời gian service tự xử lý. Một service có độ trễ tổng tăng nhưng thời gian tự thân không đổi thường chỉ đang chờ callee chậm.

**Log.** Log là thông điệp văn bản có dấu thời gian, mức độ (INFO, WARN, ERROR) và thường kèm trace ID. Vì log có nội dung tự do, người ta gom chúng thành *mẫu* (template) bằng các thuật toán như Drain [2], thay phần biến đổi (số, ID) bằng ký tự đại diện. Sự xuất hiện của một mẫu log lỗi mới trong lúc sự cố là tín hiệu mạnh. Đề tài dùng OpenSearch làm kho log và Drain3 (bản cài đặt Python của Drain) để gom mẫu.

**Metric.** Metric là chuỗi số theo thời gian, ví dụ mức dùng CPU, bộ nhớ của mỗi container. Đề tài dùng Prometheus làm kho metric.

**Sự kiện Kubernetes.** Kubernetes ghi các sự kiện như `BackOff` (container khởi động lại liên tục), `OOMKilled` (bị giết vì vượt giới hạn bộ nhớ), `Unhealthy` (không đạt kiểm tra sức khoẻ), kèm loại `Normal` hoặc `Warning`.

**OpenTelemetry** là dự án mã nguồn mở của CNCF chuẩn hoá API, SDK và giao thức thu thập cả ba loại tín hiệu [16]. **OpenTelemetry Demo** [17] là một ứng dụng thương mại điện tử mẫu gồm khoảng 15 service viết bằng nhiều ngôn ngữ (Go, Java, .NET, Python, Node.js, Rust...), được trang bị OpenTelemetry đầy đủ, có bộ sinh tải giả lập người dùng và một dịch vụ cờ tính năng (flagd) để bật các lỗi có sẵn. Đề tài dùng ứng dụng này làm hệ thống đích.

## 2.3. Kubernetes và Google Kubernetes Engine

Kubernetes là nền tảng điều phối container, kế thừa kinh nghiệm từ các hệ thống Borg và Omega của Google [19]. Các khái niệm dùng trong báo cáo:

- **Pod, Deployment, Service:** pod là đơn vị chạy (một hoặc vài container); Deployment quản lý số bản sao của pod; Service cung cấp tên và địa chỉ ổn định cho một nhóm pod.
- **Namespace:** không gian tên tách biệt tài nguyên. Hệ thống đích chạy ở `depgraph-lab`, ứng dụng CloudRCA chạy ở `cloudrca-app`.
- **RBAC:** Role và RoleBinding quy định một ServiceAccount được làm động từ nào (get, list, watch, create, delete...) trên loại tài nguyên nào.
- **NetworkPolicy:** quy tắc cho phép hoặc chặn lưu lượng mạng vào/ra pod; chỉ có hiệu lực khi cụm có bộ thực thi (trên GKE là Dataplane V2).
- **PersistentVolumeClaim (PVC):** ổ đĩa bền gắn vào pod, dữ liệu còn khi pod hay node bị xoá.
- **Helm:** trình quản lý gói cho Kubernetes; một *chart* là tập mẫu YAML có tham số, cài bằng `helm upgrade --install` [18].

Google Kubernetes Engine (GKE) là dịch vụ Kubernetes được quản lý của Google Cloud. Ở chế độ Standard, người dùng quản lý *node pool* và có thể thu nhỏ về 0 node khi không dùng để tiết kiệm chi phí; phần control plane vẫn giữ trạng thái cụm.

## 2.4. Phương pháp RCA truyền thống

Các phương pháp RCA tự động cho microservice có thể chia theo nguồn dữ liệu.

**Dựa trên trace và đồ thị phụ thuộc.** MicroRank [3] xây đồ thị từ trace và dùng một biến thể PageRank cá nhân hoá kết hợp phân tích phổ (spectrum analysis) để xếp hạng service gây tăng độ trễ. TraceRCA [4] khai thác các tập span bất thường cùng xuất hiện để định vị service gốc. MicroHECL [5] lần theo các chuỗi bất thường trên đồ thị phụ thuộc để phân biệt service gây lỗi với service chịu lỗi lan. Điểm chung là dùng *cấu trúc* của lỗi: lỗi phát sinh ở đâu và lan theo hướng nào.

**Dựa trên metric và suy luận nhân quả.** CIRCA [6] dùng đồ thị nhân quả có cấu trúc và kiểm định hồi quy; RCD [7] dùng học cấu trúc nhân quả cục bộ; BARO [8] dùng phát hiện điểm thay đổi Bayes trên chuỗi metric đa biến.

**Đa nguồn.** Eadro [9] và Nezha [10] kết hợp trace, log và metric để chẩn đoán sự cố, cho thấy mỗi nguồn bổ sung cho nhau: có lỗi chỉ lộ ra trong log, có lỗi chỉ lộ ra trong metric.

Hạn chế chung của nhóm phương pháp này đối với người vận hành là đầu ra thường chỉ là danh sách xếp hạng tên service hoặc chỉ số, không kèm lời giải thích cơ chế và không chỉ ra bằng chứng cụ thể.

Heuristic B1 của đề tài **không phải** một phương pháp mới. Nó tổng hợp các tín hiệu đã được dùng trong các công trình trên: tỉ lệ lỗi tự sinh, độ trễ tự thân, mẫu log lỗi mới, sự kiện Kubernetes, mức tăng tài nguyên, và một hệ số giảm điểm cho service có vẻ chỉ chịu lỗi lan. Các tín hiệu được gộp thành một công thức tất định, có giải thích từng thành phần.

## 2.5. LLM và agent LLM cho vận hành

**Mô hình ngôn ngữ lớn** (LLM) là mạng nơ-ron Transformer được huấn luyện trên lượng văn bản rất lớn, có khả năng hiểu và sinh ngôn ngữ, bao gồm đọc log, mã nguồn và mô tả kỹ thuật. Khi được cấp **công cụ** (tool), tức các hàm mà mô hình có thể yêu cầu gọi rồi nhận kết quả, LLM trở thành một **agent** (agent): nó lặp lại chu trình suy nghĩ, chọn công cụ, quan sát kết quả, như trong khuôn mẫu ReAct [11].

Trong vận hành hệ thống (AIOps), RCACopilot [12] của Microsoft dùng LLM để thu thập thông tin sự cố theo quy trình định sẵn và dự đoán loại nguyên nhân gốc. RCAgent [13] là một agent dùng công cụ để chẩn đoán sự cố trên nền tảng đám mây. Các hệ này cho thấy LLM có thể đọc telemetry và viết lời giải thích hữu ích.

Rủi ro chính khi dùng LLM cho RCA:

- **Ảo giác (hallucination):** mô hình viết ra bằng chứng không tồn tại, hoặc gán cho bằng chứng một ý nghĩa nó không có.
- **Nhầm tương quan với nhân quả:** hai service cùng lỗi không có nghĩa service này gây lỗi cho service kia.
- **Thiên lệch ngữ nghĩa:** đọc thông điệp "không gọi được X" thành "X hỏng".
- **Chi phí và độ trễ:** telemetry của một sự cố có thể lên tới hàng chục nghìn span và log; đưa toàn bộ vào ngữ cảnh mô hình là không khả thi.
- **An toàn:** một agent có công cụ ghi (khởi động lại pod, sửa cấu hình) trên hệ thống thật có thể gây thêm sự cố.

Đề tài giải quyết các rủi ro này bằng ba ràng buộc: agent chỉ có công cụ đọc trên một snapshot đóng băng; mọi phát biểu phải trích evidence ID; và một validator tất định đứng giữa agent và báo cáo cuối.

## 2.6. Bộ dữ liệu và chỉ số đánh giá RCA

**RCAEval** [14] là bộ đánh giá công khai cho RCA microservice, gồm nhiều hệ thống, nhiều loại lỗi, dữ liệu metric, log và trace, cùng các phương pháp cơ sở được cài đặt sẵn. RCAEval định nghĩa các chỉ số:

- **AC@k:** tỉ lệ ca mà service gốc đúng nằm trong k hạng đầu của danh sách xếp hạng.
- **Avg@k:** trung bình của AC@1, ..., AC@k, thưởng cho việc đưa đáp án lên hạng cao.

Đề tài dùng đúng các chỉ số này.

**OpenRCA** [15] (ICLR 2025) là bộ đánh giá dành cho LLM, gồm 335 sự cố trên ba hệ thống phần mềm doanh nghiệp, kèm hơn 68 GB telemetry. Ngay cả khi dùng agent chuyên biệt RCA-agent do nhóm tác giả thiết kế, mô hình tốt nhất (Claude 3.5) chỉ giải đúng 11,34% số sự cố. Con số này cho thấy RCA bằng LLM trên dữ liệu thật vẫn là bài toán khó, và cũng là lời nhắc rằng các con số AC@1 cao trên một hệ thống demo nhỏ (như trong đề tài) không thể so trực tiếp với các bộ dữ liệu như vậy.

Đề tài không dùng trực tiếp hai bộ dữ liệu trên. Lý do: đề tài nhắm vào một hệ thống chạy thật trên Kubernetes, nơi agent truy vấn telemetry sống và cần đánh giá cả phần triển khai, quyền hạn và luồng dữ liệu đầu–cuối. Hệ quả là kết quả của đề tài không so sánh định lượng được với các công trình khác; việc chạy hệ thống trên OpenRCA và RCAEval là hướng phát triển ưu tiên (mục 6.3).

## 2.7. Kiểm chứng bằng chứng

Trong các hệ thống hỏi đáp dùng LLM, **trích dẫn** (citation) là cách phổ biến để người đọc kiểm tra kết luận. Tuy nhiên, một trích dẫn hợp lệ về mặt hình thức (mã bằng chứng tồn tại) chưa có nghĩa là bằng chứng thực sự ủng hộ phát biểu. Đề tài phân biệt rõ hai mức:

1. **Trích dẫn hợp lệ:** evidence ID tồn tại trong snapshot và nằm trong cửa sổ thời gian liên quan.
2. **Bằng chứng ủng hộ:** nội dung bằng chứng khớp với phát biểu. Ví dụ, phát biểu "CPU tăng" phải dẫn metric cao hơn đỉnh của baseline; phát biểu "lỗi lan từ A sang B" phải có cạnh gọi quan sát được giữa A và B và có span lỗi trong cửa sổ sự cố.

Validator của đề tài kiểm cả hai mức bằng các luật tất định, không dùng LLM để chấm LLM.

## 2.8. Tóm tắt chương

Chương 2 đã trình bày nền tảng của đề tài: sự lan truyền lỗi trong microservice, các nguồn telemetry, Kubernetes, hai hướng RCA (heuristic đồ thị và LLM) với điểm mạnh, điểm yếu ngược nhau, cùng các chỉ số đánh giá chuẩn. Chương 3 mô tả cách CloudRCA-Agent kết hợp hai hướng này.
