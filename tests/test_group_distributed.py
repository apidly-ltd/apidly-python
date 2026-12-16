"""groups.distributed_env and apidly.context. Run from packages/sdk-python:  python3 -m unittest"""

import unittest

import apidly

try:
    from .test_endpoint_jobs import make
except ImportError:
    from test_endpoint_jobs import make  # type: ignore[no-redef]

D = {
    "common": {"MASTER_ADDR": "h0", "MASTER_PORT": "29500", "WORLD_SIZE": "2", "NNODES": "2"},
    "ready": True,
    "note": None,
    "nodes": [
        {"id": f"srv_{r}", "label": f"n{r}", "status": "running", "host": f"h{r}", "rank": r,
         "env": {"MASTER_ADDR": "h0", "NODE_RANK": str(r)}}
        for r in (0, 1)
    ],
}
ANSWER = (200, {"group": {"id": "grp_1"}, "distributed": D})


class DistributedEnv(unittest.TestCase):
    def test_block_and_one_rank(self) -> None:
        c, _, _ = make(ANSWER)
        self.assertEqual(len(c.groups.distributed_env("grp_1")["nodes"]), 2)
        self.assertEqual(c.groups.distributed_env("grp_1", node=1)["nodes"][0]["rank"], 1)

    def test_exports(self) -> None:
        c, _, _ = make(ANSWER)
        self.assertEqual(
            c.groups.distributed_env("grp_1", node=1, exports=True),
            "export MASTER_ADDR=h0\nexport NODE_RANK=1",
        )
        self.assertIn("# rank 0\n", c.groups.distributed_env("grp_1", exports=True))

    def test_unknown_rank(self) -> None:
        c, _, _ = make(ANSWER)
        with self.assertRaises(ValueError):
            c.groups.distributed_env("grp_1", node=9)


class Context(unittest.TestCase):
    def test_marks_a_class(self) -> None:
        @apidly.context
        class Model:
            pass

        self.assertTrue(Model.__apidly_context__)  # type: ignore[attr-defined]
