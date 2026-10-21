import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from cloud.ai_provider_client import generate_json
from cloud.identity import IdentityError


SCHEMA = {
    "type": "object",
    "properties": {"feedback": {"type": "string"}, "level": {"type": ["string", "null"]}},
    "required": ["feedback", "level"],
    "additionalProperties": False,
}
EXPECTED = {"feedback": "근거를 확인해 보세요.", "level": None}


class FakeResponse:
    def __init__(self, value):
        self.raw = value if isinstance(value, bytes) else json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit=-1):
        return self.raw if limit < 0 else self.raw[:limit]


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.request, self.timeout = response, error, None, None

    def open(self, request, timeout=None):
        self.request, self.timeout = request, timeout
        if self.error:
            raise self.error
        return FakeResponse(self.response)


class ProviderClientTests(unittest.TestCase):
    def test_structured_requests_use_each_providers_expected_headers_and_response_shape(self):
        fixtures = {
            "openai": ({"output": [{"content": [{"type": "output_text", "text": json.dumps(EXPECTED)}]},],
                        "usage": {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}},
                       "Authorization", "Bearer synthetic-secret"),
            "anthropic": ({"content": [{"type": "tool_use", "name": "return_json", "input": EXPECTED}],
                           "usage": {"input_tokens": 8, "output_tokens": 4}},
                          "x-api-key", "synthetic-secret"),
            "gemini": ({"candidates": [{"content": {"parts": [{"text": json.dumps(EXPECTED)}]}}],
                        "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 5, "totalTokenCount": 14}},
                       "x-goog-api-key", "synthetic-secret"),
        }
        for provider, (response, header, expected_header) in fixtures.items():
            with self.subTest(provider=provider):
                opener = FakeOpener(response)
                with patch("cloud.ai_provider_client.urllib.request.build_opener", return_value=opener):
                    parsed, usage = generate_json(provider, "test-model", "synthetic-secret", "교사 검토용", {"answer": "합성 답안"}, SCHEMA)
                self.assertEqual(parsed, EXPECTED)
                self.assertNotIn("synthetic-secret", opener.request.full_url)
                request_headers = {name.casefold(): value for name, value in opener.request.header_items()}
                self.assertEqual(request_headers[header.casefold()], expected_header)
                self.assertNotIn("synthetic-secret", opener.request.data.decode())
                self.assertEqual(usage["total_tokens"], {"openai": 10, "anthropic": 12, "gemini": 14}[provider])
                if provider == "gemini":
                    body = json.loads(opener.request.data)
                    schema = body["generationConfig"]["responseFormat"]["text"]["schema"]
                    self.assertEqual(schema["type"], "object")
                    self.assertEqual(schema["properties"]["level"]["type"], ["string", "null"])
                    self.assertFalse(schema["additionalProperties"])

    def test_redirect_is_refused_and_provider_error_body_is_not_echoed(self):
        opener = FakeOpener(error=urllib.error.HTTPError(
            "https://api.example.test", 302, "Found", {}, io.BytesIO(b"secret-bearing redirect body")))
        with patch("cloud.ai_provider_client.urllib.request.build_opener", return_value=opener):
            with self.assertRaises(IdentityError) as caught:
                generate_json("openai", "test-model", "synthetic-secret", "system", {}, SCHEMA)
        self.assertEqual(caught.exception.code, "AI_REDIRECT_REFUSED")
        self.assertNotIn("secret-bearing", str(caught.exception))

    def test_response_size_limit_and_model_path_injection_are_rejected(self):
        opener = FakeOpener(b"x" * (2 * 1024 * 1024 + 1))
        with patch("cloud.ai_provider_client.urllib.request.build_opener", return_value=opener):
            with self.assertRaises(IdentityError) as caught:
                generate_json("openai", "test-model", "synthetic-secret", "system", {}, SCHEMA)
        self.assertEqual(caught.exception.code, "AI_RESPONSE_TOO_LARGE")
        with self.assertRaises(IdentityError) as caught:
            generate_json("gemini", "../leak", "synthetic-secret", "system", {}, SCHEMA)
        self.assertEqual(caught.exception.code, "AI_MODEL_INVALID")


if __name__ == "__main__":
    unittest.main()
