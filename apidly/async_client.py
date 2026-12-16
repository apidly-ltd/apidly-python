"""``AsyncClient``: the asyncio twin of ``Client``. Standard library only.

Every resource and method of ``Client`` is there under the same name and arguments; each call is awaited instead of
called, and each ``iter*`` helper is an async iterator::

    async with AsyncClient() as client:
        me = await client.me()
        async for server in client.servers.iter(limit=50):
            ...

A call runs the blocking ``Client`` method in a worker thread (``asyncio.to_thread``), so retries, backoff, timeouts,
idempotency keys and errors are exactly those of ``Client``. Cancelling the awaiting task stops waiting at once; the
request already sent finishes in its thread (bound it with ``timeout``).
"""

from __future__ import annotations

import asyncio
import functools
import threading
import time
from typing import Any, AsyncIterator, Callable, Iterator, Optional, TypeVar, cast

from .client import Client, StreamTransport, Transport, _Resource

_T = TypeVar("_T")
_AsyncClientT = TypeVar("_AsyncClientT", bound="AsyncClient")

_DONE = object()


async def _aiter(make: Callable[[], Iterator[_T]]) -> AsyncIterator[_T]:
    """An async iterator over a blocking one: each step (and so each page request) runs in a worker thread."""
    it = await asyncio.to_thread(make)
    running = threading.Lock()
    stopped = threading.Event()

    def close() -> None:
        # A step still running (its task was cancelled) cannot be closed from outside: it closes by itself below.
        if running.acquire(blocking=False):
            try:
                cast("Any", getattr(it, "close", lambda: None))()
            finally:
                running.release()

    def step() -> Any:
        with running:
            item = next(it, _DONE)
        if stopped.is_set():
            close()
        return item

    try:
        while True:
            item: Any = await asyncio.to_thread(step)
            if item is _DONE:
                return
            yield cast("_T", item)
    finally:
        # A ``break`` (or a cancelled task) must close the blocking iterator now, so a watch connection is released
        # at once instead of whenever the garbage collector gets to it.
        stopped.set()
        await asyncio.to_thread(close)


def _wrap(fn: Callable[..., Any], name: str) -> Callable[..., Any]:
    # ``watch_workers`` is a generator of events, like the ``iter*`` helpers.
    if name.startswith("iter") or name == "watch_workers":

        @functools.wraps(fn)
        def iterate(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            return _aiter(lambda: fn(*args, **kwargs))

        return iterate

    @functools.wraps(fn)
    async def call(*args: Any, **kwargs: Any) -> Any:
        return await asyncio.to_thread(fn, *args, **kwargs)

    return call


class _AsyncResource:
    """One resource of ``Client`` (``servers``, ``billing``, ...) with awaitable methods."""

    def __init__(self, resource: _Resource) -> None:
        self._r = resource

    def __getattr__(self, name: str) -> Any:
        if name == "_r":
            raise AttributeError(name)
        attr = getattr(self._r, name)
        if name.startswith("_") or not callable(attr):
            return attr
        return _wrap(attr, name)

    def __dir__(self) -> list[str]:
        return [n for n in dir(self._r) if not n.startswith("_")]

    def __repr__(self) -> str:
        return f"<async {type(self._r).__name__.lstrip('_')}>"


class AsyncClient:
    """The Apidly API client for asyncio. Same arguments, resources and methods as ``Client``; await each call.

    Pass ``client=`` to wrap an existing ``Client`` (its transport, key and options) instead of building one.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        *,
        transport: Optional[Transport] = None,
        stream_transport: Optional[StreamTransport] = None,
        max_retries: int = 2,
        timeout: float = 60.0,
        sleep: Callable[[float], None] = time.sleep,
        client: Optional[Client] = None,
    ) -> None:
        self.sync: Client = client or Client(
            api_key,
            base_url,
            transport=transport,
            stream_transport=stream_transport,
            max_retries=max_retries,
            timeout=timeout,
            sleep=sleep,
        )

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        attr = getattr(self.sync, name)
        if isinstance(attr, _Resource):
            return _AsyncResource(attr)
        # ``transport`` and ``stream_transport`` are callable settings, not API methods: hand them back as they are.
        if not callable(attr) or name in ("transport", "stream_transport"):
            return attr
        return _wrap(attr, name)

    def __dir__(self) -> list[str]:
        return sorted(
            set(super().__dir__())
            | {n for n in dir(self.sync) if not n.startswith("_")}
        )

    def __repr__(self) -> str:
        """Shows the address and whether a key is set, never the key itself."""
        return "Async" + repr(self.sync)

    def with_options(
        self: _AsyncClientT,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
        idempotency_key: Optional[str] = None,
    ) -> _AsyncClientT:
        """A copy with other per-request options, as ``Client.with_options``."""
        return type(self)(
            client=self.sync.with_options(
                timeout=timeout,
                max_retries=max_retries,
                idempotency_key=idempotency_key,
            )
        )

    async def close(self) -> None:
        """Close the transport when it has a ``close()`` method."""
        await asyncio.to_thread(self.sync.close)

    async def __aenter__(self: _AsyncClientT) -> _AsyncClientT:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()
