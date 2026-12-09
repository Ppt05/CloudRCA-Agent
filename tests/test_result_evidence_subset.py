import unittest

from backend.database import _graph_span_ids


class ResultEvidenceSubsetTests(unittest.TestCase):
    def test_graph_span_ids_are_the_edge_spans_only(self):
        graph = {"nodes": ["frontend", "cart"],
                 "edges": [{"caller": "frontend", "callee": "cart", "evidence": [{"trace_id": "a" * 32, "span_id": "1" * 16}]},
                           {"caller": "cart", "callee": "redis", "evidence": []}]}
        self.assertEqual(_graph_span_ids(graph), {f"ev:span:{'a' * 32}/{'1' * 16}"})
        self.assertEqual(_graph_span_ids(None), set())


if __name__ == "__main__":
    unittest.main()
