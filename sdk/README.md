# KuroAI SDKs

Official clients for calling KuroAI with an OpenAI-like interface.

- Python distribution: [`kuroai`](kuro-python/), install with `pip install kuroai`.
- TypeScript/JavaScript package: [`@kuroai/sdk`](kuro-js/), install with `npm install @kuroai/sdk` or `bun add @kuroai/sdk`.

Each package has its own README and examples. Set `KUROAI_API_KEY` in your application environment and pass it to the client. The default API URL is `http://localhost:8000/api/v1`.

## Releases

Python releases use tags `python-vX.Y.Z` and publish through PyPI Trusted Publishing. JS releases use tags `js-vX.Y.Z` and publish through npm with provenance; add the `NPM_TOKEN` GitHub secret before tagging.
