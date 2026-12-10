# Học code CloudRCA-Agent trong 4 giờ

Tài liệu tự học cho chính tác giả, đi theo đường đi của dữ liệu. Có 6 phần, mỗi phần khoảng 40 phút. Mỗi phần gồm:
- mở file nào, theo thứ tự nào;
- nhìn vào đâu;
- tóm tắt 5 dòng giả mã;
- 2–3 câu tự kiểm tra (đáp án ngắn ngay dưới).

Mẹo: mở VS Code ở thư mục `CloudRCA-Agent`, dùng `Ctrl+P` gõ tên file, `Ctrl+Shift+O` nhảy tới tên hàm.

---

## Phần 1 (40 phút). Bức tranh lớn và chạy thử trên máy

**Ý chính.** Hệ thống nhận một *cửa sổ thời gian sự cố*, thu telemetry (trace, log, metric, sự kiện k8s), đóng băng thành **snapshot**, rồi chạy:
- **B1**: xếp hạng tất định, không dùng LLM;
- **tác tử LLM** (Full-Routed): điều tra và viết báo cáo;
- **validator**: gỡ những phát biểu không có bằng chứng.

Giao diện web hiển thị báo cáo; phần đánh giá (eval) so các cấu hình với đáp án.

**Mở theo thứ tự:**
1. `README.md`: mục *Luồng hoạt động* (bảng D1–D7, E1–E2). Đây là bản đồ.
2. `scripts/demo.py`, hàm `main`: chạy demo cục bộ (API + worker + web) với Postgres tạm.
3. `backend/app.py`, hàm `create_app`: các endpoint FastAPI (đăng nhập, tạo sự cố, xem báo cáo).
4. `backend/worker.py`: `run_once` lấy việc trong hàng đợi; `_run_llm` gọi `investigate`.
5. `frontend/app/page.tsx` (trang điều tra) và `frontend/app/results/page.tsx` (bảng kết quả thực nghiệm).

**Chạy thử** (không cần cụm, không cần key: chế độ chỉ B1):
```powershell
.\.venv\Scripts\python.exe -B -m scripts.demo
```

**Giả mã:**
```
người dùng chọn sự cố trên web -> API lưu "incident" vào Postgres
worker lấy incident -> tải snapshot (hoặc thu live) -> analyze_input (B1, đồ thị, bằng chứng)
nếu có key LLM: investigate(...) -> báo cáo JSON đã qua validator
lưu báo cáo + bằng chứng -> web hiển thị
eval/run.py làm đúng việc đó cho từng ca, rồi so với đáp án
```

**Tự kiểm tra:**
- *Không có key LLM thì hệ thống còn chạy không?* Có, chỉ có B1 và bảng tín hiệu.
- *Đáp án (service gốc) nằm ở đâu, agent có thấy không?* Ở `eval/cases.py`, chỉ phía eval; agent không bao giờ thấy.
- *Worker và API nói chuyện qua đâu?* Qua bảng trong Postgres (`backend/database.py`).

---

## Phần 2 (40 phút). Thu dữ liệu, snapshot, evidence ID, che nhãn

**Mở theo thứ tự:**
1. `scripts/experiment/inject.py`:
   - `set_live_flag`: bật/tắt cờ lỗi trong flagd;
   - `write_label`: ghi `t_on`/`t_off` vào `datasets/labels/` (ngoài Git).
2. `scripts/experiment/infra.py`: lỗi hạ tầng bằng kubectl (scale về 0, giới hạn CPU/RAM). `restore_patch` khôi phục đúng cấu hình cũ.
3. `scripts/experiment/export.py`:
   - `windows_for`: W = [T, T+10 phút), B = [T−20, T−10 phút);
   - `validate_capture` cùng `fault_check`: tiêu chí hợp lệ (span lỗi, RAM/CPU, p95, vắng mặt, sự kiện Warning).
4. `shared/capture.py`:
   - `capture`: gọi Jaeger, OpenSearch, Prometheus, `kubectl get events`;
   - `normalize_*`: chuẩn hoá dữ liệu;
   - `scrub_labels`: che các chuỗi trùng tên cờ/đáp án.
5. `shared/redaction.py`, `redact_content`: che secret, email, IP.
6. `backend/analysis.py`, `analyze_input`: biến snapshot thành `correlation`, gồm `evidence` (sổ bằng chứng), `graph`, `b1`, `gaps`.

**Nhìn vào đâu:** mở một `datasets/snapshots/<ca>/request.json` (ví dụ `cartFailure`) để thấy `window`, `baseline`, `signals.metrics`, `signals.events`. Mỗi bằng chứng có ID dạng:
- `ev:span:<trace>/<span>`;
- `ev:log:...`;
- `ev:tpl:<service>/<sha>`: mẫu log do Drain3 gom;
- `ev:k8s:<uid>`;
- `ev:metric:...`.

**Giả mã:**
```
inject --on (ghi t_on) ; chờ 11 phút ; inject --off (ghi t_off)
export: W, B từ t_on -> capture() đọc 4 nguồn -> chuẩn hoá -> che nhãn/secret
validate_capture: W có thể hiện lỗi ở service gốc không? không -> loại ca
đóng băng request.json + manifest.json (sha256)
analyze_input: mỗi span/log/metric/sự kiện -> một evidence ID ổn định
```

**Tự kiểm tra:**
- *Vì sao chờ 30 phút giữa hai ca?* Để B của ca sau không chứa lỗi của ca trước.
- *Ca bị loại khi nào?* Khi không qua tiêu chí đã commit trước khi thu; ngưỡng không được nới.
- *Evidence ID dùng để làm gì?* Mọi phát biểu của agent phải dẫn ID; validator kiểm ID có thật và nằm trong W/B.

---

## Phần 3 (40 phút). Đồ thị gọi và điểm B1, đi qua ca paymentUnreachable

**Mở theo thứ tự:**
1. `shared/service_graph.py`: `trace_parent_links`, `build_service_graph`. Cạnh caller → callee lấy từ quan hệ cha–con giữa span của hai service khác nhau.
2. `shared/trace_stats.py`, `analyze_snapshot`: **B0** = xếp theo số span lỗi; `nearest_rank_p95`.
3. `shared/correlation.py`, `compute_self_times`: thời gian *tự thân* của span (trừ thời gian con).
4. `shared/b1.py`:
   - `analyze_b1`: tính 5 thành phần cho từng service;
   - `combine_components`: chuẩn hoá theo cột lớn nhất, trọng số 0,2 mỗi thành phần, nhân (1 − 0,5·P_prop).
5. `docs/` có mô tả B1. So từng thành phần với code.

**Năm thành phần:**
- `E_own`: lỗi tự sinh (span lỗi không có con lỗi);
- `L_self`: độ trễ tự thân tăng;
- `G_log`: mẫu log lỗi mới;
- `K_k8s`: sự kiện k8s;
- `M_res`: CPU/RAM tăng.

`P_prop` là tỉ lệ span lỗi *có con lỗi ở service khác*, tức lỗi lan từ dưới lên.

**Ví dụ thật, paymentUnreachable** (đáp án: checkout bị cấu hình sai địa chỉ payment):
- B0 xếp **frontend** đầu (40 span lỗi), checkout và frontend-proxy cùng 20. Đếm lỗi thì frontend "trông" tệ nhất.
- B1 cho **checkout**:
  - các thành phần sau chuẩn hoá: E_own = 1,0, L_self = 1,0, G_log = 0, K_k8s = 0, M_res = 0,119;
  - P_prop = 0/20 = 0 (lỗi không lan từ dưới lên);
  - điểm = 0,2 × (1 + 1 + 0 + 0 + 0,119) × (1 − 0) ≈ **0,424**, xếp hạng 1.
- frontend có P_prop = 10/40 = 0,25 và E_own = 0, điểm chỉ khoảng 0,015.
- payment **không có span nào** trong W (request không tới được), nên E_own và L_self ghi `missing_reason = no_spans_in_analysis_window`. Đây là thiếu dữ liệu, không phải bằng 0.

**Giả mã:**
```
cho mỗi service: E_own, L_self, G_log, K_k8s, M_res (thiếu thì ghi lý do)
chuẩn hoá mỗi cột theo giá trị lớn nhất
partial = 0.2 * tổng các cột có dữ liệu
P_prop = span lỗi có con lỗi khác service / span lỗi trong W
score = partial * (1 - 0.5 * P_prop) ; xếp giảm dần
```

**Tự kiểm tra:**
- *Vì sao B1 thắng B0 ở ca này?* E_own và P_prop tách service *tạo* lỗi (checkout) khỏi service *nhận* lỗi lan (frontend).
- *Vì sao B1 mù ở ca email crash hay ad = 0?* Service gốc không có span nào, nên không có E_own; chỉ bên gọi có lỗi, và B1 xếp bên gọi lên đầu.
- *Thiếu dữ liệu có bị tính là 0 không?* Không: ghi null kèm lý do, và không chia lại trọng số.

---

## Phần 4 (50 phút). Tác tử: coordinator, router, hai tác tử kiểm, luật dừng, v2, v3

**Mở theo thứ tự (tất cả trong `backend/agents.py` trừ khi ghi khác):**
1. `SnapshotTools`: 10 công cụ **chỉ đọc** trên snapshot: `TRACE_TOOLS` (`find_traces`, `get_trace`, `get_service_dependencies`, `get_neighbors`), `CONTEXT_TOOLS` (`search_logs`, `get_log_templates`, `query_metric`, `get_k8s_context`, `get_k8s_events`) và `get_evidence`.
2. `build_overview`: Top-5 B1 kèm thành phần, `error_frontier`, gaps. Đây là đầu vào của coordinator.
3. `error_frontier`, `edge_stats`: manh mối đồ thị (nơi lỗi bắt đầu, cạnh có lỗi tăng), là *gợi ý*, không phải bằng chứng.
4. `investigate` (hàm chính):
   - `coordinate`: LLM đặt tối đa 3 giả thuyết;
   - `route`: LLM router chọn `trace | context | replan | synthesize`, tối đa `ROUTED_STEPS = 6`;
   - `routed_trace`, `routed_context`: hai tác tử kiểm, trả `supports | refutes | inconclusive` (luật trong `VERDICT_RULE`);
   - `confirmed_hypotheses`: **luật dừng sớm** khi một giả thuyết có ≥ 2 bằng chứng, ≥ 2 loại nguồn, có trong W và không bị bác bỏ;
   - `synthesize`: viết báo cáo, có một lượt `synthesizer_repair`.
5. `backend/llm.py`: `Budget` (12 lượt LLM, 30 lượt công cụ, 90 KB đầu vào), `ModelCalls`, profile `single_groq`.
6. **v2**, `eval/anchor.py`, `anchor_to_b1`: giữ hạng 1 của B1 trừ khi tác tử có bằng chứng mạnh hơn. Không gọi thêm LLM.
7. **v3**:
   - `backend/candidates.py`, `anomaly_candidates`: dò service **im lặng** (span giảm ≥ 80% *và* chính nó có sự kiện k8s hoặc mất metric), **sự kiện Warning**, **RAM/CPU ≥ 1,5×**, **độ trễ tự thân ≥ 2×**;
   - `backend/agents.py`, `v3_hypotheses`: giả thuyết luôn gồm hạng 1 B1 và các ứng viên; mỗi giả thuyết được kiểm ít nhất 1 lần, ứng viên kiểm bằng log/metric trước;
   - `eval/anchor.py`, `v3_rank`: ứng viên nằm **phía dưới** hạng 1 B1 trên đồ thị gọi thay hạng 1 nếu được *supports* hoặc có tín hiệu mạnh (im lặng/Warning) và không bị *refutes*.

**Giả mã (Full-Routed):**
```
H = coordinator(overview B1 + manh mối)            # v3: H += ứng viên bất thường
lặp tối đa 6 bước: router chọn (tác tử, giả thuyết)
    tác tử gọi công cụ chỉ đọc -> verdict + evidence IDs
    nếu có giả thuyết đã xác nhận -> dừng           # v3: chỉ khi mọi giả thuyết đã kiểm 1 lần
báo cáo = synthesizer(findings) -> validator -> (sửa 1 lần nếu thiếu gốc)
```

**Tự kiểm tra:**
- *Vì sao v1/v2 sai ở test2?* Giả thuyết chỉ lấy từ B1. B1 sai thì tác tử kiểm sai chỗ, và v2 lại tin B1.
- *v3 vá điều đó bằng cách nào mà vẫn dựa vào đồ thị?* Thêm nghi phạm từ tín hiệu B1 bỏ sót, rồi dùng đồ thị để xét ứng viên có nằm phía dưới (là callee của) hạng 1 B1 không.
- *Tại sao service payment ở paymentUnreachable không thành ứng viên "im lặng"?* Vì pod payment vẫn khoẻ (metric vẫn có, không có sự kiện k8s); nó chỉ không được ai gọi tới.

---

## Phần 5 (40 phút). Validator và đánh giá

**Mở theo thứ tự:**
1. `backend/agents.py`:
   - `validate_report` gỡ phát biểu có ID không tồn tại hoặc ngoài W, metric không cao hơn đỉnh B (`_metric_not_elevated`), bước lan truyền không có cạnh gọi thật hay không có span lỗi trong W (`_propagation_problem`);
   - `_source_types`: đếm loại nguồn.
2. `eval/cases.py`: `CASES` (ca, split, đáp án, mô tả triệu chứng trung tính) và `FAULT_TYPES` (loại lỗi).
3. `eval/run.py`:
   - `run_case`: chạy B0, B1, B2, Full-Routed, v2, v3 trên một ca;
   - `summarize`, `_aggregate`: các cột của bảng;
   - `derive_v2_rows`: tính v2 từ báo cáo đã lưu.
4. `eval/metrics.py`:
   - `hit_rank`, `ac_at_k`, `avg_at_k` (theo RCAEval);
   - `citation_validity`, `claims_removed_rate`, `propagation_validity`.
5. `eval/b2.py`, `run_b2`: baseline LLM 1 lượt (tóm tắt + một lần gọi).
6. `eval/fault_type.py`, `classify`: bảng từ khoá, cho ra 6 loại lỗi; `fault_type_match`.
7. `eval/ablation.py`: bỏ validator, so bản nháp với báo cáo cuối (0 token).
8. `eval/blind.py`: phiếu chấm mù (`export`) và nhập điểm (`import`).

**Giả mã:**
```
cho mỗi ca hợp lệ: cho mỗi cấu hình: ranking (Top-5)
hit_rank = vị trí của đáp án trong ranking
AC@k = tỉ lệ ca có đáp án trong Top-k ; Avg@5 = trung bình AC@1..5
citation = tỉ lệ ID được dẫn có thật và nằm trong W/B
đúng loại lỗi = classify(văn bản cơ chế) == FAULT_TYPES[ca]
```

**Tự kiểm tra:**
- *AC@1 = 0,5 trên 2 ca nghĩa là gì?* Đúng hạng 1 ở 1 trong 2 ca.
- *Bỏ validator thì sao?* Khoảng 46% phát biểu không có căn cứ sẽ được gửi đi; ID vẫn hợp lệ, LLM không bịa ID.
- *Vì sao 8 ca cũ là "v3-dev"?* v3 được thiết kế sau khi xem chúng, nên chỉ ca test3 (thu sau tag `experiment-c-freeze`) mới là kết quả test của v3.

---

## Phần 6 (30 phút). Triển khai: Docker, Helm, GKE

*Code triển khai nằm ở nhánh `deploy/k8s-helm` (worktree `.worktrees/deploy-k8s`).*

**Mở theo thứ tự:**
1. `deploy/docker/backend.Dockerfile` (target `api` và `worker`) và `deploy/docker/web.Dockerfile`.
2. `deploy/scripts/common.ps1`: tên project, cụm, namespace `cloudrca-app`, registry, tag image.
3. `deploy/scripts/build-push.ps1`: build 3 image, đẩy lên Artifact Registry (đang chạy `v0.2.0`).
4. `deploy/scripts/up.ps1` và `down.ps1`:
   - `up.ps1`: bật node pool, `helm upgrade --install`, kiểm sức khoẻ, port-forward;
   - `down.ps1`: về 0 node.
5. `deploy/helm/cloudrca/`:
   - PostgreSQL có PVC (dữ liệu còn khi tắt cụm);
   - worker có **Role chỉ đọc** trong `depgraph-lab`;
   - key LLM lấy từ Secret ngoài Git;
   - NetworkPolicy chặn mặc định.
6. `docs/k8s-runbook.md`, `docs/acceptance.md`: F11 (quyền chỉ đọc, 17/17) và F12 (tắt/bật lại, dữ liệu còn).

**Giả mã:**
```
build-push.ps1 -Push : docker build api/worker/web -> push registry:tag
up.ps1 : resize node pool 2 -> helm upgrade --install (images.tag) -> rollout status
worker trong cụm đọc Jaeger/OpenSearch/Prometheus/k8s events (chỉ đọc) -> chạy như ở máy
down.ps1 : resize node pool 0 (PVC giữ dữ liệu)
muốn chạy code mới: build tag mới -> helm upgrade
```

**Tự kiểm tra:**
- *Sửa code xong, cụm có tự cập nhật không?* Không: phải build image tag mới rồi `helm upgrade`.
- *Agent có quyền sửa gì trong cụm không?* Không: Role của worker (`rbac.workerRules` trong `deploy/helm/cloudrca/values.yaml`) chỉ có get/list/watch, không đọc Secret, không exec; F11 kiểm 17/17 bằng `kubectl auth can-i`.
- *Tắt cụm có mất báo cáo không?* Không: Postgres nằm trên PVC (F12). Nhưng Jaeger/OpenSearch/Prometheus của demo thì mất dữ liệu cũ.
