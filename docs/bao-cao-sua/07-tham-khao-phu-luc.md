# TÀI LIỆU THAM KHẢO {-}

[1] B. H. Sigelman, L. A. Barroso, M. Burrows, P. Stephenson, M. Plakal, D. Beaver, S. Jaspan, C. Shanbhag, "Dapper, a Large-Scale Distributed Systems Tracing Infrastructure," Google Technical Report dapper-2010-1, 2010.

[2] P. He, J. Zhu, Z. Zheng, M. R. Lyu, "Drain: An Online Log Parsing Approach with Fixed Depth Tree," in *Proc. IEEE International Conference on Web Services (ICWS)*, 2017.

[3] G. Yu, P. Chen, H. Chen, Z. Guan, Z. Huang, L. Jing, T. Weng, X. Sun, X. Li, "MicroRank: End-to-End Latency Issue Localization with Extended Spectrum Analysis in Microservice Environments," in *Proc. The Web Conference (WWW)*, 2021.

[4] Z. Li et al., "Practical Root Cause Localization for Microservice Systems via Trace Analysis," in *Proc. IEEE/ACM International Symposium on Quality of Service (IWQoS)*, 2021.

[5] D. Liu et al., "MicroHECL: High-Efficient Root Cause Localization in Large-Scale Microservice Systems," in *Proc. IEEE/ACM International Conference on Software Engineering: Software Engineering in Practice (ICSE-SEIP)*, 2021.

[6] M. Li et al., "Causal Inference-Based Root Cause Analysis for Online Service Systems with Intervention Recognition," in *Proc. ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD)*, 2022.

[7] A. Ikram, S. Chakraborty, S. Mitra, S. Saini, S. Bagchi, M. Kocaoglu, "Root Cause Analysis of Failures in Microservices through Causal Discovery," in *Advances in Neural Information Processing Systems (NeurIPS)*, 2022.

[8] L. Pham, H. Ha, H. Zhang, "BARO: Robust Root Cause Analysis for Microservices via Multivariate Bayesian Online Change Point Detection," in *Proc. ACM International Conference on the Foundations of Software Engineering (FSE)*, 2024.

[9] C. Lee, T. Yang, Z. Chen, Y. Su, M. R. Lyu, "Eadro: An End-to-End Troubleshooting Framework for Microservices on Multi-source Data," in *Proc. IEEE/ACM International Conference on Software Engineering (ICSE)*, 2023.

[10] G. Yu et al., "Nezha: Interpretable Fine-Grained Root Causes Analysis for Microservices on Multi-modal Observability Data," in *Proc. ACM Joint European Software Engineering Conference and Symposium on the Foundations of Software Engineering (ESEC/FSE)*, 2023.

[11] S. Yao, J. Zhao, D. Yu, N. Du, I. Shafran, K. Narasimhan, Y. Cao, "ReAct: Synergizing Reasoning and Acting in Language Models," in *Proc. International Conference on Learning Representations (ICLR)*, 2023.

[12] Y. Chen et al., "Automatic Root Cause Analysis via Large Language Models for Cloud Incidents," in *Proc. European Conference on Computer Systems (EuroSys)*, 2024.

[13] Z. Wang et al., "RCAgent: Cloud Root Cause Analysis by Autonomous Agents with Tool-Augmented Large Language Models," in *Proc. ACM International Conference on Information and Knowledge Management (CIKM)*, 2024.

[14] L. Pham, H. Zhang, H. Ha, F. Salim, X. Zhang, "RCAEval: A Benchmark for Root Cause Analysis of Microservice Systems with Telemetry Data," in *Companion Proceedings of the ACM Web Conference (WWW Companion)*, 2025.

[15] J. Xu et al., "OpenRCA: Can Large Language Models Locate the Root Cause of Software Failures?," in *Proc. International Conference on Learning Representations (ICLR)*, 2025.

[16] OpenTelemetry Authors, "OpenTelemetry Documentation," https://opentelemetry.io/docs/ (truy cập 12/2026).

[17] OpenTelemetry Authors, "OpenTelemetry Demo Documentation," https://opentelemetry.io/docs/demo/ (truy cập 12/2026).

[18] The Kubernetes Authors, "Kubernetes Documentation," https://kubernetes.io/docs/ (truy cập 12/2026).

[19] B. Burns, B. Grant, D. Oppenheimer, E. Brewer, J. Wilkes, "Borg, Omega, and Kubernetes," *ACM Queue*, vol. 14, no. 1, 2016.

*Ghi chú cho tác giả: trước khi nộp, đối chiếu lại số trang và DOI của từng bài trên trang của hội nghị.*

# PHỤ LỤC {-}

## Phụ lục A. Tái lập kết quả {-}

- Mã nguồn: nhánh `exp/experiment-live`. Các tag đóng băng: `experiment-a-freeze` (phương pháp), `experiment-b-freeze` (luật v2), `experiment-c-freeze` (v3 và tiêu chí test3), `experiment-d-freeze` (tiêu chí test4, v3 giữ nguyên).
- Chạy đánh giá (cần biến môi trường `CLOUDRCA_ENV_FILE` trỏ tới file khoá và `CLOUDRCA_LLM_PROFILE=single_groq`):

```
python -B -m eval.run --split test --configs B0,B1,B2,Full-Routed
python -B -m eval.run --split test2 --configs B0,B1,B2,Full-Routed
python -B -m eval.run --derive-v2
python -B -m eval.run --split test3 --configs B0,B1,B2
python -B -m eval.run --split test3 --configs Full-Routed-v3 --runs 2
python -B -m eval.ablation
```

- Kết quả: `datasets/results/summary.md`, `results.json`, `ablation.md`. Lời gọi LLM đã ghi: `datasets/runs/<ca>/`. Quy trình thu dữ liệu: `docs/experiment-runbook.md`. Kiểm thử tự động: `python -B -m unittest discover -s tests`.

## Phụ lục B. Các luật chính trong prompt {-}

Prompt được viết bằng tiếng Anh trong mã nguồn (`backend/agents.py`). Các đoạn dưới đây là bản dịch nội dung chính.

**Router.** Chọn bước kế tiếp và trả JSON `{"action": "trace|context|replan|synthesize", "hypothesis_id": "H1", "reason": "..."}`. *trace*: kiểm trace lỗi và liên kết gọi của service trong giả thuyết. *context*: kiểm log, mẫu log và metric CPU/bộ nhớ. *replan* (tối đa 1 lần): sửa giả thuyết khi các giả thuyết đã kiểm không được ủng hộ. *synthesize*: dừng khi một giả thuyết được hai loại nguồn telemetry ủng hộ, hoặc khi không bước nào còn lại có khả năng giúp. Không lặp lại bước đã kiểm. Ưu tiên giả thuyết có service trong `error_frontier` hoặc là callee của một cạnh trong `growing_links`; với một giả thuyết, tìm cả bằng chứng trace lẫn log/metric; sau kết quả bác bỏ thì chuyển giả thuyết khác. `error_frontier` và `growing_links` là manh mối, không phải bằng chứng.

**Giả thuyết.** Mỗi giả thuyết là một phát biểu kiểm chứng được về lỗi của chính một service trong W; không ghép với phát biểu về service khác hay ảnh hưởng phía dưới.

**Kết luận của agent kiểm.** *supports* khi quan sát cho thấy chính service trong giả thuyết hỏng trong W (span lỗi hoặc log lỗi, hoặc độ trễ, CPU, bộ nhớ cao hơn baseline), kể cả khi không thấy ảnh hưởng phía dưới. *refutes* chỉ khi quan sát có loại dữ liệu kiểm được cơ chế của giả thuyết và dữ liệu đó bình thường trong W (span trace không thể hiện bão hoà CPU hay bộ nhớ, nên không bao giờ bác bỏ giả thuyết tài nguyên). Các trường hợp khác là *inconclusive*.

**Bổ sung của v3.** `anomaly_candidates` liệt kê các service có tín hiệu B1 bỏ sót (im lặng trong W, sự kiện Warning, bộ nhớ hoặc CPU cao hơn baseline, độ trễ tự thân cao hơn baseline): là manh mối, không phải bằng chứng. Khi lỗi nói một lời gọi không kết nối hoặc không phân giải được, xét cả khả năng lỗi cấu hình của chính bên gọi, không chỉ bên bị gọi.

## Phụ lục C. Ví dụ báo cáo {-}

Báo cáo cuối của Full-Routed cho ca cartFailure (tập test, đáp án: cart), trích các trường chính:

| Trường | Nội dung |
|---|---|
| Service gốc | cart |
| Cơ chế | Redis connection failures increase Cart own errors |
| Độ tin cậy | low |
| Mô tả | Own error rate in Cart rose (E_own > 0), likely due to Redis connectivity issues. |
| Bằng chứng | `ev:span:171451ae.../49be151e...` (một span lỗi của cart trong W) |
| Lan truyền | (trống: phát biểu lan truyền đã bị validator gỡ vì không có cạnh gọi quan sát được giữa các service được dẫn) |
| Giả thuyết thay thế | High latency in Cart could also impact performance. (có bằng chứng span) |
| Khoảng trống | thiếu metric độ trễ cấp pod của cart; không có thống kê CPU/bộ nhớ lúc lỗi tăng; phát biểu lan truyền bị gỡ; ít hơn hai loại nguồn ủng hộ giả thuyết; router dừng vì giả thuyết đã xác nhận |
| Bước tiếp theo | thu CPU/bộ nhớ của pod cart lúc lỗi; tăng tỉ lệ lấy mẫu span cho lời gọi checkout → cart |

: Bảng C.1: Ví dụ báo cáo của Full-Routed (ca cartFailure)

Ví dụ cho thấy cách validator hoạt động: chuỗi lan truyền do LLM viết đã bị gỡ và ghi lý do vào phần khoảng trống, nên người đọc biết phần nào của báo cáo không có căn cứ.

## Phụ lục D. Cấu hình Helm chính {-}

```
images:
  registry: us-central1-docker.pkg.dev/<project>/cloudrca
  tag: v0.2.0
target:
  namespace: depgraph-lab
  jaegerUrl: http://jaeger.depgraph-lab.svc.cluster.local:16686/jaeger/ui
  opensearchUrl: http://opensearch.depgraph-lab.svc.cluster.local:9200
  prometheusUrl: http://prometheus.depgraph-lab.svc.cluster.local:9090
llm:
  existingSecret: cloudrca-llm      # tạo từ .env, không nằm trong Git
worker:
  replicas: 1                       # khoá tư vấn PostgreSQL: chỉ một worker xử lý
networkPolicy:
  enabled: true                     # chặn mặc định, mở từng luồng
web:
  public:
    enabled: false                  # bật khi demo: Ingress + chứng chỉ Google
```
