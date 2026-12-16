import asyncio
import os
from typing import Dict, List

from apidly import (
    ApiError,
    AsyncClient,
    Client,
    InsufficientBalanceError,
    RateLimitError,
    verify_webhook,
)
from apidly.types import Template

client = Client(api_key=os.environ["APIDLY_API_KEY"])
tpl = client.templates.get("pytorch")["template"]
vram: int = tpl["minVramGb"]
plans = client.plans.list(
    min_vram_gb=vram, availability="available", sort="price", limit=1
)["plans"]
for p in plans:
    name: str = p.get("name", "")
    print(name, p.get("id"))
quote = client.servers.estimate(
    plan_id=plans[0].get("id", ""), template_id=tpl.get("id", ""), label="x", disk_gb=50
)["quote"]
total: str = quote["totalHourlyUsd"]
try:
    created = client.servers.create(
        plan_id=plans[0].get("id", ""),
        template_id=tpl.get("id", ""),
        label="x",
        disk_gb=50,
    )
    server = created["server"]
    if server is not None:
        client.servers.delete(server.get("id", ""))
except InsufficientBalanceError as e:
    print(e.status, e.code, e.message)
except RateLimitError as e:
    print(e.retry_after)
except ApiError as e:
    print(e.request_id)
for s in client.servers.iter():
    ident: str = s.get("id", "")
ok: bool = verify_webhook(b"{}", "sig", "secret")
for ev in client.endpoints.watch_workers("ep_1"):
    kind: str = ev["type"]


async def main() -> None:
    async with AsyncClient(api_key="k") as ac:
        data = await ac.billing.balance()
        print(data)
        async for srv in ac.servers.iter():
            print(srv["id"])


asyncio.run(main())
labels: Dict[str, List[Template]] = {}
