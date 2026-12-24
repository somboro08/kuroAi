"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, ChevronUp, CircleAlert, LoaderCircle, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { AdminPricingItem } from "@/lib/types";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader, StatusBadge, formatFcfa } from "@/components/ui";

type Draft = { input: string; output: string; active: boolean };

function isValidAmount(value: string): boolean {
  return /^(?:\\d{1,12})(?:\\.\\d{1,6})?$/.test(value.trim());
}

function toDraft(item: AdminPricingItem): Draft {
  return {
    input: item.input_fcfa_per_million == null ? "" : String(item.input_fcfa_per_million),
    output: item.output_fcfa_per_million == null ? "" : String(item.output_fcfa_per_million),
    active: item.rule_active,
  };
}

export default function AdminPricingPage() {
  const queryClient = useQueryClient();
  const access = useQuery({ queryKey: ["admin-access"], queryFn: api.adminAccess, retry: false });
  const pricing = useQuery({ queryKey: ["admin-pricing"], queryFn: api.adminPricing, enabled: access.data?.is_admin === true, retry: false });
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>({ input: "", output: "", active: true });
  const [savedSlug, setSavedSlug] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [providerFilter, setProviderFilter] = useState("all");
  const visibleItems = useMemo(() => pricing.data?.items.filter(item => {
    const term = search.trim().toLocaleLowerCase();
    const matchesSearch = !term || `${item.display_name} ${item.model_slug} ${item.provider}`.toLocaleLowerCase().includes(term);
    return matchesSearch && (providerFilter === "all" || item.provider === providerFilter);
  }) ?? [], [pricing.data, search, providerFilter]);

  const mutation = useMutation({
    mutationFn: (payload: { slug: string; billingMode: "chat" | "embedding"; draft: Draft }) => api.updateAdminPricing(payload.slug, {
      input_fcfa_per_million: payload.draft.input,
      output_fcfa_per_million: payload.billingMode === "embedding" ? (payload.draft.output || "0") : payload.draft.output,
      active: payload.draft.active,
    }),
    onSuccess: async (_, variables) => {
      setSavedSlug(variables.slug);
      setSelected(null);
      await queryClient.invalidateQueries({ queryKey: ["admin-pricing"] });
      await queryClient.invalidateQueries({ queryKey: ["models"] });
    },
  });

  function edit(item: AdminPricingItem) {
    setSelected(item.model_slug);
    setDraft(toDraft(item));
    setSavedSlug(null);
    mutation.reset();
  }

  if (access.isLoading) return <><PageHeader eyebrow="Administration" title="Tarification" description="Gestion centralisée des tarifs modèles." /><LoadingSkeleton rows={4} /></>;
  if (access.isError) return <ErrorState message="Impossible de vérifier les droits d’administration." onRetry={() => void access.refetch()} />;
  if (!access.data?.is_admin) return <><PageHeader eyebrow="Administration" title="Accès restreint" description="Cette section est réservée aux administrateurs de la plateforme." /><Card><EmptyState icon={ShieldCheck} title="Droits insuffisants" detail="Votre compte n’est pas autorisé à gérer les tarifs de la plateforme." /></Card></>;
  if (pricing.isLoading) return <><PageHeader eyebrow="Administration" title="Tarification" description="Gestion centralisée des tarifs modèles." /><LoadingSkeleton rows={5} variant="table" /></>;
  if (pricing.isError) return <ErrorState message={pricing.error.message || "Impossible de charger les règles tarifaires."} onRetry={() => void pricing.refetch()} />;
  if (!pricing.data) return <ErrorState message="Aucune donnée de tarification reçue." onRetry={() => void pricing.refetch()} />;

  const configured = pricing.data.items.filter(item => item.pricing_configured).length;
  const activeCount = pricing.data.items.filter(item => item.model_active).length;
  const providers = Array.from(new Set(pricing.data.items.map(item => item.provider))).sort();

  return <>
    <PageHeader eyebrow="Administration de la plateforme" title="Tarification" description="Définissez les coûts d’entrée et de sortie en FCFA par million de tokens. Ces valeurs sont utilisées directement par le moteur de facturation." />
    <div className="mb-6 flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line pb-4 text-xs text-muted">
      <span><strong className="font-semibold text-ink">{configured}</strong> règles prêtes à facturer</span>
      <span><strong className="font-semibold text-ink">{activeCount}</strong> modèles actifs au catalogue</span>
      <span><strong className="font-semibold text-ink">{pricing.data.items.length}</strong> modèles référencés</span>
    </div>
    <div className="mb-4 flex items-start gap-2 border-l-2 border-[#c58a25] bg-[#fcf8ee] px-3 py-2.5 text-xs leading-5 text-[#805a00]">
      <CircleAlert size={15} className="mt-0.5 shrink-0" />
      <p>Ne saisissez que les tarifs confirmés dans les contrats ou les grilles officielles des fournisseurs, convertis en FCFA. Un tarif nul ou une règle inactive ne rend pas les appels gratuits : les appels concernés restent bloqués. Les valeurs sont appliquées immédiatement après enregistrement.</p>
    </div>
    <div className="mb-3 flex flex-col gap-2 sm:flex-row">
      <input aria-label="Rechercher un modèle" value={search} onChange={event => setSearch(event.target.value)} placeholder="Rechercher un modèle…" className="h-9 min-w-0 flex-1 rounded-md border border-line bg-white px-3 text-xs outline-none focus:border-accent" />
      <select aria-label="Filtrer par fournisseur" value={providerFilter} onChange={event => setProviderFilter(event.target.value)} className="h-9 rounded-md border border-line bg-white px-3 text-xs text-ink outline-none focus:border-accent"><option value="all">Tous les fournisseurs</option>{providers.map(provider => <option key={provider} value={provider}>{provider}</option>)}</select>
    </div>
    <Card className="overflow-hidden">
      {pricing.data.items.length === 0 ? <EmptyState title="Aucun modèle dans le catalogue" detail="Ajoutez d’abord les modèles dans le catalogue de la plateforme." /> : visibleItems.length === 0 ? <EmptyState title="Aucun résultat" detail="Modifiez la recherche ou le fournisseur sélectionné." /> : <div className="divide-y divide-line">
        {visibleItems.map(item => {
          const editing = selected === item.model_slug;
          return <div key={item.model_slug}>
            <div className="flex flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><p className="text-[13px] font-medium text-ink">{item.display_name}</p><StatusBadge>{item.provider}</StatusBadge>{item.pricing_configured ? <StatusBadge tone="success">Facturation prête</StatusBadge> : <StatusBadge tone="warning">Tarif incomplet</StatusBadge>}</div>
                <p className="mt-1 font-mono text-[10px] text-muted">{item.model_slug}</p>
                <p className="mt-1 text-[11px] text-muted">Entrée : {item.input_fcfa_per_million == null ? "Non défini" : formatFcfa(item.input_fcfa_per_million)} / million · {item.billing_mode === "embedding" ? "Sortie : non facturée" : `Sortie : ${item.output_fcfa_per_million == null ? "Non définie" : `${formatFcfa(item.output_fcfa_per_million)} / million`}`}</p>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge tone={item.model_active ? "success" : "neutral"}>{item.model_active ? "Catalogue actif" : "Catalogue inactif"}</StatusBadge>
                <button type="button" onClick={() => editing ? setSelected(null) : edit(item)} className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line px-3 text-xs font-medium text-ink hover:bg-secondary">{editing ? "Fermer" : "Configurer"}{editing ? <ChevronUp size={13} /> : <ChevronDown size={13} />}</button>
              </div>
            </div>
            {editing && <div className="border-t border-line bg-secondary/30 px-4 py-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-xs font-medium text-ink">Coût d’entrée (FCFA / 1 M tokens)<input type="number" min="0" step="0.000001" inputMode="decimal" value={draft.input} onChange={event => setDraft(current => ({ ...current, input: event.target.value }))} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm font-normal outline-none focus:border-accent" placeholder="Ex. 125.50" /></label>
                {item.billing_mode === "chat" && <label className="text-xs font-medium text-ink">Coût de sortie (FCFA / 1 M tokens)<input type="number" min="0" step="0.000001" inputMode="decimal" value={draft.output} onChange={event => setDraft(current => ({ ...current, output: event.target.value }))} className="mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm font-normal outline-none focus:border-accent" placeholder="Ex. 350.00" /></label>}
              </div>
              <label className="mt-3 flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={draft.active} onChange={event => setDraft(current => ({ ...current, active: event.target.checked }))} className="accent-[#FF3B00]" />Règle active</label>
              {mutation.isError && <p role="alert" className="mt-3 text-xs text-danger">{mutation.error.message || "Échec de l’enregistrement."}</p>}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <p className="text-[11px] text-muted">La règle concerne {item.model_slug} chez {item.provider}.</p>
                <button type="button" disabled={mutation.isPending || !isValidAmount(draft.input) || (item.billing_mode === "chat" && !isValidAmount(draft.output)) || (draft.output.trim() !== "" && !isValidAmount(draft.output))} onClick={() => mutation.mutate({ slug: item.model_slug, billingMode: item.billing_mode, draft })} className="inline-flex h-9 items-center gap-2 rounded-md bg-accent px-3.5 text-xs font-medium text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50">{mutation.isPending ? <LoaderCircle size={14} className="animate-spin" /> : <Check size={14} />}Enregistrer les tarifs</button>
              </div>
            </div>}
          </div>;
        })}
      </div>}
    </Card>
    {savedSlug && <p role="status" className="mt-3 text-xs text-[#267346]">Tarification mise à jour pour {savedSlug}.</p>}
    <p className="mt-4 text-[11px] leading-5 text-muted">Les prix affichés ici sont les paramètres de facturation KuroAI, pas une copie automatique des prix fournisseurs. Les embeddings sont facturés sur les tokens d’entrée uniquement ; le chat nécessite des tarifs d’entrée et de sortie strictement positifs.</p>
  </>;
}
