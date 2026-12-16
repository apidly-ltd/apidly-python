"""Request bodies travel as UTF-8 JSON: a function's non-ASCII source is sent as its own bytes, not as \\u escapes."""

import json
import unittest
from typing import Dict, List, Optional, Tuple

from apidly import Client


class _Record:
    def __init__(self) -> None:
        self.sent: List[Tuple[Dict[str, str], Optional[bytes]]] = []

    def __call__(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes],
        timeout: float,
    ) -> Tuple[int, Dict[str, str], bytes]:
        self.sent.append((dict(headers), body))
        return 200, {"content-type": "application/json"}, b'{"function": {}}'


class Utf8Body(unittest.TestCase):
    def test_function_deploy_sends_utf8_not_escapes(self) -> None:
        rec = _Record()
        client = Client(api_key="apc_live_x", base_url="https://t.test", transport=rec)
        source = 'def greet():\n    return "héllo 世界 🚀"\n'
        client.functions.deploy(
            {
                "name": "greet",
                "entry": "app",
                "attr": "greet",
                "files": {"app.py": source},
            }
        )
        headers, body = rec.sent[-1]
        assert body is not None
        self.assertIn("世界".encode(), body)
        self.assertNotIn(b"\\u4e16", body)
        self.assertEqual(json.loads(body.decode("utf-8"))["files"]["app.py"], source)
        self.assertTrue(headers["content-type"].startswith("application/json"))
        self.assertIn("utf-8", headers["content-type"])


if __name__ == "__main__":
    unittest.main()
