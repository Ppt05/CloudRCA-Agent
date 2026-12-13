# Demo CloudRCA trên GKE từ một laptop khác

Hướng dẫn cho trường hợp demo trên một máy không phải máy chính (ví dụ laptop mang lên phòng bảo vệ). Hướng dẫn đầy đủ về giao diện và xử lý sự cố nằm trong `docs/demo-gke.md`; file này chỉ nói phần khác biệt khi đổi máy.

Cụm: `depgraph-pilot`, zone `us-central1-a`, project `vivid-cache-514312-p2`, namespace `cloudrca-app`.

## Điều cần biết trước

**Không có link web công khai.** Web CloudRCA chỉ là Service nội bộ trong cụm và được mở bằng `kubectl port-forward` tới `http://localhost:3000`. Vì vậy máy nào muốn mở giao diện cũng phải có `gcloud` + `kubectl` và đăng nhập Google có quyền trên project. Không gửi link cho máy khác được, và không mở qua mạng LAN được: API chỉ nhận yêu cầu từ `http://localhost:3000` hoặc `http://127.0.0.1:3000`, địa chỉ khác bị chặn "Origin rejected".

Chart có chế độ địa chỉ HTTPS công khai (`web.public`, GKE Ingress + chứng chỉ Google), nhưng chưa từng chạy thử, cần 15–60 phút để cấp chứng chỉ và tốn tiền load balancer. Không nên bật ngay trước buổi bảo vệ.

Hai trường hợp:

| | Trường hợp A | Trường hợp B |
|---|---|---|
| Ai bật/tắt cụm | Máy chính (`up.ps1` / `down.ps1`) | Chính laptop này |
| Laptop này cần | gcloud, kubectl, plugin GKE | thêm Helm và repo nhánh `storage-gcs` |
| Thời gian cài | 10–15 phút | 20–30 phút |

---

## 1. Cài công cụ (cả hai trường hợp)

PowerShell (Windows):

```powershell
winget install Google.CloudSDK
winget install Kubernetes.kubectl
```

Mở **PowerShell mới**, rồi:

```powershell
gcloud components install gke-gcloud-auth-plugin
gcloud --version
kubectl version --client
```

macOS (Homebrew), nếu laptop là Mac:

```bash
brew install --cask google-cloud-sdk
brew install kubectl
gcloud components install gke-gcloud-auth-plugin
```

## 2. Đăng nhập và lấy quyền vào cụm (cả hai trường hợp)

Dùng **cùng tài khoản Google** đang sở hữu project (hoặc một tài khoản đã được cấp vai trò Kubernetes Engine Developer trên project).

```powershell
gcloud auth login
gcloud config set project vivid-cache-514312-p2
gcloud container clusters get-credentials depgraph-pilot --zone us-central1-a --project vivid-cache-514312-p2
kubectl get nodes
```

`kubectl get nodes` trả về danh sách node (khi cụm đang bật) hoặc `No resources found` (cụm đang 0 node) là đã kết nối được.

Không cần chép file `.env` hay khóa LLM sang máy này: khóa đã nằm trong Secret `cloudrca-llm` trong cụm.

---

## 3. Trường hợp A: máy chính đã bật cụm, laptop này chỉ mở giao diện

Trên **máy chính** (làm trước):

```powershell
cd E:\CloudRCA-Agent\CloudRCA-Agent\.worktrees\storage-gcs
$env:CLOUDRCA_IMAGE_TAG = "v0.3.0"
.\deploy\scripts\up.ps1 -Nodes 3 -NoPortForward
```

Trên **laptop này**:

1. Kiểm tra 4 pod đã sẵn sàng:

   ```powershell
   kubectl -n cloudrca-app get pods
   ```

2. Lấy mật khẩu đăng nhập (email là `demo@cloudrca.local`):

   ```powershell
   [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n cloudrca-app get secret cloudrca-login -o jsonpath='{.data.password}')))
   ```

   Trên Mac/Linux:

   ```bash
   kubectl -n cloudrca-app get secret cloudrca-login -o jsonpath='{.data.password}' | base64 -d; echo
   ```

3. Mở đường hầm và **để nguyên cửa sổ này**:

   ```powershell
   kubectl -n cloudrca-app port-forward svc/cloudrca-web 3000:3000
   ```

   Nếu đường hầm rớt (thường sau một lúc không dùng), chạy lại đúng lệnh này.

4. Mở trình duyệt tới **http://localhost:3000**, đăng nhập, rồi demo theo mục 4 của `docs/demo-gke.md`.

Sau buổi demo, **máy chính** tắt cụm:

```powershell
.\deploy\scripts\down.ps1
```

Nếu máy chính không ở gần, laptop này cũng tắt được bằng hai lệnh dưới. Không có `down.ps1` thì PostgreSQL không được tắt sạch trước, nhưng dữ liệu vẫn nằm trên PVC:

```powershell
kubectl -n cloudrca-app scale deployment/cloudrca-web deployment/cloudrca-api deployment/cloudrca-worker statefulset/cloudrca-postgres --replicas=0
gcloud container clusters resize depgraph-pilot --node-pool default-pool --num-nodes 0 --zone us-central1-a --project vivid-cache-514312-p2 --quiet
```

---

## 4. Trường hợp B: laptop này tự bật và tắt cụm

### 4.1. Cài thêm Helm và Git

```powershell
winget install Helm.Helm
winget install Git.Git
```

Mở PowerShell mới, kiểm tra `helm version` và `git --version`.

### 4.2. Lấy code nhánh `storage-gcs`

Repo là `https://github.com/Ppt05/CloudRCA-Agent`. Nếu repo private, Git sẽ mở trình duyệt để đăng nhập GitHub.

```powershell
cd $HOME
git clone --branch storage-gcs https://github.com/Ppt05/CloudRCA-Agent.git
cd CloudRCA-Agent
```

Chỉ cần nhánh này để chạy `deploy\scripts\*.ps1`. Không cần Python, Node hay Docker: image đã có sẵn trên Artifact Registry.

Nếu PowerShell chặn chạy script (`running scripts is disabled`), cho phép trong cửa sổ hiện tại:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

### 4.3. Bật cụm

```powershell
$env:CLOUDRCA_IMAGE_TAG = "v0.3.0"
$env:GEMINI_MODEL = "gemini-4-hydrogen"
.\deploy\scripts\up.ps1 -Nodes 3
```

Script resize node pool (bắt đầu tính tiền), chờ node, chạy `helm upgrade --install`, chờ 4 pod, rồi mở port-forward cổng 3000 và tự nối lại khi rớt. Thấy `5/5 Port-forward http://localhost:3000` là xong; để nguyên cửa sổ này.

- Nếu `v0.3.0` chưa được đẩy lên Artifact Registry thì dùng `v0.2.0` (có ca thật nhưng chưa có ca test4) hoặc `v0.1.0` (không có nút ca thật và trang Kết quả thực nghiệm, xem mục 4A trong `docs/demo-gke.md`).
- Nếu script dừng giữa chừng, chạy lại `.\deploy\scripts\up.ps1 -Nodes 0` (không resize nữa).

### 4.4. Lấy mật khẩu, mở giao diện

Ở một cửa sổ PowerShell khác, lấy mật khẩu như bước 2 của trường hợp A, rồi mở **http://localhost:3000**.

### 4.5. Tắt cụm sau demo (bắt buộc)

Ở cửa sổ port-forward bấm **Ctrl+C** (có thể vài lần), rồi:

```powershell
.\deploy\scripts\down.ps1
gcloud container clusters describe depgraph-pilot --zone us-central1-a --format="value(currentNodeCount)"
```

Kết quả phải là `0` (hoặc trống).

---

## 5. Lỗi hay gặp khi đổi máy

| Hiện tượng | Cách xử lý |
|---|---|
| `gke-gcloud-auth-plugin not found` | `gcloud components install gke-gcloud-auth-plugin`, mở terminal mới. |
| `kubectl` báo `Unauthorized` / hết hạn đăng nhập | `gcloud auth login` rồi chạy lại `get-credentials`. |
| `Forbidden` khi `get secret` hoặc `helm` | Tài khoản Google thiếu quyền trên project. Dùng tài khoản chủ project. |
| `helm is not on PATH` | Cài Helm rồi mở PowerShell mới. |
| Trình duyệt báo `Origin rejected` khi đăng nhập | Không mở đúng `http://localhost:3000` (cổng khác, IP LAN). |
| Cổng 3000 đã bị dùng | Có ứng dụng khác trên cổng 3000 (ví dụ một dự án Next.js); tắt nó đi. Port-forward phải dùng cổng 3000. |
| Mạng phòng bảo vệ chặn | Dùng 4G điện thoại; port-forward chỉ cần HTTPS tới Google Cloud. |
