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
    split: Literal["dev", "test"]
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
}
