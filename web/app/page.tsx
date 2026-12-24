"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowDownRight, ArrowRight, Check, ChevronRight, Copy, ExternalLink, Layers3, LockKeyhole, Menu, Radio, WalletCards, X, Zap } from "lucide-react";
import { API_URL } from "@/lib/api";

const pythonCode = `from kuroai import KuroAI

client = KuroAI(api_key="kuro_sk_live_...")
stream = client.chat.completions.create(
    model="gpt-5",
    messages=[{"role": "user", "content": "Bonjour"}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="")`;

const typescriptCode = `import { KuroAI } from "@kuroai/sdk";

const client = new KuroAI({ apiKey: "kuro_sk_live_..." });
const stream = await client.chat.completions.create({
  model: "gpt-5",
  messages: [{ role: "user", content: "Bonjour" }],
  stream: true,
});
for await (const chunk of stream) {
  process.stdout.write(chunk.choices[0].delta.content ?? "");
}`;

const providers = [
  { name: "OpenAI", mark: "O" },
  { name: "Anthropic", mark: "A" },
  { name: "Gemini", mark: "G" },
];

export default function Home() {
  const [language, setLanguage] = useState<"Python" | "TypeScript">("Python");
  const [menuOpen, setMenuOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const code = language === "Python" ? pythonCode : typescriptCode;
  const docsUrl = `${API_URL.replace(/\/api\/v1\/?$/, "")}/docs`;

  async function copyCode() {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1400);
  }

  return <div className="min-h-screen bg-canvas text-ink">
    <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur-sm">
      <nav aria-label="Navigation principale" className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 lg:px-8">
        <Link href="/" className="flex items-center gap-2.5 text-[17px] font-medium" aria-label="KuroAI, accueil">
          <span className="grid h-8 w-8 place-items-center rounded-md bg-accent text-white"><Zap size={16} fill="currentColor" /></span>KuroAI
        </Link>
        <div className="hidden items-center gap-7 text-[13px] text-muted md:flex">
          <a className="hover:text-ink" href="#produit">Produit</a>
          <a className="hover:text-ink" href="#modeles">Modèles</a>
          <a className="hover:text-ink" href="#tarifs">Tarification</a>
          <a className="hover:text-ink" href={docsUrl} target="_blank" rel="noreferrer">Documentation</a>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={() => setMenuOpen(value => !value)} className="grid h-9 w-9 place-items-center rounded-md border border-line text-muted hover:bg-secondary md:hidden" aria-label={menuOpen ? "Fermer le menu" : "Ouvrir le menu"}>{menuOpen ? <X size={16} /> : <Menu size={16} />}</button>
          <Link href="/login" className="hidden rounded-md px-3 py-2 text-[13px] text-muted hover:bg-secondary hover:text-ink sm:inline-flex">Connexion</Link>
          <Link href="/register" className="inline-flex h-9 items-center gap-1.5 rounded-md bg-accent px-3.5 text-[13px] font-medium text-white hover:bg-[#e63500]">Créer un compte<ArrowRight size={14} /></Link>
        </div>
      </nav>
      {menuOpen && <div className="grid gap-1 border-t border-line bg-white px-5 py-3 text-[13px] text-muted md:hidden"><a href="#produit" onClick={() => setMenuOpen(false)} className="rounded px-2 py-2 hover:bg-secondary">Produit</a><a href="#modeles" onClick={() => setMenuOpen(false)} className="rounded px-2 py-2 hover:bg-secondary">Modèles</a><a href="#tarifs" onClick={() => setMenuOpen(false)} className="rounded px-2 py-2 hover:bg-secondary">Tarification</a><a href={docsUrl} target="_blank" rel="noreferrer" onClick={() => setMenuOpen(false)} className="rounded px-2 py-2 hover:bg-secondary">Documentation</a><Link href="/login" onClick={() => setMenuOpen(false)} className="rounded px-2 py-2 hover:bg-secondary">Connexion</Link></div>}
    </header>

    <main>
      <section className="mx-auto max-w-7xl px-5 pb-14 pt-16 sm:pt-20 lg:px-8 lg:pb-16 lg:pt-24">
        <div className="max-w-3xl">
          <p className="mb-5 inline-flex items-center gap-2 text-xs font-medium text-muted"><span className="h-1.5 w-1.5 rounded-full bg-accent" />Infrastructure API pour développeurs</p>
          <h1 className="max-w-[760px] text-[32px] font-normal leading-[1.18]">KuroAI, une API pour vos modèles d’intelligence artificielle.</h1>
          <p className="mt-5 max-w-2xl text-base leading-7 text-muted">Intégrez plusieurs fournisseurs derrière un contrat simple. Gérez vos clés, vos projets et votre consommation depuis un seul espace.</p>
          <div className="mt-7 flex flex-wrap items-center gap-3">
            <Link href="/register" className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-[13px] font-medium text-white hover:bg-[#e63500]">Créer un compte<ArrowRight size={15} /></Link>
            <a href={docsUrl} target="_blank" rel="noreferrer" className="inline-flex h-10 items-center gap-2 rounded-md border border-line bg-white px-4 text-[13px] font-medium hover:bg-secondary">Voir l’API<ChevronRight size={15} /></a>
          </div>
        </div>

        <div id="demo" className="mt-12 max-w-5xl overflow-hidden rounded-xl border border-[#303030] bg-[#1c1c1c] text-[#ededed] shadow-[0_1px_2px_rgba(0,0,0,.04)]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-4 py-3 sm:px-5">
            <div className="flex items-center gap-2.5"><span className="grid h-6 w-6 place-items-center rounded bg-white/10 text-[#ff6a3d]"><Radio size={13} /></span><span className="text-xs font-medium">Streaming de chat</span><span className="hidden rounded border border-white/10 px-1.5 py-0.5 font-mono text-[10px] text-[#a3a3a3] sm:inline">POST /api/v1/chat/completions</span></div>
            <div className="flex items-center gap-1 rounded-md bg-white/[.06] p-0.5" role="tablist" aria-label="Langage du code">
              {(["Python", "TypeScript"] as const).map(item => <button key={item} role="tab" aria-selected={language === item} onClick={() => setLanguage(item)} className={`rounded px-2.5 py-1 text-[11px] ${language === item ? "bg-white/15 text-white" : "text-[#aaa] hover:text-white"}`}>{item}</button>)}
              <button onClick={copyCode} className="ml-1 grid h-6 w-7 place-items-center rounded text-[#aaa] hover:bg-white/10 hover:text-white" aria-label="Copier le code" title="Copier le code">{copied ? <Check size={13} /> : <Copy size={13} />}</button>
            </div>
          </div>
          <pre className="overflow-x-auto px-4 py-5 text-[11px] leading-[1.8] sm:px-6 sm:py-6 sm:text-[12px]"><code>{code}</code></pre>
          <div className="flex items-center justify-between border-t border-white/10 px-4 py-2.5 text-[10px] text-[#a3a3a3] sm:px-5"><span>SDK KuroAI · {language}</span><span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full bg-[#69b98c]" />SSE</span></div>
        </div>
      </section>

      <section id="modeles" className="border-y border-line bg-white">
        <div className="mx-auto grid max-w-7xl gap-8 px-5 py-10 md:grid-cols-[1fr_1.4fr] md:items-center lg:px-8">
          <div><p className="text-xs font-medium text-muted">Une interface, plusieurs providers</p><h2 className="mt-2 text-xl font-normal">Gardez votre application indépendante du fournisseur.</h2></div>
          <div className="flex flex-wrap gap-2.5">
            {providers.map(provider => <div key={provider.name} className="flex items-center gap-2.5 rounded-lg border border-line bg-white px-3.5 py-2.5"><span className="grid h-7 w-7 place-items-center rounded-md bg-secondary text-xs font-medium">{provider.mark}</span><span className="text-[13px] font-medium">{provider.name}</span><span className="ml-1 rounded-full border border-line px-2 py-0.5 text-[10px] text-muted">Connecteur</span></div>)}
            <p className="basis-full text-[11px] text-muted">Les clés fournisseur doivent être configurées sur l’instance KuroAI.</p>
          </div>
        </div>
      </section>

      <section id="produit" className="mx-auto max-w-7xl px-5 py-16 lg:px-8 lg:py-20">
        <div className="max-w-xl"><p className="text-xs font-medium text-accent">La plateforme</p><h2 className="mt-2 text-[28px] font-normal leading-tight">Tout ce qu’il faut pour opérer une API IA.</h2><p className="mt-3 text-sm leading-6 text-muted">Une couche d’accès commune, avec visibilité sur l’activité et les ressources de votre équipe.</p></div>
        <div className="mt-10 grid border-y border-line sm:grid-cols-2 lg:grid-cols-3">
          <Feature icon={Layers3} title="API unifiée" text="Format de chat compatible OpenAI, routé vers le modèle sélectionné." />
          <Feature icon={LockKeyhole} title="Clés et projets" text="Créez des projets et des clés API dédiées depuis votre espace." />
          <Feature icon={Radio} title="Réponses en streaming" text="Recevez les fragments de texte via Server-Sent Events." />
          <Feature icon={WalletCards} title="Usage et portefeuille" text="Suivez les tokens, les coûts et un solde prépayé en FCFA." />
          <Feature icon={Zap} title="Catalogue de modèles" text="Consultez les modèles actifs fournis par l’API, sans liste dupliquée dans le dashboard." />
          <Feature icon={ArrowDownRight} title="SDK développeur" text="SDK Python et TypeScript inclus dans le dépôt KuroAI. Publication publique à venir." />
        </div>
      </section>

      <section className="border-y border-line bg-white">
        <div className="mx-auto grid max-w-7xl gap-8 px-5 py-14 md:grid-cols-[.8fr_1.2fr] md:items-start lg:px-8 lg:py-16">
          <div><p className="text-xs font-medium text-muted">Cas d’usage</p><h2 className="mt-2 text-2xl font-normal">De l’expérimentation à la production.</h2></div>
          <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {["Assistants intégrés à vos produits", "Automatisation de tâches", "Analyse et synthèse documentaire", "Agents connectés à vos services"].map(item => <div key={item} className="flex items-start gap-3 border-b border-line pb-4 text-[13px]"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />{item}</div>)}
            <p className="text-[11px] leading-5 text-muted sm:col-span-2">Ces exemples décrivent des usages possibles de l’API ; KuroAI ne fournit pas ces applications clés en main.</p>
          </div>
        </div>
      </section>

      <section id="tarifs" className="mx-auto max-w-7xl px-5 py-16 lg:px-8 lg:py-20">
        <div className="grid gap-8 md:grid-cols-[1fr_1fr] md:items-center">
          <div><p className="text-xs font-medium text-accent">Facturation</p><h2 className="mt-2 text-[28px] font-normal">Un portefeuille prépayé en FCFA.</h2><p className="mt-3 max-w-lg text-sm leading-6 text-muted">Les appels associés à un projet sont facturés selon les règles de prix actives du catalogue. Les tarifs sont définis côté serveur en FCFA par million de tokens ; aucun prix n’est inventé ou appliqué par défaut.</p></div>
          <div className="border-l-2 border-accent pl-5"><p className="text-sm font-medium">Paiement mobile</p><p className="mt-2 text-sm leading-6 text-muted">L’initiation de recharge est simulée pour le moment. Les intégrations de paiement et la confirmation opérateur restent à finaliser.</p></div>
        </div>
      </section>

      <section className="border-y border-line bg-[#f5f5f5]">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-12 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div><h2 className="text-2xl font-normal">Prêt à connecter votre premier modèle ?</h2><p className="mt-2 text-sm text-muted">Créez un compte et configurez votre espace KuroAI.</p></div>
          <Link href="/register" className="inline-flex h-10 w-fit items-center gap-2 rounded-md bg-accent px-4 text-[13px] font-medium text-white hover:bg-[#e63500]">Créer un compte<ArrowRight size={15} /></Link>
        </div>
      </section>
    </main>

    <footer className="bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-7 text-xs text-muted sm:flex-row sm:items-center sm:justify-between lg:px-8">
        <Link href="/" className="flex items-center gap-2 font-medium text-ink"><span className="grid h-6 w-6 place-items-center rounded bg-accent text-white"><Zap size={12} fill="currentColor" /></span>KuroAI</Link>
        <div className="flex flex-wrap gap-x-5 gap-y-2"><Link href="/login" className="hover:text-ink">Connexion</Link><Link href="/register" className="hover:text-ink">Créer un compte</Link><a href={docsUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:text-ink">Documentation<ExternalLink size={11} /></a></div>
        <span>Infrastructure IA · FCFA</span>
      </div>
    </footer>
  </div>;
}

function Feature({ icon: Icon, title, text }: { icon: typeof Layers3; title: string; text: string }) {
  return <div className="flex gap-3 border-b border-line px-1 py-5 sm:odd:border-r sm:odd:pr-6 sm:even:pl-6 lg:border-r lg:px-5 lg:odd:pr-5 lg:even:pl-5 lg:[&:nth-child(3n)]:border-r-0"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-secondary text-muted"><Icon size={15} /></span><div><h3 className="text-[14px] font-medium">{title}</h3><p className="mt-1.5 text-[12px] leading-5 text-muted">{text}</p></div></div>;
}
