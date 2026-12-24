"use client";

import { FormEvent, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, CreditCard, Plus, WalletCards } from "lucide-react";
import { api } from "@/lib/api";
import { Card, ErrorState, formatFcfa, LoadingSkeleton, PageHeader } from "@/components/ui";

export default function WalletPage() {
  const queryClient = useQueryClient();
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations });
  const [organizationId, setOrganizationId] = useState("");
  const selectedOrganizationId = organizationId || organizations.data?.[0]?.id;
  const wallet = useQuery({ queryKey: ["wallet", selectedOrganizationId], queryFn: () => api.wallet(selectedOrganizationId), enabled: organizations.isSuccess });
  const summary = useQuery({ queryKey: ["wallet-summary", selectedOrganizationId], queryFn: () => api.walletSummary(selectedOrganizationId), enabled: organizations.isSuccess });
  const [show, setShow] = useState(false);
  const [amount, setAmount] = useState("");
  const [provider, setProvider] = useState("mtn");
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const topUp = useMutation({
    mutationFn: () => api.initiateTopUp(provider, Number(amount), phone.trim(), selectedOrganizationId),
    onSuccess: result => {
      setMessage(`Demande simulée ${result.reference} créée. Aucun paiement réel n’a été initié.`);
      setShow(false);
      setAmount("");
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    },
  });

  useEffect(() => {
    if (organizationId && !organizations.data?.some(item => item.id === organizationId)) setOrganizationId("");
  }, [organizationId, organizations.data]);
  useEffect(() => {
    if (wallet.data && organizations.data?.length === 0) void queryClient.invalidateQueries({ queryKey: ["organizations"] });
  }, [organizations.data?.length, queryClient, wallet.data]);

  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setMessage(""); topUp.mutate(); }
  if (wallet.isLoading || summary.isLoading || organizations.isLoading) return <><PageHeader eyebrow="Facturation" title="Portefeuille" description="Solde prépayé de l’organisation en FCFA." /><LoadingSkeleton rows={2} variant="wallet" /></>;
  if (wallet.error || summary.error || organizations.error) return <ErrorState message="Impossible de charger le portefeuille." onRetry={() => { void wallet.refetch(); void summary.refetch(); void organizations.refetch(); }} />;
  const organization = organizations.data?.find(item => item.id === wallet.data?.organization_id);

  return <>
    <PageHeader eyebrow="Facturation" title="Portefeuille" description="Consultez le solde prépayé et les opérations d’une organisation." action={<div className="flex flex-wrap items-center gap-2"><label className="sr-only" htmlFor="wallet-organization">Organisation du portefeuille</label><select id="wallet-organization" aria-label="Organisation du portefeuille" value={selectedOrganizationId ?? ""} onChange={event => setOrganizationId(event.target.value)} className="h-9 max-w-[220px] rounded-md border border-line bg-white px-2.5 text-xs outline-none focus:border-accent">{organizations.data?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select><button onClick={() => setShow(value => !value)} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-[13px] font-medium text-white hover:bg-[#e63500]"><Plus size={15} />Simuler une recharge</button></div>} />
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(280px,.8fr)]">
      <section className="border-y border-line py-5">
        <div className="flex items-center justify-between"><div><p className="text-xs text-muted">Solde disponible</p><p className="mt-2 text-[34px] font-normal leading-tight tabular-nums">{formatFcfa(wallet.data?.available_fcfa ?? wallet.data?.balance_fcfa ?? 0)}</p></div><span className="grid h-10 w-10 place-items-center rounded-md bg-secondary text-muted"><WalletCards size={19} /></span></div>
        <p className="mt-5 text-xs text-muted">Les appels rattachés à un projet sont débités selon les règles de prix actives.</p>
      </section>
      <section className="border-y border-line py-5">
        <div className="flex items-center gap-2"><CreditCard size={16} className="text-muted" /><h2 className="text-sm font-medium">Recharges mobiles</h2></div>
        <p className="mt-2 text-xs leading-5 text-muted">MTN, Moov et Orange sont proposés en mode simulation. Aucun paiement réel n’est traité dans cette version.</p>
      </section>
    </div>

    <section className="mt-8">
      <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-medium">Activité financière</h2><span className="text-[11px] text-muted">{summary.data?.transaction_count ?? 0} opération(s)</span></div>
      <div className="grid grid-cols-2 border-y border-line sm:grid-cols-5">
        <div className="py-4 pr-3"><p className="text-xs text-muted">Total des dépôts confirmés</p><p className="mt-2 text-base font-medium tabular-nums">{formatFcfa(summary.data?.total_deposits_fcfa ?? 0)}</p></div>
        <div className="border-l border-line py-4 pl-3 sm:pl-4"><p className="text-xs text-muted">Dépenses API</p><p className="mt-2 text-base font-medium tabular-nums">{formatFcfa(summary.data?.total_usage_fcfa ?? 0)}</p></div>
        <div className="border-t border-line py-4 pr-3 sm:border-t-0 sm:border-l sm:pl-4"><p className="text-xs text-muted">Dépôts en attente</p><p className="mt-2 text-base font-medium tabular-nums">{formatFcfa(summary.data?.pending_deposits_fcfa ?? 0)}</p></div>
        <div className="border-l border-t border-line py-4 pl-3 sm:border-t-0 sm:pl-4"><p className="text-xs text-muted">Montant réservé</p><p className="mt-2 text-base font-medium tabular-nums">{formatFcfa(summary.data?.reserved_fcfa ?? wallet.data?.reserved_fcfa ?? 0)}</p></div><div className="border-l border-t border-line py-4 pl-3 sm:border-t-0 sm:pl-4"><p className="text-xs text-muted">Solde disponible</p><p className="mt-2 text-base font-medium tabular-nums">{formatFcfa(summary.data?.available_fcfa ?? wallet.data?.available_fcfa ?? 0)}</p></div>
      </div>
      <p className="mt-2 text-[11px] text-muted">Les totaux sont calculés à partir des transactions enregistrées pour cette organisation.</p>
    </section>

    {message && <p role="status" className="mt-5 rounded-md border border-[#eadbb8] bg-[#fcf8ee] px-3 py-2.5 text-xs text-[#805a00]">{message}</p>}
    {topUp.error && <p role="alert" className="mt-5 rounded-md border border-[#efc7c2] bg-[#fff5f3] px-3 py-2.5 text-xs text-danger">{topUp.error.message}</p>}

    {show && <Card className="mt-6 max-w-xl p-5">
      <h2 className="text-sm font-medium">Préparer une recharge simulée</h2>
      <form onSubmit={submit} className="mt-4 space-y-4">
        <label className="block text-xs font-medium">Opérateur<select value={provider} onChange={event => setProvider(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent"><option value="mtn">MTN MoMo</option><option value="moov">Moov Money</option><option value="orange">Orange Money</option></select></label>
        <label className="block text-xs font-medium">Montant en FCFA<input required min="1" type="number" inputMode="numeric" value={amount} onChange={event => setAmount(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent" placeholder="25000" /></label>
        <label className="block text-xs font-medium">Numéro de téléphone<input required type="tel" autoComplete="tel" value={phone} onChange={event => setPhone(event.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm outline-none focus:border-accent" placeholder="+229 ..." /></label>
        <div className="flex items-center justify-end gap-2"><button type="button" onClick={() => setShow(false)} className="h-9 rounded-md border border-line px-3 text-xs text-muted hover:bg-secondary">Annuler</button><button disabled={!amount || !phone.trim() || topUp.isPending} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3 text-xs font-medium text-white hover:bg-[#e63500] disabled:opacity-50"><ArrowDownToLine size={14} />{topUp.isPending ? "Préparation..." : "Créer la demande"}</button></div>
      </form>
    </Card>}
  </>;
}
