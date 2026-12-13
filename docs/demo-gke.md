# Hướng dẫn demo CloudRCA trên GKE (chạy tay, từng bước)

Dùng cho buổi bảo vệ. Mọi lệnh chạy trong **PowerShell trên Windows**. Thời gian ghi theo giờ Việt Nam.

Hai thư mục dùng trong hướng dẫn:

| Ký hiệu | Đường dẫn | Dùng để |
|---|---|---|
| `DEPLOY` | `E:\CloudRCA-Agent\CloudRCA-Agent\.worktrees\storage-gcs` | chạy `deploy\scripts\*.ps1` (nhánh `storage-gcs` có đủ thư mục `deploy\`) |
| `REPO` | `E:\CloudRCA-Agent\CloudRCA-Agent` | có `.venv`, `.env`, `datasets\snapshots` (file snapshot để tải lên, script tiêm lỗi) |

Cụm: `depgraph-pilot`, zone `us-central1-a`, project `vivid-cache-514312-p2`. CloudRCA ở namespace `cloudrca-app`, OTel Demo ở `depgraph-lab`.

---

## 0. Biết trước khi demo (đọc 2 phút)

1. **Image nào có ca thật?** Image `v0.3.0` chứa sẵn snapshot của các ca thực nghiệm và `results.json`, nên giao diện GKE có các nút ca thật (`cartFailure`, `paymentFailure`…) và trang **Kết quả thực nghiệm**. Image cũ `v0.1.0` không có hai thứ này (khi đó dùng cách 4A tải file lên). Ở mọi lệnh dưới đây, nếu `v0.3.0` chưa được đẩy lên thì thay bằng `v0.1.0`.
2. **Luôn đặt biến môi trường trước khi chạy `up.ps1`** (mục 2). Bản script mới kiểm tra tag có trong Artifact Registry trước khi bật node và dừng ngay nếu không có (không tốn tiền). Model Gemini mặc định trong chart là `gemini-4-hydrogen`.
3. **Telemetry của OTel Demo mất khi cụm về 0 node.** Sau khi bật lại, Jaeger/OpenSearch/Prometheus trống. Muốn demo GKE live thì phải bật cụm **sớm ít nhất 45 phút** (baseline B lấy 20 đến 10 phút trước lúc lỗi, lỗi cần chạy 10 phút).
4. **Tính tiền:** từ lúc `up.ps1` resize node đến lúc `down.ps1` về 0 node. Đĩa PVC 5 GiB, image trong Artifact Registry và bucket GCS vẫn tính tiền khi 0 node (vài xu/ngày).

---

## 1. Chuẩn bị máy (làm hôm trước, khoảng 10 phút)

Kiểm tra công cụ:

```powershell
gcloud --version
kubectl version --client
helm version
gke-gcloud-auth-plugin --version
```

Thiếu Helm: `winget install Helm.Helm` rồi mở terminal mới. Thiếu plugin: `gcloud components install gke-gcloud-auth-plugin`.

Đăng nhập và lấy kubeconfig (phiên đăng nhập có thể hết hạn, nên làm lại sáng hôm demo):

```powershell
gcloud auth login
gcloud config set project vivid-cache-514312-p2
gcloud container clusters get-credentials depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2
```

Kiểm tra cụm đang 0 node, chưa tốn tiền node:

```powershell
gcloud container clusters describe depgraph-pilot --zone us-central1-a --format="value(currentNodeCount)"
gcloud container node-pools describe default-pool --cluster depgraph-pilot --zone us-central1-a --format="value(autoscaling)"
```

Dòng thứ hai nên trống hoặc không có `minNodeCount` lớn hơn 0; nếu có autoscaling với min > 0 thì cụm sẽ tự bật node lại sau `down.ps1`.

Kiểm tra image `v0.3.0` có trong Artifact Registry:

```powershell
gcloud artifacts docker images list us-central1-docker.pkg.dev/vivid-cache-514312-p2/cloudrca --include-tags --filter="tags:v0.3.0"
```

Phải thấy 3 image `cloudrca-api`, `cloudrca-worker`, `cloudrca-web`.

Chuẩn bị sẵn 1 đến 2 file snapshot để tải lên (mục 4A), ví dụ chép ra Desktop:

```powershell
Copy-Item E:\CloudRCA-Agent\CloudRCA-Agent\datasets\snapshots\cartFailure\request.json $HOME\Desktop\cartFailure.json
Copy-Item E:\CloudRCA-Agent\CloudRCA-Agent\datasets\snapshots\paymentFailure\request.json $HOME\Desktop\paymentFailure.json
```

Mỗi file khoảng 8 đến 9,3 MB, dưới giới hạn 10 MB của API. Nhớ đáp án để đối chiếu bằng lời: `cartFailure` → `cart`, `paymentFailure` → `payment`.

---

## 2. Bật cụm (khoảng 10–15 phút, bắt đầu tính tiền node)

Mở **PowerShell mới** (cửa sổ này sẽ giữ port-forward, đừng đóng):

```powershell
cd E:\CloudRCA-Agent\CloudRCA-Agent\.worktrees\storage-gcs
$env:CLOUDRCA_IMAGE_TAG = "v0.3.0"
$env:GEMINI_MODEL = "gemini-4-hydrogen"
.\deploy\scripts\up.ps1 -Nodes 3
```

- Dùng `-Nodes 3` thay vì 2 mặc định: với 2 node, một node đã gần đầy RAM nên pod CloudRCA dễ bị `Pending`. Thêm một node e2-standard-2 chỉ tốn thêm vài nghìn đồng/giờ.
- Script chạy 5 bước: resize node pool, chờ node Ready, `helm upgrade --install`, chờ 4 workload, rồi mở port-forward cổng 3000 và tự nối lại khi rớt.
- Thấy `Up in about N min.` rồi `5/5 Port-forward http://localhost:3000` là xong. **Để nguyên cửa sổ này.**

Nếu script dừng giữa chừng (mạng, hết thời gian chờ), chạy lại mà không resize nữa:

```powershell
.\deploy\scripts\up.ps1 -Nodes 0
```

### Kiểm tra nhanh (cửa sổ PowerShell thứ hai)

```powershell
kubectl -n cloudrca-app get pods,pvc
kubectl -n depgraph-lab get pods
```

4 pod `cloudrca-*` phải `Running`/`Ready`, PVC `data-cloudrca-postgres-0` phải `Bound`. Các pod OTel Demo trong `depgraph-lab` cần thêm vài phút để `Running`.

### Lấy mật khẩu đăng nhập

```powershell
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n cloudrca-app get secret cloudrca-login -o jsonpath='{.data.password}')))
```

Email: `demo@cloudrca.local`.

---

## 3. Mở giao diện

1. Mở trình duyệt tới **http://localhost:3000** (phải đúng cổng 3000, cổng khác bị API từ chối "Origin rejected").
2. Đăng nhập bằng email và mật khẩu ở trên.
3. Thanh trạng thái nguồn ở góc trên phải nên có `jaeger`, `opensearch`, `prometheus`, `kubernetes` màu xanh. Nếu có cái đỏ, xem mục 6.
4. Bên trái là **Danh sách sự cố**: các sự cố và phiên điều tra cũ (chạy ngày 08/12 trên cụm) vẫn còn vì dữ liệu nằm trên PVC. Đây cũng là bằng chứng cho F12 (dữ liệu bền qua down/up).

---

## 4. Kịch bản demo trong giao diện

Chọn cách theo thời gian bạn có. Cách A an toàn nhất; cách C ấn tượng nhất nhưng phải chuẩn bị sớm.

### 4A0. Chạy lại một ca thực nghiệm thật (image `v0.3.0`, khuyên dùng)

1. Bấm **Sự cố mới**. Dưới form có dòng "Hoặc tạo từ một **ca thực nghiệm thật**": bấm một nút ca, ví dụ `cartFailure`. Sự cố được tạo với mô tả trung tính, nguồn dữ liệu chọn sẵn là ca đó.
2. **Chế độ**: `Chỉ B1 · không LLM` để giải thích B1, rồi chạy lại với `LLM thật + record`.
3. **Bắt đầu điều tra**. Khi xong, ô **Kết luận** hiện thêm "Đáp án thật của ca … : `cart`" để đối chiếu (đáp án chỉ hiện cho người xem, agent không thấy).
4. Mở **Kết quả thực nghiệm** ở thanh bên để trình bày bảng tổng hợp B0/B1/B2/Full.

Xem mục 4A bên dưới để biết cần chỉ những gì trên trang kết quả.

### 4A. Điều tra từ file snapshot tải lên (dùng với image `v0.1.0`)

1. Bấm **Sự cố mới**. Ở ô **Biểu hiện** nhập mô tả trung tính, ví dụ: `Người dùng báo thêm hàng vào giỏ bị lỗi`. Bỏ trống Service. Bấm **+ Tạo sự cố**.
   - Nói khi demo: không nhập tên cờ lỗi hay đáp án, agent không được thấy nhãn.
2. Ở phần cấu hình phiên, **Nguồn dữ liệu**: để mặc định (snapshot), bấm **Nhập snapshot JSON** và chọn `cartFailure.json` đã chép ra Desktop.
3. **Chế độ**:
   - `Chỉ B1 · không LLM`: chạy vài giây, chỉ ra bảng xếp hạng heuristic B1. Chạy cái này trước để giải thích B1.
   - `LLM thật + record`: chạy multi-agent thật, gọi Gemini, mất 1–3 phút.
4. Bấm **Bắt đầu điều tra**. Trang tự cập nhật mỗi 2 giây.
5. Những chỗ cần chỉ cho hội đồng:
   - **Kết luận**: nguyên nhân gốc (giả thuyết) và đối chiếu bằng lời với đáp án (`cart`).
   - **Tín hiệu tương quan (B1)**: bấm vào **điểm** của một service để xem cách tính; bấm vào giá trị thành phần để mở **bằng chứng gốc** (span, log, metric thật).
   - **Sơ đồ gọi service** (đồ thị phụ thuộc).
   - **Đường điều tra**: các giả thuyết, manh mối từ đồ thị, các bước router chọn.
   - **Giới hạn dữ liệu** và dòng chân "Bằng chứng đã được kiểm" (validator).
   - **Model theo vai trò** để trả lời câu hỏi dùng model nào.

Nếu tải lên báo `Snapshot exceeds 10 MB`, chọn file nhỏ hơn, ví dụ `productCatalogLockContention` (7,6 MB) hoặc `emailMemoryLeak` (8,0 MB).

### 4B. Phát lại phiên đã record (không tốn quota LLM)

Dùng khi mạng hoặc quota Gemini có vấn đề.

1. Chọn một sự cố cũ ở danh sách bên trái, chọn một phiên chế độ record trong ô **Phiên điều tra**.
2. Bấm **Dùng ID cho replay**, rồi **Bắt đầu điều tra**. Phiên mới hiển thị "Phát lại · không gọi API LLM mới" và cho cùng kết quả: đây là tính tái lập.

### 4C. Tiêm lỗi thật rồi điều tra GKE live (cần bật cụm sớm ≥ 45 phút)

Chỉ làm khi đã bật cụm từ sớm. Lịch ví dụ nếu bảo vệ lúc 9:00:

| Giờ VN | Việc |
|---|---|
| 7:45 | `up.ps1 -Nodes 3` (mục 2) |
| 8:00 | OTel Demo chạy bình thường, load generator tạo traffic (baseline) |
| 8:20 | Bật lỗi (T = 8:20) |
| 8:31 | Tắt lỗi |
| 8:32 | Tạo phiên GKE live, cửa sổ 8:20 → 8:30, chế độ record |
| 9:00 | Trong buổi bảo vệ: mở phiên đã chạy, hoặc replay nó |

**Quan trọng:** `inject.py` ghi đè nhãn trong `datasets\labels\<ca>.json` (dữ liệu thực nghiệm). Sao lưu trước:

```powershell
cd E:\CloudRCA-Agent\CloudRCA-Agent
Copy-Item datasets\labels datasets\labels-backup-truoc-demo -Recurse
```

Bật lỗi (ví dụ `cartFailure`):

```powershell
.\.venv\Scripts\python.exe -B -m scripts.experiment.inject --case cartFailure --on --configmap flagd-config --key demo.flagd.json
```

Ghi lại giờ bật (T). Chờ 11 phút rồi **tắt lỗi** (đừng quên, cờ để bật sẽ làm hỏng baseline lần sau):

```powershell
.\.venv\Scripts\python.exe -B -m scripts.experiment.inject --case cartFailure --off --configmap flagd-config --key demo.flagd.json
```

Khôi phục nhãn gốc:

```powershell
Copy-Item datasets\labels-backup-truoc-demo\* datasets\labels -Force
```

Trong giao diện:

1. **Sự cố mới**, mô tả trung tính, **+ Tạo sự cố**.
2. **Nguồn dữ liệu**: `GKE live · thu trực tiếp`.
3. **Bắt đầu sự cố (giờ VN)** = T, **Kết thúc** = T + 10 phút. Baseline B tự lấy từ 20 đến 10 phút trước T.
4. **Chế độ**: `LLM thật + record` → **Bắt đầu điều tra**. Phiên thu trace/log/metric/sự kiện Kubernetes trực tiếp trong cụm rồi chạy agent.

---

## 5. Tắt cụm sau demo (bắt buộc, khoảng 3–5 phút)

Ở cửa sổ port-forward: **Ctrl+C** (có thể phải bấm vài lần vì vòng lặp nối lại). Rồi:

```powershell
cd E:\CloudRCA-Agent\CloudRCA-Agent\.worktrees\storage-gcs
.\deploy\scripts\down.ps1
```

Script scale web/api/worker về 0, tắt PostgreSQL sạch, in danh sách PVC, rồi resize node pool về 0.

Xác nhận không còn máy ảo chạy:

```powershell
gcloud container clusters describe depgraph-pilot --zone us-central1-a --format="value(currentNodeCount)"
gcloud compute instances list --project vivid-cache-514312-p2
```

Dòng đầu phải là `0` (hoặc trống), danh sách máy ảo phải trống.

(Tuỳ chọn, **trước** khi chạy `down.ps1`) sao lưu PostgreSQL lên bucket:

```powershell
.\deploy\scripts\storage.ps1 backup-db
```

Không chạy `storage.ps1 pull` vào thư mục `REPO` trước buổi bảo vệ: lệnh này ghi đè file local khác với bucket.

---

## 6. Xử lý sự cố nhanh

| Hiện tượng | Làm gì |
|---|---|
| `up.ps1` báo `Image … not found` | Sai hoặc quên `$env:CLOUDRCA_IMAGE_TAG`. Đặt `v0.3.0` (hoặc `v0.2.0`, `v0.1.0`) rồi chạy lại. Chưa có node nào được bật. |
| Pod `ImagePullBackOff` | Node thiếu quyền đọc Artifact Registry, hoặc image bị xóa. Xem `kubectl -n cloudrca-app describe pod <tên>`. |
| Không thấy nút ca thật / trang Kết quả trống | Đang chạy image `v0.1.0`. Dùng cách 4A, hoặc bật lại với `v0.3.0`. |
| Pod `Pending` | Thiếu RAM: `up.ps1 -Nodes 3` (hoặc 4). Xem lý do: `kubectl -n cloudrca-app describe pod <tên>`. |
| `up.ps1` dừng ở bước 2/5 | Node chưa đăng ký kịp: chờ 1 phút, `up.ps1 -Nodes 0`. |
| Đăng nhập báo `Origin rejected` | Không dùng cổng 3000. Nếu demo local đang chạy thì bấm Ctrl+C ở cửa sổ của nó để tắt, rồi dùng http://localhost:3000. |
| Port-forward cảnh báo liên tục "Tunnel dropped" | Cổng 3000 đang bị chiếm hoặc pod web chưa sẵn sàng. Kiểm tra `kubectl -n cloudrca-app get pods`. |
| Nguồn `jaeger/opensearch/prometheus` đỏ | Pod OTel Demo chưa lên: `kubectl -n depgraph-lab get pods`, chờ thêm. |
| Nguồn `kubernetes` đỏ | Chạy lại `up.ps1 -Nodes 0` (script điền lại IP API server cho NetworkPolicy). |
| Phiên LLM báo thiếu key hoặc lỗi model | Secret còn giữ từ 08/12. Nếu cần tạo lại (chạy trong `REPO`, nơi có `.env`): `& .worktrees\storage-gcs\deploy\scripts\create-llm-secret.ps1 -EnvFile .env` rồi `kubectl -n cloudrca-app rollout restart deployment/cloudrca-worker`. |
| Gemini hết quota / mạng chậm | Chuyển sang cách 4B (replay) hoặc chế độ `Chỉ B1`. |
| GKE live báo thiếu span trong W | Telemetry chưa đủ (cụm vừa bật) hoặc giờ nhập sai. Dùng cách 4A. |
| Mọi thứ hỏng | Phương án dự phòng: demo local trong `REPO` (`.\.venv\Scripts\python.exe -m scripts.demo`, như đã làm trước giờ), có đủ 12 ca thật và trang `/results`. Nhớ `down.ps1` để tắt cụm. |

Xem log:

```powershell
kubectl -n cloudrca-app logs deploy/cloudrca-worker --tail=100
kubectl -n cloudrca-app logs deploy/cloudrca-api --tail=100
```

---

## 7. Câu trả lời ngắn nếu hội đồng hỏi về triển khai

- **Worker có quyền gì?** RBAC Kubernetes chỉ đọc (get/list/watch pods, services, events, deployments, replicasets, get pods/log) trong `depgraph-lab`; không đọc Secret/ConfigMap, không exec, không ghi. Kiểm bằng `.\deploy\scripts\check-rbac.ps1` (17/17 OK ngày 08/12).
- **Mạng?** NetworkPolicy chặn mặc định, chỉ mở web→api, api/worker→postgres, tới 3 cổng kho telemetry, Kubernetes API, DNS và Internet cổng 443 cho LLM. Cụm dùng Dataplane V2 nên policy có hiệu lực. Nói rõ giới hạn: kho telemetry không có xác thực, và egress 443 không lọc theo tên miền (chưa dùng FQDN policy).
- **Agent có đổi được cờ lỗi không?** Không: cổng flagd không được mở và RBAC không cho exec. Chỉ người vận hành bật/tắt cờ bằng quyền kubectl của mình.
- **Dữ liệu có mất khi tắt cụm?** Không: PostgreSQL nằm trên PVC; mật khẩu sinh một lần và giữ qua upgrade/uninstall. Telemetry của OTel Demo thì mất (bộ nhớ/emptyDir), đó là lý do snapshot thực nghiệm được đóng băng và lưu ở bucket GCS riêng.
- **Khoá LLM ở đâu?** Secret `cloudrca-llm`, tạo từ `.env` trên máy, chỉ worker mount. Repo không chứa khóa.

---

## 8. Làm một lần trước buổi bảo vệ: đẩy image `v0.3.0` và sao lưu database

Chạy trên máy chính có Docker Desktop. Bước này đẩy image lên Google Cloud và bật cụm nên có tốn tiền (dưới 1 USD nếu tắt ngay).

```powershell
cd E:\CloudRCA-Agent\CloudRCA-Agent\.worktrees\storage-gcs
gcloud auth configure-docker us-central1-docker.pkg.dev
$env:CLOUDRCA_IMAGE_TAG = "v0.3.0"
.\deploy\scripts\build-push.ps1 -Push -Datasets E:\CloudRCA-Agent\CloudRCA-Agent\datasets
```

Script in `Experiment data: N cases (...)`: chỉ chép `snapshots\<ca>\request.json`, `manifest.json` (bỏ các thư mục `*_invalid_*`) và `results\results.json`; không bao giờ chép `labels\`.

Bật cụm với image mới, kiểm tra, sao lưu database, rồi tắt:

```powershell
.\deploy\scripts\up.ps1 -Nodes 3 -NoPortForward
kubectl -n cloudrca-app exec deploy/cloudrca-api -- ls datasets/snapshots
.\deploy\scripts\storage.ps1 backup-db
gcloud storage ls gs://vivid-cache-514312-p2-cloudrca-data/db-backups/
.\deploy\scripts\down.ps1
```

Lệnh `ls` phải liệt kê các ca; `gcloud storage ls` phải thấy file `.dump` mới. Muốn xem giao diện trước khi tắt thì bỏ `-NoPortForward` (Ctrl+C rồi mới `down.ps1`).
