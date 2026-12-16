"""Live worker stream: ``endpoints.watch_workers``. Run from packages/sdk-python:  python3 -m unittest"""

import asyncio
import json
import threading
import unittest
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

from apidly import AsyncClient, Client, NotFoundError, RateLimitError, ServerError
from apidly.client import _sse_events


def frame(event: str, data: Any, event_id: Optional[str] = None) -> bytes:
    head = f"id: {event_id}\n" if event_id else ""
    return f"{head}event: {event}\ndata: {json.dumps(data)}\n\n".encode()


Answer = Union[bytes, Tuple[int, bytes], Tuple[int, bytes, Dict[str, str]]]


class Streams:
    """A stream transport: one answer per connection (the last repeats); bytes are cut into 7-byte chunks."""

    def __init__(self, *answers: Answer) -> None:
        self.answers = list(answers)
        self.calls: List[Dict[str, Any]] = []

    def __call__(
        self, method: str, url: str, headers: Dict[str, str], timeout: float
    ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
        self.calls.append({"method": method, "url": url, "headers": headers})
        a = self.answers[min(len(self.calls) - 1, len(self.answers) - 1)]
        status, body, res_headers = (
            (200, a, {})
            if isinstance(a, bytes)
            else (a[0], a[1], a[2] if len(a) > 2 else {})
        )
        return (
            status,
            res_headers,
            iter([body[i : i + 7] for i in range(0, len(body), 7)]),
        )


def make(*answers: Answer) -> Tuple[Client, Streams, List[float]]:
    s = Streams(*answers)
    sleeps: List[float] = []
    c = Client(
        api_key="apc_live_x",
        base_url="https://t.test/api/v1/",
        stream_transport=s,
        sleep=sleeps.append,
    )
    return c, s, sleeps


W = {"id": "ins_1", "status": "running", "ready": True}


class WatchWorkers(unittest.TestCase):
    def test_sse_parser_joins_chunks_and_skips_comments(self) -> None:
        raw = b': heartbeat\n\nid: 1\nevent: snapshot\ndata: {"a":\ndata: 1}\r\n\r\n'
        parts = [raw[i : i + 5] for i in range(0, len(raw), 5)]
        self.assertEqual(
            list(_sse_events(iter(parts))), [("snapshot", '{"a":\n1}', "1")]
        )

    def test_sse_parser_crlf_split_across_chunks_is_one_break(self) -> None:
        parts = [b"event: a\r\ndata: 1\r", b"\n\r", b"\n", b"event: b\ndata: 2\r"]
        self.assertEqual(
            list(_sse_events(iter(parts))), [("a", "1", None)]
        )
        # a lone trailing CR is flushed at the end as a line break
        self.assertEqual(
            list(_sse_events(iter([b"data: 3\n\r"]))), [("message", "3", None)]
        )

    def test_non_dict_payload_is_skipped(self) -> None:
        body = (
            b"event: snapshot\ndata: [1]\n\n"
            + b"event: snapshot\ndata: null\n\n"
            + frame("snapshot", {"workers": [W]}, "a-1")
        )
        c, _, _ = make(body)
        it = c.endpoints.watch_workers("ep_1")
        self.assertEqual(next(it), {"type": "snapshot", "workers": [W]})
        it.close()

    def test_yields_snapshot_then_changes(self) -> None:
        body = (
            b"retry: 3000\n\n"
            + frame("snapshot", {"workers": [W]}, "a-1")
            + b": heartbeat\n\n"
            + frame(
                "worker", {"change": "updated", "worker": {**W, "ready": False}}, "a-2"
            )
        )
        c, s, _ = make(body)
        it = c.endpoints.watch_workers("ep_1")
        first, second = next(it), next(it)
        it.close()
        self.assertEqual(first, {"type": "snapshot", "workers": [W]})
        self.assertEqual(second["change"], "updated")
        self.assertEqual(
            s.calls[0]["url"], "https://t.test/api/v1/endpoints/ep_1/workers/stream"
        )
        self.assertEqual(s.calls[0]["headers"]["accept"], "text/event-stream")
        self.assertEqual(s.calls[0]["headers"]["authorization"], "Bearer apc_live_x")

    def test_reconnects_with_last_event_id(self) -> None:
        c, s, sleeps = make(
            frame("snapshot", {"workers": [W]}, "a-1")
            + frame("end", {"reason": "max_duration"}),
            frame("snapshot", {"workers": []}, "b-1"),
        )
        it = c.endpoints.watch_workers("ep_1")
        next(it)
        again = next(it)
        it.close()
        self.assertEqual(again, {"type": "snapshot", "workers": []})
        self.assertEqual(len(s.calls), 2)
        self.assertEqual(s.calls[1]["headers"]["last-event-id"], "a-1")
        self.assertEqual(sleeps, [3.0])

    def test_unknown_endpoint_raises_and_is_not_retried(self) -> None:
        err = json.dumps(
            {"error": {"code": "not_found", "message": "Endpoint not found."}}
        ).encode()
        c, s, _ = make((404, err))
        with self.assertRaises(NotFoundError):
            next(c.endpoints.watch_workers("nope"))
        self.assertEqual(len(s.calls), 1)

    def test_busy_server_is_retried(self) -> None:
        c, s, sleeps = make((503, b"{}"), frame("snapshot", {"workers": []}, "a-1"))
        it = c.endpoints.watch_workers("ep_1")
        self.assertEqual(next(it)["type"], "snapshot")
        it.close()
        self.assertEqual(len(s.calls), 2)
        self.assertEqual(len(sleeps), 1)

    def test_rate_limited_waits_the_whole_retry_after_and_returns_a_longer_one(
        self,
    ) -> None:
        limited = json.dumps(
            {"error": {"code": "rate_limited", "message": "Too many requests."}}
        ).encode()
        c, s, sleeps = make(
            (429, limited, {"retry-after": "20"}),
            frame("snapshot", {"workers": []}, "a-1"),
        )
        it = c.endpoints.watch_workers("ep_1")
        self.assertEqual(next(it)["type"], "snapshot")
        it.close()
        self.assertEqual(len(sleeps), 1)
        self.assertGreaterEqual(sleeps[0], 20.0)
        self.assertLess(sleeps[0], 20.5)

        c, s, sleeps = make(
            (429, limited, {"retry-after": "90"}), frame("snapshot", {"workers": []})
        )
        with self.assertRaises(RateLimitError) as cm:
            next(c.endpoints.watch_workers("ep_1"))
        self.assertEqual(cm.exception.retry_after, 90)
        self.assertEqual(len(s.calls), 1)
        self.assertEqual(sleeps, [])

    def test_async_client_iterates(self) -> None:
        async def go() -> List[Dict[str, Any]]:
            s = Streams(frame("snapshot", {"workers": [W]}, "a-1"))
            c = AsyncClient(
                api_key="k",
                base_url="https://t.test",
                stream_transport=s,
                sleep=lambda _s: None,
            )
            got: List[Dict[str, Any]] = []
            async for ev in c.endpoints.watch_workers("ep_1"):
                got.append(ev)
                break
            return got

        self.assertEqual(asyncio.run(go()), [{"type": "snapshot", "workers": [W]}])

    def test_backs_off_then_gives_up_when_every_connection_ends_in_an_error(
        self,
    ) -> None:
        c, s, sleeps = make(
            frame("error", {"code": "internal", "message": "The stream stopped."})
        )
        with self.assertRaises(ServerError):
            for _ in c.endpoints.watch_workers("ep_1"):
                pass
        self.assertEqual(len(s.calls), 5)
        self.assertEqual(sleeps, [6.0, 12.0, 24.0, 30.0])

    def test_backoff_starts_over_after_a_snapshot(self) -> None:
        err = frame("error", {"code": "internal", "message": "x"})
        c, _s, sleeps = make(
            err,
            err,
            frame("snapshot", {"workers": []}, "a-1"),
            err,
            frame("snapshot", {"workers": []}, "a-2"),
        )
        it = c.endpoints.watch_workers("ep_1")
        next(it)
        next(it)
        it.close()
        self.assertEqual(sleeps, [6.0, 12.0, 3.0, 6.0])

    def test_async_break_closes_the_connection(self) -> None:
        closed: List[bool] = []

        def chunks() -> Iterator[bytes]:
            try:
                yield frame("snapshot", {"workers": [W]}, "a-1")
                yield b": heartbeat\n\n"
            finally:
                closed.append(True)

        def transport(
            method: str, url: str, headers: Dict[str, str], timeout: float
        ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
            return 200, {}, chunks()

        async def go() -> None:
            c = AsyncClient(
                api_key="k",
                base_url="https://t.test",
                stream_transport=transport,
                sleep=lambda _s: None,
            )
            async for _ev in c.endpoints.watch_workers("ep_1"):
                break

        asyncio.run(go())
        self.assertEqual(closed, [True])

    def test_async_cancel_while_waiting_for_the_stream(self) -> None:
        """Cancelled in the middle of a read (a watch spends its life there): CancelledError, and the stream is closed."""
        closed = threading.Event()
        waiting = threading.Event()
        more = threading.Event()

        def chunks() -> Iterator[bytes]:
            try:
                waiting.set()
                more.wait(10)
                yield frame("snapshot", {"workers": [W]}, "a-1")
            finally:
                closed.set()

        def transport(
            method: str, url: str, headers: Dict[str, str], timeout: float
        ) -> Tuple[int, Dict[str, str], Iterator[bytes]]:
            return 200, {}, chunks()

        async def go() -> None:
            c = AsyncClient(
                api_key="k",
                base_url="https://t.test",
                stream_transport=transport,
                sleep=lambda _s: None,
            )

            async def watch() -> None:
                async for _ev in c.endpoints.watch_workers("ep_1"):
                    pass

            task = asyncio.create_task(watch())
            await asyncio.to_thread(waiting.wait, 10)
            task.cancel()
            try:
                with self.assertRaises(asyncio.CancelledError):
                    await task
            finally:
                more.set()

        asyncio.run(go())
        self.assertTrue(closed.wait(10))


if __name__ == "__main__":
    unittest.main()
