"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowRight, BarChart3, Coins, Gauge, Layers3 } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, formatFcfa, formatDate, LoadingSkeleton, PageHeader } from "@/components/ui";

export default function DashboardPage() {
  const wallet = useQuery({ queryKey: ["wallet"], queryFn: () => api.wallet() });
  const summary = useQuery({ queryKey: ["usage-summary"], queryFn: () => api.usageSummary() });
  const usage = useQuery({ queryKey: ["usage", 1], queryFn: () => api.usage(1) });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations });
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  const loading = wallet.isLoading || summary.isLoading || usage.isLoading || organizations.isLoading || projects.isLoading;
  if (loading) return <><PageHeader eyebrow="Espace de travail" title="Accueil" description="Vue synthétique de votre activité KuroAI." /><LoadingSkeleton rows={5} variant="metrics" /></>;
  if (wallet.error || summary.error || usage.error || organizations.error || projects.error) return <ErrorState message="Certaines données du dashboard n’ont pas pu être chargées." onRetry={() => { void wallet.refetch(); void summary.refetch(); void usage.refetch(); void organizations.refetch(); void projects.refetch(); }} />;

  const walletOrganization = organizations.data?.find(item => item.id === wallet.data?.organization_id);
  const chartData = [...(usage.data?.items ?? [])].reverse().map((item, index) => ({ label: `#${index + 1}`, tokens: item.total_tokens }));
  const stats = [
    { label: "Solde du portefeuille", value: formatFcfa(wallet.data?.balance_fcfa ?? 0), note: walletOrganization?.name ?? "Organisation", icon: Coins },
    { label: "Requêtes traitées", value: (summary.data?.request_count ?? 0).toLocaleString("fr-FR"), note: "Depuis la création", icon: Activity },
    { label: "Tokens consommés", value: (summary.data?.total_tokens ?? 0).toLocaleString("fr-FR"), note: "Entrée et sortie", icon: Layers3 },
    { label: "Latence moyenne", value: `${Math.round(summary.data?.average_latency_ms ?? 0)} ms`, note: "Tous les modèles", icon: Gauge },
  ];

  return <>
    <PageHeader eyebrow="Espace de travail" title="Accueil" description="Vue synthétique de votre activité KuroAI." action={<Link href="/projects" className="inline-flex h-9 items-center gap-2 rounded-md border border-line bg-white px-3 text-[13px] font-medium hover:bg-secondary"><Layers3 size={15} />Gérer les projets</Link>} />

    <section aria-label="Indicateurs d’usage" className="grid border-y border-line sm:grid-cols-2 xl:grid-cols-4">
      {stats.map(({ label, value, note, icon: Icon }, index) => <div key={label} className={`border-line py-4 sm:px-4 ${index % 2 ? "sm:border-l" : ""} ${index >= 2 ? "sm:border-t xl:border-t-0" : ""} ${index > 0 ? "xl:border-l" : ""}`}>
        <div className="flex items-center justify-between"><p className="text-xs text-muted">{label}</p><Icon size={15} className="text-muted" /></div>
        <p className="mt-2 text-[22px] font-normal leading-7 text-ink">{value}</p><p className="mt-1 truncate text-[11px] text-muted">{note}</p>
      </div>)}
    </section>

    <div className="mt-8 grid gap-9 xl:grid-cols-[minmax(0,1.5fr)_minmax(260px,.8fr)]">
      <section className="min-w-0">
        <div className="flex items-start justify-between gap-3"><div><h2 className="text-[16px] font-medium">Consommation récente</h2><p className="mt-1 text-xs text-muted">Tokens par appel enregistré · 50 derniers appels</p></div><Link href="/usage" className="inline-flex shrink-0 items-center gap-1 text-xs text-muted hover:text-accent">Détails<ArrowRight size={13} /></Link></div>
        <div className="mt-5 h-[250px] border-b border-line pb-2">
          {chartData.length ? <ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}><CartesianGrid stroke="#e6e6e6" vertical={false} /><XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: "#767676", fontSize: 11 }} minTickGap={24} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "#767676", fontSize: 11 }} /><Tooltip contentStyle={{ background: "#fff", border: "1px solid #e6e6e6", borderRadius: 6, color: "#353535", fontSize: 12 }} /><Area type="monotone" dataKey="tokens" name="Tokens" stroke="#ff3b00" fill="#fff0eb" strokeWidth={1.8} /></AreaChart></ResponsiveContainer> : <EmptyState icon={BarChart3} title="Pas encore de données" detail="Les appels effectués avec une clé de projet apparaîtront ici." />}
        </div>
      </section>

      <section>
        <div className="flex items-start justify-between"><div><h2 className="text-[16px] font-medium">Activité par fournisseur</h2><p className="mt-1 text-xs text-muted">Répartition des requêtes suivies</p></div><BarChart3 size={16} className="text-muted" /></div>
        <div className="mt-5 divide-y divide-line border-y border-line">
          {Object.entries(summary.data?.by_provider ?? {}).map(([provider, item]) => <div key={provider} className="py-3"><div className="flex items-center justify-between text-xs"><span className="capitalize">{provider}</span><span className="text-muted">{item.request_count}</span></div><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-secondary"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, item.request_count / Math.max(1, summary.data?.request_count ?? 1) * 100)}%` }} /></div></div>)}
          {!Object.keys(summary.data?.by_provider ?? {}).length && <p className="py-5 text-xs text-muted">Aucun appel enregistré pour le moment.</p>}
        </div>
        <div className="mt-5 flex items-center justify-between text-xs"><span className="text-muted">Projets actifs dans l’espace</span><span className="font-medium">{projects.data?.length ?? 0}</span></div>
      </section>
    </div>

    <section className="mt-9">
      <div className="mb-3 flex items-center justify-between"><h2 className="text-[16px] font-medium">Derniers appels</h2><Link href="/usage" className="inline-flex items-center gap-1 text-xs text-muted hover:text-accent">Tout voir<ArrowRight size={13} /></Link></div>
      <Card className="overflow-hidden">
        {usage.data?.items.length ? <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-xs"><thead className="border-b border-line bg-secondary/60 text-[11px] font-medium text-muted"><tr><th className="px-4 py-2.5">Modèle</th><th className="px-4 py-2.5">Fournisseur</th><th className="px-4 py-2.5">Tokens</th><th className="px-4 py-2.5">Latence</th><th className="px-4 py-2.5">Statut</th><th className="px-4 py-2.5">Date</th></tr></thead><tbody className="divide-y divide-line">{usage.data.items.slice(0, 6).map(item => <tr key={item.id} className="hover:bg-secondary/40"><td className="px-4 py-3 font-medium">{item.model}</td><td className="px-4 py-3 capitalize text-muted">{item.provider}</td><td className="px-4 py-3 tabular-nums">{item.total_tokens.toLocaleString("fr-FR")}</td><td className="px-4 py-3 tabular-nums text-muted">{item.latency_ms} ms</td><td className="px-4 py-3"><span className={`rounded-full px-2 py-0.5 text-[10px] ${item.status === "success" ? "bg-[#f3faf5] text-[#267346]" : "bg-[#fff5f3] text-danger"}`}>{item.status}</span></td><td className="px-4 py-3 text-muted">{formatDate(item.created_at)}</td></tr>)}</tbody></table></div> : <EmptyState icon={Activity} title="Aucune requête pour le moment" detail="Créez un projet et une clé API pour commencer à envoyer des appels." />}
      </Card>
    </section>
  </>;
}
