# Phiếu chấm tay mù: cơ chế nguyên nhân gốc

16 báo cáo, mã ngẫu nhiên, đã che tên cấu hình. Chấm theo thang ở `docs/experiment-runbook.md` mục 3:

- **2 — đúng:** đúng service gốc **và** nêu đúng loại cơ chế **và** ít nhất một bằng chứng thể hiện cơ chế đó;
- **1 — đúng một phần:** đúng service nhưng cơ chế mơ hồ/sai một nửa; hoặc sai service nhưng cơ chế đúng có nêu ở tóm tắt/giả thuyết thay thế kèm bằng chứng;
- **0 — sai:** sai hoặc không có service gốc, và cơ chế đúng không xuất hiện.

Ghi điểm vào `docs/cham-tay/diem.csv` (cột `diem` = 0/1/2, cột `ly_do` = một dòng). **Đừng mở `.local/blind-key.json` trước khi chấm xong.**

## R01

**Ca:** cartFailure. **Triệu chứng người dùng báo:** Người dùng báo lỗi ở bước cuối khi đặt hàng.
**Đáp án (chỉ phía chấm):** service gốc `cart`; cơ chế: cart EmptyCart fails against its store; checkout sees errors.

**Báo cáo:**

- Tóm tắt: Multiple EmptyCart calls fail, traced to cart service errors and Redis connection issues. (bằng chứng: `ev:tpl:cart/44e998871b9eba82a7312f8e76c8064d78b641710714e711d78d81068a644d8a`, `ev:span:2dca7af7b3256aebd0fc410aefdc06db/51f87b2a4f17ebe5`)
- Nguyên nhân gốc: service `cart`; cơ chế: Redis connection failure; độ tin cậy: high
  - Mô tả: Cart service cannot connect to its Redis backend (valkey-cart), causing EmptyCart RPC failures. (bằng chứng: `ev:tpl:cart/44e998871b9eba82a7312f8e76c8064d78b641710714e711d78d81068a644d8a`, `ev:span:2dca7af7b3256aebd0fc410aefdc06db/51f87b2a4f17ebe5`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Investigate ad service EventStream errors, though unrelated to cart failures. (bằng chứng: `ev:span:2fc6daf8ccd432d089b6411ef1c4a1c0/adb95db5e7a18a56`)
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Check Redis endpoint health and network connectivity.
  - Restart or scale valkey-cart instance.
  - Review cart service retry logic.

**Điểm R01:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R02

**Ca:** cartFailure. **Triệu chứng người dùng báo:** Người dùng báo lỗi ở bước cuối khi đặt hàng.
**Đáp án (chỉ phía chấm):** service gốc `cart`; cơ chế: cart EmptyCart fails against its store; checkout sees errors.

**Báo cáo:**

- Tóm tắt: Cart service shows increased own errors (redis connection failures) correlating with checkout failures. (bằng chứng: `ev:span:171451ae2a6002d13b13f3a305c07f5f/49be151e9baa0bf4`, `ev:log:otel-logs-2026-12-09/4cGSW6IBTHWXELZaRDqt`)
- Nguyên nhân gốc: service `cart`; cơ chế: Redis connection failures increase Cart own errors; độ tin cậy: low
  - Mô tả: Own error rate in Cart rose (E_own>0), likely due to Redis connectivity issues. (bằng chứng: `ev:span:171451ae2a6002d13b13f3a305c07f5f/49be151e9baa0bf4`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - High latency in Cart could also impact performance. (bằng chứng: `ev:span:171451ae2a6002d13b13f3a305c07f5f/6ab09386e229df7b`)
- Khoảng trống dữ liệu: 
  - Missing pod‑level latency metrics for Cart
  - No CPU/memory stats during error spikes
- Bước tiếp theo: 
  - Collect Cart pod CPU/memory metrics during errors
  - Increase span sampling for checkout‑Cart calls

**Điểm R02:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R03

**Ca:** adHighCpu. **Triệu chứng người dùng báo:** Trang chủ và trang sản phẩm tải chậm bất thường.
**Đáp án (chỉ phía chấm):** service gốc `ad`; cơ chế: ad service CPU saturation raises GetAds latency without hard errors.

**Báo cáo:**

- Tóm tắt: CPU usage spikes in ad service (max 1.73 cores) during window W while baseline is near zero; log shows high‑CPU pattern matching observed self‑latency rise. (bằng chứng: `ev:metric:cpu%3Aad@1796704852553000-1796704852553001`, `ev:log:otel-logs-2026-12-08/12fwU6IBkqzMjvRjjfEJ`)
- Nguyên nhân gốc: service `ad`; cơ chế: CPU saturation → increased processing time; độ tin cậy: medium
  - Mô tả: Ad service experiences own CPU saturation, driving its high self‑latency (L_self 10755). (bằng chứng: `ev:metric:cpu%3Aad@1796704852553000-1796704852553001`, `ev:log:otel-logs-2026-12-08/12fwU6IBkqzMjvRjjfEJ`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Email service delay lacks metric or span evidence; hypothesis remains unsubstantiated. (bằng chứng: `ev:span:2555cfc42c103bb75ca7845f064e8060/7c29e27c3f95662b`)
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Gather per‑pod CPU data for ad during W to verify saturation.
  - Add tracing and resource metrics to email service for hypothesis testing.

**Điểm R03:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R04

**Ca:** emailMemoryLeak. **Triệu chứng người dùng báo:** Đặt hàng chậm dần theo thời gian, đôi lúc bước xác nhận đơn treo lâu.
**Đáp án (chỉ phía chấm):** service gốc `email`; cơ chế: email leaks memory on every request; its container memory keeps growing.

**Báo cáo:**

- Tóm tắt: Checkout shows error spans and WARN logs for email POST failures, suggesting its own errors likely drive the high partial score. (bằng chứng: `ev:span:1422fc395ec26413950ccc3995cb2332/cb3e3bd5dc8ccf69`, `ev:log:otel-logs-2026-12-09/JG0MXaIBW_E2Nk_z_uvA`)
- Nguyên nhân gốc: service `checkout`; cơ chế: own errors (E_own>0) observed in spans and logs; độ tin cậy: medium
  - Mô tả: Own errors in checkout (error span and WARN log) appear to be the primary driver of its elevated score, though causality cannot be proven without full correlation. (bằng chứng: `ev:span:1422fc395ec26413950ccc3995cb2332/cb3e3bd5dc8ccf69`, `ev:log:otel-logs-2026-12-09/JG0MXaIBW_E2Nk_z_uvA`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Resource saturation could contribute, but no latency spikes are observed in checkout spans. (bằng chứng: `ev:span:1422fc395ec26413950ccc3995cb2332/2de786e7adeacd50`)
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Collect pod‑level metrics for checkout to assess resource usage
  - Extend span collection window to capture more downstream calls
  - Correlate error logs with request IDs to confirm error origin

**Điểm R04:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R05

**Ca:** productCatalogLockContention. **Triệu chứng người dùng báo:** Duyệt danh mục và mở trang sản phẩm chậm hơn bình thường.
**Đáp án (chỉ phía chấm):** service gốc `product-catalog`; cơ chế: lock contention on the product catalog database raises product lookup latency.

**Báo cáo:**

- Tóm tắt: Frontend-proxy showed a surge of 504 error spans and matching timeout logs in window W, indicating its own request handling failures. (bằng chứng: `ev:span:0cccf67b4b763bb076f0cc7ea5b001a3/5b9dd0c7d252889a`, `ev:log:otel-logs-2026-12-09/8G3rXKIBW_E2Nk_zYMHm`)
- Nguyên nhân gốc: service `frontend-proxy`; cơ chế: its own request handling errors generate 504 responses; độ tin cậy: medium
  - Mô tả: Frontend-proxy’s request handling errors (504 responses) are the primary cause of failures in window W. (bằng chứng: `ev:span:0cccf67b4b763bb076f0cc7ea5b001a3/2f57332e77d47f56`, `ev:log:otel-logs-2026-12-09/8G3rXKIBW_E2Nk_zYMHm`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: không có

**Điểm R05:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R06

**Ca:** paymentFailure. **Triệu chứng người dùng báo:** Người dùng báo không đặt hàng được, trang báo lỗi khi xác nhận đơn.
**Đáp án (chỉ phía chấm):** service gốc `payment`; cơ chế: payment Charge returns errors; checkout PlaceOrder fails downstream.

**Báo cáo:**

- Tóm tắt: Error spans and warning logs show payment and frontend‑proxy failures, but quantitative error‑rate and resource‑usage data are missing, so cause remains uncertain. (bằng chứng: `ev:span:5084fcf6d0ef8a32eec814c7e7c6e121/b2f61e997ac69e10`, `ev:log:otel-logs-2026-12-07/02V6UqIBkqzMjvRjd7rd`)
- Nguyên nhân gốc: service `payment`; cơ chế: possible intermittent token validation failure or hidden CPU pressure; độ tin cậy: low
  - Mô tả: Insufficient metric coverage prevents confirming whether token validation or resource saturation triggered the observed errors. (bằng chứng: `ev:metric:cpu%3Afrontend-proxy@1796679993950000-1796679993950001`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - High warning‑log frequency suggests intermittent token validation issue. (bằng chứng: `ev:log:otel-logs-2026-12-07/02V6UqIBkqzMjvRjd7rd`)
  - Resource saturation could be hidden; CPU/Memory metrics are sparse. (bằng chứng: `ev:metric:cpu%3Afrontend-proxy@1796679993950000-1796679993950001`)
- Khoảng trống dữ liệu: 
  - no quantitative error‑rate metric for payment
  - insufficient CPU/Memory samples
  - missing spans for shipping service
- Bước tiếp theo: 
  - Collect error‑rate counters and latency histograms for payment and frontend‑proxy
  - Increase metric sampling frequency for CPU and memory
  - Instrument shipping service to obtain spans and error logs

**Điểm R06:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R07

**Ca:** cartCpuThrottle. **Triệu chứng người dùng báo:** Thêm hàng vào giỏ và xem giỏ hàng chậm bất thường.
**Đáp án (chỉ phía chấm):** service gốc `cart`; cơ chế: cart CPU limit far below its demand; CPU throttling raises cart latency.

**Báo cáo:**

- Tóm tắt: Checkout latency spikes align with error‑marked spans in checkout (internal error) and its downstream cart call (UNAVAILABLE). (bằng chứng: `ev:span:1ed67a6a0304ed8d26bb3c33fcef5da5/bd66b796925e8065`, `ev:span:1ed67a6a0304ed8d26bb3c33fcef5da5/c89ff680844ddb85`, `ev:span:973907f117a09d29ac2cf04f4b09e8ae/4556751d46ec4256`)
- Nguyên nhân gốc: service `cart`; cơ chế: service returned UNAVAILABLE error to checkout RPC; độ tin cậy: low
  - Mô tả: Cart service returns UNAVAILABLE, causing checkout RPC failures and increased latency. (bằng chứng: `ev:span:973907f117a09d29ac2cf04f4b09e8ae/4556751d46ec4256`, `ev:span:1ed67a6a0304ed8d26bb3c33fcef5da5/c89ff680844ddb85`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Frontend proxy ECONNREFUSED to cart may add latency. (bằng chứng: `ev:span:1ed67a6a0304ed8d26bb3c33fcef5da5/916ae93b958b9813`)
- Khoảng trống dữ liệu: 
  - no pod‑level CPU/memory samples for cart
  - missing error logs for checkout during spikes
- Bước tiếp theo: 
  - Collect pod‑level metrics for cart and checkout
  - Increase tracing sampling for frontend and checkout

**Điểm R07:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R08

**Ca:** paymentFailure. **Triệu chứng người dùng báo:** Người dùng báo không đặt hàng được, trang báo lỗi khi xác nhận đơn.
**Đáp án (chỉ phía chấm):** service gốc `payment`; cơ chế: payment Charge returns errors; checkout PlaceOrder fails downstream.

**Báo cáo:**

- Tóm tắt: Multiple checkout and payment requests failed, traced to errors in Kafka log management causing delays in event streaming and payment processing.
- Nguyên nhân gốc: service `kafka`; cơ chế: Log segment deletion and snapshot rotation introduced processing delays, causing downstream services to time out.; độ tin cậy: low
  - Mô tả: Kafka log segment deletions and snapshot handling caused backlog and latency, breaking the checkout->payment call chain. (bằng chứng: `ev:tpl:kafka/0e26f8118436805254ce55be296ded19d5a019a9057908eab76c72e5e449f3bd`, `ev:tpl:kafka/246fad0b1a7aa0c483ec033db6c5231b7bd4fca3f48a7130f6a6eeb4ab033434`, `ev:tpl:kafka/68712fb3bcf7e8db6d3be406ae2c25926e667b4baa477377795e4df647a23925`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Investigate Kafka log retention and snapshot configuration.
  - Increase Kafka segment size or adjust deletion thresholds.
  - Add retries/backoff in checkout and payment services.
  - Monitor Kafka lag metrics during load spikes.

**Điểm R08:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R09

**Ca:** cartCpuThrottle. **Triệu chứng người dùng báo:** Thêm hàng vào giỏ và xem giỏ hàng chậm bất thường.
**Đáp án (chỉ phía chấm):** service gốc `cart`; cơ chế: cart CPU limit far below its demand; CPU throttling raises cart latency.

**Báo cáo:**

- Tóm tắt: Multiple errors observed across cart, checkout, and frontend services during API calls, including failed PlaceOrder and GetCart operations. (bằng chứng: `ev:span:973907f117a09d29ac2cf04f4b09e8ae/4556751d46ec4256`, `ev:span:f778eba6c3563e508b1dca612533f54d/3a06cfdfeb9f9b14`, `ev:span:96bb8e574571f6c2a28bd0baf0fbdc54/4c56bb8186fb5729`, `ev:span:96bb8e574571f6c2a28bd0baf0fbdc54/66d6aaafb83551ff`, `ev:span:f778eba6c3563e508b1dca612533f54d/dc05ddbfa5bf3e02`)
- Nguyên nhân gốc: service `cart`; cơ chế: Slow Redis connection or thread pool starvation in cart leading to timeouts.; độ tin cậy: low
  - Mô tả: Cart service latency or failure causing downstream checkout errors. (bằng chứng: `ev:span:973907f117a09d29ac2cf04f4b09e8ae/4556751d46ec4256`, `ev:span:f778eba6c3563e508b1dca612533f54d/3a06cfdfeb9f9b14`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Investigate cart service logs for Redis connectivity issues
  - Check thread pool metrics for cart
  - Profile checkout latency
  - Review frontend proxy routing latency

**Điểm R09:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R10

**Ca:** adHighCpu. **Triệu chứng người dùng báo:** Trang chủ và trang sản phẩm tải chậm bất thường.
**Đáp án (chỉ phía chấm):** service gốc `ad`; cơ chế: ad service CPU saturation raises GetAds latency without hard errors.

**Báo cáo:**

- Tóm tắt: Kafka is aggressively deleting offsets, snapshots, and log segments for __cluster_metadata-0, indicating storage pressure and possible performance impact. (bằng chứng: `ev:tpl:kafka/784d94967b6e590c9f7c4e34c89c7c29e939e7e7599f4127fa92d294dd61f270`, `ev:tpl:kafka/7325e832ea1f04eb0f0248f74edc2dce22a0bc8dc1a26fb0bce810a8a9ae1b62`, `ev:tpl:kafka/a9b449f8ec26701b20973f94554e207640953e8a3bef9769acf194cbc99b87fe`, `ev:tpl:kafka/0e26f8118436805254ce55be296ded19d5a019a9057908eab76c72e5e449f3bd`, `ev:tpl:kafka/68712fb3bcf7e8db6d3be406ae2c25926e667b4baa477377795e4df647a23925`)
- Nguyên nhân gốc: service `kafka`; cơ chế: Frequent deletion of offset indexes, snapshots, and log segments triggers disk churn and CPU spikes.; độ tin cậy: low
  - Mô tả: Kafka log cleanup for the internal __cluster_metadata-0 topic is causing high I/O and CPU usage, leading to system instability. (bằng chứng: `ev:tpl:kafka/784d94967b6e590c9f7c4e34c89c7c29e939e7e7599f4127fa92d294dd61f270`, `ev:tpl:kafka/7325e832ea1f04eb0f0248f74edc2dce22a0bc8dc1a26fb0bce810a8a9ae1b62`, `ev:tpl:kafka/0e26f8118436805254ce55be296ded19d5a019a9057908eab76c72e5e449f3bd`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Increase Kafka log retention thresholds for __cluster_metadata-0.
  - Monitor disk I/O and adjust snapshot deletion policies.
  - Scale Kafka resources (CPU/memory) to handle cleanup load.

**Điểm R10:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R11

**Ca:** adScaleZero. **Triệu chứng người dùng báo:** Trang web hiển thị thiếu một phần nội dung, giao diện báo lỗi ở một số trang.
**Đáp án (chỉ phía chấm):** service gốc `ad`; cơ chế: the ad deployment is scaled to zero replicas; callers cannot reach ad.

**Báo cáo:**

- Tóm tắt: Frontend shows a rise in 500 errors and error‑marked spans, suggesting a fault in handling its own requests. (bằng chứng: `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/4f9271aaab77cc78`, `ev:log:otel-logs-2026-12-09/3W44XaIBW_E2Nk_zTCF7`)
- Nguyên nhân gốc: service `frontend`; cơ chế: increased error‑marked spans and logs show request handling failure; độ tin cậy: medium
  - Mô tả: Frontend service is generating own‑request errors (E_own ≈ 0.04), indicating a processing fault. (bằng chứng: `ev:span:09937a89b678506908efaf57a898aa13/3f19b4ab8ba9e98e`, `ev:log:otel-logs-2026-12-09/3W44XaIBW_E2Nk_zTCF7`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - High self‑latency could indicate CPU saturation rather than logic errors. (bằng chứng: `ev:span:09937a89b678506908efaf57a898aa13/3f19b4ab8ba9e98e`)
- Khoảng trống dữ liệu: 
  - no pod‑level CPU/memory metrics for frontend during error spikes
- Bước tiếp theo: 
  - Collect pod CPU/Memory stats for frontend and correlate with error spans

**Điểm R11:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R12

**Ca:** paymentUnreachable. **Triệu chứng người dùng báo:** Người dùng báo không hoàn tất được đơn hàng.
**Đáp án (chỉ phía chấm):** service gốc `checkout`; cơ chế: checkout is configured with a bad payment address and cannot connect.

**Báo cáo:**

- Tóm tắt: Multiple checkout attempts failed, triggering error logs in frontend and checkout services. (bằng chứng: `ev:tpl:frontend/575d498b692fff04d27a6be8a15d4f1c8bbae974248796cf35f9c53621e6cf95`, `ev:span:131b145310ee709209ebf3b866c56b2a/7050b75786d13162`, `ev:span:131b145310ee709209ebf3b866c56b2a/044816893f891ffd`)
- Nguyên nhân gốc: service `payment`; cơ chế: RPC timeout or exception in Charge operation; độ tin cậy: low
  - Mô tả: Payment service Charge RPC errors caused checkout failures. (bằng chứng: `ev:span:131b145310ee709209ebf3b866c56b2a/044816893f891ffd`, `ev:span:768efd48cefa5e57c914f0695ae0c35a/6e2a91d894c7f39b`, `ev:span:123ea521cf6db3d2d9e107fcd427554a/fcdec1b0700349eb`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: 
  - No direct logs from payment service showing error details.
- Bước tiếp theo: 
  - Collect payment service logs for Charge RPC failures.
  - Increase timeout/retry settings on checkout‑payment calls.

**Điểm R12:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R13

**Ca:** paymentUnreachable. **Triệu chứng người dùng báo:** Người dùng báo không hoàn tất được đơn hàng.
**Đáp án (chỉ phía chấm):** service gốc `checkout`; cơ chế: checkout is configured with a bad payment address and cannot connect.

**Báo cáo:**

- Tóm tắt: Checkout failed with high latency and 500 errors; traces show PaymentService name‑resolution error producing zero addresses. (bằng chứng: `ev:span:123ea521cf6db3d2d9e107fcd427554a/64552583125de065`, `ev:span:123ea521cf6db3d2d9e107fcd427554a/fcdec1b0700349eb`, `ev:span:123ea521cf6db3d2d9e107fcd427554a/814f14fd5af7900d`)
- Nguyên nhân gốc: service `payment`; cơ chế: DNS/name‑resolution returned empty address list; độ tin cậy: low
  - Mô tả: Name resolver returned no addresses for PaymentService, causing request failures in checkout. (bằng chứng: `ev:span:123ea521cf6db3d2d9e107fcd427554a/fcdec1b0700349eb`, `ev:span:123ea521cf6db3d2d9e107fcd427554a/64552583125de065`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Shipping service latency could contribute, but no error spans or high CPU observed. (bằng chứng: `ev:metric:cpu%3Acheckout@1796827222672000-1796827222672001`)
  - Frontend‑proxy latency bottleneck without errors is unlikely given observed error spans. (bằng chứng: `ev:span:123ea521cf6db3d2d9e107fcd427554a/9711feb3516f81ed`, `ev:span:123ea521cf6db3d2d9e107fcd427554a/60b08ca1c144966c`)
- Khoảng trống dữ liệu: không có
- Bước tiếp theo: 
  - Gather full CPU/memory metrics for checkout and payment services during the failure window.
  - Collect latency metrics for frontend‑proxy and shipping services.
  - Map trace IDs across services to verify the error propagation path.

**Điểm R13:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R14

**Ca:** emailMemoryLeak. **Triệu chứng người dùng báo:** Đặt hàng chậm dần theo thời gian, đôi lúc bước xác nhận đơn treo lâu.
**Đáp án (chỉ phía chấm):** service gốc `email`; cơ chế: email leaks memory on every request; its container memory keeps growing.

**Báo cáo:**

- Tóm tắt: Checkout POST operations failed with errors when sending order confirmations; the POST to email service timed out (context deadline exceeded). (bằng chứng: `ev:span:8aa04debe62aae180c91df46c0125bdf/e53787710b842e76`, `ev:span:7d59226a99dbad0d6a4a910ac15c116e/581e3bfc60cfc7a0`, `ev:span:1422fc395ec26413950ccc3995cb2332/cb3e3bd5dc8ccf69`, `ev:tpl:checkout/2d346950d412b9335879b3818d1468e902121cdf66aab889a233b8fcd47c2734`)
- Nguyên nhân gốc: service `email`; cơ chế: Network deadline exceeded due to email service overload or misconfiguration; độ tin cậy: high
  - Mô tả: The email service is experiencing timeouts, causing checkout to fail when posting order confirmations. (bằng chứng: `ev:k8s:c6e258a7-cb04-4dd9-84bb-d0bbc3ca4f9f`, `ev:tpl:checkout/2d346950d412b9335879b3818d1468e902121cdf66aab889a233b8fcd47c2734`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Payment service appears healthy; its metrics are within normal ranges. (bằng chứng: `ev:span:7d59226a99dbad0d6a4a910ac15c116e/581e3bfc60cfc7a0`)
- Khoảng trống dữ liệu: 
  - No latency metrics for email service are provided.
- Bước tiếp theo: 
  - Restart email pod
  - Investigate email service resource usage
  - Increase timeout settings for checkout-email calls
  - Monitor email service health

**Điểm R14:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R15

**Ca:** adScaleZero. **Triệu chứng người dùng báo:** Trang web hiển thị thiếu một phần nội dung, giao diện báo lỗi ở một số trang.
**Đáp án (chỉ phía chấm):** service gốc `ad`; cơ chế: the ad deployment is scaled to zero replicas; callers cannot reach ad.

**Báo cáo:**

- Tóm tắt: High error rate observed in frontend and frontend-proxy spans during GET /api/data calls. (bằng chứng: `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/4f9271aaab77cc78`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/2adc1401e72646a8`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/6cf23510f6838e62`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/c6f5916a2dd8dbbd`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/4e211c59f80e8501`)
- Nguyên nhân gốc: service `frontend`; cơ chế: Network connectivity issues leading to failed TCP connects.; độ tin cậy: low
  - Mô tả: Frontend service experiencing TCP connection failures causing request timeouts. (bằng chứng: `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/34436b6ca922bf30`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/3e013ed1fe98748b`, `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/0b66b1c237457e2d`)
- Lan truyền: không có
- Giả thuyết thay thế: 
  - Investigate frontend-proxy configuration for routing issues. (bằng chứng: `ev:span:bec0e42325ff0ecba2b04233fcf0bd01/2adc1401e72646a8`)
  - Check load-generator load spikes causing resource contention. (bằng chứng: `ev:span:9e5a91bc6a991c9564b887709b1cda0e/de5263981286a41b`)
- Khoảng trống dữ liệu: 
  - No direct metrics linking TCP failures to resource exhaustion.
  - Missing detailed error codes from frontend logs.
- Bước tiếp theo: 
  - Collect network trace logs for frontend TCP connections.
  - Increase frontend pod resources and monitor latency.
  - Review frontend-proxy routing rules for correctness.

**Điểm R15:** ___ (0 / 1 / 2)   **Lý do:** ________________________

## R16

**Ca:** productCatalogLockContention. **Triệu chứng người dùng báo:** Duyệt danh mục và mở trang sản phẩm chậm hơn bình thường.
**Đáp án (chỉ phía chấm):** service gốc `product-catalog`; cơ chế: lock contention on the product catalog database raises product lookup latency.

**Báo cáo:**

- Tóm tắt: High latency observed in frontend-proxy GET calls and router egress spans, correlated with product-catalog lock contention (ACCESS EXCLUSIVE on catalog.products). (bằng chứng: `ev:span:0cccf67b4b763bb076f0cc7ea5b001a3/5b9dd0c7d252889a`, `ev:span:f3ef42815ff7eb0daa873f57638c30db/1e7db80caac8a249`, `ev:tpl:product-catalog/b04318118d7ea5686495f73498a5749b75b5c65986bbe05cd0ae02acd540f050`)
- Nguyên nhân gốc: service `product-catalog`; cơ chế: Lock contention on primary DB table; độ tin cậy: low
  - Mô tả: Product‑catalog service holds an ACCESS EXCLUSIVE lock on catalog.products, blocking reads and causing downstream latency. (bằng chứng: `ev:tpl:product-catalog/b04318118d7ea5686495f73498a5749b75b5c65986bbe05cd0ae02acd540f050`)
- Lan truyền: không có
- Giả thuyết thay thế: không có
- Khoảng trống dữ liệu: 
  - Missing detailed DB lock metrics during window
  - No trace of retry behavior
- Bước tiếp theo: 
  - Collect lock wait stats from product‑catalog DB
  - Profile query patterns causing exclusive lock
  - Evaluate read‑replica deployment

**Điểm R16:** ___ (0 / 1 / 2)   **Lý do:** ________________________
