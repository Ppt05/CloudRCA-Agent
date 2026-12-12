"""Experiment A case catalog. Ground truth lives here and in datasets/labels/, never in agent tools.

Service names follow the OpenTelemetry Demo Helm chart; check them against the
Jaeger service list printed by scripts.experiment.discover before the freeze.
"""

from typing import Literal, NamedTuple


class Case(NamedTuple):
    flag: str
    on_variant: str
    root_service: str
    mechanism: str
    split: Literal["dev", "test", "test2", "test3", "test4"]  # test2: supplementary test cases, added on 2026-12-10
    difficulty: Literal["easy", "medium", "hard"]
    description: str  # neutral symptom report given to the incident; no flag or root service names


CASES: dict[str, Case] = {
    "paymentFailure": Case("paymentFailure", "100%", "payment",
                           "payment Charge returns errors; checkout PlaceOrder fails downstream",
                           "dev", "easy", "Người dùng báo không đặt hàng được, trang báo lỗi khi xác nhận đơn."),
    "adHighCpu": Case("adHighCpu", "on", "ad",
                      "ad service CPU saturation raises GetAds latency without hard errors",
                      "dev", "hard", "Trang chủ và trang sản phẩm tải chậm bất thường."),
    "cartFailure": Case("cartFailure", "100%", "cart",
                        "cart EmptyCart fails against its store; checkout sees errors",
                        "test", "medium", "Người dùng báo lỗi ở bước cuối khi đặt hàng."),
    "adFailure": Case("adFailure", "on", "ad",
                      "ad GetAds returns errors; frontend renders pages without ads",
                      "test", "easy", "Trang web hiển thị thiếu nội dung và có lỗi trên giao diện."),
    "productCatalogFailure": Case("productCatalogFailure", "on", "product-catalog",
                                  "GetProduct fails for one product id; frontend and checkout see errors",
                                  "test", "medium", "Một số trang sản phẩm báo lỗi khi mở."),
    "paymentUnreachable": Case("paymentUnreachable", "on", "checkout",
                               "checkout is configured with a bad payment address and cannot connect",
                               "test", "hard", "Người dùng báo không hoàn tất được đơn hàng."),
    # Supplementary test split, added after the first test run excluded 2 of 4 test cases.
    # Fixed, with their validity checks in scripts/experiment/export.py, before any capture.
    "emailMemoryLeak": Case("emailMemoryLeak", "10000x", "email",
                            "email leaks memory on every request; its container memory keeps growing",
                            "test2", "hard", "Đặt hàng chậm dần theo thời gian, đôi lúc bước xác nhận đơn treo lâu."),
    "recommendationCacheFailure": Case("recommendationCacheFailure", "on", "recommendation",
                                       "recommendation cache fails and keeps growing; ListRecommendations slows or fails",
                                       "test2", "medium", "Trang sản phẩm tải chậm, phần gợi ý đôi khi không hiển thị."),
    "productCatalogLockContention": Case("productCatalogLockContention", "on", "product-catalog",
                                         "lock contention on the product catalog database raises product lookup latency",
                                         "test2", "hard", "Duyệt danh mục và mở trang sản phẩm chậm hơn bình thường."),
    # Infrastructure faults injected with kubectl (scripts/experiment/infra.py), not flagd; flag = case name,
    # on_variant = the change made. Fixed with their validity checks before capture (10/12/2026).
    "adScaleZero": Case("adScaleZero", "replicas=0", "ad",
                        "the ad deployment is scaled to zero replicas; callers cannot reach ad",
                        "test2", "medium", "Trang web hiển thị thiếu một phần nội dung, giao diện báo lỗi ở một số trang."),
    "recommendationOOM": Case("recommendationOOM", "limits.memory=30Mi", "recommendation",
                              "recommendation memory limit is below its working set; the container is OOM-killed and restarts",
                              "test2", "medium", "Trang sản phẩm lúc được lúc không, một số phần trên trang bị lỗi."),
    "cartCpuThrottle": Case("cartCpuThrottle", "limits.cpu=3m", "cart",
                            "cart CPU limit far below its demand; CPU throttling raises cart latency",
                            "test2", "hard", "Thêm hàng vào giỏ và xem giỏ hàng chậm bất thường."),
    # test3: new cases for Full-Routed-v3, fixed with their validity checks before capture (10/12/2026, tag
    # experiment-c-freeze). None of them was seen while v3 was designed.
    "failedReadinessProbe": Case("failedReadinessProbe", "on", "cart",
                                 "cart readiness probe fails; Kubernetes takes cart out of its Service and callers cannot reach it",
                                 "test3", "medium", "Người dùng báo không thêm được hàng vào giỏ, trang giỏ hàng lỗi."),
    "adManualGc": Case("adManualGc", "on", "ad",
                       "ad triggers full manual garbage collections; GetAds pauses and its latency rises",
                       "test3", "hard", "Trang sản phẩm thỉnh thoảng tải chậm, phần quảng cáo hiện ra muộn."),
    "recommendationScaleZero": Case("recommendationScaleZero", "replicas=0", "recommendation",
                                    "the recommendation deployment is scaled to zero replicas; callers cannot reach it",
                                    "test3", "medium", "Trang sản phẩm thiếu phần gợi ý, đôi khi báo lỗi."),
    "productCatalogCpuThrottle": Case("productCatalogCpuThrottle", "limits.cpu=1m", "product-catalog",
                                      "product-catalog CPU limit far below its demand; CPU throttling raises its latency",
                                      "test3", "hard", "Duyệt danh mục và mở trang sản phẩm rất chậm."),
    # test4: fresh cases for the frozen v3 (tag experiment-c-freeze), fixed with their validity checks before capture
    # (12/12/2026, tag experiment-d-freeze). Chosen on services with >= 20 spans per 10 min in earlier baselines.
    "checkoutCpuThrottle": Case("checkoutCpuThrottle", "limits.cpu=1m", "checkout",
                                "checkout CPU limit far below its demand; CPU throttling raises its latency",
                                "test4", "hard", "Bước đặt hàng rất chậm, người dùng phải chờ lâu mới xác nhận được đơn."),
    "cartScaleZero": Case("cartScaleZero", "replicas=0", "cart",
                          "the cart deployment is scaled to zero replicas; callers cannot reach cart",
                          "test4", "medium", "Người dùng không thêm được hàng vào giỏ, trang giỏ hàng báo lỗi."),
    "adNetworkDeny": Case("adNetworkDeny", "networkpolicy deny ingress + restart", "ad",
                          "a NetworkPolicy blocks all ingress to the ad pods (restarted so no old connection survives); "
                          "callers cannot connect to ad",
                          "test4", "medium", "Trang web hiển thị thiếu một phần nội dung, một số trang tải chậm hơn bình thường."),
    "frontendCpuThrottle": Case("frontendCpuThrottle", "limits.cpu=10m", "frontend",
                                "frontend CPU limit far below its demand; CPU throttling raises its latency",
                                "test4", "hard", "Toàn bộ trang web tải rất chậm, đôi khi báo hết thời gian chờ."),
}

# Fault-type category of each case (eval-only, like the root service), for the automatic "đúng loại lỗi" check
# in eval/fault_type.py. Fixed from the injected fault, before the new cases were captured (10/12/2026).
FAULT_TYPES: dict[str, str] = {
    "paymentFailure": "error_return", "adHighCpu": "cpu", "cartFailure": "connection", "adFailure": "error_return",
    "productCatalogFailure": "error_return", "paymentUnreachable": "connection", "emailMemoryLeak": "memory",
    "recommendationCacheFailure": "memory", "productCatalogLockContention": "latency", "adScaleZero": "unavailable",
    "recommendationOOM": "memory", "cartCpuThrottle": "cpu",
    "failedReadinessProbe": "unavailable", "adManualGc": "latency", "recommendationScaleZero": "unavailable",
    "productCatalogCpuThrottle": "cpu",
    "checkoutCpuThrottle": "cpu", "cartScaleZero": "unavailable", "adNetworkDeny": "connection",
    "frontendCpuThrottle": "cpu",
}
