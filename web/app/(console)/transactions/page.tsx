"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowUpRight, Receipt } from "lucide-react";
import { api } from "@/lib/api";
import { Card, EmptyState, ErrorState, formatDate, formatFcfa, LoadingSkeleton, PageHeader, StatusBadge } from "@/components/ui";

export default function TransactionsPage() {
  const [page, setPage] = useState(1);
  const [organizationId, setOrganizationId] = useState("");
  const [transactionType, setTransactionType] = useState("");
  const [transactionStatus, setTransactionStatus] = useState("");
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations });
  const selectedOrganizationId = organizationId || organizations.data?.[0]?.id;
  const transactions = useQuery({ queryKey: ["transactions", page, selectedOrganizationId, transactionType, transactionStatus], queryFn: () => api.transactions(page, selectedOrganizationId, transactionType || undefined, transactionStatus || undefined), enabled: organizations.isSuccess });
  if (organizations.isLoading || transactions.isLoading) return <><PageHeader eyebrow="Facturation" title="Transactions" description="Mouvements du portefeuille de l’organisation." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (organizations.error || transactions.error) return <ErrorState message="Impossible de charger les transactions." onRetry={() => { void organizations.refetch(); void transactions.refetch(); }} />;

  return <>
    <PageHeader eyebrow="Facturation" title="Transactions" description={`${transactions.data?.total ?? 0} mouvement(s) enregistrés.`} action={<div className="flex flex-wrap gap-2"><label className="sr-only" htmlFor="transactions-organization">Organisation des transactions</label><select id="transactions-organization" aria-label="Organisation des transactions" value={selectedOrganizationId ?? ""} onChange={event => { setOrganizationId(event.target.value); setPage(1); }} className="h-9 max-w-[180px] rounded-md border border-line bg-white px-2.5 text-xs outline-none focus:border-accent">{organizations.data?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select><label className="sr-only" htmlFor="transactions-type">Type de transaction</label><select id="transactions-type" value={transactionType} onChange={event => { setTransactionType(event.target.value); setPage(1); }} className="h-9 rounded-md border border-line bg-white px-2.5 text-xs outline-none focus:border-accent"><option value="">Tous les types</option><option value="deposit">Dépôts</option><option value="api_usage">Usage API</option></select><label className="sr-only" htmlFor="transactions-status">Statut de transaction</label><select id="transactions-status" value={transactionStatus} onChange={event => { setTransactionStatus(event.target.value); setPage(1); }} className="h-9 rounded-md border border-line bg-white px-2.5 text-xs outline-none focus:border-accent"><option value="">Tous les statuts</option><option value="success">Confirmées</option><option value="pending">En attente</option><option value="failed">Échouées</option></select></div>} />
    <Card className="overflow-hidden">
      {transactions.data?.items.length ? <>
        <div className="overflow-x-auto"><table className="w-full min-w-[740px] text-left text-xs"><thead className="border-b border-line bg-secondary/60 text-[11px] font-medium text-muted"><tr><th className="px-4 py-2.5">Mouvement</th><th className="px-4 py-2.5">Opérateur</th><th className="px-4 py-2.5">Référence</th><th className="px-4 py-2.5">Montant</th><th className="px-4 py-2.5">Statut</th><th className="px-4 py-2.5">Date</th></tr></thead><tbody className="divide-y divide-line">{transactions.data.items.map(item => {
          const isDeposit = item.type === "deposit";
          const isRefund = item.type === "refund";
          return <tr key={item.id} className="hover:bg-secondary/40"><td className="px-4 py-3"><span className="inline-flex items-center gap-2 font-medium">{isDeposit || isRefund ? <ArrowDownLeft size={14} className="text-[#267346]" /> : <ArrowUpRight size={14} className="text-muted" />}{isDeposit ? "Dépôt" : isRefund ? "Remboursement" : "Usage API"}</span></td><td className="px-4 py-3 capitalize text-muted">{item.provider}</td><td className="px-4 py-3 font-mono text-[10px] text-muted">{item.reference}</td><td className={`px-4 py-3 tabular-nums ${isDeposit || isRefund ? "text-[#267346]" : "text-ink"}`}>{isDeposit || isRefund ? "+" : "−"}{formatFcfa(item.amount_fcfa)}</td><td className="px-4 py-3"><StatusBadge tone={item.status === "success" ? "success" : item.status === "pending" ? "warning" : "danger"}>{item.status}</StatusBadge></td><td className="px-4 py-3 text-muted">{formatDate(item.created_at)}</td></tr>;
        })}</tbody></table></div>
        <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted"><span>Page {transactions.data.page} sur {Math.max(1, transactions.data.pages)}</span><div className="flex gap-2"><button disabled={page <= 1} onClick={() => setPage(value => value - 1)} className="h-8 rounded-md border border-line px-3 disabled:opacity-40">Précédent</button><button disabled={page >= transactions.data.pages} onClick={() => setPage(value => value + 1)} className="h-8 rounded-md border border-line px-3 disabled:opacity-40">Suivant</button></div></div>
      </> : <EmptyState icon={Receipt} title="Aucune transaction" detail="Les dépôts et débits apparaîtront ici." />}
    </Card>
  </>;
}
