"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Boxes, Search } from "lucide-react";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

export default function ModelsPage() {
  const models = useQuery({ queryKey: ["models"], queryFn: api.models });
  const [search, setSearch] = useState("");
  const [provider, setProvider] = useState("all");
  const providers = useMemo(() => [...new Set((models.data ?? []).map(model => model.provider))].sort(), [models.data]);
  const hasUnpricedModels = (models.data ?? []).some(model => Number(model.input_price) <= 0 || Number(model.output_price) <= 0);
  const filtered = useMemo(() => (models.data ?? []).filter(model => {
    const term = search.trim().toLowerCase();
    const matchesSearch = !term || [model.display_name, model.slug, model.provider].some(value => value.toLowerCase().includes(term));
    return matchesSearch && (provider === "all" || model.provider === provider);
  }), [models.data, search, provider]);

  if (models.isLoading) return <><PageHeader eyebrow="Catalogue" title="Modèles" description="Explorez les modèles actifs exposés par votre instance KuroAI." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (models.error) return <ErrorState message="Impossible de charger le catalogue des modèles." onRetry={() => void models.refetch()} />;

  return <>
    <PageHeader eyebrow="Catalogue" title="Modèles" description={`${models.data?.length ?? 0} modèles actifs exposés par votre instance KuroAI.`} />
    {hasUnpricedModels && <p role="status" className="mb-4 border-l-2 border-[#c58a25] bg-[#fcf8ee] px-3 py-2.5 text-xs leading-5 text-[#805a00]">La tarification de certains modèles n’est pas configurée. Les appels facturables concernés sont refusés jusqu’à ce que leurs prix en FCFA soient définis sur le serveur.</p>}
    <div className="mb-4 flex flex-col gap-3 sm:flex-row">
      <label className="relative min-w-0 flex-1"><span className="sr-only">Rechercher un modèle</span><Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Rechercher par nom, identifiant ou fournisseur" className="h-10 w-full rounded-md border border-line bg-white pl-9 pr-3 text-sm outline-none focus:border-accent" /></label>
      <label className="sm:w-48"><span className="sr-only">Filtrer par fournisseur</span><select value={provider} onChange={event => setProvider(event.target.value)} className="h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent"><option value="all">Tous les fournisseurs</option>{providers.map(item => <option key={item} value={item}>{item.charAt(0).toUpperCase() + item.slice(1)}</option>)}</select></label>
    </div>
    <Card className="overflow-hidden">
      {filtered.length ? <div className="overflow-x-auto"><table className="w-full min-w-[680px] text-left text-xs"><thead className="border-b border-line bg-secondary/40 text-[11px] font-medium text-muted"><tr><th className="px-4 py-3">Modèle</th><th className="px-4 py-3">Fournisseur</th><th className="px-4 py-3">Fenêtre de contexte</th><th className="px-4 py-3">État</th></tr></thead><tbody className="divide-y divide-line">{filtered.map(model => <tr key={model.slug} className="hover:bg-secondary/30"><td className="px-4 py-3.5"><div className="flex items-center gap-2.5"><span className="grid h-8 w-8 place-items-center rounded-md bg-secondary text-muted"><Boxes size={15} /></span><div><p className="font-medium text-ink">{model.display_name}</p><p className="mt-0.5 font-mono text-[10px] text-muted">{model.slug}</p></div></div></td><td className="px-4 py-3.5 capitalize text-muted">{model.provider}</td><td className="px-4 py-3.5 tabular-nums">{model.context_window.toLocaleString("fr-FR")} tokens</td><td className="px-4 py-3.5"><StatusBadge tone="success">Actif</StatusBadge></td></tr>)}</tbody></table></div> : <EmptyState icon={Boxes} title="Aucun modèle correspondant" detail={search || provider !== "all" ? "Modifiez votre recherche ou le fournisseur sélectionné." : "Le catalogue est alimenté par l’API KuroAI."} />}
    </Card>
    <p className="mt-3 text-[11px] leading-5 text-muted">Le catalogue est fourni par <code>GET /api/v1/models</code>. L’accès effectif à un modèle dépend également de la configuration du provider sur le serveur.</p>
  </>;
}
