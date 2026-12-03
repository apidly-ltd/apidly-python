from apidly import Client

client = Client()
MODEL = "Qwen/Qwen2.5-7B-Instruct"

# The platform picks template, GPU plan and disk for a model id.
endpoint = client.endpoints.create_from_model(MODEL, min_workers=0, max_workers=2)["endpoint"]
print("endpoint:", endpoint["id"])

try:
    # OpenAI-style call: the first one waits for a worker to start.
    chat = client.endpoints.openai(
        endpoint["id"],
        "chat/completions",
        {"model": MODEL, "messages": [{"role": "user", "content": "Say hello in five words."}]},
    )
    print(chat["choices"][0]["message"]["content"])

    # Or queue an asynchronous job and wait for its answer.
    queued = client.endpoints.create_job(
        endpoint["id"],
        {"path": "/v1/chat/completions", "input": {"model": MODEL, "messages": [{"role": "user", "content": "Hi"}]}},
    )
    done = client.endpoints.wait_job(endpoint["id"], queued["job"]["id"], timeout_seconds=600)
    print("job:", done["job"]["status"])
finally:
    client.endpoints.pause(endpoint["id"])  # releases the workers
