"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Coins, Gauge } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, formatDate, formatFcfa, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

export default function UsagePage() {
  const [projectId, setProjectId] = useState("");
  const [page, setPage] = useState(1);
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const summary = useQuery({ queryKey: ["usage-summary", projectId], queryFn: () => api.usageSummary(projectId || undefined) });
  const usage = useQuery({ queryKey: ["usage", page, projectId], queryFn: () => api.usage(page, projectId || undefined) });

  if (projects.isLoading || summary.isLoading || usage.isLoading) return <><PageHeader eyebrow="Observabilité" title="Consommation" description="Suivez les appels, les tokens et les coûts retournés par l’API." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (projects.error || summary.error || usage.error) return <ErrorState message="Les données de consommation sont indisponibles." onRetry={() => { void projects.refetch(); void summary.refetch(); void usage.refetch(); }} />;

  const models = Object.entries(summary.data?.by_model ?? {}).map(([name, item]) => ({ name, requêtes: item.request_count, tokens: item.total_tokens }));

  return <>
    <PageHeader eyebrow="Observabilité" title="Consommation" description="Suivez les appels, les tokens et les coûts retournés par l’API." action={<label className="flex items-center gap-2 text-xs text-muted">Projet<select aria-label="Filtrer par projet" value={projectId} onChange={event => { setProjectId(event.target.value); setPage(1); }} className="h-9 max-w-[220px] rounded-md border border-line bg-white px-2.5 text-xs text-ink outline-none focus:border-accent"><option value="">Tous les projets</option>{projects.data?.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>} />

    <section className="grid border-y border-line sm:grid-cols-2 xl:grid-cols-4">
      <Metric icon={BarChart3} label="Requêtes" value={(summary.data?.request_count ?? 0).toLocaleString("fr-FR")} />
      <Metric icon={Gauge} label="Latence moyenne" value={`${Math.round(summary.data?.average_latency_ms ?? 0)} ms`} />
      <Metric icon={Coins} label="Coût fournisseur" value={formatFcfa(summary.data?.provider_cost ?? 0)} />
      <Metric icon={Coins} label="Prix calculé" value={formatFcfa(summary.data?.customer_price ?? 0)} />
    </section>

    <section className="mt-8">
      <h2 className="text-[16px] font-medium">Activité par modèle</h2>
      <p className="mt-1 text-xs text-muted">Requêtes et tokens sur la période enregistrée</p>
      <div className="mt-4 h-[280px]">
        {models.length ? <ResponsiveContainer width="100%" height="100%"><BarChart data={models} barGap={8} margin={{ left: -18, right: 8, top: 8, bottom: 0 }}><CartesianGrid stroke="#e6e6e6" vertical={false} /><XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: "#767676", fontSize: 11 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "#767676", fontSize: 11 }} /><Tooltip contentStyle={{ background: "#fff", border: "1px solid #e6e6e6", borderRadius: 6, color: "#353535", fontSize: 12 }} /><Bar dataKey="requêtes" fill="#ff3b00" radius={[3, 3, 0, 0]} /><Bar dataKey="tokens" fill="#b9b9b9" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer> : <EmptyState icon={BarChart3} title="Aucune donnée à visualiser" detail="Les appels associés à vos projets apparaîtront ici." />}
      </div>
    </section>

    <section className="mt-8">
      <div className="mb-3 flex items-end justify-between"><div><h2 className="text-[16px] font-medium">Journal des appels</h2><p className="mt-1 text-xs text-muted">{usage.data?.total ?? 0} enregistrement(s)</p></div></div>
      <Card className="overflow-hidden">
        {usage.data?.items.length ? <>
          <div className="overflow-x-auto"><table className="w-full min-w-[880px] text-left text-xs"><thead className="border-b border-line bg-secondary/60 text-[11px] font-medium text-muted"><tr><th className="px-4 py-2.5">Modèle</th><th className="px-4 py-2.5">Fournisseur</th><th className="px-4 py-2.5">Tokens</th><th className="px-4 py-2.5">Appels outils</th><th className="px-4 py-2.5">Tâche agent</th><th className="px-4 py-2.5">Cache</th><th className="px-4 py-2.5">Latence</th><th className="px-4 py-2.5">Coût</th><th className="px-4 py-2.5">Statut</th><th className="px-4 py-2.5">Date</th></tr></thead><tbody className="divide-y divide-line">{usage.data.items.map(item => <tr key={item.id} className="hover:bg-secondary/40"><td className="px-4 py-3 font-medium">{item.model}</td><td className="px-4 py-3 capitalize text-muted">{item.provider}</td><td className="px-4 py-3 tabular-nums">{item.total_tokens.toLocaleString("fr-FR")}</td><td className="px-4 py-3 tabular-nums">{item.tool_calls_count}</td><td className="px-4 py-3 font-mono text-[10px] text-muted" title={item.agent_task_id ?? undefined}>{item.agent_task_id ? item.agent_task_id.slice(0, 8) : "—"}</td><td className="px-4 py-3">{item.cache_hit ? <StatusBadge tone="success">Hit</StatusBadge> : <span className="text-muted">—</span>}</td><td className="px-4 py-3 tabular-nums text-muted">{item.latency_ms} ms</td><td className="px-4 py-3 tabular-nums">{formatFcfa(item.customer_price)}</td><td className="px-4 py-3"><StatusBadge tone={item.status === "success" ? "success" : "danger"}>{item.status}</StatusBadge></td><td className="px-4 py-3 text-muted">{formatDate(item.created_at)}</td></tr>)}</tbody></table></div>
          <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted"><span>Page {usage.data.page} sur {Math.max(1, usage.data.pages)}</span><div className="flex gap-2"><button disabled={page <= 1} onClick={() => setPage(value => value - 1)} className="h-8 rounded-md border border-line px-3 disabled:opacity-40">Précédent</button><button disabled={page >= usage.data.pages} onClick={() => setPage(value => value + 1)} className="h-8 rounded-md border border-line px-3 disabled:opacity-40">Suivant</button></div></div>
        </> : <EmptyState title="Aucun appel pour ce filtre" detail="Essayez un autre projet ou envoyez votre premier appel API." />}
      </Card>
    </section>
  </>;
}

function Metric({ icon: Icon, label, value }: { icon: typeof BarChart3; label: string; value: string }) {
  return <div className="border-line py-4 sm:px-4 sm:[&:nth-child(even)]:border-l xl:[&:nth-child(n+2)]:border-l"><div className="flex items-center justify-between"><p className="text-xs text-muted">{label}</p><Icon size={15} className="text-muted" /></div><p className="mt-2 text-lg font-normal tabular-nums">{value}</p></div>;
}
