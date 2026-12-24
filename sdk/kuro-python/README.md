# KuroAI Python SDK

Python client source for the KuroAI API. The SDK is currently in the repository and has **not yet been published to PyPI**.

## Install from this repository

From the repository root:

```bash
python -m pip install ./sdk/kuro-python
```

After the first PyPI release, the package will be installable with `pip install kuroai`. Do not use that command before publication.

## Quickstart

Create a project and an API key in the KuroAI console, then set `KUROAI_API_KEY` to the generated key. API keys are scoped to their project.

```python
import os
from kuroai import KuroAI

client = KuroAI(
    api_key=os.environ["KUROAI_API_KEY"],
    base_url=os.environ.get("KUROAI_BASE_URL", "http://localhost:8000/api/v1"),
)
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

The client currently exposes `embeddings.create(...)` and `models.list()`. Embeddings requests are project-scoped and billed from the active input-token pricing rule in FCFA per million tokens. The server checks the wallet, records usage and debits the wallet. Providers that do not support embeddings reject the request.

```python
models = client.models.list()
print([model.id for model in models.data])
```

The API key is sent as a Bearer token. Configure `base_url` to point to another KuroAI deployment. Common failures raise `APIError`, `AuthenticationError`, `RateLimitError` or `APIConnectionError`.

Streaming uses Server-Sent Events and relays provider text deltas as they arrive. Provider credentials must be configured on the KuroAI server.

## Examples

See [`examples/`](examples/).

## PyPI release

The PyPI workflow is tag-triggered. A repository environment named `pypi` and PyPI Trusted Publishing must be configured before creating a `python-v*` release tag. Until then, install from the repository as shown above.
