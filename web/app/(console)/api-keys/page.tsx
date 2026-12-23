"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, formatDate, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

export default function ApiKeysPage() {
  const queryClient = useQueryClient();
  const keys = useQuery({ queryKey: ["api-keys"], queryFn: api.apiKeys });
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const [name, setName] = useState("");
  const [projectId, setProjectId] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");

  const create = useMutation({ mutationFn: () => api.createApiKey(projectId, name.trim()), onSuccess: result => { setCreatedKey(result.key || null); setFormOpen(false); setName(""); void queryClient.invalidateQueries({ queryKey: ["api-keys"] }); } });
  const revoke = useMutation({ mutationFn: api.revokeApiKey, onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["api-keys"] }) });
  async function copyKey() {
    if (!createdKey) return;
    setCopyError("");
    try {
      await navigator.clipboard.writeText(createdKey);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopyError("La copie automatique a échoué. Sélectionnez et copiez la clé manuellement.");
    }
  }

  if (keys.isLoading || projects.isLoading) return <><PageHeader eyebrow="Développement" title="Clés API" description="Créez et révoquez les accès de vos projets." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (keys.error || projects.error) return <ErrorState message="Impossible de charger les clés et les projets." onRetry={() => { void keys.refetch(); void projects.refetch(); }} />;

  return <>
    <PageHeader eyebrow="Développement" title="Clés API" description="Créez et révoquez les accès de vos projets." action={<button disabled={!projects.data?.length} onClick={() => setFormOpen(value => !value)} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-[13px] font-medium text-white hover:bg-[#e63500] disabled:opacity-50"><Plus size={15} />Nouvelle clé</button>} />

    {revoke.error && <p role="alert" className="mb-4 rounded-md border border-[#efc7c2] bg-[#fff5f3] px-3 py-2.5 text-xs text-danger">{revoke.error.message}</p>}
    {createdKey && <div role="status" aria-live="polite" className="mb-5 rounded-lg border border-[#cce5d6] bg-white p-4">
      <div className="flex items-start gap-3"><Check size={16} className="mt-0.5 text-[#267346]" /><div className="min-w-0 flex-1"><p className="text-sm font-medium">Clé créée</p><p className="mt-1 text-xs leading-5 text-muted">Copiez-la maintenant. Elle ne sera plus affichée après cette étape.</p><div className="mt-3 flex min-w-0 items-center gap-2"><code className="min-w-0 flex-1 overflow-x-auto rounded-md border border-line bg-secondary px-3 py-2 font-mono text-xs text-ink">{createdKey}</code><button onClick={copyKey} aria-label="Copier la clé" className="grid h-9 w-9 shrink-0 place-items-center rounded-md border border-line text-muted hover:bg-secondary">{copied ? <Check size={15} /> : <Copy size={15} />}</button></div>{copyError && <p role="alert" className="mt-2 text-xs text-danger">{copyError}</p>}</div></div>
    </div>}

    {formOpen && <Card className="mb-5 max-w-xl p-5"><h2 className="text-sm font-medium">Créer une clé</h2><form aria-busy={create.isPending} className="mt-4 space-y-4" onSubmit={event => { event.preventDefault(); create.mutate(); }}>
      <label className="block text-xs font-medium">Nom<input required maxLength={150} value={name} onChange={event => setName(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent" placeholder="Production backend" /></label>
      <label className="block text-xs font-medium">Projet<select required value={projectId} onChange={event => setProjectId(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent"><option value="">Sélectionner un projet</option>{projects.data?.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
      {create.error && <p role="alert" className="text-xs text-danger">{create.error.message}</p>}
      <div className="flex justify-end gap-2"><button type="button" onClick={() => setFormOpen(false)} className="h-9 rounded-md border border-line px-3 text-xs text-muted hover:bg-secondary">Annuler</button><button disabled={!name.trim() || !projectId || create.isPending} className="h-9 rounded-md bg-accent px-3 text-xs font-medium text-white hover:bg-[#e63500] disabled:opacity-50">{create.isPending ? "Création..." : "Générer la clé"}</button></div>
    </form></Card>}

    {!projects.data?.length && <p className="mb-4 text-xs text-muted">Créez d’abord un projet pour pouvoir lui rattacher une clé API.</p>}
    <Card className="overflow-hidden">
      {keys.data?.length ? <div className="overflow-x-auto"><table className="w-full min-w-[650px] text-left text-xs"><thead className="border-b border-line bg-secondary/60 text-[11px] font-medium text-muted"><tr><th className="px-4 py-2.5">Nom</th><th className="px-4 py-2.5">Préfixe</th><th className="px-4 py-2.5">Projet</th><th className="px-4 py-2.5">Dernière utilisation</th><th className="px-4 py-2.5">Créée le</th><th className="px-4 py-2.5"><span className="sr-only">Actions</span></th></tr></thead><tbody className="divide-y divide-line">{keys.data.map(item => <tr key={item.id} className="hover:bg-secondary/40"><td className="px-4 py-3"><span className="inline-flex items-center gap-2 font-medium"><KeyRound size={14} className="text-muted" />{item.name}</span></td><td className="px-4 py-3 font-mono text-[10px] text-muted">{item.key_prefix}...</td><td className="px-4 py-3 text-muted">{projects.data?.find(project => project.id === item.project_id)?.name || item.project_id.slice(0, 8)}</td><td className="px-4 py-3 text-muted">{item.last_used_at ? formatDate(item.last_used_at) : "Jamais"}</td><td className="px-4 py-3 text-muted">{formatDate(item.created_at)}</td><td className="px-4 py-3 text-right"><StatusBadge tone={item.is_active ? "success" : "neutral"}>{item.is_active ? "Active" : "Révoquée"}</StatusBadge>{item.is_active && <button onClick={() => { if (window.confirm(`Révoquer la clé « ${item.name} » ?`)) revoke.mutate(item.id); }} aria-label={`Révoquer ${item.name}`} className="ml-2 inline-grid h-7 w-7 place-items-center rounded text-muted hover:bg-[#fff5f3] hover:text-danger"><Trash2 size={14} /></button>}</td></tr>)}</tbody></table></div> : <EmptyState icon={KeyRound} title="Aucune clé API" detail="Créez un projet, puis générez une clé dédiée à son intégration." />}
    </Card>
  </>;
}
