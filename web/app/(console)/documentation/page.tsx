import { ArrowUpRight, BookOpen, Code2, KeyRound, Layers3, Radio, WalletCards } from "lucide-react";
import { Card, PageHeader, StatusBadge } from "@/components/ui";
import { API_URL } from "@/lib/api";

const routes = [
  ["POST", "/auth/register", "Créer un compte et son espace"],
  ["POST", "/auth/login", "Obtenir un jeton JWT"],
  ["GET", "/models", "Lire le catalogue actif"],
  ["POST", "/chat/completions", "Créer une complétion compatible OpenAI"],
  ["POST", "/embeddings", "Créer des embeddings"],
  ["GET", "/usage", "Consulter le journal d’usage"],
  ["GET", "/wallet", "Lire le solde FCFA"],
];

const sample = `from kuroai import KuroAI

client = KuroAI(api_key="kuro_sk_live_...")
stream = client.chat.completions.create(
    model="gpt-5",
    messages=[{"role": "user", "content": "Bonjour"}],
    stream=True,
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="")`;

export default function DocumentationPage() {
  const docsUrl = `${API_URL.replace(/\/api\/v1\/?$/, "")}/docs`;
  return <>
    <PageHeader eyebrow="Ressources" title="Documentation" description="Références de l’API et exemples d’intégration KuroAI." action={<a href={docsUrl} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center gap-2 rounded-md border border-line bg-white px-3 text-[13px] font-medium hover:bg-secondary">Ouvrir Swagger<ArrowUpRight size={14} /></a>} />

    <section className="grid gap-8 lg:grid-cols-[minmax(0,.8fr)_minmax(0,1.2fr)]">
      <div>
        <h2 className="text-[16px] font-medium">Pour commencer</h2>
        <div className="mt-4 divide-y divide-line border-y border-line">
          <Guide icon={KeyRound} title="Authentification" text="Utilisez un JWT pour le dashboard ou une clé de projet dans l’en-tête Authorization Bearer." />
          <Guide icon={Layers3} title="Choix du modèle" text="Passez le slug du modèle dans la requête. Le routeur choisit le connecteur configuré." />
          <Guide icon={Radio} title="Streaming" text="Ajoutez stream: true pour recevoir des événements SSE avec des deltas et le marqueur [DONE]." />
          <Guide icon={WalletCards} title="Usage et facturation" text="Les logs et les règles de prix sont gérés par le backend. Les recharges mobiles sont simulées actuellement." />
        </div>
      </div>

      <div>
        <div className="flex items-center justify-between"><div><h2 className="text-[16px] font-medium">Routes principales</h2><p className="mt-1 text-xs text-muted">Base URL : {API_URL}</p></div><StatusBadge>FastAPI</StatusBadge></div>
        <Card className="mt-4 overflow-hidden">
          <div className="divide-y divide-line">{routes.map(([method, path, description]) => <div key={path} className="flex items-center gap-3 px-4 py-3"><span className={`w-11 shrink-0 rounded border px-1.5 py-1 text-center font-mono text-[9px] font-medium ${method === "POST" ? "border-[#efc7c2] bg-[#fff5f3] text-accent" : "border-line bg-secondary text-muted"}`}>{method}</span><div className="min-w-0"><p className="truncate font-mono text-[11px] text-ink">{path}</p><p className="mt-0.5 truncate text-[11px] text-muted">{description}</p></div></div>)}</div>
        </Card>
      </div>
    </section>

    <section className="mt-9">
      <div className="mb-3 flex items-center gap-2"><Code2 size={16} className="text-muted" /><h2 className="text-[16px] font-medium">Exemple Python en streaming</h2></div>
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-4 py-2.5"><span className="text-xs text-muted">SDK local · Python</span><span className="font-mono text-[10px] text-muted">chat.completions.create</span></div>
        <pre className="overflow-x-auto bg-[#f5f5f5] p-4 text-[11px] leading-6 text-ink sm:p-5 sm:text-xs"><code>{sample}</code></pre>
      </Card>
      <p className="mt-2 text-[11px] leading-5 text-muted">Le code source des SDK Python et TypeScript se trouve dans le dépôt. Leur publication PyPI/npm est distincte du déploiement de cette API.</p>
    </section>
  </>;
}

function Guide({ icon: Icon, title, text }: { icon: typeof BookOpen; title: string; text: string }) {
  return <div className="flex gap-3 py-4"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-secondary text-muted"><Icon size={15} /></span><div><h3 className="text-[13px] font-medium">{title}</h3><p className="mt-1 text-xs leading-5 text-muted">{text}</p></div></div>;
}
