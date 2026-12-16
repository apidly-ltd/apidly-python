"""Parity with the JavaScript SDK: idempotency keys on every operation that honours them, per-request options
(``with_options``), the iter helpers of every paged list, the asyncio client and webhook signatures.
Run from packages/sdk-python:  python3 -m unittest"""

import asyncio
import base64
import hashlib
import hmac
import inspect
import json
import re
import unittest
from pathlib import Path
from typing import Any, Callable, Dict, List

import apidly.client as client_module
from apidly import (
    ApidlyError,
    AsyncClient,
    Client,
    NotFoundError,
    OPERATIONS,
    ServerError,
    verify_standard_webhook,
    verify_webhook,
    verify_webhook_request,
)

try:
    from .test_endpoint_jobs import Stub, make
except (
    ImportError
):  # run by `unittest discover -s tests`, where the tests are top-level modules
    from test_endpoint_jobs import Stub, make  # type: ignore[no-redef]

SPEC = json.loads((Path(__file__).parent / "openapi.snapshot.json").read_text())
UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


def _declares_idempotency(op: Dict[str, Any]) -> bool:
    return any(
        str(p.get("name", "")).lower() == "idempotency-key"
        for p in op.get("parameters") or []
    )


class IdempotencyKeys(unittest.TestCase):
    #: Every way a create-like method can be called, with no key given.
    CALLS: Dict[str, Callable[[Client], Any]] = {
        "templates.create": lambda c: c.templates.create({"name": "t"}),
        "servers.save_image": lambda c: c.servers.save_image(
            "ins_1", "reg_1", "me/img"
        ),
        "endpoints.create": lambda c: c.endpoints.create({"name": "e"}),
        "endpoints.create_from_model": lambda c: c.endpoints.create_from_model(
            "Qwen/Qwen2.5-7B-Instruct"
        ),
        "volumes.create": lambda c: c.volumes.create("v", 10, plan_id="p_1"),
        "volumes.import_data": lambda c: c.volumes.import_data("vol_1", {"source": {}}),
        "transfers.start": lambda c: c.transfers.start({"kind": "copy"}),
        "scheduled_actions.create": lambda c: c.scheduled_actions.create(
            "stop", "2030-01-01T00:00:00Z", server_id="i"
        ),
    }

    def test_every_operation_that_honours_the_header_gets_a_random_key(self) -> None:
        """Static: each operation whose OpenAPI entry declares Idempotency-Key is called with ``_new_key``."""
        source = inspect.getsource(client_module)
        chunks = re.split(r'_call\(\s*"', source)[1:]
        auto = {
            c.split('"', 1)[0]
            for c in chunks
            if "_new_key(" in re.split(r"\n\s{0,8}(?:def |class |@)", c)[0]
        }
        missing = []
        for path, item in SPEC["paths"].items():
            for method, op in item.items():
                if not isinstance(op, dict) or not _declares_idempotency(op):
                    continue
                names = [
                    n
                    for n, (m, p, _a) in OPERATIONS.items()
                    if m == method and p == path
                ]
                if not names or not any(n in auto for n in names):
                    missing.append(f"{method.upper()} {path} {names}")
        self.assertEqual(missing, [])

    def test_create_like_methods_send_a_uuid_and_reuse_it_on_a_retry(self) -> None:
        for name, call in self.CALLS.items():
            with self.subTest(name):
                c, stub, sleeps = make(
                    (503, {"error": {"code": "no_capacity", "message": "busy"}}),
                    (200, {}),
                )
                call(c)
                keys = [x["headers"].get("idempotency-key") for x in stub.calls]
                self.assertEqual(len(keys), 2, "a keyed POST is retried")
                self.assertRegex(str(keys[0]), UUID)
                self.assertEqual(keys[0], keys[1])
                self.assertEqual(len(sleeps), 1)

    def test_a_key_given_to_the_method_wins(self) -> None:
        c, stub, _ = make()
        c.volumes.create("v", 10, plan_id="p_1", idempotency_key="mine")
        c.with_options(idempotency_key="copy").volumes.create(
            "v", 10, plan_id="p_1", idempotency_key="mine"
        )
        self.assertEqual(
            [x["headers"]["idempotency-key"] for x in stub.calls], ["mine", "mine"]
        )

    def test_a_dry_run_sends_no_key(self) -> None:
        c, stub, _ = make()
        c.endpoints.create_from_model("Qwen/Qwen2.5-7B-Instruct", dry_run=True)
        self.assertNotIn("idempotency-key", stub.calls[0]["headers"])

    def test_two_calls_get_two_keys(self) -> None:
        c, stub, _ = make()
        c.transfers.start({"kind": "copy"})
        c.transfers.start({"kind": "copy"})
        a, b = (x["headers"]["idempotency-key"] for x in stub.calls)
        self.assertNotEqual(a, b)


class WithOptions(unittest.TestCase):
    def test_timeout_and_retries_apply_to_the_copy_only(self) -> None:
        c, stub, sleeps = make((503, {}), timeout=60.0)
        fast = c.with_options(timeout=2.5, max_retries=0)
        with self.assertRaises(ServerError):
            fast.me()
        self.assertEqual([x["timeout"] for x in stub.calls], [2.5])
        self.assertEqual(sleeps, [])
        with self.assertRaises(ServerError):
            c.me()
        self.assertEqual([x["timeout"] for x in stub.calls[1:]], [60.0, 60.0, 60.0])
        self.assertEqual((c.timeout, c.max_retries), (60.0, 2))

    def test_resources_of_the_copy_use_the_copy(self) -> None:
        c, stub, _ = make()
        fast = c.with_options(timeout=1.0)
        fast.servers.get("ins_1")
        self.assertIs(fast.servers._c, fast)
        self.assertIs(c.servers._c, c)
        self.assertEqual(stub.calls[0]["timeout"], 1.0)

    def test_idempotency_key_makes_a_bare_post_retryable_and_beats_the_random_one(
        self,
    ) -> None:
        c, stub, _ = make((503, {}), (200, {"server": {}}))
        c.with_options(idempotency_key="start-1").servers.start("ins_1")
        self.assertEqual(
            [x["headers"].get("idempotency-key") for x in stub.calls],
            ["start-1", "start-1"],
        )
        c2, stub2, _ = make()
        c2.with_options(idempotency_key="t-1").templates.create({"name": "t"})
        self.assertEqual(stub2.calls[0]["headers"]["idempotency-key"], "t-1")
        c2.servers.start("ins_1")
        self.assertNotIn("idempotency-key", stub2.calls[1]["headers"])

    def test_a_subclass_stays_a_subclass(self) -> None:
        class Mine(Client):
            pass

        m = Mine(api_key="k", transport=Stub())
        self.assertIsInstance(m.with_options(timeout=1), Mine)


class PagedListsHaveIter(unittest.TestCase):
    def test_every_list_with_a_cursor_has_an_iter_twin(self) -> None:
        c = Client(api_key="k", transport=Stub())
        missing = []
        for path, item in SPEC["paths"].items():
            op = item.get("get")
            if not isinstance(op, dict):
                continue
            if not any(
                p.get("name") == "cursor" and p.get("in") == "query"
                for p in op.get("parameters") or []
            ):
                continue
            for name, (m, p, _a) in OPERATIONS.items():
                if m != "get" or p != path:
                    continue
                res, meth = name.split(".") if "." in name else ("", name)
                obj = getattr(c, res) if res else c
                twin = (
                    "iter" if meth == "list" else "iter_" + re.sub(r"^list_", "", meth)
                )
                if not hasattr(obj, twin):
                    missing.append(f"{name} -> {twin}")
        self.assertEqual(missing, [])

    def test_new_iter_helpers_follow_the_cursor(self) -> None:
        cases = [
            ("cloud_connections", "iter", "connections", "/api/v1/cloud-connections"),
            ("registries", "iter", "registries", "/api/v1/registries"),
            ("credit_transfers", "iter", "transfers", "/api/v1/credit-transfers"),
            ("transfers", "iter_schedules", "schedules", "/api/v1/transfers/schedules"),
        ]
        for res, meth, key, path in cases:
            with self.subTest(res):
                c, stub, _ = make(
                    (200, {key: [{"id": "a"}], "nextCursor": "c2"}),
                    (200, {key: [{"id": "b"}], "nextCursor": None}),
                )
                ids = [x["id"] for x in getattr(getattr(c, res), meth)(limit=1)]
                self.assertEqual(ids, ["a", "b"])
                self.assertEqual([x["path"] for x in stub.calls], [path, path])
                self.assertEqual(stub.calls[1]["query"], {"limit": "1", "cursor": "c2"})


class Async(unittest.TestCase):
    def run_async(self, coro: Any) -> Any:
        return asyncio.run(coro)

    def test_methods_are_awaitable_and_return_the_same_json(self) -> None:
        stub = Stub((200, {"org": {"id": "org_1"}}), (200, {"server": {"id": "ins_1"}}))

        async def go() -> List[Any]:
            async with AsyncClient(
                api_key="k", base_url="https://t.test", transport=stub
            ) as c:
                return [await c.me(), await c.servers.get("ins_1")]

        me, srv = self.run_async(go())
        self.assertEqual(me["org"]["id"], "org_1")
        self.assertEqual(srv["server"]["id"], "ins_1")
        self.assertEqual(
            [x["path"] for x in stub.calls], ["/api/v1/me", "/api/v1/servers/ins_1"]
        )
        self.assertEqual(stub.calls[0]["headers"]["authorization"], "Bearer k")

    def test_iter_is_an_async_iterator(self) -> None:
        stub = Stub(
            (200, {"servers": [{"id": "a"}], "nextCursor": "c2"}),
            (200, {"servers": [{"id": "b"}], "nextCursor": None}),
        )

        async def go() -> List[str]:
            c = AsyncClient(api_key="k", transport=stub)
            return [s["id"] async for s in c.servers.iter(limit=1)]

        self.assertEqual(self.run_async(go()), ["a", "b"])

    def test_errors_and_refused_ids_raise_the_same_classes(self) -> None:
        stub = Stub(
            (404, {"error": {"code": "not_found", "message": "No such server."}})
        )

        async def go() -> None:
            c = AsyncClient(api_key="k", transport=stub, sleep=lambda s: None)
            with self.assertRaises(NotFoundError):
                await c.servers.get("ins_x")
            with self.assertRaises(ApidlyError):
                await c.servers.get("..")

        self.run_async(go())
        self.assertEqual(len(stub.calls), 1)

    def test_with_options_wraps_and_shares_attributes(self) -> None:
        stub = Stub()
        c = AsyncClient(api_key="secret-key", transport=stub)
        fast = c.with_options(timeout=3.0)
        self.assertIsInstance(fast, AsyncClient)
        self.assertEqual(fast.timeout, 3.0)
        self.assertEqual(c.timeout, 60.0)
        self.assertNotIn("secret-key", repr(c))
        self.assertIn("servers", dir(c))
        self.assertIn("iter", dir(c.servers))
        self.run_async(fast.me())
        self.assertEqual(stub.calls[0]["timeout"], 3.0)

    def test_wraps_an_existing_client(self) -> None:
        stub = Stub()
        sync = Client(api_key="k", transport=stub)
        c = AsyncClient(client=sync)
        self.assertIs(c.sync, sync)
        self.run_async(c.request("GET", "/me"))
        self.assertEqual(stub.calls[0]["path"], "/api/v1/me")

    def test_transports_are_plain_settings(self) -> None:
        stub = Stub()
        sync = Client(api_key="k", transport=stub)
        c = AsyncClient(client=sync)
        self.assertIs(c.transport, sync.transport)
        self.assertIs(c.stream_transport, sync.stream_transport)

    def test_every_resource_method_is_reachable(self) -> None:
        sync = Client(api_key="k", transport=Stub())
        c = AsyncClient(client=sync)
        for rname, res in vars(sync).items():
            if not isinstance(res, client_module._Resource):
                continue
            ares = getattr(c, rname)
            for m in dir(res):
                if m.startswith("_"):
                    continue
                fn = getattr(ares, m)
                self.assertTrue(callable(fn), f"{rname}.{m}")
                # `watch_workers` is an async iterator, like the `iter*` helpers.
                if not (m.startswith("iter") or m == "watch_workers"):
                    self.assertTrue(inspect.iscoroutinefunction(fn), f"{rname}.{m}")


class Webhook(unittest.TestCase):
    def test_upper_case_hex_signature_is_accepted_as_in_javascript(self) -> None:
        body = b'{"type":"server.running"}'
        sig = (
            hmac.new(b"whsec_1", b"1700000000." + body, hashlib.sha256)
            .hexdigest()
            .upper()
        )
        self.assertTrue(
            verify_webhook(body, f"t=1700000000,v1={sig}", "whsec_1", now=1700000000)
        )
        self.assertFalse(
            verify_webhook(
                body,
                f"t=1700000000,v1={sig[:-1]}{'1' if sig[-1] == '0' else '0'}",
                "whsec_1",
                now=1700000000,
            )
        )


class StandardWebhook(unittest.TestCase):
    SECRET = "whsec_" + base64.b64encode(bytes(range(36))).decode()
    BODY = b'{"type":"server.running"}'

    def _sig(
        self, secret: str = SECRET, wid: str = "evt_1", ts: str = "1700000000"
    ) -> str:
        key = base64.b64decode(secret[6:])
        mac = hmac.new(
            key, f"{wid}.{ts}.".encode() + self.BODY, hashlib.sha256
        ).digest()
        return "v1," + base64.b64encode(mac).decode()

    def test_valid_and_tampered(self) -> None:
        sig = self._sig()
        self.assertTrue(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", sig, self.SECRET, now=1700000000
            )
        )
        self.assertTrue(
            verify_standard_webhook(
                self.BODY.decode(),
                "evt_1",
                "1700000000",
                sig,
                self.SECRET,
                now=1700000100,
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY + b" ",
                "evt_1",
                "1700000000",
                sig,
                self.SECRET,
                now=1700000000,
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_2", "1700000000", sig, self.SECRET, now=1700000000
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", sig, "whsec_other", now=1700000000
            )
        )

    def test_tolerance_and_malformed(self) -> None:
        sig = self._sig()
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", sig, self.SECRET, now=1700000301
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "17e8", sig, self.SECRET, now=1700000000
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", "v1,!!!", self.SECRET, now=1700000000
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", "", self.SECRET, now=1700000000
            )
        )
        self.assertFalse(
            verify_standard_webhook(
                self.BODY, "evt_1", "1700000000", sig, "", now=1700000000
            )
        )

    def test_rotation_overlap_matches_either_signature(self) -> None:
        old = "whsec_" + base64.b64encode(b"o" * 36).decode()
        header = f"{self._sig(old)} {self._sig()}"
        for secret in (old, self.SECRET):
            self.assertTrue(
                verify_standard_webhook(
                    self.BODY, "evt_1", "1700000000", header, secret, now=1700000000
                )
            )

    def test_request_helper_prefers_standard_then_legacy(self) -> None:
        h = {
            "Webhook-Id": "evt_1",
            "Webhook-Timestamp": "1700000000",
            "Webhook-Signature": self._sig(),
        }
        self.assertTrue(
            verify_webhook_request(self.BODY, h, self.SECRET, now=1700000000)
        )
        self.assertFalse(
            verify_webhook_request(
                self.BODY, {**h, "Webhook-Id": "x"}, self.SECRET, now=1700000000
            )
        )
        legacy = hmac.new(
            self.SECRET.encode(), b"1700000000." + self.BODY, hashlib.sha256
        ).hexdigest()
        self.assertTrue(
            verify_webhook_request(
                self.BODY,
                {"apidly-signature": f"t=1700000000,v1={legacy}"},
                self.SECRET,
                now=1700000000,
            )
        )
        self.assertFalse(
            verify_webhook_request(self.BODY, {}, self.SECRET, now=1700000000)
        )


if __name__ == "__main__":
    unittest.main()
