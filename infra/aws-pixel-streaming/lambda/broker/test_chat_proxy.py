import json
import os
import unittest
from unittest.mock import patch

import chat_proxy


class ChatProxyTests(unittest.TestCase):
    def test_parse_json_object(self):
        data = chat_proxy._parse_api_response('{"response_text":"Hello","session_id":"abc"}')
        self.assertEqual(data["response_text"], "Hello")

    def test_parse_sse_final_payload(self):
        raw = (
            'data: {"type":"text-delta","delta":"Hel"}\n'
            'data: {"type":"data-meta","data":{"type":"final_payload","payload":{"response_text":"Hello","session_id":"s1"}}}\n'
            "data: [DONE]\n"
        )
        data = chat_proxy._parse_api_response(raw)
        self.assertEqual(data["response_text"], "Hello")
        self.assertEqual(data["session_id"], "s1")

    def test_parse_sse_text_fallback(self):
        raw = 'data: {"type":"text-delta","delta":"Hi "}\ndata: {"type":"text-delta","delta":"there"}'
        data = chat_proxy._parse_api_response(raw)
        self.assertEqual(data["response_text"], "Hi there")

    def test_missing_prompt_raises(self):
        with patch.dict(os.environ, {"AI_AGENT_API_URL": "https://example.test/chat"}, clear=False):
            with self.assertRaises(ValueError):
                chat_proxy.proxy_chat({"prompt": "   "})

    def test_offline_without_url(self):
        with patch.dict(os.environ, {"AI_AGENT_API_URL": ""}, clear=False):
            status, payload = chat_proxy.proxy_chat({"prompt": "Hello"})
        self.assertEqual(status, 503)
        self.assertEqual(payload["errorType"], "offline")

    def test_unsupported_language_maps_to_en(self):
        captured = {}

        def fake_post(_url, payload, _timeout):
            captured.update(payload)
            return json.dumps({"response_text": "ok", "session_id": payload["session_id"]})

        with patch.dict(os.environ, {"AI_AGENT_API_URL": "https://example.test/chat"}, clear=False):
            with patch.object(chat_proxy, "_post_json", fake_post):
                status, result = chat_proxy.proxy_chat({"prompt": "Hi", "app_language": "fi"})
        self.assertEqual(status, 200)
        self.assertEqual(captured["app_language"], "en")
        self.assertEqual(result["text"], "ok")

    def test_forwards_player_geo(self):
        captured = {}

        def fake_post(_url, payload, _timeout):
            captured.update(payload)
            return json.dumps({"response_text": "ok", "session_id": payload["session_id"]})

        with patch.dict(os.environ, {"AI_AGENT_API_URL": "https://example.test/chat"}, clear=False):
            with patch.object(chat_proxy, "_post_json", fake_post):
                status, result = chat_proxy.proxy_chat({
                    "prompt": "Hi",
                    "app_language": "en",
                    "latitude": 57.707232,
                    "longitude": 11.967017,
                })
        self.assertEqual(status, 200)
        self.assertEqual(captured["latitude"], 57.707232)
        self.assertEqual(captured["longitude"], 11.967017)
        self.assertEqual(result["text"], "ok")


if __name__ == "__main__":
    unittest.main()
