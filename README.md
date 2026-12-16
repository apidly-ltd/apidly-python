# apidly

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/apidly-ltd/apidly-python/blob/main/LICENSE)
[![CI](https://github.com/apidly-ltd/apidly-python/actions/workflows/ci.yml/badge.svg)](https://github.com/apidly-ltd/apidly-python/actions/workflows/ci.yml)
[![CodeQL](https://github.com/apidly-ltd/apidly-python/actions/workflows/codeql.yml/badge.svg)](https://github.com/apidly-ltd/apidly-python/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/apidly-ltd/apidly-python/badge)](https://securityscorecards.dev/viewer/?uri=github.com/apidly-ltd/apidly-python)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
[![Docs](https://img.shields.io/badge/docs-apidly.com-informational)](https://apidly.com/docs)

> **Status:** pre-1.0. Install from https://apidly.com/downloads; the API may still change between minor versions, and every change is listed in the [changelog](https://github.com/apidly-ltd/apidly-python/blob/main/CHANGELOG.md).

Part of [Apidly](https://apidly.com), the AI developer platform from APIDLY LTD: GPU servers and serverless inference, billed per second with no subscription.

![Apidly: build, deploy and serve AI. CLI, SDKs, MCP server and Terraform provider](https://raw.githubusercontent.com/apidly-ltd/apidly-python/main/docs/apidly-banner.png)

Python client for the Apidly API: servers, templates, SSH keys, secrets, billing, webhooks and server groups. Pure Python 3.9+, standard library only (`urllib`), typed (`py.typed`). Tested on Python 3.9, 3.10, 3.11, 3.12 and 3.13 (wheel and sdist), and clean under `mypy --strict` and pyright.

Install it from apidly.com (checksums and the version list are in the [SDK docs](https://apidly.com/docs/sdks)). pip needs the real file name, so the version is in the address:

```bash
curl -fsSLO https://apidly.com/downloads/SHA256SUMS
curl -fsSLO https://apidly.com/downloads/apidly-0.1.73-py3-none-any.whl
grep -F apidly-0.1.73-py3-none-any.whl SHA256SUMS | sha256sum -c -    # macOS: shasum -a 256 -c -
pip install ./apidly-0.1.73-py3-none-any.whl
```

## Quick start

```python
import os
from apidly import Client

client = Client(api_key=os.environ["APIDLY_API_KEY"])

plans = client.plans.list(limit=20)["plans"]
templates = client.templates.list()["templates"]

result = client.servers.create(
    plan_id=plans[0]["id"],
    template_id=templates[0]["id"],
    label="training",
    disk_gb=80,
    ssh_key_ids=["ssh_abc123"],
)
# result["server"] is None while the request waits for approval; look at result["deployment"]["status"].
```

Create an API key in the console under **API keys**. The key's scope (`read`, `servers`, `full`) decides which calls work; see the [API reference](https://apidly.com/docs/api-reference).

## Resources

| Resource | Methods |
| --- | --- |
| `client.me()`, `client.get_spend_status()`, `client.openapi()` | The organization, key and wallet; the room left to spend (key, member, budget, balance); the OpenAPI document. |
| `team` | `list_members`, `iter_members`, `list_roles`, `list_invitations`, `iter_invitations`, `invite`, `revoke_invitation`, `update_member`, `remove_member` |
| `plans`, `gpus`, `regions` | `list`, `iter`; `plans.history` |
| `templates` | `list`, `iter`, `get`, `create`, `update`, `delete`, `share`, `unshare` (`share_id=` revokes one link) |
| `ssh_keys` | `list`, `iter`, `create`, `delete` |
| `servers` | `list`, `iter`, `create`, `get`, `rename`, `delete` (`force=True` deletes even while a backup or copy is unfinished), `start`, `stop`, `restart`, `recreate` (`recycle` is its deprecated alias), `logs`, `exec`, `list_events`, `iter_events`, `list_ssh_keys`, `attach_ssh_key`, `detach_ssh_key`, `metrics`, `get_automation`, `set_automation`, `clear_automation`, `quote_reservation`, `reserve` |
| `secrets` | `list`, `set`, `delete` (values are write-only) |
| `registries` | `list`, `iter`, `create`, `update`, `delete` (the token is write-only) |
| `deployments` | `list`, `iter`, `get`, `cancel` |
| `billing` | `balance`, `list_ledger`, `iter_ledger`, `list_invoices`, `iter_invoices`, `usage`, `iter_usage`, `list_statements`, `iter_statements`, `statement`, `statement_csv`, `statement_pdf`, `receipt_pdf`, `topup`, `get_details`, `set_details` |
| `budget`, `notifications` | `get`, `set` |
| `activity` | `list`, `iter` |
| `api_keys` | `list`, `create`, `revoke` |
| `webhooks` | `list`, `create`, `delete`, `list_deliveries` |
| `groups` | `list`, `create`, `get`, `update`, `delete`, `pause`, `resume`, `distributed_env` |
| `volumes`, `transfers` | `list`, `iter` (volumes also `offers`, `create`, `get`, `delete`; transfers also `start`, `get`, `cancel`) |
| `referrals` | `get` |
| `endpoints` | `list`, `create`, `get`, `update`, `delete`, `pause`, `resume`, `metrics`, `proxy_get`, `proxy`, `openai`, `openai_get`, `list_jobs`, `create_job`, `get_job`, `wait_job`, `cancel_job`, `retry_job`, `purge_jobs`, `health`, `list_requests` |

Methods return the API's own JSON (as `dict`, with `TypedDict` shapes in `apidly.types`). Every list takes `limit` and `cursor` and returns `nextCursor`; the `iter` twin walks every page:

```python
for server in client.servers.iter(include_destroyed=True):
    print(server["id"], server["status"])
```

Every `iter` also takes `cursor=`: pass the `nextCursor` of an earlier page to resume a walk there.

For an endpoint the typed methods do not cover yet: `client.request("GET", "/something", query={...})`.

## Functions

Decorate a function, deploy the file, call it from anywhere. A function runs on a GPU worker that starts with the first call and is released when it has had no call for `ttl` seconds.

```python
import apidly

@apidly.function(gpu="RTX 4090", ttl=600, requirements=["numpy>=1.26"])
def embed(text):
    return len(text)

if __name__ == "__main__":
    apidly.deploy("app.py")            # uploads the file (and `include=[...]` files next to it); the name is `embed`
    print(embed.remote("hello"))       # waits for the value
    call = embed.spawn("hello")        # returns at once
    print(call.get())                  # waits, raises apidly.FunctionError if the function raised
```

Load a model once per worker with `@apidly.context` on a class (the same marker as `apidly_worker.context`): the worker builds it before it reports ready and passes it to the parameter named `ctx` (or annotated with the class). Arguments and results are JSON only. `client.functions` has the plain operations (list, get, deploy, delete, create_call, get_call, wait_call, cancel_call, logs); the CLI is `apidly functions`.

## Check the budget

`get_spend_status()` reads this key's monthly limit and use, its member's, the organization's monthly budget and the balance in one call, in the shape of the `get_spend_status` tool of the MCP server (awaitable on `AsyncClient`). Every amount is a number in US dollars (`leftUsd`) and a string of micros (`leftMicros`); `leftUsd` is `None` when there is no limit, and a part the key may not read is `{"known": False, "reason": ...}`, never shown as unlimited. Limits are checked about every minute; once a limit is reached, new launches are refused.

```python
status = client.get_spend_status()
limit = status["key"]["monthlyLimit"]
if limit["known"] and limit["leftUsd"] is not None and limit["leftUsd"] < 5:
    raise RuntimeError("Less than $5 left on this key")
```

## Safe retries

Every operation that honours an `Idempotency-Key` (`servers.create`, `billing.topup`, `volumes.create`, `endpoints.create`, `templates.create`, `transfers.start`, `scheduled_actions.create` and the other creates) sends one (a random one unless you pass `idempotency_key=`), so the client can retry a failed attempt without running it twice. GET requests and idempotent calls are retried up to `max_retries` (default 2) on 429, 500, 502, 503, 504 and network errors, with exponential backoff and jitter, honoring `retry-after`. A 409 `idempotency_in_progress` (an earlier attempt with the same key is still running on the server, for example after a timeout here) is waited out for its `retry-after` and repeated with the same key, so you get that attempt's answer. A bare POST such as `servers.start` is never retried. A create whose answer holds a secret shown only once (`api_keys.create`, `api_keys.rotate`, `webhooks.create`) is never replayed: a repeat with the same key raises `ConflictError` with `code` `already_done`. The key or webhook exists; find it with `api_keys.list()` or `webhooks.list()`, and if the secret was lost revoke the key and create another, or rotate the webhook's secret. The wait between attempts is at most 30 seconds: a `retry-after` longer than that is not waited out but raised to you (`RateLimitError` with `retry_after`), so you decide when to try again. `timeout` (seconds, default 60) applies to each attempt as a whole, the body included, so an answer that trickles in still ends on time; `client.request(..., timeout=)` or `client.with_options(timeout=)` changes it for one call. An answer cut off mid-way counts as a network error. `iter` stops with an `ApidlyError` if the API ever hands back a cursor it already gave.

## Errors

Every error extends `ApidlyError`. HTTP failures are `ApiError` with `status`, `code` (stable; branch on it), `message`, `request_id` (the `x-request-id` of the answer: quote it to support, and `str(err)` shows it), `retry_after`, `fields` (one `{"path", "message"}` per invalid field on validation errors, else `None`) and `docs_url`:

| Class | When |
| --- | --- |
| `ValidationError` | 400, and 422 `idempotency_key_reused` |
| `AuthenticationError` | 401 |
| `InsufficientBalanceError` | 402 |
| `PermissionDeniedError` | 403 |
| `NotFoundError` | 404 |
| `ConflictError` | 409 |
| `RateLimitError` | 429 |
| `ServerError` | 5xx, including `no_capacity` |
| `ApidlyConnectionError` | no HTTP answer (network, timeout) |

```python
from apidly import InsufficientBalanceError

try:
    client.servers.create(plan_id, template_id, "x", 50)
except InsufficientBalanceError:
    ...  # add credit with client.billing.topup(...)
```

## Spending limits

`client.me()` returns the key's own limit and use (`key.monthlyLimitMicros`, `key.monthToDateMicros`, and the same for the member while spending limits are on for your organization). A person sets these limits; code using the key cannot raise them. Limits are checked about every minute; once a limit is reached, new launches are refused. A refusal is a decision for a person, so branch on it, report it and do not retry:

```python
from apidly import is_limit_error

try:
    client.servers.create(plan_id, template_id, "x", 50)
except Exception as err:
    if not is_limit_error(err):
        raise
    print(f"Stopped: {err.limit_kind} limit reached. Ask a person.")  # "key", "member", "budget", "spending" or "balance"
```

The `api_key.limit_reached` webhook event tells your own systems the moment a key reaches its monthly limit (once per key and month); see the [webhook receiver example](https://github.com/apidly-ltd/apidly-examples/tree/main/22-webhook-limit-reached).

## Webhooks

```python
from apidly import verify_webhook

# Flask: request.get_data() is the raw body.
if not verify_webhook(request.get_data(), request.headers.get("Apidly-Signature", ""), SECRET, 300):
    return "", 400
```

`verify_webhook_request(raw_body, headers, secret)` checks the Standard Webhooks headers (`webhook-id`, `webhook-timestamp`, `webhook-signature`) when they are present and the `Apidly-Signature` header otherwise; `verify_standard_webhook(raw_body, webhook_id, timestamp, signature, secret)` takes the three values directly. `verify_webhook(raw_body, header, secret, tolerance_sec=300)` returns a bool. Pass the raw body (bytes or str) before parsing it. It accepts either signature while a secret is being rotated and rejects timestamps further than `tolerance_sec` from now.

## Options

`Client(api_key=None, base_url=None, *, transport=None, max_retries=2, timeout=60.0)`. `api_key` defaults to `APIDLY_API_KEY`. `base_url` defaults to `APIDLY_API_URL`, then `DEFAULT_BASE_URL` in `apidly/_version.py`. `transport` is any function `(method, url, headers, body, timeout) -> (status, headers, body_bytes)`; the tests use a stub.

`repr(client)` shows the address and whether a key is set, never the key, and no error message contains it. One client can be shared between threads: it keeps no state between requests, and the default transport opens a connection per request. `with Client() as client:` closes a custom transport that has a `close()` method; the default one needs no closing.

`client.with_options(timeout=, max_retries=, idempotency_key=)` returns a copy with other per-request options (the original is unchanged), the counterpart of the JavaScript SDK's last `{ timeoutMs, maxRetries, idempotencyKey }` argument: `client.with_options(timeout=5).servers.list()`. A key given there is sent with every request of the copy, so use the copy for one write.

### asyncio

`AsyncClient` takes the same arguments (or `client=` an existing `Client`) and has the same resources and methods; await each call, and use `async for` with the `iter` helpers:

```python
from apidly import AsyncClient

async with AsyncClient() as client:
    me = await client.me()
    async for server in client.servers.iter(limit=50):
        print(server["id"])
```

Each call runs the blocking client in a worker thread (`asyncio.to_thread`), so retries, timeouts, idempotency keys and errors are the same as `Client`'s. Cancelling a task stops waiting at once; the request already sent finishes in its thread within `timeout`.

## Examples

The [`examples/`](https://github.com/apidly-ltd/apidly-python/tree/main/examples) folder has quickstart, launching a priced server, a serverless endpoint, a webhook receiver, asyncio and function-level serverless. Full documentation: https://apidly.com/docs.

## Changelog

See [CHANGELOG.md](https://github.com/apidly-ltd/apidly-python/blob/main/CHANGELOG.md) and https://apidly.com/changelog.

## Community

Questions, ideas and things you built belong in [Discussions](https://github.com/apidly-ltd/apidly-python/discussions). Reproducible bugs go in [Issues](https://github.com/apidly-ltd/apidly-python/issues), and [good first issues](https://github.com/apidly-ltd/apidly-python/labels/good%20first%20issue) are a place to start contributing. Vulnerabilities: see [SECURITY.md](https://github.com/apidly-ltd/apidly-python/blob/main/SECURITY.md), not a public thread.

## Links

- Website: https://apidly.com
- Documentation: https://apidly.com/docs
- Source: https://github.com/apidly-ltd/apidly-python
- Issues: https://github.com/apidly-ltd/apidly-python/issues

## Contributing and license

See [CONTRIBUTING.md](https://github.com/apidly-ltd/apidly-python/blob/main/CONTRIBUTING.md), [SECURITY.md](https://github.com/apidly-ltd/apidly-python/blob/main/SECURITY.md) and [CODE_OF_CONDUCT.md](https://github.com/apidly-ltd/apidly-python/blob/main/CODE_OF_CONDUCT.md).
Licensed under the [Apache License 2.0](https://github.com/apidly-ltd/apidly-python/blob/main/LICENSE). Copyright 2026 APIDLY LTD.

<!-- apidly-family -->
---

Part of [Apidly](https://apidly.com) by APIDLY LTD. Docs: [apidly.com/docs](https://apidly.com/docs). More open source: [CLI](https://github.com/apidly-ltd/apidly-cli) · [examples](https://github.com/apidly-ltd/apidly-examples) · [GPU benchmarks](https://github.com/apidly-ltd/apidly-gpu-benchmarks) · [LangChain, LlamaIndex, Vercel AI SDK](https://github.com/apidly-ltd/apidly-integrations) · [JavaScript SDK](https://github.com/apidly-ltd/apidly-js) · [MCP server](https://github.com/apidly-ltd/apidly-mcp) · [voice agent](https://github.com/apidly-ltd/apidly-voice-agent) · [GPU budget desk](https://github.com/apidly-ltd/gpu-budget-desk) · [n8n node](https://github.com/apidly-ltd/n8n-nodes-apidly) · [GitHub Action](https://github.com/apidly-ltd/setup-apidly) · [Terraform provider](https://github.com/apidly-ltd/terraform-provider-apidly).
