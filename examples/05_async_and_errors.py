import asyncio

from apidly import (
    ApiError,
    AsyncClient,
    AuthenticationError,
    InsufficientBalanceError,
    RateLimitError,
)


async def main() -> None:
    async with AsyncClient() as client:
        try:
            count = 0
            # iter follows the cursor for you.
            async for server in client.servers.iter(limit=50):
                count += 1
                print(server["id"], server["status"])
            print(count, "servers")
        except AuthenticationError:
            print("check APIDLY_API_KEY")
        except InsufficientBalanceError:
            print("add credit first")
        except RateLimitError as e:
            print("retry after", e.retry_after, "seconds")
        except ApiError as e:
            print(e.status, e.code, e, "request id:", e.request_id)


asyncio.run(main())
