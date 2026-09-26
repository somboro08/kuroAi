import type { AIModel, ApiKey, Project, TransactionPage, UsagePage, UsageSummary, Wallet } from "@/lib/types";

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
  wallet: () => request<Wallet>("/wallet"),
  usageSummary: () => request<UsageSummary>("/usage/summary"),
  usage: (page = 1) => request<UsagePage>(`/usage?page=${page}&page_size=50`),
  transactions: (page = 1) => request<TransactionPage>(`/wallet/transactions?page=${page}&page_size=50`),
  models: () => request<AIModel[]>("/models"),
  projects: () => request<Project[]>("/projects"),
  apiKeys: () => request<ApiKey[]>("/api-keys"),
  createApiKey: (project_id: string, name: string) => request<ApiKey>("/api-keys", { method: "POST", body: JSON.stringify({ project_id, name }) }),
  revokeApiKey: (id: string) => request<void>(`/api-keys/${id}`, { method: "DELETE" }),
  initiateTopUp: (provider: string, amount_fcfa: number, phone_number: string) => request<{ reference: string; status: string }>("/wallet/mobile-money/initiate", { method: "POST", body: JSON.stringify({ provider, amount_fcfa, phone_number }) }),
};
