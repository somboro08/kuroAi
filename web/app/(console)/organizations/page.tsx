"use client";

import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Check, Pencil, Plus, WalletCards } from "lucide-react";
import { api } from "@/lib/api";
import { Card, ErrorState, formatDate, LoadingSkeleton, PageHeader } from "@/components/ui";

export default function OrganizationsPage() {
  const queryClient = useQueryClient();
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations });
  const [name, setName] = useState("");
  const [createdName, setCreatedName] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const create = useMutation({
    mutationFn: () => api.createOrganization(name.trim()),
    onSuccess: organization => {
      setCreatedName(organization.name);
      setName("");
      queryClient.invalidateQueries({ queryKey: ["organizations"] });
    },
  });

  const update = useMutation({ mutationFn: (input: { id: string; name: string }) => api.updateOrganization(input.id, input.name.trim()), onSuccess: () => { setEditingId(null); queryClient.invalidateQueries({ queryKey: ["organizations"] }); } });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreatedName("");
    create.mutate();
  }

  if (organizations.isLoading) {
    return <><PageHeader eyebrow="Workspace" title="Organisations" description="Gérez vos espaces de travail KuroAI." /><LoadingSkeleton rows={5} variant="list" /></>;
  }
  if (organizations.error) return <ErrorState message="Impossible de charger les organisations." onRetry={() => void organizations.refetch()} />;

  return <>
    <PageHeader eyebrow="Workspace" title="Organisations" description="Chaque organisation possède son propre wallet et peut contenir plusieurs projets." />

    <div className="grid gap-6 xl:grid-cols-[minmax(280px,0.8fr)_minmax(0,1.4fr)]">
      <Card className="h-fit p-5">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-md bg-[#fff0eb] text-accent"><Plus size={17} /></span>
          <div><h2 className="text-sm font-medium">Nouvelle organisation</h2><p className="mt-1 text-xs text-muted">Un wallet FCFA sera créé automatiquement.</p></div>
        </div>
        <form onSubmit={submit} className="mt-5 space-y-4">
          <label className="block text-xs text-muted" htmlFor="organization-name">Nom
            <input id="organization-name" required minLength={1} maxLength={150} value={name} onChange={event => setName(event.target.value)} className="mt-2 h-10 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" placeholder="Ex. KuroAI Production" />
          </label>
          {create.error && <p role="alert" className="rounded-md border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger">{create.error.message}</p>}
          {createdName && <p role="status" className="flex items-center gap-2 text-xs text-accent"><Check size={14} />Organisation « {createdName} » créée avec son wallet.</p>}
          <button disabled={!name.trim() || create.isPending} className="flex h-10 w-full items-center justify-center gap-2 rounded-md bg-accent px-3 text-xs font-medium text-white hover:bg-[#e63500] disabled:opacity-50">
            <Plus size={15} />{create.isPending ? "Création..." : "Créer l'organisation"}
          </button>
        </form>
      </Card>

      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <div><h2 className="text-sm font-medium">Vos organisations</h2><p className="mt-1 text-xs text-muted">{organizations.data?.length ?? 0} espace(s)</p></div>
          <Building2 size={18} className="text-accent" />
        </div>
        <div className="divide-y divide-line">
          {organizations.data?.map(organization => <div key={organization.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-center gap-3">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md border border-line bg-secondary text-muted"><Building2 size={16} /></span>
              <div className="min-w-0"><p className="truncate text-sm font-medium text-ink">{organization.name}</p><p className="mt-1 font-mono text-[10px] text-muted">{organization.id}</p></div>
            </div>
            <div className="flex shrink-0 items-center gap-3 sm:text-right">
              <span className="flex items-center gap-1.5 text-xs text-accent"><WalletCards size={14} />Wallet FCFA actif</span>
              <time className="text-[11px] text-muted">{formatDate(organization.created_at)}</time>
              <button type="button" onClick={() => { setEditingId(organization.id); setEditName(organization.name); update.reset(); }} className="inline-flex h-8 items-center gap-1 rounded-md border border-line px-2 text-xs text-muted hover:text-ink"><Pencil size={12} />Modifier</button>
            </div>
          {editingId === organization.id && <form onSubmit={event => { event.preventDefault(); update.mutate({ id: organization.id, name: editName }); }} className="flex flex-col gap-3 border-t border-line bg-secondary/20 px-5 py-4 sm:flex-row sm:items-end"><label className="flex-1 text-xs text-muted">Nom de l’organisation<input required maxLength={150} value={editName} onChange={event => setEditName(event.target.value)} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label>{update.error && <p role="alert" className="text-xs text-danger">{update.error.message}</p>}<div className="flex justify-end gap-2"><button type="button" onClick={() => setEditingId(null)} className="h-9 rounded-md border border-line px-3 text-xs text-muted">Annuler</button><button disabled={!editName.trim() || update.isPending} className="h-9 rounded-md bg-accent px-3 text-xs font-medium text-white disabled:opacity-50">{update.isPending ? "Enregistrement..." : "Enregistrer"}</button></div></form>}
          </div>)}
          {!organizations.data?.length && <div className="grid place-items-center px-5 py-14 text-sm text-muted">Aucune organisation pour le moment.</div>}
        </div>
      </Card>
    </div>
  </>;
}
