"""Transport behaviour against a real local HTTP server and the default urllib transport: retries, retry-after,
idempotency keys, timeouts, cut answers, pagination, errors and secrets. Nothing leaves 127.0.0.1."""

import gc
import json
import os
import threading
import time
import unittest
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple

import apidly
from apidly import (
    ApidlyConnectionError,
    ApidlyError,
    Client,
    NotFoundError,
    RateLimitError,
    ServerError,
)
from apidly.errors import retry_after_seconds

KEY = "ak_live_SECRET123"

Answer = Callable[[BaseHTTPRequestHandler], None]


def json_answer(
    status: int, body: Any, headers: Optional[Dict[str, str]] = None
) -> Answer:
    def send(h: BaseHTTPRequestHandler) -> None:
        data = json.dumps(body).encode()
        h.send_response(status)
        h.send_header("content-type", "application/json")
        h.send_header("content-length", str(len(data)))
        for k, v in (headers or {}).items():
            h.send_header(k, v)
        h.end_headers()
        h.wfile.write(data)

    return send


def silent(h: BaseHTTPRequestHandler) -> None:
    time.sleep(0.5)  # longer than the client's timeout in the tests that use it


def trickle(h: BaseHTTPRequestHandler) -> None:
    """Headers at once, then the body a byte every 0.1 s: no single read waits long, the whole answer takes ~2 s."""
    data = json.dumps({"gpus": [], "nextCursor": None, "pad": "x" * 6}).encode()
    h.send_response(200)
    h.send_header("content-type", "application/json")
    h.send_header("content-length", str(len(data)))
    h.end_headers()
    h.wfile.flush()
    for b in data:
        try:
            h.wfile.write(bytes([b]))
            h.wfile.flush()
        except OSError:
            return
        time.sleep(0.1)


def cut(h: BaseHTTPRequestHandler) -> None:
    h.send_response(200)
    h.send_header("content-type", "application/json")
    h.send_header("content-length", "100")
    h.end_headers()
    h.wfile.write(b'{"gpus": [')
    h.wfile.flush()
    h.close_connection = True


class StubServer:
    def __init__(self) -> None:
        self.answers: List[Answer] = []
        self.seen: List[Dict[str, Any]] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def _any(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(length) if length else b""
                stub.seen.append(
                    {
                        "method": self.command,
                        "path": self.path,
                        "headers": dict(self.headers),
                        "body": body,
                    }
                )
                answer = (
                    stub.answers.pop(0) if len(stub.answers) > 1 else stub.answers[0]
                )
                answer(self)

            do_GET = do_POST = do_PATCH = do_DELETE = _any

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def answer(self, *answers: Answer) -> None:
        self.answers = list(answers)
        self.seen = []


SERVER: StubServer


def setUpModule() -> None:
    global SERVER
    SERVER = StubServer()


def tearDownModule() -> None:
    SERVER.httpd.shutdown()
    SERVER.httpd.server_close()


def client(**kw: Any) -> Tuple[Client, List[float]]:
    sleeps: List[float] = []
    return Client(KEY, SERVER.base, sleep=sleeps.append, **kw), sleeps


class Retries(unittest.TestCase):
    def test_get_retries_on_503_and_429_waiting_as_retry_after_says(self) -> None:
        SERVER.answer(
            json_answer(503, {"error": {"code": "no_capacity", "message": "busy"}}),
            json_answer(
                429,
                {"error": {"code": "rate_limited", "message": "slow"}},
                {"retry-after": "2"},
            ),
            json_answer(200, {"plans": [], "nextCursor": None}),
        )
        c, sleeps = client()
        self.assertEqual(c.plans.list(), {"plans": [], "nextCursor": None})
        self.assertEqual(len(SERVER.seen), 3)
        # Backoff 0.5 s jittered down to at most half; retry-after (2 s) is the floor and jitter only adds to it.
        self.assertTrue(0.25 <= sleeps[0] <= 0.5, sleeps)
        self.assertTrue(2.0 <= sleeps[1] <= 2.6, sleeps)

    def test_create_reuses_one_idempotency_key(self) -> None:
        SERVER.answer(
            json_answer(502, {}),
            json_answer(504, {}),
            json_answer(200, {"deployment": {"id": "dep_1"}, "server": None}),
        )
        c, _ = client()
        c.servers.create(plan_id="p", template_id="t", label="l", disk_gb=20)
        keys = [s["headers"].get("Idempotency-Key") for s in SERVER.seen]
        self.assertEqual(len(keys), 3)
        self.assertEqual(len(set(keys)), 1)
        self.assertRegex(str(keys[0]), r"^[0-9a-f-]{36}$")

    def test_limit_refusals_are_never_retried_and_say_which_limit(self) -> None:
        for status, code, kind in (
            (403, "key_limit_reached", "key"),
            (403, "member_limit_reached", "member"),
            (403, "budget_reached", "budget"),
            (403, "hard_limit_reached", "spending"),
            (403, "child_limit_reached", "child"),
            (402, "insufficient_balance", "balance"),
        ):
            with self.subTest(code=code):
                SERVER.answer(
                    json_answer(status, {"error": {"code": code, "message": "Refused"}})
                )
                c, sleeps = client()
                with self.assertRaises(apidly.ApiError) as cm:
                    c.servers.create(
                        plan_id="p", template_id="t", label="l", disk_gb=20
                    )
                err = cm.exception
                self.assertEqual(len(SERVER.seen), 1)
                self.assertEqual(sleeps, [])
                self.assertTrue(apidly.is_limit_error(err))
                self.assertTrue(err.is_limit)  # type: ignore[attr-defined]
                self.assertEqual(err.limit_kind, kind)  # type: ignore[attr-defined]
                self.assertIn("set outside the agent and the key", err.message)
                self.assertIn("Do not retry", err.message)
                self.assertEqual(err.docs_url, apidly.LIMIT_DOCS_URL)
                self.assertIn("/docs/agent-errors-and-retries#", apidly.LIMIT_DOCS_URL)

    def test_other_errors_are_not_limits_and_an_api_docs_url_wins(self) -> None:
        SERVER.answer(
            json_answer(
                403,
                {
                    "error": {
                        "code": "forbidden",
                        "message": "No",
                        "docsUrl": "https://x/y",
                    }
                },
            )
        )
        c, _ = client()
        with self.assertRaises(apidly.ApiError) as cm:
            c.plans.list()
        self.assertFalse(apidly.is_limit_error(cm.exception))
        self.assertIsNone(cm.exception.limit_kind)  # type: ignore[attr-defined]
        self.assertFalse(apidly.is_limit_error(ValueError("x")))
        SERVER.answer(
            json_answer(
                403,
                {
                    "error": {
                        "code": "key_limit_reached",
                        "message": "Over.",
                        "docsUrl": "https://x/y",
                    }
                },
            )
        )
        with self.assertRaises(apidly.ApiError) as cm2:
            c.plans.list()
        self.assertEqual(cm2.exception.docs_url, "https://x/y")

    def test_bare_post_is_not_retried(self) -> None:
        SERVER.answer(
            json_answer(503, {"error": {"code": "no_capacity", "message": "busy"}})
        )
        c, _ = client()
        with self.assertRaises(ServerError):
            c.servers.start("srv_1")
        self.assertEqual(len(SERVER.seen), 1)

    def test_a_429_on_a_write_without_an_idempotency_key_is_not_retried(self) -> None:
        SERVER.answer(
            json_answer(
                429,
                {"error": {"code": "rate_limited", "message": "slow"}},
                {"retry-after": "1"},
            )
        )
        c, sleeps = client()
        with self.assertRaises(apidly.RateLimitError) as cm:
            c.servers.start("srv_1")
        self.assertEqual(cm.exception.retry_after, 1)
        self.assertEqual(len(SERVER.seen), 1)
        self.assertIsNone(SERVER.seen[0]["headers"].get("Idempotency-Key"))
        self.assertEqual(sleeps, [])

    def test_long_retry_after_is_raised_instead_of_retrying_early(self) -> None:
        SERVER.answer(
            json_answer(
                429,
                {"error": {"code": "rate_limited", "message": "slow"}},
                {"retry-after": "60"},
            )
        )
        c, sleeps = client()
        with self.assertRaises(RateLimitError) as cm:
            c.plans.list()
        self.assertEqual(cm.exception.retry_after, 60.0)
        self.assertEqual(len(SERVER.seen), 1)
        self.assertEqual(sleeps, [])

    def test_retry_after_at_the_limit_is_retried_despite_jitter(self) -> None:
        SERVER.answer(
            json_answer(
                429,
                {"error": {"code": "rate_limited", "message": "slow"}},
                {"retry-after": "30"},
            ),
            json_answer(200, {"plans": [], "nextCursor": None}),
        )
        c, sleeps = client()
        self.assertEqual(c.plans.list(), {"plans": [], "nextCursor": None})
        self.assertEqual(len(SERVER.seen), 2)
        self.assertTrue(30.0 <= sleeps[0] <= 30.3, sleeps)

    def test_idempotency_in_progress_is_waited_out_with_the_same_key(self) -> None:
        SERVER.answer(
            json_answer(
                409,
                {
                    "error": {
                        "code": "idempotency_in_progress",
                        "message": "Still being processed.",
                    }
                },
                {"retry-after": "2"},
            ),
            json_answer(200, {"deployment": {"id": "dep_1"}, "server": None}),
        )
        c, sleeps = client()
        c.servers.create(plan_id="p", template_id="t", label="l", disk_gb=20)
        keys = [s["headers"].get("Idempotency-Key") for s in SERVER.seen]
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1])
        self.assertTrue(2.0 <= sleeps[0] <= 2.6, sleeps)

    def test_already_done_is_not_retried_and_keeps_the_request_id(self) -> None:
        SERVER.answer(
            json_answer(
                409,
                {
                    "error": {
                        "code": "already_done",
                        "message": "Already went through.",
                        "requestId": "req_ad",
                    }
                },
                {"x-request-id": "req_ad"},
            )
        )
        c, sleeps = client()
        with self.assertRaises(apidly.ConflictError) as cm:
            c.api_keys.create(name="ci")
        self.assertEqual(cm.exception.code, "already_done")
        self.assertEqual(cm.exception.request_id, "req_ad")
        self.assertIn("request req_ad", str(cm.exception))
        self.assertEqual(len(SERVER.seen), 1)
        self.assertEqual(sleeps, [])

    def test_retry_after_as_http_date(self) -> None:
        now = 1795428000.0  # Mon, 23 Nov 2026 10:00:00 GMT
        self.assertEqual(retry_after_seconds("Mon, 23 Nov 2026 10:00:05 GMT", now), 5.0)
        self.assertIsNone(retry_after_seconds("Mon, 23 Nov 2026 09:00:00 GMT", now))
        self.assertEqual(retry_after_seconds("3", now), 3.0)
        self.assertIsNone(retry_after_seconds("0", now))
        self.assertIsNone(retry_after_seconds("soon", now))
        self.assertIsNone(retry_after_seconds(None, now))


class TimeoutsAndCutAnswers(unittest.TestCase):
    def test_timeout_retries_a_get_then_raises_connection_error(self) -> None:
        SERVER.answer(silent)
        c, sleeps = client(timeout=0.1, max_retries=1)
        with self.assertRaises(ApidlyConnectionError):
            c.gpus.list()
        self.assertEqual(len(SERVER.seen), 2)
        self.assertEqual(len(sleeps), 1)

    def test_per_call_timeout_on_request(self) -> None:
        SERVER.answer(silent)
        c, _ = client(timeout=30, max_retries=0)
        started = time.monotonic()
        with self.assertRaises(ApidlyConnectionError):
            c.request("GET", "/gpus", timeout=0.1)
        self.assertLess(time.monotonic() - started, 5)

    def test_timeout_covers_the_whole_attempt_not_each_read(self) -> None:
        SERVER.answer(trickle)
        c, _ = client(timeout=0.5, max_retries=0)
        started = time.monotonic()
        with self.assertRaises(ApidlyConnectionError) as cm:
            c.gpus.list()
        # Each byte arrives well within 0.5 s; the attempt as a whole is what times out.
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertIn("within 0.5 seconds", str(cm.exception))

    def test_answer_cut_mid_body_is_a_connection_error_and_is_retried(self) -> None:
        SERVER.answer(cut, json_answer(200, {"gpus": [], "nextCursor": None}))
        c, _ = client()
        self.assertEqual(c.gpus.list(), {"gpus": [], "nextCursor": None})
        self.assertEqual(len(SERVER.seen), 2)


class Pagination(unittest.TestCase):
    def test_iter_walks_pages_and_stops_on_a_repeated_cursor(self) -> None:
        SERVER.answer(
            json_answer(200, {"gpus": [{"gpuModel": "A"}], "nextCursor": "c1"}),
            json_answer(200, {"gpus": [{"gpuModel": "B"}], "nextCursor": None}),
        )
        c, _ = client()
        self.assertEqual([g["gpuModel"] for g in c.gpus.iter(limit=1)], ["A", "B"])
        self.assertIn("cursor=c1", SERVER.seen[1]["path"])

        # A cursor from an earlier walk resumes there instead of at the first page.
        SERVER.answer(
            json_answer(200, {"gpus": [{"gpuModel": "C"}], "nextCursor": None})
        )
        self.assertEqual(
            [g["gpuModel"] for g in c.gpus.iter(limit=1, cursor="c2")], ["C"]
        )
        self.assertIn("cursor=c2", SERVER.seen[0]["path"])
        SERVER.answer(json_answer(200, {"events": [], "nextCursor": None}))
        list(c.servers.iter_events("srv_1", cursor="e9"))
        self.assertIn("cursor=e9", SERVER.seen[0]["path"])
        SERVER.answer(json_answer(200, {"plans": [], "nextCursor": None}))
        list(c.plans.iter(cursor="p3", gpu="H100"))
        self.assertIn("cursor=p3", SERVER.seen[0]["path"])

        SERVER.answer(
            json_answer(200, {"gpus": [{"gpuModel": "A"}], "nextCursor": "same"})
        )
        with self.assertRaises(ApidlyError):
            list(c.gpus.iter())
        self.assertEqual(len(SERVER.seen), 2)


class ErrorsAndSecrets(unittest.TestCase):
    def test_errors_carry_status_code_request_id_and_never_the_key(self) -> None:
        SERVER.answer(
            json_answer(
                404,
                {"error": {"code": "not_found", "message": "No such server."}},
                {"x-request-id": "req_9"},
            )
        )
        c, _ = client()
        with self.assertRaises(NotFoundError) as cm:
            c.servers.get("srv_x")
        e = cm.exception
        self.assertEqual((e.status, e.code, e.request_id), (404, "not_found", "req_9"))
        self.assertEqual(
            SERVER.seen[0]["headers"].get("Authorization"), f"Bearer {KEY}"
        )
        for text in (str(e), repr(e)):
            self.assertNotIn("SECRET123", text)

    def test_a_refused_key_is_not_retried_and_str_names_code_status_and_request_id(
        self,
    ) -> None:
        SERVER.answer(
            json_answer(
                401,
                {
                    "error": {
                        "code": "unauthenticated",
                        "message": "This API key is not valid.",
                    }
                },
                {"x-request-id": "req_401"},
            )
        )
        c, sleeps = client()
        with self.assertRaises(apidly.AuthenticationError) as cm:
            c.servers.list()
        e = cm.exception
        self.assertEqual(len(SERVER.seen), 1)
        self.assertEqual(sleeps, [])
        self.assertEqual(e.message, "This API key is not valid.")
        self.assertEqual(
            str(e),
            "This API key is not valid. (unauthenticated, HTTP 401, request req_401)",
        )

    def test_invalid_json_is_a_validation_error_and_not_retried(self) -> None:
        SERVER.answer(
            json_answer(
                400,
                {
                    "error": {
                        "code": "invalid_json",
                        "message": "Not JSON.",
                        "requestId": "req_400",
                    }
                },
            )
        )
        c, sleeps = client()
        with self.assertRaises(apidly.ValidationError) as cm:
            c.servers.list()
        self.assertEqual(
            (cm.exception.code, cm.exception.request_id), ("invalid_json", "req_400")
        )
        self.assertIn("(invalid_json, HTTP 400, request req_400)", str(cm.exception))
        self.assertEqual(len(SERVER.seen), 1)
        self.assertEqual(sleeps, [])

    def test_an_error_without_a_message_names_the_status_and_its_reason(self) -> None:
        SERVER.answer(json_answer(404, {}))
        c, _ = client(max_retries=0)
        with self.assertRaises(apidly.ApiError) as cm:
            c.gpus.list()
        self.assertIn("HTTP 404 (Not Found)", str(cm.exception.message))
        SERVER.answer(json_answer(599, {}))
        with self.assertRaises(apidly.ApiError) as cm:
            c.gpus.list()
        self.assertIn("HTTP 599. Retry", str(cm.exception.message))

    def test_the_fallback_sentence_fits_the_kind_of_status(self) -> None:
        c, _ = client(max_retries=0)
        for status, needle, absent in (
            (401, "API key", "Retry in a moment"),
            (403, "scope", "Retry in a moment"),
            (400, "Check the request", "Retry in a moment"),
            (503, "Retry in a moment", ""),
        ):
            SERVER.answer(json_answer(status, {}))
            with self.assertRaises(apidly.ApiError) as cm:
                c.gpus.list()
            self.assertIn(needle, cm.exception.message)
            if absent:
                self.assertNotIn(absent, cm.exception.message)

    def test_a_success_that_is_not_json_is_refused_with_the_address(self) -> None:
        def html(h: BaseHTTPRequestHandler) -> None:
            data = b"<html>Sign in to the Wi-Fi</html>"
            h.send_response(200)
            h.send_header("content-type", "text/html")
            h.send_header("content-length", str(len(data)))
            h.end_headers()
            h.wfile.write(data)

        SERVER.answer(html)
        c, _ = client(max_retries=0)
        with self.assertRaises(ApidlyError) as cm:
            c.gpus.list()
        self.assertIn("not JSON", str(cm.exception))
        self.assertIn(SERVER.base, str(cm.exception))
        self.assertNotIn("Wi-Fi", str(cm.exception))

    def test_an_error_answer_does_not_leave_its_connection_open(self) -> None:
        SERVER.answer(
            json_answer(
                404, {"error": {"code": "not_found", "message": "No such server."}}
            )
        )
        c, _ = client()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with self.assertRaises(NotFoundError):
                c.servers.get("srv_x")
            gc.collect()
        self.assertEqual(
            [w for w in caught if issubclass(w.category, ResourceWarning)], []
        )

    def test_repr_hides_the_key(self) -> None:
        c, _ = client()
        self.assertEqual(c.api_key, KEY)
        self.assertNotIn("SECRET123", repr(c))
        self.assertIn("api_key=set", repr(c))
        self.assertIn("api_key=unset", repr(Client("", SERVER.base)))

    def test_connection_error_names_the_address_not_the_key(self) -> None:
        c = Client(KEY, "http://127.0.0.1:9", max_retries=0)
        with self.assertRaises(ApidlyConnectionError) as cm:
            c.me()
        self.assertIn("127.0.0.1:9", str(cm.exception))
        self.assertNotIn("SECRET123", str(cm.exception))


class Lifecycle(unittest.TestCase):
    def test_context_manager_closes_a_transport_that_has_close(self) -> None:
        closed: List[bool] = []

        class Transport:
            def __call__(
                self,
                method: str,
                url: str,
                headers: Dict[str, str],
                body: Optional[bytes],
                timeout: float,
            ) -> Tuple[int, Dict[str, str], bytes]:
                return 200, {}, b'{"ok": true}'

            def close(self) -> None:
                closed.append(True)

        with Client(KEY, SERVER.base, transport=Transport()) as c:
            self.assertEqual(c.me(), {"ok": True})
        self.assertEqual(closed, [True])
        with Client(
            KEY, SERVER.base
        ) as plain:  # the default transport has nothing to close
            self.assertIsInstance(plain, Client)

    def test_py_typed_marker_is_in_the_package(self) -> None:
        self.assertTrue(
            os.path.isfile(os.path.join(os.path.dirname(apidly.__file__), "py.typed"))
        )


if __name__ == "__main__":
    unittest.main()


class ErrorDetails(unittest.TestCase):
    def test_code_message_request_id_and_unmet_details(self) -> None:
        SERVER.answer(
            json_answer(
                409,
                {
                    "error": {
                        "code": "constraint_unavailable",
                        "message": "No host has 64 GB of RAM.",
                        "requestId": "req_9",
                        "unmet": ["minRamGb", "staticIp"],
                    }
                },
                {"x-request-id": "req_9"},
            )
        )
        c, _ = client()
        with self.assertRaises(apidly.ApiError) as cm:
            c.plans.list()
        err = cm.exception
        self.assertEqual(err.code, "constraint_unavailable")
        self.assertEqual(err.message, "No host has 64 GB of RAM.")
        self.assertEqual(err.request_id, "req_9")
        self.assertEqual(err.details, {"unmet": ["minRamGb", "staticIp"]})

    def test_details_is_none_without_extra_members(self) -> None:
        SERVER.answer(
            json_answer(404, {"error": {"code": "not_found", "message": "x"}})
        )
        c, _ = client()
        with self.assertRaises(apidly.ApiError) as cm:
            c.plans.list()
        self.assertIsNone(cm.exception.details)

    def test_get_retries_a_500_but_a_bare_post_is_sent_once(self) -> None:
        SERVER.answer(
            json_answer(500, {"error": {"code": "internal", "message": "x"}}),
            json_answer(200, {"plans": [], "nextCursor": None}),
        )
        c, _ = client()
        c.plans.list()
        self.assertEqual(len(SERVER.seen), 2)
        SERVER.answer(json_answer(500, {"error": {"code": "internal", "message": "x"}}))
        with self.assertRaises(apidly.ApiError):
            c.servers.start("srv_1")
        self.assertEqual(len(SERVER.seen), 1)

    def test_unreachable_address_names_the_address(self) -> None:
        c = apidly.Client(
            "k", "http://127.0.0.1:1", max_retries=0, sleep=lambda s: None
        )
        with self.assertRaises(apidly.ApidlyConnectionError) as cm:
            c.plans.list()
        self.assertIn("Could not reach http://127.0.0.1:1", str(cm.exception))
