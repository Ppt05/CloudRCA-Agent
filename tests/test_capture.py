import json
import unittest
import unittest.mock

import httpx

from backend.schemas import SnapshotAnalysisInput
from shared.logs import LogRecord

W = (1_800_000_000_000_000, 1_800_000_600_000_000)
B = (1_799_998_800_000_000, 1_799_999_400_000_000)


def span(trace, sid, start, *, error=False, parent=None, process="p1", tags=None):
    tags = list(tags or [])
    if error:
        tags.append({"key": "error", "type": "bool", "value": True})
    refs = [{"refType": "CHILD_OF", "traceID": trace, "spanID": parent}] if parent else []
    return {"traceID": trace, "spanID": sid, "operationName": "op", "processID": process,
            "startTime": start, "duration": 10, "references": refs, "tags": tags}


def trace(tid, start, *, error=False, n=2, service="cart", tags=None):
    spans = [span(tid, f"{i + 1:016x}", start + i, error=error and i == n - 1,
                  parent=f"{i:016x}" if i else None, tags=tags) for i in range(n)]
    return {"traceID": tid, "spans": spans, "processes": {"p1": {"serviceName": service, "tags": []}}}


def config(**overrides):
    from shared.capture import CaptureConfig
    values = {
        "jaeger_url": "http://jaeger", "opensearch_url": "http://os", "opensearch_index": "otel-logs-*",
        "log_fields": {"timestamp": "@timestamp", "service": "resource.service.name", "severity": "severityText",
                       "body": "body", "trace_id": "traceId", "span_id": "spanId", "pod": "resource.k8s.pod.name"},
        "prometheus_url": "http://prom",
        "metric_queries": {"cpu": "sum by (service) (rate(cpu{namespace='{namespace}'}[1m]))",
                           "memory": "sum by (service) (mem{namespace='{namespace}'})"},
        "metric_service_label": "service", "kube_context": "ctx",
        "label_strings": ["paymentFailure", "cartFailure"],
    }
    values.update(overrides)
    return CaptureConfig.model_validate(values)


class NormalizeTest(unittest.TestCase):
    def test_jaeger_keeps_error_traces_first_and_whole(self):
        from shared.capture import normalize_jaeger
        traces = [trace("a" * 32, W[0] + 1), trace("b" * 32, W[0] + 2), trace("c" * 32, W[0] + 3, error=True, n=4)]
        snapshot, stats = normalize_jaeger([{"data": traces}], W, B, cap=2)
        kept = {t["traceID"]: t for t in snapshot["data"]}
        self.assertIn("c" * 32, kept)
        self.assertEqual(len(kept["c" * 32]["spans"]), 4)
        self.assertEqual(stats["W"], {"seen": 3, "kept": 2})

    def test_envoy_string_error_tags_become_bool_and_count_as_errors(self):
        from shared.capture import normalize_jaeger
        from shared.telemetry import span_tags_have_error
        bad = trace("f" * 32, W[0] + 1, tags=[{"key": "error", "type": "string", "value": "true"}])
        ok = trace("a" * 32, W[0] + 2, tags=[{"key": "error", "type": "string", "value": "false"}])
        snapshot, _ = normalize_jaeger([{"data": [ok, bad]}], W, B, cap=1)
        kept = snapshot["data"][0]
        self.assertEqual(kept["traceID"], "f" * 32)  # error trace sorted first
        self.assertEqual(kept["spans"][0]["tags"], [{"key": "error", "type": "bool", "value": True}])
        self.assertTrue(span_tags_have_error(kept["spans"][0]["tags"]))
        # Any other non-bool shape is still left alone, so analysis keeps rejecting it.
        odd = trace("b" * 32, W[0] + 3, tags=[{"key": "error", "type": "string", "value": "yes"}])
        snapshot, _ = normalize_jaeger([{"data": [odd]}], W, B)
        self.assertEqual(snapshot["data"][0]["spans"][0]["tags"][0]["value"], "yes")

    def test_jaeger_merges_duplicate_trace_ids(self):
        from shared.capture import normalize_jaeger
        snapshot, _ = normalize_jaeger([{"data": [trace("a" * 32, W[0] + 1)]},
                                        {"data": [trace("a" * 32, W[0] + 1)]}], W, B)
        self.assertEqual(len(snapshot["data"]), 1)

    def test_jaeger_trace_starting_outside_both_windows_is_dropped_whole(self):
        from shared.capture import normalize_jaeger
        late = trace("d" * 32, W[1] + 5)
        edge = trace("e" * 32, W[1] - 1, n=3)  # later spans fall past W end but stay attached
        snapshot, stats = normalize_jaeger([{"data": [late, edge]}], W, B)
        self.assertEqual([t["traceID"] for t in snapshot["data"]], ["e" * 32])
        self.assertEqual(len(snapshot["data"][0]["spans"]), 3)
        self.assertEqual(stats["W"], {"seen": 1, "kept": 1})

    def test_opensearch_maps_fields_and_builds_evidence_ids(self):
        from shared.capture import normalize_opensearch
        hits = [{"_index": "otel-logs-2026.12.08", "_id": "x1", "_source": {
            "@timestamp": "2026-12-08T07:05:00.123456Z", "resource": {"service": {"name": "cart"},
                                                                    "k8s": {"pod": {"name": "cart-1"}}},
            "severityText": "ERROR", "body": "boom", "traceId": "a" * 32, "spanId": "1" * 16}},
            {"_index": "i", "_id": "x2", "_source": {"@timestamp": "2026-12-08T07:05:00Z", "body": "no service"}}]
        records, truncated = normalize_opensearch(hits, config())
        self.assertFalse(truncated)
        self.assertEqual(len(records), 1)
        record = LogRecord.model_validate(records[0])
        self.assertEqual((record.index, record.doc_id), ("otel-logs-2026.12.08", "x1"))
        self.assertEqual(record.timestamp_us, 1796713500123456)
        self.assertEqual((record.service, record.pod, record.severity), ("cart", "cart-1", "ERROR"))

    def test_opensearch_resolves_keys_that_contain_dots(self):
        from shared.capture import normalize_opensearch
        hits = [{"_index": "otel", "_id": "1", "_source": {"@timestamp": "2026-12-08T07:05:00Z", "body": "b",
                                                           "resource": {"service.name": "cart"}}}]
        records, _ = normalize_opensearch(hits, config())
        self.assertEqual(records[0]["service"], "cart")

    def test_opensearch_cap_sets_truncated(self):
        from shared.capture import normalize_opensearch
        hits = [{"_index": "i", "_id": str(i), "_source": {"@timestamp": 1796713500000 + i,
                                                           "resource": {"service": {"name": "cart"}}, "body": "b"}}
                for i in range(5)]
        records, truncated = normalize_opensearch(hits, config(), cap=3)
        self.assertEqual(len(records), 3)
        self.assertTrue(truncated)
        self.assertEqual(records[0]["timestamp_us"], 1796713500000000)

    def test_prometheus_matrix_to_samples(self):
        from shared.capture import normalize_prometheus
        matrix = [{"metric": {"service": "cart"}, "values": [[1796713500, "0.5"], [1796713515, "0.25"], [1796713530, "1"]]},
                  {"metric": {"service": "ad"}, "values": [[1796713500, "2"], [1796713515.5, "3"], [1796713530, "4"]]}]
        samples = normalize_prometheus(matrix, "cpu", config())
        self.assertEqual(len(samples), 6)
        first = next(s for s in samples if s["service"] == "cart")
        self.assertEqual((first["query_key"], first["unit"], first["timestamp_us"]), ("cpu:cart", "cores", 1796713500000000))
        self.assertIsInstance(first["value"], float)
        self.assertIn(1796713515500000, [s["timestamp_us"] for s in samples])

    def test_prometheus_sums_series_of_the_same_service(self):
        from shared.capture import normalize_prometheus
        matrix = [{"metric": {"service": "cart", "pod": "a"}, "values": [[1796713500, "1"]]},
                  {"metric": {"service": "cart", "pod": "b"}, "values": [[1796713500, "2"]]},
                  {"metric": {"pod": "nolabel"}, "values": [[1796713500, "9"]]}]
        samples = normalize_prometheus(matrix, "memory", config())
        self.assertEqual([(s["service"], s["value"], s["unit"]) for s in samples], [("cart", 3.0, "bytes")])

    def test_events_mapped_by_longest_prefix(self):
        from shared.capture import normalize_events
        def event(uid, name, kind="Warning"):
            return {"metadata": {"uid": uid}, "involvedObject": {"name": name}, "type": kind,
                    "reason": "BackOff", "lastTimestamp": "2026-12-08T07:05:00Z"}
        events = normalize_events({"items": [event("1", "cartservice-7c9f-abc"), event("2", "cart-7c9f-abc"),
                                             event("3", "ad-5-x"), event("4", "zzz-1")]},
                                  {"cart", "cartservice", "ad", "ads"})
        self.assertEqual({e["uid"]: e["service"] for e in events}, {"1": "cartservice", "2": "cart", "3": "ad"})
        self.assertEqual(events[0]["timestamp_us"], 1796713500000000)

    def test_scrub_removes_flag_tags_and_strings(self):
        from shared.capture import scrub_labels
        value = {"body": "flag PAYMENTFAILURE on", "tags": [{"key": "feature_flag.key", "value": "x"},
                                                             {"key": "http.status", "value": 500}]}
        scrubbed, found = scrub_labels(value, ["paymentFailure", "cartFailure"])
        self.assertEqual(scrubbed["body"], "flag [REDACTED_LABEL] on")
        self.assertEqual(scrubbed["tags"], [{"key": "http.status", "value": 500}])
        self.assertEqual(found, ["paymentFailure"])


def transport(*, opensearch_down=False):
    w_trace = trace("a" * 32, W[0] + 10, error=True, tags=[{"key": "feature_flag.key", "type": "string",
                                                             "value": "cartFailure"}])
    b_trace = trace("b" * 32, B[0] + 10)

    def handler(request):
        url = str(request.url)
        if url.startswith("http://jaeger/api/services"):
            return httpx.Response(200, json={"data": ["cart"]})
        if url.startswith("http://jaeger/api/traces"):
            start = int(request.url.params["start"])
            return httpx.Response(200, json={"data": [w_trace if start == W[0] else b_trace]})
        if url.startswith("http://os/"):
            if opensearch_down:
                raise httpx.ConnectError("refused", request=request)
            body = json.loads(request.content)
            if "search_after" in body:
                return httpx.Response(200, json={"hits": {"hits": []}})
            return httpx.Response(200, json={"hits": {"hits": [{
                "_index": "logs", "_id": "1", "sort": [1, "1"], "_source": {
                    "@timestamp": W[0] // 1000 + 5, "resource": {"service": {"name": "cart"}},
                    "body": "cartFailure triggered", "severityText": "ERROR"}}]}})
        if url.startswith("http://prom/"):
            return httpx.Response(200, json={"status": "success", "data": {"resultType": "matrix", "result": [
                {"metric": {"service": "cart"}, "values": [[W[0] / 1e6, "0.5"]]}]}})
        raise AssertionError(url)
    return httpx.MockTransport(handler)


def kubectl(args):
    return json.dumps({"items": [{"metadata": {"uid": "u1"}, "involvedObject": {"name": "cart-1"}, "type": "Warning",
                                  "reason": "BackOff", "lastTimestamp": "2027-01-15T08:00:10Z"}]})


class CaptureTest(unittest.TestCase):
    def test_capture_payload_validates(self):
        from shared.capture import capture
        with httpx.Client(transport=transport()) as client:
            result = capture(config(), W, B, client=client, kubectl=kubectl)
        payload = SnapshotAnalysisInput.model_validate(result["payload"])
        self.assertEqual(payload.data_origin, "gke_capture")
        self.assertEqual(len(payload.snapshot.data), 2)
        self.assertEqual(len(payload.logs), 1)
        self.assertEqual(len(payload.signals.metrics), 2)
        self.assertEqual(result["gaps"], [])
        dumped = json.dumps(result["payload"])
        self.assertNotIn("cartFailure", dumped)
        self.assertNotIn("feature_flag", dumped)
        self.assertEqual(result["manifest"]["redacted_strings"], ["cartFailure"])
        self.assertEqual(result["manifest"]["sampling"]["W"], {"seen": 1, "kept": 1})

    def test_capture_marks_unavailable_source(self):
        from shared.capture import capture
        with httpx.Client(transport=transport(opensearch_down=True)) as client:
            result = capture(config(), W, B, client=client, kubectl=kubectl)
        self.assertIsNone(result["payload"]["logs"])
        self.assertIn("source_unavailable:opensearch", result["gaps"])
        self.assertEqual(len(result["payload"]["snapshot"]["data"]), 2)
        SnapshotAnalysisInput.model_validate(result["payload"])

    def test_capture_kubectl_failure_is_a_gap(self):
        from shared.capture import capture
        def broken(args):
            raise OSError("kubectl not found")
        with httpx.Client(transport=transport()) as client:
            result = capture(config(prometheus_url=None), W, B, client=client, kubectl=broken)
        self.assertIn("source_unavailable:kubernetes", result["gaps"])
        self.assertIn("source_not_configured:prometheus", result["gaps"])
        self.assertIsNone(result["payload"]["signals"])


class ReviewFixesTest(unittest.TestCase):
    def test_kubectl_called_process_error_is_a_gap(self):
        import subprocess
        from shared.capture import capture
        def failing(args):
            raise subprocess.CalledProcessError(1, ["kubectl"])
        with httpx.Client(transport=transport()) as client:
            result = capture(config(), W, B, client=client, kubectl=failing)
        self.assertIn("source_unavailable:kubernetes", result["gaps"])

    def test_log_cap_keeps_logs_across_all_of_W(self):
        from shared import capture as module
        requested = []

        def handler(request):
            url = str(request.url)
            if "/api/services" in url:
                return httpx.Response(200, json={"data": []})
            if url.startswith("http://os/"):
                body = json.loads(request.content)
                bounds = body["query"]["range"]["@timestamp"]
                requested.append((bounds["gte"], bounds["lt"]))
                if "search_after" in body:
                    return httpx.Response(200, json={"hits": {"hits": []}})
                # every slice is busy: return a full page of logs at the slice start
                start = bounds["gte"]
                hits = [{"_index": "l", "_id": f"{start}-{i}", "sort": [start, f"{start}-{i}"],
                         "_source": {"@timestamp": start, "resource": {"service": {"name": "cart"}}, "body": "b"}}
                        for i in range(body["size"])]
                return httpx.Response(200, json={"hits": {"hits": hits}})
            return httpx.Response(500)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = module.capture(config(prometheus_url=None), W, B, client=client, kubectl=kubectl)
        logs = result["payload"]["logs"]
        self.assertLessEqual(len(logs), module.LOG_CAP)
        in_w = [r["timestamp_us"] for r in logs if W[0] <= r["timestamp_us"] < W[1]]
        self.assertGreater(len(in_w), len(logs) // 2)
        self.assertGreaterEqual(max(in_w), W[0] + 9 * (W[1] - W[0]) // 10)
        self.assertIn("logs_truncated", result["gaps"])

    def test_jaeger_limit_reached_is_recorded_and_error_traces_queried(self):
        from shared import capture as module
        params = []

        def handler(request):
            url = str(request.url)
            if "/api/services" in url:
                return httpx.Response(200, json={"data": ["cart"]})
            if "/api/traces" in url:
                params.append(dict(request.url.params))
                start = int(request.url.params["start"])
                limit = int(request.url.params["limit"])
                data = [trace(f"{start % 10**6 + i + 1:032x}", start + i) for i in range(limit)]
                return httpx.Response(200, json={"data": data})
            return httpx.Response(500)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = module.capture(config(opensearch_url=None, prometheus_url=None), W, B, client=client, kubectl=kubectl)
        self.assertIn("jaeger_limit_reached:W", result["gaps"])
        self.assertTrue(any("tags" in p and "error" in p["tags"] for p in params))

    def test_shrink_is_linear_and_can_drop_baseline_traces(self):
        from shared import capture as module
        big = "x" * 2000
        data = [trace(f"{i + 1:032x}", B[0] + i, tags=[{"key": "blob", "type": "string", "value": big}]) for i in range(60)]
        payload = {"snapshot": {"data": data}, "logs": [], "window": list(W)}
        with unittest.mock.patch.object(module, "BYTE_CAP", 50_000):
            calls = []
            real = module.json.dumps
            with unittest.mock.patch.object(module.json, "dumps", side_effect=lambda *a, **k: calls.append(1) or real(*a, **k)):
                module._shrink(payload, W)
            self.assertLessEqual(len(real(payload)), 50_000)
        self.assertLess(len(calls), 200)


class ConfigFileTest(unittest.TestCase):
    def test_example_config_loads(self):
        from pathlib import Path
        from shared.capture import load_capture_config
        loaded = load_capture_config(Path(__file__).parents[1] / "datasets" / "experiment-config.example.json")
        self.assertEqual(loaded.namespace, "depgraph-lab")
        self.assertEqual(set(loaded.metric_queries), {"cpu", "memory"})

    def test_discover_draft_contains_flags_and_services(self):
        from scripts.experiment.discover import draft_config
        flagd = {"flags": {"cartFailure": {"defaultVariant": "off"}, "adHighCpu": {"defaultVariant": "off"}}}
        draft = draft_config(context="ctx", jaeger_url="http://j", opensearch_url=None, prometheus_url=None,
                             flag_documents=[flagd])
        self.assertEqual(draft["label_strings"], ["adHighCpu", "cartFailure"])
        self.assertEqual(draft["kube_context"], "ctx")
        from shared.capture import CaptureConfig
        CaptureConfig.model_validate(draft)


if __name__ == "__main__":
    unittest.main()
