import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from plainvoice.ai_editor import AIEditorError, is_configured, review_and_edit


def valid_result():
    return {
        "overall_assessment": "The draft is clear but needs stronger evidence.",
        "priority_actions": ["Replace broad claims with a specific example."],
        "findings": [{
            "severity": "medium",
            "excerpt": "I am a strong problem solver.",
            "issue": "The claim is unsupported.",
            "why_it_matters": "The reader cannot assess it.",
            "recommended_action": "Describe one problem you solved.",
            "example_edit": "I traced the timeout to the blocking call and changed the flow.",
        }],
        "revised_draft": "I traced the timeout to the blocking call and changed the flow.",
        "revision_notes": ["Replaced an unsupported claim with a concrete example."],
        "facts_to_verify": ["Confirm that the described change matches your actual work."],
    }


class AIEditorTests(unittest.TestCase):
    def test_configuration_check_never_returns_the_secret(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-secret"}):
            self.assertTrue(is_configured())
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            self.assertFalse(is_configured())

    def test_missing_api_key_fails_without_network_access(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            with patch("plainvoice.ai_editor.urlopen") as mocked:
                with self.assertRaises(AIEditorError):
                    review_and_edit("A short draft.")
                mocked.assert_not_called()

    def test_sends_strict_schema_and_returns_structured_review(self):
        provider_body = {"choices": [{"message": {"content": json.dumps(valid_result())}}]}
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-secret", "GROQ_MODEL": "openai/gpt-oss-20b"}):
            with patch("plainvoice.ai_editor.urlopen", return_value=BytesIO(json.dumps(provider_body).encode())) as mocked:
                result = review_and_edit("I am a strong problem solver.")
        self.assertEqual(result["revised_draft"], valid_result()["revised_draft"])
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        payload = json.loads(request.data.decode())
        self.assertEqual(payload["model"], "openai/gpt-oss-20b")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertIn("do not invent", payload["messages"][0]["content"].lower())

    def test_provider_auth_error_is_sanitized(self):
        error = HTTPError("https://api.groq.com", 401, "unauthorized", {}, BytesIO(b"secret provider details"))
        with patch.dict(os.environ, {"GROQ_API_KEY": "invalid"}):
            with patch("plainvoice.ai_editor.urlopen", side_effect=error):
                with self.assertRaisesRegex(AIEditorError, "rejected its API key"):
                    review_and_edit("A short draft.")

    def test_invalid_model_output_is_rejected(self):
        provider_body = {"choices": [{"message": {"content": json.dumps({"unexpected": "shape"})}}]}
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-secret"}):
            with patch("plainvoice.ai_editor.urlopen", return_value=BytesIO(json.dumps(provider_body).encode())):
                with self.assertRaises(AIEditorError):
                    review_and_edit("A short draft.")


if __name__ == "__main__":
    unittest.main()
