"""get_spend_status(): the budget check in one call, in the shape of the MCP tool. Run from packages/sdk-python:  python3 -m unittest"""

import asyncio
import json
import unittest
from typing import Any, Dict, List, Optional, Tuple

from apidly import ApiError, AsyncClient, Client


class Routes:
    def __init__(self, routes: Dict[str, Any]) -> None:
        self.routes = routes
        self.calls: List[str] = []

    def __call__(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        body: Optional[bytes],
        timeout: float,
    ) -> Tuple[int, Dict[str, str], bytes]:
        path = url.split("//", 1)[1].split("/", 1)[1].split("?")[0]
        self.calls.append(f"{method} /{path}")
        hit = self.routes.get(f"{method} /{path}")
        if hit is None:
            hit = (404, {"error": {"code": "not_found", "message": "no"}})
        elif not isinstance(hit, tuple):
            hit = (200, hit)
        return hit[0], {"content-type": "application/json"}, json.dumps(hit[1]).encode()


def me(key: Optional[Dict[str, Any]] = None, **extra: Any) -> Dict[str, Any]:
    return {
        "org": {"id": "org_1", "name": "Acme"},
        "key": {
            "id": "key_1",
            "name": "agent",
            "prefix": "apidly_ab",
            "scope": "full",
            "permissions": ["servers.create"],
            "expiresAt": None,
            **(key or {}),
        },
        "balance": {
            "balanceMicros": "42000000",
            "monthToDateMicros": "7500000",
            "runwayHours": 30,
        },
        **extra,
    }


BUDGET = {
    "status": {
        "month": "2026-12",
        "level": "ok",
        "percent": 25,
        "hardStop": True,
        "spentMicros": "25000000",
        "budgetMicros": "100000000",
    }
}


def make(routes: Dict[str, Any]) -> Tuple[Client, Routes]:
    r = Routes(routes)
    return Client(
        api_key="apc_live_x",
        base_url="https://t.test/api/v1/",
        transport=r,
        max_retries=0,
    ), r


class SpendStatus(unittest.TestCase):
    def test_limits_budget_and_balance(self) -> None:
        c, r = make(
            {
                "GET /api/v1/me": me(
                    {"monthlyLimitMicros": "20000000", "monthToDateMicros": "5250000"},
                    member={"monthlyLimitMicros": None, "monthToDateMicros": "9000000"},
                ),
                "GET /api/v1/budget/status": BUDGET,
            }
        )
        s = c.get_spend_status()
        self.assertEqual(
            s["key"]["monthlyLimit"],
            {
                "known": True,
                "limitUsd": 20.0,
                "limitMicros": "20000000",
                "usedUsd": 5.25,
                "usedMicros": "5250000",
                "leftUsd": 14.75,
                "leftMicros": "14750000",
                "reached": False,
            },
        )
        m: Any = s["member"]["monthlyLimit"]
        self.assertEqual(
            (m["limitUsd"], m["usedUsd"], m["leftUsd"], m["reached"]),
            (None, 9.0, None, None),
        )
        b: Any = s["organization"]["monthlyBudget"]
        self.assertEqual(
            (b["limitUsd"], b["leftUsd"], b["stopsServersAtBudget"], b["level"]),
            (100.0, 75.0, True, "ok"),
        )
        self.assertEqual(
            (s["organization"]["balanceUsd"], s["organization"]["balanceMicros"]),
            (42.0, "42000000"),
        )
        self.assertIn("once a limit is reached, new launches are refused", s["note"])
        self.assertTrue(all(x.startswith("GET ") for x in r.calls))

    def test_reached_clamps_left_to_zero(self) -> None:
        c, _ = make(
            {
                "GET /api/v1/me": me(
                    {"monthlyLimitMicros": "1000000", "monthToDateMicros": "1200000"}
                ),
                "GET /api/v1/budget/status": BUDGET,
            }
        )
        k: Any = c.get_spend_status()["key"]["monthlyLimit"]
        self.assertEqual(
            (k["leftUsd"], k["leftMicros"], k["reached"]), (0.0, "0", True)
        )

    def test_unknown_is_not_unlimited(self) -> None:
        c, _ = make(
            {
                "GET /api/v1/me": me(),
                "GET /api/v1/budget/status": (
                    403,
                    {"error": {"code": "forbidden", "message": "x"}},
                ),
            }
        )
        s = c.get_spend_status()
        self.assertFalse(s["key"]["monthlyLimit"]["known"])
        self.assertEqual(
            s["organization"]["monthlyBudget"],
            {"known": False, "reason": "this key may not read it"},
        )

    def test_missing_budget_field_is_unknown_not_unlimited(self) -> None:
        c, _ = make(
            {
                "GET /api/v1/me": me(),
                "GET /api/v1/budget/status": {"status": {"month": "2026-12"}},
            }
        )
        self.assertEqual(
            c.get_spend_status()["organization"]["monthlyBudget"],
            {"known": False, "reason": "the API did not report the budget"},
        )
        c, _ = make(
            {
                "GET /api/v1/me": me(),
                "GET /api/v1/budget/status": {
                    "status": {"budgetMicros": None, "spentMicros": "5"}
                },
            }
        )
        b: Any = c.get_spend_status()["organization"]["monthlyBudget"]
        self.assertEqual((b["known"], b["limitUsd"], b["leftUsd"]), (True, None, None))

    def test_other_errors_pass_through(self) -> None:
        c, _ = make(
            {
                "GET /api/v1/me": me(),
                "GET /api/v1/budget/status": (
                    500,
                    {"error": {"code": "internal", "message": "x"}},
                ),
            }
        )
        with self.assertRaises(ApiError):
            c.get_spend_status()

    def test_async_twin(self) -> None:
        c, _ = make({"GET /api/v1/me": me(), "GET /api/v1/budget/status": BUDGET})
        s = asyncio.run(AsyncClient(client=c).get_spend_status())
        self.assertEqual(s["organization"]["balanceUsd"], 42.0)


if __name__ == "__main__":
    unittest.main()
