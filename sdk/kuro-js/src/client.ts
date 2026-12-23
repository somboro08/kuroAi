import { APIConnectionError, AuthenticationError, KuroAIError, RateLimitError } from "./errors.js";
import type { ChatCompletion, ChatCompletionChunk, ChatCompletionCreateParams, EmbeddingCreateParams, EmbeddingResponse, ModelList } from "./types.js";

export type KuroAIOptions = {
  apiKey: string;
  baseURL?: string;
  timeout?: number;
  fetch?: typeof fetch;
};

export class KuroAI {
  readonly chat: { completions: { create: (params: ChatCompletionCreateParams) => Promise<ChatCompletion | AsyncIterable<ChatCompletionChunk>> } };
  readonly embeddings: { create: (params: EmbeddingCreateParams) => Promise<EmbeddingResponse> };
  readonly models: { list: () => Promise<ModelList> };

  private readonly apiKey: string;
  private readonly baseURL: string;
  private readonly timeout: number;
  private readonly fetcher: typeof fetch;

  constructor(options: KuroAIOptions) {
    if (!options.apiKey) throw new Error("apiKey is required");
    this.apiKey = options.apiKey;
    this.baseURL = (options.baseURL ?? "http://localhost:8000/api/v1").replace(/\/$/, "");
    this.timeout = options.timeout ?? 60_000;
    this.fetcher = options.fetch ?? fetch;
    this.chat = { completions: { create: (params) => params.stream ? this.streamChat(params) : this.request("/chat/completions", params) } };
    this.embeddings = { create: (params) => this.request("/embeddings", params) };
    this.models = { list: () => this.request("/models") };
  }

  private async request<T>(path: string, body?: unknown): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeout);
    try {
      const response = await this.fetcher(`${this.baseURL}${path}`, {
        method: body ? "POST" : "GET",
        headers: { Authorization: `Bearer ${this.apiKey}`, Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) },
        body: body ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });
      if (!response.ok) await this.throwForResponse(response);
      return await response.json() as T;
    } catch (error) {
      if (error instanceof KuroAIError) throw error;
      throw new APIConnectionError(error instanceof Error ? error.message : "Network request failed");
    } finally {
      clearTimeout(timer);
    }
  }

  private async streamChat(params: ChatCompletionCreateParams): Promise<AsyncIterable<ChatCompletionChunk>> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeout);
    let response: Response;
    try {
      response = await this.fetcher(`${this.baseURL}/chat/completions`, {
        method: "POST",
        headers: { Authorization: `Bearer ${this.apiKey}`, Accept: "text/event-stream", "Content-Type": "application/json" },
        body: JSON.stringify({ ...params, stream: true }),
        signal: controller.signal,
      });
      if (!response.ok) await this.throwForResponse(response);
      if (!response.body) throw new APIConnectionError("Streaming response has no body");
    } catch (error) {
      clearTimeout(timer);
      if (error instanceof KuroAIError) throw error;
      throw new APIConnectionError(error instanceof Error ? error.message : "Network request failed");
    }
    const body = response.body;
    const decoder = new TextDecoder();
    const chunks = (async function* () {
      const reader = body.getReader();
      let buffer = "";
      let done = false;
      try {
        while (!done) {
          const next = await reader.read();
          done = next.done;
          buffer = (buffer + decoder.decode(next.value ?? new Uint8Array(), { stream: !done })).replace(/\r\n/g, "\n");
          const events = buffer.split("\n\n");
          buffer = events.pop() ?? "";
          for (const event of events) {
            const data = event.split(/\r?\n/).filter(line => line.startsWith("data:")).map(line => line.slice(5).trimStart()).join("\n");
            if (!data) continue;
            if (data === "[DONE]") return;
            const parsed = JSON.parse(data) as ChatCompletionChunk & { error?: { message?: string } };
            if (parsed.error) throw new KuroAIError(parsed.error.message ?? "Streaming request failed", response.status, parsed);
            yield parsed;
          }
        }
      } catch (error) {
        if (error instanceof KuroAIError) throw error;
        throw new APIConnectionError(error instanceof Error ? error.message : "Streaming connection failed");
      } finally {
        await reader.cancel().catch(() => undefined);
        reader.releaseLock();
        clearTimeout(timer);
      }
    })();
    return chunks;
  }

  private async throwForResponse(response: Response): Promise<never> {
    const body = await response.json().catch(() => undefined) as { detail?: string; error?: { message?: string } } | undefined;
    const message = body?.detail ?? body?.error?.message ?? `Request failed with status ${response.status}`;
    if (response.status === 401 || response.status === 403) throw new AuthenticationError(message, response.status, body);
    if (response.status === 429) throw new RateLimitError(message, response.status, body);
    throw new KuroAIError(message, response.status, body);
  }
}
