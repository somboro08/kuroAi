export class KuroAIError extends Error {
  constructor(message: string, public readonly status?: number, public readonly body?: unknown) {
    super(message);
    this.name = new.target.name;
  }
}

export class AuthenticationError extends KuroAIError {}
export class RateLimitError extends KuroAIError {}
export class APIConnectionError extends KuroAIError {}
