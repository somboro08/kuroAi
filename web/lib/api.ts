import type { AgentTask, AgentToolRun, ChatJob, AdminAccess, AdminModelItem, AdminModelList, AdminPricingItem, AdminPricingList, ModelCapabilities, AIModel, ApiKey, ModelListItem, Organization, Project, TransactionPage, UsagePage, UsageSummary, User, Wallet, WalletActivitySummary } from "@/lib/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== "undefined" ? window.localStorage.getItem("kuroai_token") : null;
  const response = await fetch(`${API_URL}${path}`, { ...init, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}), ...init?.headers } });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export const api = {
  login: (username: string, password: string) => request<{ access_token: string }>("/auth/login", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ username, password }) }),
  register: (fullname: string, email: string, password: string) => request<User>("/auth/register", { method: "POST", body: JSON.stringify({ fullname, email, password }) }),
  me: () => request<User>("/auth/me"),
  health: () => request<{ status: string }>("/health"),
  adminAccess: () => request<AdminAccess>("/admin/access"),
  createAgentTask: (data: { project_id: string; label?: string; max_budget_fcfa: number; max_iterations?: number }) => request<AgentTask>("/agent-tasks", { method: "POST", body: JSON.stringify(data) }),
  agentTask: (id: string) => request<AgentTask>(`/agent-tasks/${encodeURIComponent(id)}`),
  updateAgentTask: (id: string, status: "completed" | "cancelled") => request<AgentTask>(`/agent-tasks/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  recordAgentToolRun: (id: string, data: { tool_name: string; duration_ms: number; success: boolean; reported_cost_fcfa?: number; metadata_json?: Record<string, unknown> }) => request<AgentToolRun>(`/agent-tasks/${encodeURIComponent(id)}/tools`, { method: "POST", body: JSON.stringify(data) }),
  agentToolRuns: (id: string) => request<AgentToolRun[]>(`/agent-tasks/${encodeURIComponent(id)}/tools`),
  queueChatJob: (data: Record<string, unknown>) => request<ChatJob>("/chat/jobs", { method: "POST", body: JSON.stringify(data) }),
  chatJob: (id: string) => request<ChatJob>(`/chat/jobs/${encodeURIComponent(id)}`),
  adminPricing: () => request<AdminPricingList>("/admin/pricing"),
  adminModels: () => request<AdminModelList>("/admin/models"),
  createAdminModel: (data: { slug: string; display_name: string; provider: "openai" | "anthropic" | "gemini"; context_window: number; active: boolean } & Partial<ModelCapabilities>) => request<AdminModelItem>("/admin/models", { method: "POST", body: JSON.stringify(data) }),
  updateAdminModel: (slug: string, data: { display_name?: string; context_window?: number; active?: boolean } & Partial<ModelCapabilities>) => request<AdminModelItem>(`/admin/models/${encodeURIComponent(slug)}`, { method: "PATCH", body: JSON.stringify(data) }),
  updateAdminPricing: (modelSlug: string, data: { input_fcfa_per_million: string; output_fcfa_per_million: string; active: boolean }) => request<AdminPricingItem>(`/admin/pricing/${encodeURIComponent(modelSlug)}`, { method: "PUT", body: JSON.stringify(data) }),
  wallet: (organizationId?: string) => request<Wallet>(`/wallet${organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : ""}`),
  walletSummary: (organizationId?: string) => request<WalletActivitySummary>(`/wallet/summary${organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : ""}`),
  usageSummary: (projectId?: string) => request<UsageSummary>(`/usage/summary${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`),
  usage: (page = 1, projectId?: string) => request<UsagePage>(`/usage?page=${page}&page_size=50${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ""}`),
  transactions: (page = 1, organizationId?: string, transactionType?: string, transactionStatus?: string) => request<TransactionPage>(`/wallet/transactions?page=${page}&page_size=50${organizationId ? `&organization_id=${encodeURIComponent(organizationId)}` : ""}${transactionType ? `&transaction_type=${encodeURIComponent(transactionType)}` : ""}${transactionStatus ? `&transaction_status=${encodeURIComponent(transactionStatus)}` : ""}`),
  models: async () => {
    const response = await request<{ object: "list"; data: ModelListItem[] }>("/models");
    return response.data.map((model): AIModel => ({ slug: model.id, display_name: model.display_name, provider: model.owned_by, context_window: model.context_window, input_price: model.input_price, output_price: model.output_price, active: true, pricing_configured: model.pricing_configured, supports_chat: model.supports_chat, supports_streaming: model.supports_streaming, supports_vision: model.supports_vision, supports_tools: model.supports_tools, supports_embeddings: model.supports_embeddings }));
  },
  projects: () => request<Project[]>("/projects"),
  createProject: (organization_id: string, name: string, description?: string) => request<Project>("/projects", { method: "POST", body: JSON.stringify({ organization_id, name, description }) }),
  updateProject: (id: string, changes: { name?: string; description?: string | null }) => request<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(changes) }),
  organizations: () => request<Organization[]>("/organizations"),
  createOrganization: (name: string) => request<Organization>("/organizations", { method: "POST", body: JSON.stringify({ name }) }),
  updateOrganization: (id: string, name: string) => request<Organization>(`/organizations/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
  apiKeys: () => request<ApiKey[]>("/api-keys"),
  createApiKey: (project_id: string, name: string) => request<ApiKey>("/api-keys", { method: "POST", body: JSON.stringify({ project_id, name }) }),
  revokeApiKey: (id: string) => request<void>(`/api-keys/${id}`, { method: "DELETE" }),
  initiateTopUp: (provider: string, amount_fcfa: number, phone_number: string, organizationId?: string) => request<{ reference: string; status: string }>(`/wallet/mobile-money/initiate${organizationId ? `?organization_id=${encodeURIComponent(organizationId)}` : ""}`, { method: "POST", body: JSON.stringify({ provider, amount_fcfa, phone_number }) }),
};
