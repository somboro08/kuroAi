export type ChatRole = "system" | "user" | "assistant";
export type ChatMessage = { role: ChatRole; content: string };
export type ChatCompletionCreateParams = {
  model: string;
  messages: ChatMessage[];
  temperature?: number;
  max_tokens?: number;
  project_id?: string;
  stream?: boolean;
};
export type ChatCompletionChoice = { index: number; message: ChatMessage; finish_reason: string | null };
export type ChatCompletion = {
  id: string;
  object: "chat.completion";
  created: number;
  model: string;
  choices: ChatCompletionChoice[];
  usage: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
};
export type ChatCompletionChunk = {
  id: string;
  object: "chat.completion.chunk";
  created: number;
  model: string;
  choices: Array<{ index: number; delta: Partial<ChatMessage>; finish_reason: string | null }>;
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
};
export type EmbeddingCreateParams = { model: string; input: string | string[] };
export type Embedding = { object: "embedding"; index: number; embedding: number[] };
export type EmbeddingResponse = { object: "list"; data: Embedding[]; model: string; usage: { prompt_tokens: number; total_tokens: number } };
export type Model = { id: string; object: "model"; created: number; owned_by: string; display_name?: string; context_window?: number; input_price?: number; output_price?: number; pricing_configured: boolean };
export type ModelList = { object: "list"; data: Model[] };
