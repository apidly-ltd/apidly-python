"""Run with: python examples/06_function.py  (deploys this file, then calls the function on a GPU worker)."""
import apidly


@apidly.function(gpu="RTX 4090", ttl=600)
def square(x: int) -> int:
    return x * x


if __name__ == "__main__":
    apidly.deploy(__file__)  # uploads the file, creates (or updates) the function `square`
    print(square.remote(12))  # runs on a worker; the worker is released after ttl seconds without a call
