# Runbook: CloudRCA trên GKE (`depgraph-pilot`)

Tài liệu này dùng cho nghiệm thu F11 (quyền worker), F12 (lưu bền qua down/up) và F13 (người khác dựng lại trong dưới 2 giờ). Mọi lệnh chạy bằng PowerShell trên Windows, ở thư mục gốc repo.

| Thành phần | Ở đâu |
|---|---|
| Dockerfile api + worker (một file, hai target) | `deploy/docker/backend.Dockerfile` |
| Dockerfile web | `deploy/docker/web.Dockerfile` |
| Helm chart | `deploy/helm/cloudrca` |
| Script | `deploy/scripts/` (`up.ps1`, `down.ps1`, `create-llm-secret.ps1`, `build-push.ps1`, `check-rbac.ps1`) |

Cụm: GKE Standard `depgraph-pilot`, zone `us-central1-a`, node pool `default-pool` (e2-standard-2), project `vivid-cache-514312-p2`. Ứng dụng bị điều tra (OTel Demo cùng Jaeger/OpenSearch/Prometheus) ở namespace `depgraph-lab`. CloudRCA cài vào namespace riêng `cloudrca-app` (D-04 trong `docs/PLAN.md`). Có thể đổi các giá trị này bằng biến môi trường `CLOUDRCA_PROJECT`, `CLOUDRCA_ZONE`, `CLOUDRCA_CLUSTER`, `CLOUDRCA_NODE_POOL`, `CLOUDRCA_REGISTRY`, `CLOUDRCA_IMAGE_TAG` (xem `deploy/scripts/common.ps1`).

## Kiến trúc trong cụm

```
trình duyệt ── kubectl port-forward ──> cloudrca-web:3000 ──> cloudrca-api:8000 ──> cloudrca-postgres:5432 (PVC 5 GiB)
                                                                                      ^
                                          cloudrca-worker ──────────────────────────────┘
                                            ├─> jaeger / opensearch / prometheus (depgraph-lab, HTTP chỉ đọc)
                                            ├─> Kubernetes API (ServiceAccount chỉ đọc trong depgraph-lab)
                                            └─> api.groq.com, openrouter.ai, generativelanguage.googleapis.com (TCP 443)
```

- Mọi Service là ClusterIP; không có LoadBalancer hay Ingress. Truy cập bằng port-forward.
- Worker dùng ServiceAccount `cloudrca-worker`. Role `cloudrca-worker-readonly` trong `depgraph-lab` chỉ có get/list/watch trên pods, services, events, deployments, replicasets và get `pods/log`. Không có Secret, ConfigMap, exec, port-forward hay động từ ghi. Worker không đổi được cờ lỗi flagd.
- API chỉ có quyền `list events` trong `depgraph-lab`, để dòng "Nguồn: … kubernetes ✓" trên giao diện kiểm tra được. Web và PostgreSQL không mount token.
- Khóa LLM nằm trong Secret `cloudrca-llm`, tạo từ `.env` trên máy, chỉ worker đọc. Repo không chứa giá trị nào.
- Mật khẩu PostgreSQL và tài khoản đăng nhập do chart sinh ngẫu nhiên một lần, giữ lại qua upgrade và cả khi `helm uninstall` (`helm.sh/resource-policy: keep`).
- Thu dữ liệu live dùng URL trong cụm (`jaeger.depgraph-lab.svc.cluster.local:16686/jaeger/ui`, `opensearch…:9200`, `prometheus…:9090`) thay cho 3 port-forward của `docs/experiment-runbook.md`. Sự kiện Kubernetes đọc bằng kubectl trong image với token của chính pod (context `in-cluster`).
- NetworkPolicy chặn mặc định mọi luồng vào/ra trong `cloudrca-app`, rồi mở từng đường: web→api, api/worker→postgres, api/worker→3 kho telemetry và Kubernetes API, worker→Internet TCP 443 (trừ dải private), DNS.

## Chuẩn bị một lần (khoảng 20–30 phút)

1. Công cụ: Docker Desktop đang chạy, `gcloud`, `kubectl`, `gke-gcloud-auth-plugin`, và Helm:

   ```powershell
   winget install Helm.Helm
   ```

   Mở terminal mới rồi kiểm tra `helm version` (đã chạy được với Helm 4.3). kubectl trên máy nên lệch tối đa một minor so với cụm (cụm đang 1.36); image worker dùng kubectl v1.36.7.

2. Đăng nhập và lấy kubeconfig:

   ```powershell
   gcloud auth login
   ```

   ```powershell
   gcloud container clusters get-credentials depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2
   ```

3. Kiểm tra cụm có thực thi NetworkPolicy chưa. Nếu chưa, các NetworkPolicy vẫn được tạo nhưng **không có hiệu lực**:

   ```powershell
   gcloud container clusters describe depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2 --format="value(networkConfig.datapathProvider,networkPolicy.enabled)"
   ```

   `ADVANCED_DATAPATH` (Dataplane V2) hoặc `True` là đã thực thi. Ngày 08/12/2026 `depgraph-pilot` trả `ADVANCED_DATAPATH`, nên NetworkPolicy đã có hiệu lực, không cần bước dưới. Nếu không, bật trên GKE Standard cần hai bước và **tạo lại node** (tốn thời gian, OTel Demo khởi động lại); đây là quyết định riêng, không nằm trong `up.ps1`:

   ```powershell
   gcloud container clusters update depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2 --update-addons=NetworkPolicy=ENABLED
   ```

   ```powershell
   gcloud container clusters update depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2 --enable-network-policy
   ```

4. Kho image Artifact Registry (một lần):

   ```powershell
   gcloud artifacts repositories create cloudrca --repository-format=docker --location=us-central1 --project vivid-cache-514312-p2
   ```

   ```powershell
   gcloud auth configure-docker us-central1-docker.pkg.dev
   ```

   Node của cụm cần quyền đọc kho (Service Account mặc định của node trong cùng project thường đã có `roles/artifactregistry.reader`; nếu pod báo `ImagePullBackOff` thì cấp quyền này cho Service Account của node).

5. Build và đẩy image (đẩy là tải image lên Google Cloud):

   ```powershell
   .\deploy\scripts\build-push.ps1 -Push
   ```

   Đổi tag bằng `$env:CLOUDRCA_IMAGE_TAG = "v1"` trước khi chạy cả `build-push.ps1` lẫn `up.ps1`.

## Bật phiên làm việc (`up.ps1`, khoảng 10–15 phút)

1. Bật node và cài/khôi phục CloudRCA. Lệnh này resize node pool lên 2 node (bắt đầu tính tiền node), đợi node Ready, chạy `helm upgrade --install`, đợi 4 workload sẵn sàng, rồi mở port-forward và tự nối lại khi rớt:

   ```powershell
   .\deploy\scripts\up.ps1
   ```

   Nếu node đã bật sẵn: `.\deploy\scripts\up.ps1 -Nodes 0`. Không muốn mở tunnel: thêm `-NoPortForward`.

   Model Gemini/OpenRouter (không phải secret) lấy từ biến môi trường trước khi chạy, giống `.env`, ví dụ `$env:GEMINI_MODEL = "gemini-4-hydrogen"`.

2. Lần đầu (hoặc khi đổi key), tạo Secret khóa LLM từ `.env` (thêm `-EnvFile <đường dẫn>` nếu `.env` không nằm ở gốc repo), rồi khởi động lại worker để nạp key:

   ```powershell
   .\deploy\scripts\create-llm-secret.ps1
   ```

   ```powershell
   kubectl -n cloudrca-app rollout restart deployment/cloudrca-worker
   ```

3. Mở http://localhost:3000. Port-forward phải dùng cổng 3000 (hoặc 127.0.0.1:3000) vì API chỉ nhận yêu cầu ghi từ origin đó; nếu demo local đang chạy cổng 3000 thì dừng nó trước (Ctrl+C ở cửa sổ đang chạy demo).

### Đăng nhập

Email mặc định `demo@cloudrca.local`. Mật khẩu nằm trong Secret, chỉ in ra màn hình của bạn:

```powershell
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n cloudrca-app get secret cloudrca-login -o jsonpath='{.data.password}')))
```

### Kiểm tra nhanh sau khi bật

```powershell
kubectl -n cloudrca-app get pods,pvc
```

Trên trang chủ, chọn nguồn "GKE live": dòng "Nguồn" phải có `jaeger ✓ · opensearch ✓ · prometheus ✓ · kubernetes ✓`. Dấu ✗ ở jaeger/opensearch/prometheus thường do tên Service trong `depgraph-lab` khác mặc định: xem `kubectl -n depgraph-lab get svc` rồi sửa `target.*Url` trong `deploy/helm/cloudrca/values.yaml`. Dấu ✗ ở kubernetes thường do NetworkPolicy chưa có IP của API server (up.ps1 tự điền; chạy lại up.ps1).

## Tắt phiên làm việc (`down.ps1`, khoảng 3–5 phút)

```powershell
.\deploy\scripts\down.ps1
```

Lệnh này scale web/api/worker về 0, scale PostgreSQL về 0 (tắt sạch), in danh sách PVC, rồi resize node pool về 0. Chỉ tắt CloudRCA, giữ node: thêm `-KeepNodes`. Telemetry của OTel Demo (Jaeger memory, OpenSearch/Prometheus emptyDir) vẫn mất khi node về 0, như hiện nay; dữ liệu CloudRCA nằm trên PVC nên còn nguyên.

## Nghiệm thu

### F11 – quyền của worker

```powershell
.\deploy\scripts\check-rbac.ps1
```

Script chạy `kubectl auth can-i … --as system:serviceaccount:cloudrca-app:cloudrca-worker` cho 17 trường hợp (5 được phép, 12 phải bị từ chối: đọc/list Secret ở cả hai namespace, ConfigMap, exec, port-forward, xóa/sửa/tạo, namespace khác) và thoát mã 1 nếu có kết quả khác kỳ vọng. Người chạy cần quyền impersonate (owner/Kubernetes Engine Admin có sẵn). Lưu bảng kết quả vào `docs/acceptance.md`.

### F12 – lưu bền qua down/up

1. Sau `up.ps1`, tạo một sự cố và chạy một phiên điều tra đến khi có báo cáo; ghi lại ID sự cố và ID phiên.
2. Chạy `down.ps1` (có resize node về 0).
3. Chạy `up.ps1`.
4. Đăng nhập lại: sự cố, báo cáo và bằng chứng của phiên cũ vẫn mở được. Ghi kết quả và `kubectl -n cloudrca-app get pvc` (cùng tên PVC, `Bound`) vào `docs/acceptance.md`.

### F13 – dựng lại từ đầu dưới 2 giờ

Người kiểm tra làm theo "Chuẩn bị một lần" rồi "Bật phiên làm việc" trên một máy có repo, ghi giờ bắt đầu/kết thúc. `up.ps1` in thời gian chạy của chính nó. Để thử dựng lại thật sự từ đầu trong namespace sạch (xóa cả dữ liệu, chỉ làm khi chấp nhận mất dữ liệu cũ):

```powershell
helm --kube-context gke_vivid-cache-514312-p2_us-central1-a_depgraph-pilot uninstall cloudrca -n cloudrca-app
```

```powershell
kubectl delete namespace cloudrca-app
```

Lệnh thứ hai xóa luôn PVC, Secret sinh tự động và Secret khóa LLM; không thể hoàn tác.

## Gỡ bỏ

- `helm uninstall` (lệnh trên) xóa workload, Service, NetworkPolicy, Role, nhưng **giữ** PVC `data-cloudrca-postgres-0` và hai Secret `cloudrca-postgres`, `cloudrca-login`, nên cài lại sẽ thấy dữ liệu cũ.
- Xóa namespace mới xóa hẳn dữ liệu.

## Ước lượng tài nguyên

Requests: PostgreSQL 50m/128Mi, API 50m/192Mi, worker 100m/256Mi, web 50m/128Mi, tổng khoảng 250m CPU và 700 MiB RAM, cộng initContainer chạy ngắn. Đĩa: PVC 5 GiB (`standard-rwo`). Với 2 node e2-standard-2 mà node 2 đã dùng khoảng 78% RAM, nhiều khả năng vẫn xếp được; nếu pod `Pending` vì `Insufficient memory` thì chạy `up.ps1 -Nodes 3`.

## Sự cố thường gặp

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| `ImagePullBackOff` | Chưa `build-push.ps1 -Push`, sai tag, hoặc node thiếu quyền `artifactregistry.reader`. |
| API `Init:CrashLoopBackOff` | initContainer `bootstrap` không nối được PostgreSQL; xem `kubectl -n cloudrca-app logs deploy/cloudrca-api -c bootstrap`. |
| Đăng nhập trả 403 "Origin rejected" | Port-forward không ở cổng 3000. |
| Phiên LLM báo thiếu key | Chưa tạo Secret `cloudrca-llm` hoặc chưa restart worker sau khi tạo. |
| Worker gọi LLM bị timeout | NetworkPolicy đang thực thi và chặn 443; kiểm tra `kubectl -n cloudrca-app get networkpolicy cloudrca-worker -o yaml`. |
| Pod `Pending` | Thiếu RAM/CPU trên node; thêm node bằng `up.ps1 -Nodes 3`. |

## Giới hạn đã biết

- NetworkPolicy không lọc theo tên miền, nên worker được ra Internet ở TCP 443 (trừ dải private) thay vì chỉ ba hostname LLM. Muốn chặn theo tên miền cần FQDN Network Policy của GKE Dataplane V2 hoặc egress proxy; chưa làm.
- Tên release phải là `cloudrca`: image web ghi sẵn `http://cloudrca-api:8000` lúc build (Next.js tạo rewrite `/api` khi build).
- Image web khoảng 1 GB vì giữ nguyên `node_modules` production; có thể giảm bằng `output: 'standalone'` trong `next.config.mjs`, chưa đổi để không ảnh hưởng demo local.
- Từ image `v0.2.0`, `build-push.ps1 -Datasets <thư mục datasets>` đóng snapshot các ca (request.json, manifest.json) và `results.json` vào image api/worker, nên giao diện trong cụm có các ca thật và trang `/results`; `labels\` không bao giờ vào image. Image `v0.1.0` không có hai thứ này.
- Dòng "configuration" trong `/api/health` báo `*_api_key_present: false` vì chỉ worker giữ khóa LLM; đây là chủ ý.

## Kết quả triển khai 08/12/2026

- Image `us-central1-docker.pkg.dev/vivid-cache-514312-p2/cloudrca/{cloudrca-api,cloudrca-worker,cloudrca-web}:v0.1.0`; release `cloudrca`, namespace `cloudrca-app`, 4 pod cùng nằm trên một node e2-standard-2 (node còn lại đã dùng ~99% RAM request), PVC 5 GiB `standard-rwo`.
- `/api/health?probe_sources=true`: jaeger, opensearch, prometheus, kubernetes đều `reachable` khi NetworkPolicy đang thực thi.
- Một phiên live record: thu W/B từ các kho trong cụm, không có `source_unavailable`, gọi LLM thành công qua egress 443 (15 308 token).
- F11: `check-rbac.ps1` 17/17 OK. F12: `down.ps1` về 0 node, `up.ps1 -Nodes 2` trong 5,5 phút, dữ liệu còn nguyên. Chi tiết ở `docs/acceptance.md`.
