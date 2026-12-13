# CHƯƠNG 4. TRIỂN KHAI TRÊN GOOGLE CLOUD

## 4.1. Môi trường

Toàn bộ thực nghiệm và ứng dụng chạy trên một cụm **GKE Standard** tên `depgraph-pilot` (vùng `us-central1-a`), node pool mặc định gồm 2 node khi bật. Cụm dùng Dataplane V2 nên NetworkPolicy được thực thi. Hai namespace được tách biệt:

| Namespace | Nội dung |
|---|---|
| `depgraph-lab` | Hệ thống đích: OpenTelemetry Demo (khoảng 15 service, bộ sinh tải, flagd), Jaeger, OpenSearch, Prometheus, OpenTelemetry Collector |
| `cloudrca-app` | Ứng dụng CloudRCA: web, API, worker, PostgreSQL |

: Bảng 4.1: Hai namespace trên cụm

Hình 4.1 vẽ hệ thống đích đúng như nó chạy trong `depgraph-lab`. Danh sách thành phần lấy từ dữ liệu đã thu chứ không theo tài liệu của demo: các container có metric CPU/bộ nhớ trong Prometheus là ad, cart, checkout, currency, email, frontend, frontend-proxy (Envoy), image-provider, load-generator, payment, product-catalog, quote, recommendation, shipping, flagd, flagd-ui, kafka, valkey-cart, astronomy-db (PostgreSQL của product-catalog), OpenTelemetry Collector, opamp-server, Jaeger, Prometheus, OpenSearch và Grafana. Các cạnh là quan hệ cha–con giữa span của hai service khác nhau, đếm trên 11 snapshot hợp lệ; độ dày tỉ lệ với số span. Kafka chỉ xuất hiện trong log và metric, không có span cha–con nào nối tới nó; valkey-cart và astronomy-db là kho dữ liệu, không phải service trong Jaeger, nên được vẽ nét đứt. Kho mã không lưu phiên bản chart của demo, nên đề tài không nêu số phiên bản.

![Hình 4.1: OpenTelemetry Demo trên GKE và đường đọc telemetry của CloudRCA](hinh/otel-demo.png)

CloudRCA chỉ đọc bốn nguồn: trace qua HTTP API của Jaeger (`/api/services`, `/api/traces`), log qua `_search` trên chỉ mục `otel-logs-*` của OpenSearch, metric CPU và bộ nhớ qua `query_range` của Prometheus, và sự kiện qua `kubectl get events` trong namespace đích.

Việc tách namespace giúp áp quyền tối thiểu: ứng dụng CloudRCA chỉ được *đọc* một số loại tài nguyên trong namespace của hệ thống đích, không bao giờ được ghi.

## 4.2. Đóng gói container

Ba image được build từ cùng kho mã (`deploy/docker/`):

- **cloudrca-api** và **cloudrca-worker**: cùng một Dockerfile Python nhiều tầng (multi-stage), khác nhau ở tầng cuối (`--target api` và `--target worker`).
- **cloudrca-web**: Dockerfile Node.js build ứng dụng Next.js. Web chuyển tiếp mọi yêu cầu `/api/*` tới Service của API trong cụm, nên trình duyệt chỉ cần nói chuyện với một địa chỉ.

Image được gắn nhãn phiên bản (`v0.1.0`, `v0.2.0`, `v0.2.1`) và nhãn revision Git, rồi đẩy lên **Artifact Registry** của dự án bằng script `deploy/scripts/build-push.ps1`. Gắn phiên bản cố định thay vì `latest` đảm bảo mỗi lần `helm upgrade` biết chính xác mã nào đang chạy.

Phiên bản đang chạy trên GKE là **v0.2.0**. Ngoài mã có Full-Routed và luật v2, image API đóng gói sẵn snapshot của 15 ca thực nghiệm đã thu (gồm cả các ca bị loại) và file `results.json`, nên giao diện có nút tạo sự cố từ một ca thật và trang **Kết quả thực nghiệm** (`/results`). Image không chứa thư mục nhãn (`labels/`, gồm thời điểm bật/tắt lỗi); đáp án của từng ca chỉ có trong `results.json` phía API để hiển thị cho người xem khi phiên điều tra kết thúc, và agent không có công cụ nào đọc file này.

## 4.3. Helm chart

Ứng dụng được cài bằng một Helm chart (`deploy/helm/cloudrca`) với release tên `cloudrca`:

```
helm upgrade --install cloudrca deploy/helm/cloudrca -n cloudrca-app --create-namespace \
  --set images.registry=<registry> --set images.tag=v0.2.0
```

Các thành phần trong chart:

| Template | Nội dung |
|---|---|
| `postgres.yaml` | StatefulSet PostgreSQL 17 với PVC 5 GiB; mật khẩu sinh một lần vào Secret |
| `api.yaml` | Deployment API, initContainer tạo tài khoản đăng nhập ban đầu |
| `worker.yaml` | Deployment worker (1 bản sao), mount Secret khoá LLM |
| `web.yaml` | Deployment và Service của web |
| `rbac.yaml` | ServiceAccount, Role chỉ đọc trong `depgraph-lab` cho worker |
| `networkpolicy.yaml` | Chặn mặc định và các luồng được phép |
| `secrets.yaml`, `configmap.yaml` | Mật khẩu sinh tự động; cấu hình URL các kho telemetry, truy vấn metric |
| `public.yaml` | (Tuỳ chọn) địa chỉ HTTPS công khai cho web |

: Bảng 4.2: Các thành phần của Helm chart

Hình 4.2 cho thấy các thành phần này trong cụm cùng các luồng mạng được phép.

![Hình 4.2: Triển khai CloudRCA-Agent trên GKE](hinh/trien-khai.png)

Trong cụm, worker đọc trực tiếp các kho telemetry qua DNS nội bộ (ví dụ `http://jaeger.depgraph-lab.svc.cluster.local:16686`), thay cho các đường hầm port-forward dùng khi chạy trên máy cá nhân. Nhờ đó cùng một mã nguồn chạy được cả cục bộ lẫn trong cụm, chỉ khác cấu hình.

## 4.4. Bảo mật

### 4.4.1. Quyền Kubernetes chỉ đọc

Worker dùng ServiceAccount riêng `cloudrca-worker`, được Role trong `depgraph-lab` cho phép:

- `get`, `list`, `watch` trên pods, services, events;
- `get` trên pods/log;
- `get`, `list`, `watch` trên deployments, replicasets.

Worker **không** được đọc Secret, không được exec hay port-forward vào pod, không được tạo, sửa, xoá bất kỳ tài nguyên nào. API chỉ có quyền `list` events để hiển thị trạng thái kết nối Kubernetes trên giao diện. Web không có ServiceAccount token.

Quyền được kiểm bằng script `deploy/scripts/check-rbac.ps1`, mạo danh (impersonate) ServiceAccount của worker và chạy `kubectl auth can-i` cho 17 trường hợp (cả được phép và bị cấm). Kết quả trên GKE ngày 08/12/2026: **17/17 đúng kỳ vọng** (tiêu chí nghiệm thu F11).

### 4.4.2. NetworkPolicy

Chart tạo một chính sách **chặn mặc định** mọi lưu lượng vào/ra cho tất cả pod của release, rồi mở từng luồng cần thiết:

| Từ | Tới | Cổng |
|---|---|---|
| Mọi pod | DNS của cụm | 53 UDP/TCP |
| web | API | 8000 |
| API, worker | PostgreSQL | 5432 |
| worker | Jaeger, OpenSearch, Prometheus trong `depgraph-lab` | 16686, 9200, 9090 |
| worker | Kubernetes API server | 443 |
| worker | Internet (gọi LLM), trừ mọi dải IP nội bộ | 443 |
| Bộ cân bằng tải Google (khi bật địa chỉ công khai) | web | 3000 |

: Bảng 4.3: Các luồng mạng được phép

NetworkPolicy không thể khớp theo tên miền (như `api.groq.com`), nên worker được ra Internet ở cổng 443 nhưng bị loại trừ các dải IP nội bộ (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, ...). Như vậy, nếu worker bị chiếm quyền, nó vẫn không truy cập được các service khác trong cụm.

### 4.4.3. Bảo mật container và bí mật

- Mọi container chạy **không phải root**, hồ sơ seccomp mặc định, cấm leo thang đặc quyền, bỏ mọi capability Linux, và hệ thống file gốc **chỉ đọc**. Các thư mục cần ghi (`/tmp`, bộ đệm của Next.js) là `emptyDir` có giới hạn dung lượng.
- Khoá LLM nằm trong Secret `cloudrca-llm`, được tạo từ file `.env` cục bộ bằng script và không bao giờ nằm trong Git hay trong file values của Helm. Chỉ worker mount Secret này.
- Mật khẩu PostgreSQL và tài khoản đăng nhập được sinh ngẫu nhiên một lần và giữ qua các lần nâng cấp.
- Cookie phiên đặt HttpOnly và SameSite=Strict; khi chạy sau HTTPS công khai thì đặt thêm Secure.

## 4.5. Vận hành và chi phí

Để tiết kiệm chi phí, cụm được thu về **0 node** khi không dùng (`down.ps1`) và bật lại khi cần (`up.ps1`). PostgreSQL nằm trên PVC nên dữ liệu không mất. Kết quả kiểm tra ngày 08/12/2026 (tiêu chí F12):

- Sau khi tạo một sự cố và một phiên điều tra trực tiếp (có gọi LLM), cụm được thu về 0 node rồi bật lại 2 node.
- Thời gian bật lại đến khi ứng dụng sẵn sàng: **5,5 phút**.
- PVC `data-cloudrca-postgres-0` vẫn ở trạng thái Bound; sự cố, báo cáo, 23 sự kiện và 4.409 bằng chứng còn nguyên, mở được qua API.

Lần dựng đầu tiên theo runbook (tạo Artifact Registry, build và đẩy 3 image, tạo Secret, cài Helm) mất khoảng 20 phút, chưa tính cài công cụ. Tiêu chí "người độc lập dựng lại dưới 2 giờ" (F13) mới đạt một phần vì chưa có người thứ hai làm theo.

Các sự cố vận hành gặp phải và cách xử lý được ghi trong runbook, ví dụ:

- tên release phải là `cloudrca` vì image web được build sẵn với địa chỉ API `http://cloudrca-api:8000`;
- địa chỉ endpoint của Kubernetes API server phải được khai báo trong NetworkPolicy, nếu không worker không đọc được sự kiện;
- sau khi đăng nhập lại `gcloud`, phải chỉ định dự án tường minh cho mọi lệnh.

## 4.6. Lưu trữ dữ liệu thực nghiệm và sao lưu

Thư mục `datasets/` (snapshot, nhãn, lượt chạy LLM đã ghi, kết quả) không đưa vào Git vì kích thước và vì chứa nhãn đáp án. Để dữ liệu không chỉ nằm trên một máy, script `deploy/scripts/storage.ps1` (lệnh `init`, `push`, `pull`, `backup-db`) sao dữ liệu lên một bucket **Google Cloud Storage riêng tư** của dự án:

- bucket ở `us-central1`, lớp Standard, bật uniform bucket-level access, **public access prevention** và **versioning**; IAM chỉ có các vai trò của chủ dự án, không có `allUsers`;
- ngày 11/12/2026 đã đẩy đủ 151/151 file của `datasets/` (khoảng 147 MB), đối chiếu từng đường dẫn;
- vì bucket chứa nhãn đáp án nên bắt buộc riêng tư; agent và worker không có quyền đọc bucket;
- lệnh `backup-db` chạy `pg_dump` cơ sở dữ liệu PostgreSQL trong cụm rồi đưa bản dump lên thư mục `db-backups/` của bucket. Bản sao lưu đầu tiên (11/12/2026, khoảng 658 KB) đã được kiểm bằng `pg_restore -l`.

Chi phí lưu trữ dưới 0,01 USD/tháng. Như vậy dữ liệu thực nghiệm có ba bản: trên máy, trên GCS và (phần snapshot, kết quả) trong image v0.2.0.

## 4.7. Truy cập giao diện

Mặc định Service của web là ClusterIP: người dùng truy cập bằng `kubectl port-forward` tới `localhost:3000`. Cách này an toàn (không mở cổng ra Internet) nhưng chỉ dùng được trên máy có quyền vào cụm.

Để demo, chart có tuỳ chọn `web.public`:

- tạo một **GKE Ingress** với địa chỉ IP tĩnh toàn cầu;
- một **chứng chỉ TLS do Google quản lý** (ManagedCertificate);
- chuyển hướng HTTP sang HTTPS (FrontendConfig);
- một NetworkPolicy chỉ cho phép các dải IP của bộ cân bằng tải Google vào pod web.

API được cấu hình chấp nhận Origin của địa chỉ công khai, và đăng nhập vẫn bắt buộc. Tuỳ chọn này tắt mặc định và chỉ bật trong thời gian demo.

## 4.8. Tóm tắt chương

Chương 4 đã trình bày cách CloudRCA-Agent được đóng gói, cài bằng Helm và bảo vệ trên GKE: quyền Kubernetes chỉ đọc đã kiểm 17/17, NetworkPolicy chặn mặc định, container không root với hệ thống file chỉ đọc, bí mật ngoài Git, dữ liệu bền qua việc tắt/bật cụm, và dữ liệu thực nghiệm cùng bản sao lưu cơ sở dữ liệu được lưu trong một bucket GCS riêng tư. Chương 5 dùng hệ thống này để đánh giá.
