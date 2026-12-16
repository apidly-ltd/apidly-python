"""Function-level serverless: the resource, the decorator and the deploy. Run from packages/sdk-python:  python3 -m unittest"""

import os
import sys
import tempfile
import unittest
from typing import Any, Dict

import apidly

try:
    from .test_endpoint_jobs import make
except (
    ImportError
):  # run by `unittest discover -s tests`, where the tests are top-level modules
    from test_endpoint_jobs import make  # type: ignore[no-redef]

SRC = """
import apidly

@apidly.function(gpu="RTX 4090", ttl=600, requirements=["numpy>=1.26"], tag="prod")
def double(x):
    return x * 2

@apidly.function(name="Say_Hi", max_workers=3)
def say_hi(name="you"):
    return "hi " + name

def helper():
    return 1
"""


def call(status: str, **extra: Any) -> Dict[str, Any]:
    return {"call": {"id": "job_1", "function": "double", "status": status, **extra}}


class Resource(unittest.TestCase):
    def test_deploy_sends_a_random_idempotency_key(self) -> None:
        c, stub, _ = make((201, {"function": {"id": "fnd_1"}}))
        c.functions.deploy(
            {"name": "f", "entry": "app", "attr": "f", "files": {"app.py": ""}}
        )
        c.functions.deploy(
            {"name": "f", "entry": "app", "attr": "f", "files": {"app.py": ""}}
        )
        self.assertEqual(
            (stub.calls[0]["method"], stub.calls[0]["path"]),
            ("POST", "/api/v1/functions"),
        )
        self.assertNotEqual(
            stub.calls[0]["headers"]["idempotency-key"],
            stub.calls[1]["headers"]["idempotency-key"],
        )

    def test_create_call_body_and_path(self) -> None:
        c, stub, _ = make((202, call("queued")))
        c.functions.create_call("double", [2], {"k": 1}, priority=3)
        self.assertEqual(stub.calls[0]["path"], "/api/v1/functions/double/calls")
        self.assertEqual(
            stub.calls[0]["body"], {"args": [2], "kwargs": {"k": 1}, "priority": 3}
        )

    def test_get_call_wait_lengthens_the_timeout(self) -> None:
        c, stub, _ = make((200, call("running")), timeout=20.0)
        c.functions.get_call("double", "job_1", wait_seconds=60)
        self.assertEqual(stub.calls[0]["query"], {"waitSeconds": "60"})
        self.assertGreaterEqual(stub.calls[0]["timeout"], 75)

    def test_versions_and_rollback(self) -> None:
        c, stub, _ = make((200, {"versions": [{"version": 2, "active": True}]}))
        res = c.functions.versions("double")
        self.assertEqual(res["versions"][0]["version"], 2)
        self.assertEqual(
            (stub.calls[0]["method"], stub.calls[0]["path"]),
            ("GET", "/api/v1/functions/double/versions"),
        )
        c.functions.rollback("double", 1)
        c.functions.rollback("double", 1)
        self.assertEqual(
            (stub.calls[1]["method"], stub.calls[1]["path"]),
            ("POST", "/api/v1/functions/double/rollback"),
        )
        self.assertEqual(stub.calls[1]["body"], {"version": 1})
        self.assertNotEqual(
            stub.calls[1]["headers"]["idempotency-key"],
            stub.calls[2]["headers"]["idempotency-key"],
        )
        with self.assertRaises(apidly.ApidlyError):
            c.functions.rollback("../servers", 1)

    def test_names_cannot_escape_the_path(self) -> None:
        c, _, _ = make()
        with self.assertRaises(apidly.ApidlyError):
            c.functions.get("../servers")

    def test_wait_call_repeats_until_done(self) -> None:
        c, stub, _ = make(
            (200, call("running")),
            (200, call("running")),
            (200, call("succeeded", value=4)),
        )
        res = c.functions.wait_call("double", "job_1", timeout_seconds=3600)
        self.assertEqual(res["call"]["value"], 4)
        self.assertEqual(len(stub.calls), 3)


class Decorator(unittest.TestCase):
    def test_a_decorated_function_still_runs_locally(self) -> None:
        @apidly.function
        def add(a: int, b: int = 1) -> int:
            return a + b

        self.assertEqual(add(2), 3)
        self.assertEqual(add.local(2, b=5), 7)
        self.assertEqual(add.name, "add")
        self.assertIs(add.__wrapped__.__name__ == "add", True)

    def test_names_are_made_valid(self) -> None:
        @apidly.function(name=None)
        def Resize_Image() -> None:
            return None

        self.assertEqual(Resize_Image.name, "resize_image")

    def test_gpu_accepts_a_string_or_a_list(self) -> None:
        self.assertEqual(apidly.function(gpu="RTX 4090")(lambda: 1).gpu, ["RTX 4090"])
        self.assertEqual(apidly.function(gpu=["A", "B"])(lambda: 1).gpu, ["A", "B"])

    def test_remote_returns_the_value(self) -> None:
        c, stub, _ = make((202, call("queued")), (200, call("succeeded", value=[1, 2])))

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        self.assertEqual(double.remote(7), [1, 2])
        self.assertEqual(stub.calls[0]["body"]["args"], [7])

    def test_remote_raises_the_workers_exception(self) -> None:
        err = {"type": "ValueError", "message": "nope", "traceback": "Traceback..."}
        c, _, _ = make((202, call("queued")), (200, call("failed", error=err)))

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        with self.assertRaises(apidly.FunctionError) as ctx:
            double.remote(1)
        self.assertEqual(
            (ctx.exception.type, ctx.exception.message), ("ValueError", "nope")
        )
        self.assertIn("Traceback", ctx.exception.traceback)

    def test_a_platform_failure_has_a_code(self) -> None:
        c, _, _ = make(
            (202, call("queued")), (200, call("expired", errorCode="no_worker"))
        )

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        with self.assertRaises(apidly.FunctionError) as ctx:
            double.remote(1)
        self.assertEqual(ctx.exception.code, "no_worker")

    def test_arguments_must_be_json(self) -> None:
        c, stub, _ = make()

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        with self.assertRaises(TypeError):
            double.spawn(object())
        self.assertEqual(stub.calls, [])

    def test_spawn_then_get_with_a_timeout(self) -> None:
        c, _, _ = make((202, call("queued")), (200, call("running")))

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        handle = double.spawn(1)
        self.assertEqual(handle.id, "job_1")
        with self.assertRaises(TimeoutError):
            handle.get(timeout=1)

    def test_map_keeps_the_order(self) -> None:
        c, _, _ = make(
            (202, call("queued")),
            (202, call("queued")),
            (200, call("succeeded", value="a")),
            (200, call("succeeded", value="b")),
        )

        @apidly.function
        def double(x: Any) -> Any:
            return x

        double.bind(c)
        self.assertEqual(double.map([1, 2]), ["a", "b"])


class Deploy(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "fn_deploy_app.py")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(SRC)
        with open(os.path.join(self.tmp.name, "data.json"), "w", encoding="utf-8") as f:
            f.write("{}")

    def tearDown(self) -> None:
        sys.modules.pop("fn_deploy_app", None)
        self.tmp.cleanup()

    def test_deploys_every_decorated_function_of_a_file(self) -> None:
        c, stub, _ = make((201, {"function": {"id": "fnd_1"}}))
        out = apidly.deploy(self.path, c)
        self.assertEqual(len(out), 2)
        first = stub.calls[0]["body"]
        self.assertEqual(
            (
                first["name"],
                first["entry"],
                first["attr"],
                first["tag"],
                first["gpu"],
                first["ttlSeconds"],
            ),
            ("double", "fn_deploy_app", "double", "prod", ["RTX 4090"], 600),
        )
        self.assertEqual(first["requirements"], ["numpy>=1.26"])
        self.assertEqual(list(first["files"]), ["fn_deploy_app.py"])
        second = stub.calls[1]["body"]
        self.assertEqual(
            (second["name"], second["attr"], second["maxWorkers"]),
            ("say_hi", "say_hi", 3),
        )

    def test_only_and_tag_override(self) -> None:
        c, stub, _ = make((201, {"function": {"id": "fnd_1"}}))
        apidly.deploy(self.path, c, tag="nightly", only=["say_hi"])
        self.assertEqual(len(stub.calls), 1)
        self.assertEqual(stub.calls[0]["body"]["tag"], "nightly")

    def test_include_ships_more_files(self) -> None:
        c, stub, _ = make((201, {"function": {"id": "fnd_1"}}))
        mod = apidly.deploy  # noqa: F841 - the import is what is checked below
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(
                '\n@apidly.function(include=["data.json"])\ndef with_data():\n    return 1\n'
            )
        apidly.deploy(self.path, c, only=["with_data"])
        self.assertEqual(
            sorted(stub.calls[0]["body"]["files"]), ["data.json", "fn_deploy_app.py"]
        )

    def test_a_file_without_functions_is_an_error(self) -> None:
        other = os.path.join(self.tmp.name, "fn_deploy_none.py")
        with open(other, "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        c, _, _ = make()
        try:
            with self.assertRaises(apidly.ApidlyError):
                apidly.deploy(other, c)
        finally:
            sys.modules.pop("fn_deploy_none", None)

    def test_a_missing_file_is_an_error(self) -> None:
        with self.assertRaises(apidly.ApidlyError):
            apidly.deploy(os.path.join(self.tmp.name, "nope.py"), make()[0])


if __name__ == "__main__":
    unittest.main()
