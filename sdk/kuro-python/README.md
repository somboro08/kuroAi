# KuroAI Python SDK

Official Python client for the KuroAI API. It uses the standard library only.

## Install

```bash
pip install kuroai
```

## Quickstart

```python
from kuroai import KuroAI

client = KuroAI(api_key="kuro_sk_live_...")
response = client.chat.completions.create(
    model="gpt-5",
    messages=[{"role": "user", "content": "Say hello in French."}],
)
print(response.choices[0].message.content)
```

## Streaming

```python
stream = client.chat.completions.create(
    model="gpt-5",
    messages=[{"role": "user", "content": "Write a short greeting."}],
    stream=True,
)
for chunk in stream:
    delta = chunk.choices[0].delta
    if delta.get("content"):
        print(delta.content, end="", flush=True)
```

## Embeddings and models

```python
vectors = client.embeddings.create(model="text-embedding-3-small", input=["KuroAI", "API unifiée"])
models = client.models.list()
```

The API key is sent as a Bearer token. Configure `base_url` to point to another KuroAI deployment. Common failures raise `APIError`, `AuthenticationError`, `RateLimitError` or `APIConnectionError`.

Streaming uses Server-Sent Events. The current server adapter emits SSE after the provider has completed its response, so it does not yet provide token-by-token low-latency generation.

## Examples

See [`examples/`](examples/).

## Publish to PyPI

Create a GitHub environment named `pypi` and configure PyPI Trusted Publishing for this repository and workflow. Then tag a release `python-v0.1.0`; the workflow builds and publishes the package using OIDC.
