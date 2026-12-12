import unittest

from eval.fault_type import classify, fault_type_match, v2_root_report


class ClassifyTests(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(classify("Redis connection failures increase cart own errors"), "connection")
        self.assertEqual(classify("DNS/name-resolution returned empty address list"), "connection")
        self.assertEqual(classify("CPU saturation raises processing time"), "cpu")
        self.assertEqual(classify("container memory keeps growing (leak)"), "memory")
        self.assertEqual(classify("Container bị OOMKilled liên tục"), "memory")
        self.assertEqual(classify("lock contention on the database slows lookups"), "latency")
        self.assertEqual(classify("deployment scaled to zero replicas, no endpoints"), "unavailable")
        self.assertEqual(classify("Charge returns an invalid token error"), "error_return")
        self.assertIsNone(classify(""))

    def test_resource_terms_win_over_generic_errors(self):
        self.assertEqual(classify("memory leak causes request errors"), "memory")
        self.assertEqual(classify("CPU throttling makes calls time out"), "cpu")

    def test_word_start_only(self):
        # "ram" must not match inside "parameter"; "down" must not match inside "downstream".
        self.assertEqual(classify("bad parameter returns error"), "error_return")
        self.assertEqual(classify("errors seen downstream"), "error_return")


class MatchTests(unittest.TestCase):
    def test_match_and_missing_root(self):
        report = {"root_cause": {"service": "cart", "mechanism": "Redis connection failure", "text": "cart fails"}}
        self.assertTrue(fault_type_match(report, "connection"))
        self.assertFalse(fault_type_match(report, "cpu"))
        self.assertFalse(fault_type_match({"root_cause": None}, "cpu"))
        self.assertIsNone(fault_type_match(report, None))

    def test_v2_uses_agent_hypothesis_for_the_service_it_put_first(self):
        report = {"root_cause": {"service": "payment", "mechanism": "DNS resolution failed"},
                  "investigation": {"hypotheses": [{"hypothesis_id": "H1", "service": "checkout",
                                                    "mechanism": "own request errors"}]}}
        self.assertIs(v2_root_report(report, "payment"), report)
        self.assertEqual(v2_root_report(report, "checkout")["root_cause"]["mechanism"], "own request errors")
        self.assertIsNone(v2_root_report(report, "shipping"))


class InfraScriptTests(unittest.TestCase):
    def test_restore_patch_puts_back_replicas_and_resources(self):
        from scripts.experiment.infra import FAULTS, container_index, restore_patch
        from eval.cases import CASES
        self.assertTrue(set(FAULTS) <= set(CASES))
        deployment = {"spec": {"template": {"spec": {"containers": [{"name": "istio"}, {"name": "cart"}]}}}}
        self.assertEqual(container_index(deployment, "cart"), 1)
        patch = restore_patch({"replicas": 1, "container_index": 1, "resources": {"limits": {"memory": "160Mi"}}})
        self.assertEqual(patch[0], {"op": "replace", "path": "/spec/replicas", "value": 1})
        self.assertEqual(patch[1]["path"], "/spec/template/spec/containers/1/resources")

    def test_deny_policy_selects_pods_without_ingress_rules(self):
        from scripts.experiment.infra import deny_policy
        policy = deny_policy("ad", {"app.kubernetes.io/name": "ad"})
        self.assertEqual(policy["spec"]["policyTypes"], ["Ingress"])
        self.assertNotIn("ingress", policy["spec"])
        self.assertEqual(policy["spec"]["podSelector"]["matchLabels"], {"app.kubernetes.io/name": "ad"})


if __name__ == "__main__":
    unittest.main()
