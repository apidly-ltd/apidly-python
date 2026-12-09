"""Every response TypedDict in ``apidly.types`` against its schema in the OpenAPI snapshot.

A TypedDict must not carry a key the API does not send, and must list every key the schema has (``EXACT``), except
the few shapes documented as a partial view (``SUBSET``). A new TypedDict must be added to one of the maps below.
"""

import json
import os
import unittest
from typing import Any, Dict, Set

from apidly import types as t

SNAPSHOT = os.path.join(os.path.dirname(__file__), "openapi.snapshot.json")


def _ok(path: str) -> str:
    return f"/paths/{path.replace('~', '~0').replace('/', '~1')}/get/responses/200/content/application~1json/schema"


#: TypedDict name -> JSON pointer of its schema (a bare name is ``/components/schemas/<name>``).
EXACT: Dict[str, str] = {
    "TeamRole": "Role",
    "ServerEvent": "Event",
    "ServerOutage": "/components/schemas/Server/properties/outage",
    "ServerLastOutage": "/components/schemas/Server/properties/lastOutage",
    "VolumeOutage": "/components/schemas/Volume/properties/outage",
    "VolumeLastOutage": "/components/schemas/Volume/properties/lastOutage",
    "GpuBenchmarkMetric": "/components/schemas/GpuBenchmark/properties/metrics/items",
    "PlanHistoryDay": "/components/schemas/PlanHistory/properties/days/items",
    "TemplatePort": "/components/schemas/Template/properties/ports/items",
    "WebhookDelivery": _ok("/webhooks/{id}/deliveries") + "/properties/deliveries/items",
    "EndpointModelCache": "/components/schemas/Endpoint/properties/modelCache",
    "EndpointKeyLimit": "/components/schemas/Endpoint/properties/keyLimit",
    "FunctionCallError": "/components/schemas/FunctionCall/properties/error",
    "TopupBonus": _ok("/billing/topup-bonus") + "/properties/topupBonus",
    "RolesResponse": _ok("/team/roles"),
    "ServersPage": _ok("/servers"),
    "PlansPage": _ok("/plans"),
    "TemplatesPage": _ok("/templates"),
    "SshKeysPage": _ok("/ssh-keys"),
    "DeploymentsPage": _ok("/deployments"),
    "LedgerPage": _ok("/ledger"),
    "InvoicesPage": _ok("/invoices"),
    "MembersPage": _ok("/team/members"),
    "BenchmarksPage": _ok("/benchmarks"),
    "GpusPage": _ok("/gpus"),
    "EventsPage": _ok("/servers/{id}/events"),
    "LaunchConstraints": "/paths/~1servers/post/requestBody/content/application~1json/schema/properties/constraints",
}
#: Shapes that are documented as a part of a larger object.
SUBSET: Dict[str, str] = {}
#: Not described with properties in the document (free-form objects).
# Spend* are built client-side by get_spend_status (the MCP tool's shape), not API responses.
UNCHECKED = {
    "TemplateConstraints",
    "EndpointJobInput",
    "SpendBudget",
    "SpendLimit",
    "SpendStatus",
    "SpendStatusKey",
    "SpendStatusMember",
    "SpendStatusOrganization",
    "SpendUnknown",
}
#: Shapes a caller builds (request bodies): every key stays optional (``Statement`` is written in the functional form and cannot split them). Response shapes carry the schema's required keys.
INPUT_SHAPES = {"LaunchConstraints", "Statement"}


def _is_typeddict(obj: Any) -> bool:
    """``typing.is_typeddict`` (Python 3.10+) for 3.9 too."""
    return isinstance(obj, type) and issubclass(obj, dict) and hasattr(obj, "__total__")


class Shapes(unittest.TestCase):
    spec: Dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        with open(SNAPSHOT, encoding="utf-8") as f:
            cls.spec = json.load(f)

    def _at(self, pointer: str) -> Any:
        if not pointer.startswith("/"):
            pointer = "/components/schemas/" + pointer
        node: Any = self.spec
        for part in pointer.split("/")[1:]:
            node = node[part.replace("~1", "/").replace("~0", "~")]
        return node

    def _props(self, schema: Any) -> Set[str]:
        if "$ref" in schema:
            return self._props(self._at(schema["$ref"][1:]))
        keys = set(schema.get("properties", {}))
        for k in ("allOf", "anyOf", "oneOf"):
            for part in schema.get(k, []):
                keys |= self._props(part)
        return keys

    def _required(self, schema: Any) -> Set[str]:
        if "$ref" in schema:
            return self._required(self._at(schema["$ref"][1:]))
        keys = set(schema.get("required", []))
        for part in schema.get("allOf", []):
            keys |= self._required(part)
        return keys

    def test_every_typeddict_matches_its_schema(self) -> None:
        schemas = self.spec["components"]["schemas"]
        problems = []
        checked = []
        for name, obj in sorted(vars(t).items()):
            if not _is_typeddict(obj) or name in UNCHECKED or name.startswith("_"):
                continue
            checked.append(name)
            pointer = EXACT.get(name) or SUBSET.get(name) or (name if name in schemas else None)
            if pointer is None:
                problems.append(f"{name}: no schema mapped (add it to EXACT, SUBSET or UNCHECKED)")
                continue
            have = set(obj.__annotations__)
            want = self._props(self._at(pointer))
            self.assertTrue(want, f"{name}: the schema at {pointer} has no properties")
            extra = sorted(have - want)
            if extra:
                problems.append(f"{name}: keys the API does not send: {extra}")
            missing = sorted(want - have)
            if missing and name not in SUBSET:
                problems.append(f"{name}: keys missing from the TypedDict: {missing}")
            if name not in INPUT_SHAPES:
                required = self._required(self._at(pointer)) & have
                got = set(obj.__required_keys__)
                if got != required:
                    problems.append(
                        f"{name}: required keys differ from the schema's: only in schema {sorted(required - got)}, only in TypedDict {sorted(got - required)}"
                    )
        self.assertIn("Server", checked)
        self.assertEqual(problems, [])

    def test_every_schema_has_a_typeddict(self) -> None:
        """A schema added to the API must get a TypedDict (or be named in EXACT/SUBSET); none may be left out."""
        have = {name for name, obj in vars(t).items() if _is_typeddict(obj)}
        mapped = {p for p in list(EXACT.values()) + list(SUBSET.values()) if not p.startswith("/")}
        missing = sorted(n for n in self.spec["components"]["schemas"] if n not in have and n not in mapped)
        self.assertEqual(missing, [], "schemas without a TypedDict in apidly.types")


if __name__ == "__main__":
    unittest.main()
