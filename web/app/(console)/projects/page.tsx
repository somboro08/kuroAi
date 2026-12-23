"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderKanban, Pencil, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, formatDate, LoadingSkeleton, PageHeader } from "@/components/ui";

export default function ProjectsPage() {
  const queryClient = useQueryClient();
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations });
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [createdProjectName, setCreatedProjectName] = useState("");
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");

  useEffect(() => {
    if (!organizationId && organizations.data?.[0]) setOrganizationId(organizations.data[0].id);
  }, [organizationId, organizations.data]);

  const create = useMutation({
    mutationFn: () => api.createProject(organizationId, name.trim(), description.trim() || undefined),
    onSuccess: project => {
      setCreatedProjectName(project.name);
      setName("");
      setDescription("");
      setFormOpen(false);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const update = useMutation({
    mutationFn: (input: { id: string; name: string; description: string }) => api.updateProject(input.id, { name: input.name.trim(), description: input.description.trim() || null }),
    onSuccess: () => { setEditingProjectId(null); queryClient.invalidateQueries({ queryKey: ["projects"] }); },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreatedProjectName("");
    create.mutate();
  }

  if (projects.isLoading || organizations.isLoading) return <><PageHeader eyebrow="Développement" title="Projets" description="Séparez les environnements et les accès de votre équipe." /><LoadingSkeleton rows={5} variant="list" /></>;
  if (projects.error || organizations.error) return <ErrorState message="Impossible de charger les projets ou les organisations." onRetry={() => { void projects.refetch(); void organizations.refetch(); }} />;

  return <>
    <PageHeader eyebrow="Développement" title="Projets" description="Organisez vos intégrations et rattachez vos clés API à un projet." action={<button onClick={() => setFormOpen(value => !value)} disabled={!organizations.data?.length} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-[13px] font-medium text-white hover:bg-[#e63500] disabled:opacity-50"><Plus size={15} />Nouveau projet</button>} />
    {createdProjectName && <p role="status" aria-live="polite" className="mb-4 rounded-md border border-[#cce5d6] bg-white px-3 py-2.5 text-xs text-[#267346]">Projet « {createdProjectName} » créé avec succès.</p>}
    {formOpen && <Card className="mb-6 max-w-2xl p-5">
      <h2 className="text-sm font-medium">Créer un projet</h2>
      <form onSubmit={submit} aria-busy={create.isPending} className="mt-4 grid gap-4 sm:grid-cols-2">
        <label className="block text-xs font-medium text-ink">Nom du projet<input required minLength={1} maxLength={150} value={name} onChange={event => setName(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent" placeholder="Application production" /></label>
        <label className="block text-xs font-medium text-ink">Organisation<select required value={organizationId} onChange={event => setOrganizationId(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent">{organizations.data?.map(organization => <option key={organization.id} value={organization.id}>{organization.name}</option>)}</select></label>
        <label className="block text-xs font-medium text-ink sm:col-span-2">Description<input maxLength={2000} value={description} onChange={event => setDescription(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent" placeholder="Usage prévu pour ce projet" /></label>
        {create.error && <p role="alert" className="text-xs text-danger sm:col-span-2">{create.error.message}</p>}
        <div className="flex gap-2 sm:col-span-2"><button type="button" onClick={() => setFormOpen(false)} className="h-9 rounded-md border border-line px-3 text-xs text-muted hover:bg-secondary">Annuler</button><button disabled={!name.trim() || create.isPending} className="h-9 rounded-md bg-accent px-3 text-xs font-medium text-white hover:bg-[#e63500] disabled:opacity-50">{create.isPending ? "Création..." : "Créer le projet"}</button></div>
      </form>
    </Card>}
    {projects.data?.length ? <Card className="overflow-hidden">
      <div className="border-b border-line px-4 py-3.5 sm:px-5"><p className="text-sm font-medium">Vos projets <span className="ml-1 text-xs font-normal text-muted">{projects.data.length}</span></p></div>
      <div className="divide-y divide-line">{projects.data.map(project => <div key={project.id} className="flex flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-5">
        <div className="flex min-w-0 items-center gap-3"><span className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-secondary text-muted"><FolderKanban size={16} /></span><div className="min-w-0"><p className="truncate text-sm font-medium">{project.name}</p><p className="mt-1 truncate text-xs text-muted">{project.description || "Aucune description"}</p></div></div>
        <div className="flex items-center gap-3 pl-12 text-[11px] text-muted sm:pl-0"><span>{organizations.data?.find(organization => organization.id === project.organization_id)?.name || "Organisation"}</span><time>{formatDate(project.created_at)}</time><button type="button" onClick={() => { setEditingProjectId(project.id); setEditName(project.name); setEditDescription(project.description || ""); update.reset(); }} className="inline-flex h-8 items-center gap-1 rounded-md border border-line px-2 text-xs text-muted hover:text-ink"><Pencil size={12} />Modifier</button></div>
        {editingProjectId === project.id && <form onSubmit={event => { event.preventDefault(); update.mutate({ id: project.id, name: editName, description: editDescription }); }} className="grid gap-3 border-t border-line bg-secondary/20 px-4 py-4 sm:grid-cols-2 sm:px-5"><label className="text-xs text-muted">Nom<input required maxLength={150} value={editName} onChange={event => setEditName(event.target.value)} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label><label className="text-xs text-muted">Description<input maxLength={2000} value={editDescription} onChange={event => setEditDescription(event.target.value)} className="mt-1.5 h-9 w-full rounded-md border border-line bg-white px-3 text-sm text-ink outline-none focus:border-accent" /></label>{update.error && <p role="alert" className="text-xs text-danger sm:col-span-2">{update.error.message}</p>}<div className="flex justify-end gap-2 sm:col-span-2"><button type="button" onClick={() => setEditingProjectId(null)} className="h-8 rounded-md border border-line px-3 text-xs text-muted">Annuler</button><button disabled={!editName.trim() || update.isPending} className="h-8 rounded-md bg-accent px-3 text-xs font-medium text-white disabled:opacity-50">{update.isPending ? "Enregistrement..." : "Enregistrer"}</button></div></form>}
      </div>)}</div>
    </Card> : <Card><EmptyState icon={FolderKanban} title="Aucun projet" detail={organizations.data?.length ? "Créez un projet pour commencer à organiser vos clés et intégrations." : "Créez d’abord une organisation pour y rattacher vos projets."} action={!organizations.data?.length ? <Link href="/organizations" className="inline-flex h-9 items-center rounded-md border border-line px-3 text-xs font-medium text-ink transition-colors hover:border-accent hover:text-accent">Créer une organisation</Link> : undefined} /></Card>}
  </>;
}
