# Examples

Runnable scripts for the Apidly Python SDK. Set an API key (console, **API keys**) and install the SDK as described in the
[main README](../README.md):

```bash
export APIDLY_API_KEY=...
python examples/01_quickstart.py
```

| File | Shows |
| --- | --- |
| [`01_quickstart.py`](./01_quickstart.py) | Who you are, balance, GPU plans |
| [`02_launch_server.py`](./02_launch_server.py) | Price a server, launch it at that price, wait, read logs, stop |
| [`03_serverless_endpoint.py`](./03_serverless_endpoint.py) | Create an endpoint from a model, call it OpenAI-style, queue an async job |
| [`04_webhook_receiver.py`](./04_webhook_receiver.py) | Verify webhook signatures in a standard-library HTTP server |
| [`05_async_and_errors.py`](./05_async_and_errors.py) | `AsyncClient`, walking every page, branching on error classes |
| [`06_function.py`](./06_function.py) | Function-level serverless: decorate, deploy, call remotely |
| [`08_timeouts_and_retries.py`](./08_timeouts_and_retries.py) | Set per-attempt timeouts, retry counts, and one-call `with_options`; read-only |

Scripts that start billable resources (`02`, `03`, `06`) price them first and stop or pause them at the end. Read each before running it.
Full reference: https://apidly.com/docs.
