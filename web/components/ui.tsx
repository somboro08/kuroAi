import { LoaderCircle } from "lucide-react";

export function PageHeader({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: React.ReactNode }) {
  return <div className="mb-8 flex flex-col justify-between gap-4 border-b border-line pb-6 sm:flex-row sm:items-end">
    <div className="min-w-0">
      {eyebrow && <p className="mb-2 text-xs font-medium text-muted">{eyebrow}</p>}
      <h1 className="text-[28px] font-normal leading-tight tracking-[-0.025em] text-ink sm:text-[32px]">{title}</h1>
      {description && <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">{description}</p>}
    </div>
    {action && <div className="flex shrink-0 flex-wrap items-center gap-2">{action}</div>}
  </div>;
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <section className={`rounded-lg border border-line bg-white shadow-soft ${className}`}>{children}</section>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton ${className}`} />;
}

export function LoadingSkeleton({ rows = 3, variant = "list" }: { rows?: number; variant?: "list" | "table" | "metrics" | "wallet" }) {
  if (variant === "metrics") return <div role="status" aria-live="polite" aria-busy="true" aria-label="Chargement du contenu" className="space-y-5 py-2">
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 4 }, (_, index) => <div key={index} className="rounded-lg border border-line bg-white p-4"><Skeleton className="h-3 w-24" /><Skeleton className="mt-4 h-7 w-32" /><Skeleton className="mt-3 h-2.5 w-20" /></div>)}</div>
    <div className="rounded-lg border border-line bg-white p-4"><Skeleton className="h-4 w-40" /><Skeleton className="mt-5 h-52 w-full" /></div>
    <div className="rounded-lg border border-line bg-white p-4"><Skeleton className="h-4 w-36" />{Array.from({ length: 3 }, (_, index) => <div key={index} className="mt-4 flex gap-3"><Skeleton className="h-8 w-8" /><Skeleton className="h-3 flex-1 self-center" /><Skeleton className="h-3 w-16 self-center" /></div>)}</div>
  </div>;

  if (variant === "wallet") return <div role="status" aria-live="polite" aria-busy="true" aria-label="Chargement du portefeuille" className="grid gap-6 py-2 lg:grid-cols-[minmax(0,1.2fr)_minmax(280px,.8fr)]">
    <div className="rounded-lg border border-line bg-white p-5"><Skeleton className="h-3 w-24" /><Skeleton className="mt-4 h-10 w-48" /><Skeleton className="mt-5 h-3 w-3/4" /></div>
    <div className="rounded-lg border border-line bg-white p-5"><Skeleton className="h-4 w-36" /><Skeleton className="mt-4 h-3 w-full" /><Skeleton className="mt-2 h-3 w-4/5" /></div>
  </div>;

  if (variant === "table") return <div role="status" aria-live="polite" aria-busy="true" aria-label="Chargement du tableau" className="overflow-hidden rounded-lg border border-line bg-white">
    <div className="flex gap-5 border-b border-line bg-secondary/60 px-4 py-3">{Array.from({ length: 5 }, (_, index) => <Skeleton key={index} className="h-3 flex-1" />)}</div>
    {Array.from({ length: rows }, (_, index) => <div key={index} className="flex items-center gap-5 border-b border-line px-4 py-4 last:border-0">{Array.from({ length: 5 }, (_, cell) => <Skeleton key={cell} className={`h-3 ${cell === 0 ? "w-28" : "flex-1"}`} />)}</div>)}
  </div>;

  return <div role="status" aria-live="polite" aria-busy="true" aria-label="Chargement de la liste" className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-white">
    {Array.from({ length: rows }, (_, index) => <div key={index} className="flex items-center gap-3 px-4 py-4">
      <Skeleton className="h-9 w-9 shrink-0 rounded-md" />
      <div className="min-w-0 flex-1 space-y-2"><Skeleton className="h-3 w-1/3" /><Skeleton className="h-2.5 w-2/3" /></div>
      <Skeleton className="hidden h-3 w-20 sm:block" />
    </div>)}
  </div>;
}
export function Loading({ label = "Chargement" }: { label?: string }) {
  return <div role="status" aria-live="polite" aria-busy="true" className="flex items-center gap-2 py-12 text-sm text-muted"><LoaderCircle size={16} className="animate-spin text-accent" />{label}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#efc7c2] bg-white px-4 py-3 text-sm text-danger">
    <span>{message}</span>
    {onRetry && <button type="button" onClick={onRetry} className="rounded-md border border-line px-3 py-1.5 text-xs font-medium text-ink hover:bg-secondary">Réessayer</button>}
  </div>;
}

export function EmptyState({ title, detail, icon: Icon, action }: { title: string; detail?: string; icon?: React.ComponentType<{ size?: number; className?: string }>; action?: React.ReactNode }) {
  return <div className="grid place-items-center px-5 py-12 text-center">
    {Icon && <span className="mb-3 grid h-9 w-9 place-items-center rounded-md bg-secondary text-muted"><Icon size={17} /></span>}
    <p className="text-sm font-medium text-ink">{title}</p>
    {detail && <p className="mt-1 max-w-md text-xs leading-5 text-muted">{detail}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>;
}

export function StatusBadge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "success" | "warning" | "danger" }) {
  const colors = { neutral: "border-line bg-secondary text-muted", success: "border-[#cce5d6] bg-[#f3faf5] text-[#267346]", warning: "border-[#eadbb8] bg-[#fcf8ee] text-[#805a00]", danger: "border-[#efc7c2] bg-[#fff5f3] text-danger" };
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] ${colors[tone]}`}>{children}</span>;
}

export function formatFcfa(value: string | number) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "— FCFA";
  return `${amount.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} FCFA`;
}

export function formatDate(value: string) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "Date indisponible";
  return new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" }).format(date);
}
