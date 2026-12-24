"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, LoaderCircle, Plus, Search, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { AdminModelItem, ModelCapabilities } from "@/lib/types";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

type CreateDraft = { slug: string; display_name: string; provider: "openai" | "anthropic" | "gemini"; context_window: string };
type CapabilityKey = keyof ModelCapabilities;
type EditDraft = { display_name: string; context_window: string } & Record<CapabilityKey, string>;
const capabilityFields: { key: CapabilityKey; label: string }[] = [{ key: "supports_chat", label: "Chat" }, { key: "supports_streaming", label: "Streaming" }, { key: "supports_vision", label: "Vision" }, { key: "supports_tools", label: "Outils" }, { key: "supports_embeddings", label: "Embeddings" }];
const emptyCapabilities = { supports_chat: "", supports_streaming: "", supports_vision: "", supports_tools: "", supports_embeddings: "" };

const emptyCreate: CreateDraft = { slug: "", display_name: "", provider: "openai", context_window: "" };

export default function AdminModelsPage() {
  const client = useQueryClient();
  const access = useQuery({ queryKey: ["admin-access"], queryFn: api.adminAccess, retry: false });
  const models = useQuery({ queryKey: ["admin-models"], queryFn: api.adminModels, enabled: access.data?.is_admin === true, retry: false });
  const [search, setSearch] = useState("");
  const [provider, setProvider] = useState("all");
  const [showCreate, setShowCreate] = useState(false);
  const [createDraft, setCreateDraft] = useState<CreateDraft>(emptyCreate);
  const [editing, setEditing] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<EditDraft>({ display_name: "", context_window: "", ...emptyCapabilities });

  const create = useMutation({
    mutationFn: () => api.createAdminModel({ ...createDraft, context_window: Number(createDraft.context_window), active: false }),
    onSuccess: async () => { setCreateDraft(emptyCreate); setShowCreate(false); await client.invalidateQueries({ queryKey: ["admin-models"] }); await client.invalidateQueries({ queryKey: ["models"] }); },
  });
  const update = useMutation({
    mutationFn: (payload: { slug: string; data: { display_name?: string; context_window?: number; active?: boolean } & Partial<ModelCapabilities> }) => api.updateAdminModel(payload.slug, payload.data),
    onSuccess: async () => { setEditing(null); await client.invalidateQueries({ queryKey: ["admin-models"] }); await client.invalidateQueries({ queryKey: ["models"] }); },
  });

  if (access.isLoading) return <><PageHeader eyebrow="Administration" title="Modèles" description="Gestion du catalogue de modèles." /><LoadingSkeleton rows={4} /></>;
  if (access.isError) return <ErrorState message="Impossible de vérifier les droits d’administration." onRetry={() => void access.refetch()} />;
  if (!access.data?.is_admin) return <><PageHeader eyebrow="Administration" title="Accès restreint" description="Cette section est réservée aux administrateurs." /><Card><EmptyState icon={ShieldCheck} title="Droits insuffisants" detail="Votre compte n’est pas autorisé à gérer le catalogue." /></Card></>;
  if (models.isLoading) return <><PageHeader eyebrow="Administration" title="Modèles" description="Gérez les modèles exposés par KuroAI." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (models.isError || !models.data) return <ErrorState message="Impossible de charger le catalogue administrateur." onRetry={() => void models.refetch()} />;

  const providers = [...new Set(models.data.items.map(item => item.provider))].sort();
  const term = search.trim().toLowerCase();
  const filtered = models.data.items.filter(item => (!term || [item.slug, item.display_name, item.provider].some(value => value.toLowerCase().includes(term))) && (provider === "all" || item.provider === provider));
  const activeCount = models.data.items.filter(item => item.active).length;

  function beginEdit(item: AdminModelItem) {
    setEditing(item.slug);
    setEditDraft({ display_name: item.display_name, context_window: String(item.context_window), ...Object.fromEntries(capabilityFields.map(({ key }) => [key, item[key] === null ? "" : String(item[key])])) } as EditDraft);
    update.reset();
  }

  return <>
    <PageHeader eyebrow="Administration de la plateforme" title="Catalogue des modèles" description="Ajoutez les identifiants pris en charge par les adaptateurs existants, modifiez leurs métadonnées et contrôlez leur exposition." />
    <div className="mb-5 flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line pb-4 text-xs text-muted">
      <span><strong className="font-semibold text-ink">{models.data.items.length}</strong> modèles référencés</span>
      <span><strong className="font-semibold text-ink">{activeCount}</strong> actifs</span>
      <span><strong className="font-semibold text-ink">{models.data.items.length - activeCount}</strong> désactivés</span>
    </div>
    <div className="mb-4 flex flex-col gap-2 sm:flex-row">
      <label className="relative min-w-0 flex-1"><span className="sr-only">Rechercher</span><Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Rechercher un modèle…" className="h-9 w-full rounded-md border border-line bg-white pl-9 pr-3 text-xs outline-none focus:border-accent" /></label>
      <select aria-label="Filtrer par fournisseur" value={provider} onChange={event => setProvider(event.target.value)} className="h-9 rounded-md border border-line bg-white px-3 text-xs outline-none focus:border-accent"><option value="all">Tous les fournisseurs</option>{providers.map(item => <option key={item} value={item}>{item}</option>)}</select>
      <button type="button" onClick={() => { setShowCreate(value => !value); create.reset(); }} className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-accent px-3 text-xs font-medium text-white hover:opacity-90"><Plus size={14} />Ajouter un modèle</button>
    </div>
    {update.isError && !editing && <p role="alert" className="mb-3 text-xs text-danger">{update.error.message}</p>}{showCreate && <Card className="mb-4 border border-line">
      <div className="mb-3 text-sm font-medium text-ink">Nouveau modèle</div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-muted">Identifiant exact fournisseur<input value={createDraft.slug} onChange={event => setCreateDraft(value => ({ ...value, slug: event.target.value.toLowerCase().trim() }))} placeholder="ex. gpt-4.1-mini" className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label>
        <label className="text-xs text-muted">Nom affiché<input value={createDraft.display_name} onChange={event => setCreateDraft(value => ({ ...value, display_name: event.target.value }))} placeholder="Nom du modèle" className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label>
        <label className="text-xs text-muted">Fournisseur<select value={createDraft.provider} onChange={event => setCreateDraft(value => ({ ...value, provider: event.target.value as CreateDraft["provider"] }))} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent"><option value="openai">OpenAI</option><option value="anthropic">Anthropic</option><option value="gemini">Gemini</option></select></label>
        <label className="text-xs text-muted">Fenêtre de contexte déclarée (tokens)<input type="number" min="1" max="10000000" step="1" value={createDraft.context_window} onChange={event => setCreateDraft(value => ({ ...value, context_window: event.target.value }))} placeholder="ex. 128000" className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label>
      </div>
      {create.isError && <p role="alert" className="mt-3 text-xs text-danger">{create.error.message}</p>}
      <div className="mt-4 flex justify-end gap-2"><button type="button" onClick={() => setShowCreate(false)} className="h-9 rounded-md border border-line px-3 text-xs text-ink">Annuler</button><button type="button" disabled={create.isPending || createDraft.slug.length < 3 || createDraft.display_name.trim().length < 2 || !Number.isInteger(Number(createDraft.context_window)) || Number(createDraft.context_window) <= 0} onClick={() => create.mutate()} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-xs font-medium text-white disabled:opacity-50">{create.isPending ? <LoaderCircle size={14} className="animate-spin" /> : <Check size={14} />}Créer le modèle</button></div>
      <p className="mt-3 text-[11px] leading-5 text-muted">Seuls les identifiants reconnus par les adaptateurs actuellement intégrés sont acceptés. Un nouveau modèle est créé désactivé. Vérifiez au minimum sa capacité Chat avant de l’activer, puis configurez ses tarifs dans Administration → Tarification.</p>
    </Card>}
    <Card className="overflow-hidden">
      {filtered.length === 0 ? <EmptyState title="Aucun modèle correspondant" detail="Modifiez la recherche ou le fournisseur sélectionné." /> : <div className="divide-y divide-line">
        {filtered.map(item => {
          const isEditing = editing === item.slug;
          return <div key={item.slug}>
            <div className="flex flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><p className="text-[13px] font-medium text-ink">{item.display_name}</p><StatusBadge>{item.provider}</StatusBadge><StatusBadge tone={item.active ? "success" : "neutral"}>{item.active ? "Actif" : "Désactivé"}</StatusBadge></div><p className="mt-1 font-mono text-[10px] text-muted">{item.slug}</p><p className="mt-1 text-[11px] text-muted">Contexte déclaré : {item.context_window.toLocaleString("fr-FR")} tokens</p></div>
              <div className="flex flex-wrap gap-2"><button type="button" onClick={() => isEditing ? setEditing(null) : beginEdit(item)} className="h-8 rounded-md border border-line px-3 text-xs text-ink hover:bg-secondary">{isEditing ? "Fermer" : "Modifier"}</button><button type="button" disabled={update.isPending || (!item.active && item.supports_chat !== true && item.supports_embeddings !== true)} title={!item.active && item.supports_chat !== true ? "Vérifiez d’abord Chat ou Embeddings" : undefined} onClick={() => update.mutate({ slug: item.slug, data: { active: !item.active } })} className="h-8 rounded-md border border-line px-3 text-xs text-ink hover:bg-secondary disabled:opacity-50">{item.active ? "Désactiver" : "Activer"}</button></div>
            </div>
            {isEditing && <div className="border-t border-line bg-secondary/30 px-4 py-4"><div className="grid gap-3 sm:grid-cols-2"><label className="text-xs text-muted">Nom affiché<input value={editDraft.display_name} onChange={event => setEditDraft(value => ({ ...value, display_name: event.target.value }))} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label><label className="text-xs text-muted">Fenêtre de contexte<input type="number" min="1" max="10000000" step="1" value={editDraft.context_window} onChange={event => setEditDraft(value => ({ ...value, context_window: event.target.value }))} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label></div><div className="mt-4"><p className="mb-2 text-xs font-medium text-ink">Capacités vérifiées</p><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{capabilityFields.map(({ key, label }) => <label key={key} className="text-xs text-muted">{label}<select value={editDraft[key]} onChange={event => setEditDraft(value => ({ ...value, [key]: event.target.value }))} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-xs text-ink outline-none focus:border-accent"><option value="">Non renseigné</option><option value="true" disabled={key === "supports_vision" || (key === "supports_tools" && item.provider === "gemini") || (key === "supports_embeddings" && !(item.provider === "openai" && item.slug.startsWith("text-embedding-")))}>Pris en charge</option><option value="false">Non pris en charge</option></select></label>)}</div><p className="mt-2 text-[11px] leading-5 text-muted">« Non renseigné » signifie que la capacité n’a pas été vérifiée. Les restrictions explicites sont appliquées par l’API pour le chat, le streaming et les embeddings.</p></div>{update.isError && <p role="alert" className="mt-3 text-xs text-danger">{update.error.message}</p>}<div className="mt-3 flex justify-end"><button type="button" disabled={update.isPending || editDraft.display_name.trim().length < 2 || !Number.isInteger(Number(editDraft.context_window)) || Number(editDraft.context_window) <= 0} onClick={() => update.mutate({ slug: item.slug, data: { display_name: editDraft.display_name.trim(), context_window: Number(editDraft.context_window), ...Object.fromEntries(capabilityFields.map(({ key }) => [key, editDraft[key] === "" ? null : editDraft[key] === "true"])) } })} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-xs font-medium text-white disabled:opacity-50">{update.isPending ? <LoaderCircle size={14} className="animate-spin" /> : <Check size={14} />}Enregistrer</button></div></div>}
          </div>;
        })}
      </div>}
    </Card>
    <p className="mt-3 text-[11px] leading-5 text-muted">La désactivation retire le modèle du catalogue public, sans supprimer ses règles tarifaires ni son historique d’usage. Le contexte et les capacités sont des métadonnées administrées : une capacité non renseignée n’est jamais présentée comme acquise. Les adaptateurs et les accès réels du compte fournisseur restent déterminants.</p>
  </>;
}
