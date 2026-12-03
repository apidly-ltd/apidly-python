from apidly import Client

client = Client()  # reads APIDLY_API_KEY

me = client.me()
print("balance:", me["balance"])

for plan in client.plans.list(limit=10)["plans"]:
    print(plan["id"])
