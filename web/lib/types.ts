export type Wallet = { id: string; organization_id: string; balance_fcfa: string | number; reserved_fcfa: string | number; available_fcfa: string | number; currency: string; created_at: string };
export type WalletActivitySummary = { balance_fcfa: string | number; reserved_fcfa: string | number; available_fcfa: string | number; total_deposits_fcfa: string | number; total_usage_fcfa: string | number; pending_deposits_fcfa: string | number; transaction_count: number };
export type UsageBreakdown = { request_count: number; total_tokens: number; provider_cost: string | number; customer_price: string | number; average_latency_ms: number };
export type UsageSummary = UsageBreakdown & { by_model: Record<string, UsageBreakdown>; by_provider: Record<string, UsageBreakdown> };
export type UsageLog = { id: string; api_key_id: string | null; project_id: string | null; agent_task_id: string | null; model: string; provider: string; input_tokens: number; output_tokens: number; total_tokens: number; latency_ms: number; provider_cost: string | number; customer_price: string | number; status: string; tool_calls_count: number; cache_hit: boolean; created_at: string };
export type AgentTask = { id: string; project_id: string; label: string; max_budget_fcfa: string | number; spent_fcfa: string | number; reserved_fcfa: string | number; tool_cost_fcfa: string | number; max_iterations: number; iteration_count: number; status: string; created_at: string; updated_at: string };
export type AgentToolRun = { id: string; task_id: string; tool_name: string; duration_ms: number; success: boolean; reported_cost_fcfa: string | number; metadata_json: Record<string, unknown> | null; created_at: string };
export type ChatJob = { id: string; project_id: string; status: "queued" | "running" | "succeeded" | "failed"; result_json: Record<string, unknown> | null; error: string | null; created_at: string; started_at: string | null; completed_at: string | null };
export type UsagePage = { items: UsageLog[]; page: number; page_size: number; total: number; pages: number };
export type Transaction = { id: string; wallet_id: string; type: string; provider: string; amount_fcfa: string | number; reference: string; status: string; metadata: Record<string, unknown>; created_at: string };
export type TransactionPage = { items: Transaction[]; page: number; page_size: number; total: number; pages: number };
export type ApiKey = { id: string; project_id: string; name: string; key_prefix: string; last_used_at: string | null; is_active: boolean; created_at: string; key?: string };
export type AIModel = { slug: string; display_name: string; provider: string; context_window: number; input_price: string | number; output_price: string | number; active: boolean; pricing_configured: boolean } & ModelCapabilities;
export type ModelListItem = { id: string; display_name: string; owned_by: string; context_window: number; input_price: string | number; output_price: string | number; pricing_configured: boolean; supports_chat: boolean | null; supports_streaming: boolean | null; supports_vision: boolean | null; supports_tools: boolean | null; supports_embeddings: boolean | null };
export type Project = { id: string; organization_id: string; name: string; description: string | null; created_at: string };
export type Organization = { id: string; name: string; owner_id: string; created_at: string };
export type User = { id: string; fullname: string; email: string; is_active: boolean; created_at: string };

export type AdminAccess = { is_admin: boolean };
export type AdminPricingItem = {
  model_slug: string;
  display_name: string;
  provider: string;
  model_active: boolean;
  billing_mode: "chat" | "embedding";
  input_fcfa_per_million: string | number | null;
  output_fcfa_per_million: string | number | null;
  rule_active: boolean;
  pricing_configured: boolean;
};
export type AdminPricingList = { items: AdminPricingItem[] };

export type ModelCapabilities = { supports_chat: boolean | null; supports_streaming: boolean | null; supports_vision: boolean | null; supports_tools: boolean | null; supports_embeddings: boolean | null };
export type AdminModelItem = { slug: string; display_name: string; provider: "openai" | "anthropic" | "gemini"; context_window: number; active: boolean } & ModelCapabilities;
export type AdminModelList = { items: AdminModelItem[] };
