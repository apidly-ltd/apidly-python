import sys
import time

from apidly import Client, shown_price

client = Client()

plans = client.plans.list(limit=20)["plans"]
templates = client.templates.list()["templates"]
request = dict(plan_id=plans[0]["id"], template_id=templates[0]["id"], label="sdk-example", disk_gb=40)

# 1. Price it without creating anything.
quote = client.servers.estimate(**request)["quote"]
print("per running hour:", quote["totalHourlyUsd"], "blockers:", quote["blockers"])
if quote["blockers"]:
    sys.exit(1)

# 2. Launch at exactly that price: the API refuses (price_changed) if it rose in the meantime.
result = client.servers.create(**request, **shown_price(quote))
server = result["server"]
if server is None:
    print("waiting for approval, deployment status:", result["deployment"]["status"])
    sys.exit(0)

# 3. Wait until it runs, but not forever: a server that ends up in another final state
# (error, interrupted, destroyed) never gets there, and one still waiting after 15 minutes is billed.
deadline = time.monotonic() + 15 * 60
while server["status"] != "running":
    if server["status"] in ("error", "interrupted", "destroyed") or time.monotonic() > deadline:
        print("server did not start, status:", server["status"], "- deleting it so it stops costing money")
        client.servers.delete(server["id"])
        sys.exit(1)
    time.sleep(10)
    server = client.servers.get(server["id"])["server"]
    print("status:", server["status"])

print(client.servers.logs(server["id"], tail=50)["logs"])

# 4. Stop it (the disk is kept and billed while stopped). Use servers.delete to remove it too.
client.servers.stop(server["id"])
