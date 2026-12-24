# `@kuroai/sdk`

TypeScript client source for the KuroAI API. The SDK is currently in the repository and has **not yet been published to npm**.

## Install from this repository

From the repository root:

```bash
npm install ./sdk/kuro-js
```

After the first npm release, the package will be installable with `npm install @kuroai/sdk`. Do not use that command before publication.

## Quickstart

Create a project and an API key in the KuroAI console, then set `KUROAI_API_KEY` to the generated key. API keys are scoped to their project.

```ts
import { KuroAI } from "@kuroai/sdk";

const client = new KuroAI({
  apiKey: process.env.KUROAI_API_KEY!,
  baseURL: process.env.KUROAI_BASE_URL ?? "http://localhost:8000/api/v1",
});
const completion = await client.chat.completions.create({
  model: "gpt-5",
  messages: [{ role: "user", content: "Say hello in French." }],
});
if (!(Symbol.asyncIterator in Object(completion))) {
  console.log(completion.choices[0]?.message.content);
}
```

## Streaming

```ts
const result = await client.chat.completions.create({
  model: "gpt-5",
  messages: [{ role: "user", content: "Write a short greeting." }],
  stream: true,
});

if (Symbol.asyncIterator in Object(result)) {
  for await (const chunk of result as AsyncIterable<import("@kuroai/sdk").ChatCompletionChunk>) {
    process.stdout.write(chunk.choices[0]?.delta.content ?? "");
  }
}
```

## Embeddings and models

The client currently exposes `embeddings.create(...)` and `models.list()`. Embeddings requests are project-scoped and billed from the active input-token pricing rule in FCFA per million tokens. The server checks the wallet, records usage and debits the wallet. Providers that do not support embeddings reject the request.

```ts
const models = await client.models.list();
console.log(models.data.map((model) => model.id));
```

Pass `baseURL` to target another KuroAI deployment. Requests use `Authorization: Bearer`. See [`examples/`](examples/) for complete scripts.

Streaming uses Server-Sent Events and relays provider text deltas as they arrive. Provider credentials must be configured on the KuroAI server.

## npm release

The npm workflow is tag-triggered. Configure the `NPM_TOKEN` secret and npm publishing permissions before creating a `js-v*` release tag. Until then, install from the repository as shown above.
