# `@kuroai/sdk`

Official TypeScript SDK for the KuroAI API. Uses the standard Fetch API and has no runtime dependencies.

## Install

```bash
npm install @kuroai/sdk
```

## Quickstart

```ts
import { KuroAI } from "@kuroai/sdk";

const client = new KuroAI({ apiKey: "kuro_sk_live_..." });
const completion = await client.chat.completions.create({
  model: "gpt-5",
  messages: [{ role: "user", content: "Say hello in French." }],
});
console.log(completion.choices[0].message.content);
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

```ts
const vectors = await client.embeddings.create({ model: "text-embedding-3-small", input: ["KuroAI", "Unified AI API"] });
const models = await client.models.list();
```

Pass `baseURL` to target another KuroAI deployment. Requests use `Authorization: Bearer`. See [`examples/`](examples/) for complete scripts.

Streaming uses Server-Sent Events. The current server adapter emits SSE after the provider has completed its response, so it does not yet provide token-by-token low-latency generation.

## Publish to npm

Set the GitHub secret `NPM_TOKEN` to an npm publish token. Tag a release `js-v0.1.0`; GitHub Actions builds the package and publishes `@kuroai/sdk` with provenance.
