"""Function-level serverless: decorate a Python function, deploy it, call it remotely. Standard library only.

.. code-block:: python

    import apidly

    @apidly.function(gpu="RTX 4090", ttl=600)
    def embed(text: str) -> list:
        ...
        return vector

    apidly.deploy("app.py")          # uploads the file, creates (or updates) the function `embed`
    embed.remote("hello")            # runs on a GPU worker, returns the value
    call = embed.spawn("hello")      # starts it, returns at once
    call.get()                       # waits for the value

Arguments and results travel as JSON (numbers, strings, booleans, lists, dicts, ``None``); a value that is not JSON is
an error on the worker. A function that raises on the worker raises :class:`FunctionError` in your code, with the
worker's traceback. A worker starts with the first call and is released after ``ttl`` seconds without one.
"""

from __future__ import annotations

import functools
import importlib.util
import inspect
import json
import os
import re
import sys
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    Optional,
    Sequence,
    TypeVar,
    Union,
)

from .client import Client
from .errors import ApidlyError

F = TypeVar("F", bound=Callable[..., Any])

#: File types a package may carry (the server accepts the same).
_TEXT_EXT = (
    ".py",
    ".txt",
    ".json",
    ".md",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
    ".csv",
)
_MAX_FILES = 50
_MAX_BYTES = 262_144
_NAME_BAD = re.compile(r"[^a-z0-9_-]+")
_DONE = ("succeeded", "failed", "cancelled", "expired")


class FunctionError(ApidlyError):
    """A remote call did not return a value. ``type``, ``message`` and ``traceback`` are the worker's exception
    (empty ``traceback`` and ``type == "CallFailed"`` when the platform ended the call: see ``code``)."""

    def __init__(
        self,
        type_: str,
        message: str,
        traceback: str = "",
        code: Optional[str] = None,
        call_id: Optional[str] = None,
    ) -> None:
        super().__init__(f"{type_}: {message}" if message else type_)
        self.type = type_
        self.message = message
        self.traceback = traceback
        self.code = code
        self.call_id = call_id


def _clean(raw: str) -> str:
    name = _NAME_BAD.sub("-", raw.lower()).strip("-_")
    return name[:40] or "function"


def _json_args(args: Sequence[Any], kwargs: Mapping[str, Any]) -> None:
    try:
        json.dumps({"args": list(args), "kwargs": dict(kwargs)}, allow_nan=False)
    except (TypeError, ValueError) as e:
        raise TypeError(
            f"remote calls take JSON arguments (numbers, strings, booleans, lists, dicts, None): {e}"
        ) from e


class Function:
    """What ``@apidly.function`` returns. Calling it runs the function in this process, like the original."""

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        name: Optional[str] = None,
        tag: Optional[str] = None,
        gpu: Union[str, Sequence[str], None] = None,
        ttl: int = 300,
        timeout: int = 300,
        requirements: Optional[Sequence[str]] = None,
        max_workers: int = 1,
        concurrency: int = 1,
        disk_gb: int = 40,
        env: Optional[Mapping[str, str]] = None,
        include: Optional[Sequence[str]] = None,
    ) -> None:
        functools.update_wrapper(
            self, fn
        )  # sets __wrapped__: the worker runs the plain function
        self.fn = fn
        self.name = _clean(name or fn.__name__)
        self.tag = tag
        self.gpu: List[str] = [gpu] if isinstance(gpu, str) else list(gpu or [])
        self.ttl = ttl
        self.timeout = timeout
        self.requirements = list(requirements or [])
        self.max_workers = max_workers
        self.concurrency = concurrency
        self.disk_gb = disk_gb
        self.env = dict(env or {})
        self.include = list(include or [])
        self._client: Optional[Client] = None
        self._entry_file: Optional[str] = None

    # Local ---------------------------------------------------------------------------------------------------------

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.fn(*args, **kwargs)

    def local(self, *args: Any, **kwargs: Any) -> Any:
        """Run the function here, in this process."""
        return self.fn(*args, **kwargs)

    # Remote --------------------------------------------------------------------------------------------------------

    def _api(self) -> Client:
        return self._client or Client()

    def bind(self, client: Client) -> Function:
        """Use this client for ``remote``, ``spawn`` and ``map`` (default: a client from ``APIDLY_API_KEY``)."""
        self._client = client
        return self

    def spawn(self, *args: Any, **kwargs: Any) -> RemoteCall:
        """Start a call and return at once; ``.get()`` on the result waits for the value."""
        _json_args(args, kwargs)
        c = self._api()
        call = c.functions.create_call(self.name, list(args), kwargs)["call"]
        return RemoteCall(c, self.name, call["id"])

    def remote(self, *args: Any, **kwargs: Any) -> Any:
        """Run the function on the platform and return its value (waits; the first call may start a worker, which
        can take minutes). Raises :class:`FunctionError` when the function raises or the call does not complete."""
        return self.spawn(*args, **kwargs).get()

    def map(
        self, items: Iterable[Any], *, timeout: Optional[float] = None
    ) -> List[Any]:
        """``remote`` for each item (one positional argument each), started together; values in input order."""
        calls = [self.spawn(item) for item in items]
        return [c.get(timeout=timeout) for c in calls]

    # Deploy --------------------------------------------------------------------------------------------------------

    def package_body(
        self, entry: str, attr: str, files: Mapping[str, str]
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "name": self.name,
            "entry": entry,
            "attr": attr,
            "files": dict(files),
            "requirements": self.requirements,
            "ttlSeconds": self.ttl,
            "timeoutSeconds": self.timeout,
            "maxWorkers": self.max_workers,
            "concurrency": self.concurrency,
            "diskGb": self.disk_gb,
        }
        if self.tag:
            body["tag"] = self.tag
        if self.gpu:
            body["gpu"] = self.gpu
        if self.env:
            body["env"] = self.env
        return body

    def __repr__(self) -> str:
        return f"<apidly function {self.name!r}>"


class RemoteCall:
    """A started call. ``get()`` returns the value, ``status()`` the state, ``cancel()`` stops it."""

    def __init__(self, client: Client, function: str, call_id: str) -> None:
        self._client = client
        self.function = function
        self.id = call_id

    def poll(self) -> Dict[str, Any]:
        """The call as the API shows it now (``status``, ``value``, ``error``, ...)."""
        return self._client.functions.get_call(self.function, self.id)["call"]  # type: ignore[no-any-return]

    def status(self) -> str:
        return str(self.poll()["status"])

    def get(self, timeout: Optional[float] = None) -> Any:
        """Wait for the call and return its value. ``timeout`` (seconds): ``TimeoutError`` when it is not done by then
        (the call keeps running; ``get`` again, or ``cancel``). Raises :class:`FunctionError` on an exception in the
        function or a call that did not complete."""
        wait = 3600.0 if timeout is None else float(timeout)
        call = self._client.functions.wait_call(self.function, self.id, wait)["call"]
        status = call.get("status")
        if status not in _DONE:
            raise TimeoutError(f"call {self.id} is still {status} after {wait:g} s")
        if status == "succeeded":
            return call.get("value")
        err = call.get("error")
        if err:
            raise FunctionError(
                str(err.get("type", "Error")),
                str(err.get("message", "")),
                str(err.get("traceback", "")),
                call_id=self.id,
            )
        code = call.get("errorCode") or status
        raise FunctionError(
            "CallFailed",
            f"the call ended as {status} ({code})",
            code=str(code),
            call_id=self.id,
        )

    def cancel(self) -> Dict[str, Any]:
        return self._client.functions.cancel_call(self.function, self.id)["call"]  # type: ignore[no-any-return]

    def __repr__(self) -> str:
        return f"<apidly call {self.id} of {self.function!r}>"


def function(
    _fn: Optional[F] = None,
    *,
    name: Optional[str] = None,
    tag: Optional[str] = None,
    gpu: Union[str, Sequence[str], None] = None,
    ttl: int = 300,
    timeout: int = 300,
    requirements: Optional[Sequence[str]] = None,
    max_workers: int = 1,
    concurrency: int = 1,
    disk_gb: int = 40,
    env: Optional[Mapping[str, str]] = None,
    include: Optional[Sequence[str]] = None,
) -> Any:
    """Decorator: mark a function to be deployed to the platform.

    ``gpu``: a GPU name such as ``"RTX 4090"``, or up to three in order of preference (default: the cheapest available).
    ``ttl``: seconds without a call after which the worker is released (60-86400, default 300). ``timeout``: longest one
    call may run (10-3600 s, default 300; a call past it fails with ``timeout`` and its worker restarts).
    ``requirements``: pip packages (``["numpy>=1.26"]``). ``max_workers``: at most this many workers (1-20);
    ``concurrency``: calls one worker runs at once before another starts. ``name``: the name
    callers use (default: the function's name). ``tag``: a label to group deployments. ``env``: variables for the
    worker (``APIDLY_`` names are reserved). ``include``: more files or folders (next to the module) to ship.
    """

    def wrap(fn: F) -> Function:
        return Function(
            fn,
            name=name,
            tag=tag,
            gpu=gpu,
            ttl=ttl,
            timeout=timeout,
            requirements=requirements,
            max_workers=max_workers,
            concurrency=concurrency,
            disk_gb=disk_gb,
            env=env,
            include=include,
        )

    return wrap(_fn) if _fn is not None else wrap


def context(obj: Any) -> Any:
    """Marks a class (or a zero-argument function returning the object) as the function's load-once context, the same
    marker as ``apidly_worker.context``: the worker builds it once, before it reports ready, and passes it to the
    parameter named ``ctx`` (or annotated with the class). The class stays an ordinary class."""
    obj.__apidly_context__ = True
    return obj


def _read_files(entry_path: str, include: Sequence[str]) -> Dict[str, str]:
    root = os.path.dirname(os.path.abspath(entry_path))
    files: Dict[str, str] = {}

    def add(path: str) -> None:
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        if rel.startswith("..") or not rel.lower().endswith(_TEXT_EXT):
            raise ApidlyError(
                f"{path}: files to deploy must sit next to the module and be text ({', '.join(_TEXT_EXT)})"
            )
        with open(path, encoding="utf-8") as f:
            files[rel] = f.read()

    add(os.path.abspath(entry_path))
    for item in include:
        full = os.path.join(root, item)
        if os.path.isdir(full):
            for dirpath, dirs, names in os.walk(full):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "__")))
                for n in sorted(names):
                    if n.lower().endswith(_TEXT_EXT) and not n.startswith("."):
                        add(os.path.join(dirpath, n))
        elif os.path.isfile(full):
            add(full)
        else:
            raise ApidlyError(f"include: {item} was not found next to {entry_path}")
    if (
        len(files) > _MAX_FILES
        or sum(len(v.encode("utf-8")) for v in files.values()) > _MAX_BYTES
    ):
        raise ApidlyError(
            f"the package is too large: at most {_MAX_FILES} files and {_MAX_BYTES // 1024} KB"
        )
    return files


def _import_file(path: str) -> Any:
    stem = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(stem, path)
    if spec is None or spec.loader is None:
        raise ApidlyError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[stem] = module
    spec.loader.exec_module(module)
    return module


def deploy(
    target: Union[str, Function, Sequence[Function]],
    client: Optional[Client] = None,
    *,
    tag: Optional[str] = None,
    only: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """Deploy the functions of a Python file (``deploy("app.py")``: every ``@apidly.function`` in it), or the
    decorated function you pass (it must come from an importable file). Creates a new function or a new version of one
    with the same name. Returns the deployments (``{"function": {...}}``). ``tag`` labels all of them; ``only`` names
    the ones to deploy. The file is imported here to find them, so keep ``deploy`` calls under ``if __name__ == "__main__":``."""
    api = client or Client()
    if isinstance(target, str):
        path = os.path.abspath(target)
        if not os.path.isfile(path):
            raise ApidlyError(f"{target} was not found")
        module = _import_file(path)
        found = [(n, v) for n, v in vars(module).items() if isinstance(v, Function)]
        entry = os.path.splitext(os.path.basename(path))[0]
    else:
        fns = [target] if isinstance(target, Function) else list(target)
        if not fns:
            raise ApidlyError("nothing to deploy")
        src = inspect.getsourcefile(fns[0].fn)
        if not src:
            raise ApidlyError("cannot find the file the function was defined in")
        path = os.path.abspath(src)
        entry = os.path.splitext(os.path.basename(path))[0]
        module = sys.modules.get(fns[0].fn.__module__)
        found = [(f.fn.__name__, f) for f in fns]
    if only:
        found = [(n, f) for n, f in found if f.name in only or n in only]
    if not found:
        raise ApidlyError(f"no @apidly.function found in {path}")
    out: List[Dict[str, Any]] = []
    for attr, fn in found:
        files = _read_files(path, fn.include)
        body = fn.package_body(entry, attr, files)
        if tag:
            body["tag"] = tag
        res = api.functions.deploy(body)
        fn.bind(api)
        out.append(res)
    return out
