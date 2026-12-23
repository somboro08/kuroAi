"use client";

import { useQuery } from "@tanstack/react-query";
import { Boxes } from "lucide-react";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

export default function ModelsPage() {
  const models = useQuery({ queryKey: ["models"], queryFn: api.models });
  if (models.isLoading) return <><PageHeader eyebrow="Catalogue" title="Modèles" description="Les modèles actifs exposés par votre instance KuroAI." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (models.error) return <ErrorState message="Impossible de charger le catalogue des modèles." onRetry={() => void models.refetch()} />;

  return <>
    <PageHeader eyebrow="Catalogue" title="Modèles" description={`${models.data?.length ?? 0} modèles actifs exposés par votre instance KuroAI.`} />
    <Card className="overflow-hidden">
      {models.data?.length ? <div className="overflow-x-auto"><table className="w-full min-w-[680px] text-left text-xs"><thead className="border-b border-line bg-secondary/60 text-[11px] font-medium text-muted"><tr><th className="px-4 py-2.5">Modèle</th><th className="px-4 py-2.5">Fournisseur</th><th className="px-4 py-2.5">Fenêtre de contexte</th><th className="px-4 py-2.5">État</th></tr></thead><tbody className="divide-y divide-line">{models.data.map(model => <tr key={model.slug} className="hover:bg-secondary/40"><td className="px-4 py-3.5"><div className="flex items-center gap-2.5"><span className="grid h-8 w-8 place-items-center rounded-md bg-secondary text-muted"><Boxes size={15} /></span><div><p className="font-medium text-ink">{model.display_name}</p><p className="mt-0.5 font-mono text-[10px] text-muted">{model.slug}</p></div></div></td><td className="px-4 py-3.5 capitalize text-muted">{model.provider}</td><td className="px-4 py-3.5 tabular-nums">{model.context_window.toLocaleString("fr-FR")} tokens</td><td className="px-4 py-3.5"><StatusBadge tone="success">Actif</StatusBadge></td></tr>)}</tbody></table></div> : <EmptyState icon={Boxes} title="Aucun modèle actif" detail="Le catalogue est alimenté par l’API KuroAI." />}
    </Card>
    <p className="mt-3 text-[11px] leading-5 text-muted">Le catalogue est fourni par `GET /api/v1/models`. L’accès effectif à un modèle dépend également de la configuration du provider sur le serveur.</p>
  </>;
}
