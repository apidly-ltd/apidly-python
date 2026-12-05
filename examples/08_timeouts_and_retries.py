"""Read-only timeout and retry examples.

Run with APIDLY_API_KEY set. No server, endpoint, or other billed resource is created.
"""

from apidly import ApidlyConnectionError, Client


def main() -> None:
    # timeout applies to each attempt; max_retries=0 makes a connection failure immediate.
    client = Client(timeout=5.0, max_retries=0)

    try:
        me = client.me()
        print("balance:", me["balance"])
    except ApidlyConnectionError as exc:
        # This covers DNS, network, and timeout failures before an HTTP response arrives.
        print("could not reach Apidly:", exc)

    # with_options() returns a copy for this call; the original client is unchanged.
    # GET requests are safe to retry, and max_retries=2 allows two additional attempts.
    plans = client.with_options(timeout=30.0, max_retries=2).plans.list(limit=5)
    print("plans:", [plan["id"] for plan in plans["plans"]])

    # For a POST that creates or changes a resource, retries are safe only when the
    # operation honours Idempotency-Key and the SAME key is reused for the SAME request
    # body. Set it with with_options(idempotency_key="...") for that one write; never
    # reuse a key with a different body. This example intentionally performs no writes.


if __name__ == "__main__":
    main()
