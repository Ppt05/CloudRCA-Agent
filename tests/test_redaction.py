"""Synthetic sensitive content; no real credentials are used."""

from copy import deepcopy
import unittest

from shared.redaction import redact_content, redact_evidence


class RedactionTests(unittest.TestCase):
    def test_internal_ip_content_is_redacted_without_changing_evidence_identity(self):
        for address in ("10.20.30.40", "172.16.1.2", "192.168.1.3", "127.0.0.1",
                        "169.254.1.2", "fd00::1234", "fe80::1", "::1", "::ffff:10.0.0.1"):
            with self.subTest(address=address):
                record = {"source": "normalized_log_snapshot", "scope": "W", "timestamp_us": 1,
                          "doc_id": address, "body": f"connect [{address}]:5432 failed",
                          "tags": [{"key": "net.peer.ip", "type": "string", "value": address}]}
                saved = deepcopy(record)
                result = redact_evidence(record)
                self.assertNotIn(address, result["body"])
                self.assertEqual(result["tags"][0]["value"], "[REDACTED]")
                self.assertEqual(result["doc_id"], address)
                self.assertEqual(record, saved)
                self.assertEqual(redact_evidence(result), result)
        public = "connect 8.8.8.8 and 2606:4700:4700::1111; version=1.2.3; ratio=1:2"
        self.assertEqual(redact_content(public), public)

    def test_nested_tags_and_structured_credentials_preserve_non_sensitive_values(self):
        value = {"tags": [{"key": "db.password", "type": "string", "value": "synthetic-secret"},
                          {"key": "http.status_code", "type": "int64", "value": 503}],
                 "nested": {"api_key": "synthetic-key", "count": 2, "ok": True}}
        saved = deepcopy(value)
        redacted = redact_content(value)
        self.assertEqual(redacted["tags"][0]["value"], "[REDACTED]")
        self.assertEqual(redacted["tags"][1], value["tags"][1])
        self.assertEqual(redacted["nested"], {"api_key": "[REDACTED]", "count": 2, "ok": True})
        self.assertEqual(value, saved)
        self.assertEqual(redact_content(redacted), redacted)

    def test_free_text_credentials_urls_email_and_private_key_are_redacted(self):
        for value in ('password="synthetic spaced secret"', "api_key='synthetic key'",
                      'password="synthetic\\\"secret"', "Cookie: session=synthetic-session; other=synthetic-other",
                      'https://example.test/path?token=synthetic-secret&ok=1',
                      "postgresql://user:synthetic-password@localhost/db",
                      "Authorization: Bearer synthetic-auth", "Basic c3ludGhldGljOm9ubHk=",
                      "person@example.com", "-----BEGIN PRIVATE KEY-----\nsynthetic\n-----END PRIVATE KEY-----"):
            with self.subTest(value=value):
                redacted = redact_content(value)
                self.assertIn("[REDACTED]", redacted)
                self.assertNotIn("synthetic", redacted)
                self.assertEqual(redact_content(redacted), redacted)

    def test_evidence_identity_timestamps_source_and_scope_remain_unchanged(self):
        record = {"evidence_id": "ev:log:token-index/secret-id", "index": "token-index", "doc_id": "secret-id",
                  "source": "normalized_log_snapshot", "scope": "B", "timestamp_us": 1000000,
                  "service": "token-service", "body": "timeout token=synthetic-secret",
                  "trace_id": "a" * 32, "span_id": "1" * 16}
        redacted = redact_evidence(record)
        self.assertEqual(redacted["body"], "timeout token=[REDACTED]")
        self.assertEqual({key: value for key, value in redacted.items() if key != "body"},
                         {key: value for key, value in record.items() if key != "body"})


if __name__ == "__main__":
    unittest.main()
