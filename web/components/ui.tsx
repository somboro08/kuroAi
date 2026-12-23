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

export function LoadingSkeleton({ rows = 3 }: { rows?: number }) {
  return <div role="status" aria-label="Chargement du contenu" className="space-y-4 py-2">
    {Array.from({ length: rows }, (_, index) => <div key={index} className="flex items-center gap-3">
      <Skeleton className="h-9 w-9 shrink-0 rounded-md" />
      <div className="min-w-0 flex-1 space-y-2">
        <Skeleton className="h-3 w-1/3" />
        <Skeleton className="h-2.5 w-2/3" />
      </div>
    </div>)}
  </div>;
}

export function Loading({ label = "Chargement" }: { label?: string }) {
  return <div role="status" aria-live="polite" className="flex items-center gap-2 py-12 text-sm text-muted"><LoaderCircle size={16} className="animate-spin text-accent" />{label}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#efc7c2] bg-white px-4 py-3 text-sm text-danger">
    <span>{message}</span>
    {onRetry && <button type="button" onClick={onRetry} className="rounded-md border border-line px-3 py-1.5 text-xs font-medium text-ink hover:bg-secondary">Réessayer</button>}
  </div>;
}

export function EmptyState({ title, detail, icon: Icon }: { title: string; detail?: string; icon?: React.ComponentType<{ size?: number; className?: string }> }) {
  return <div className="grid place-items-center px-5 py-12 text-center">
    {Icon && <span className="mb-3 grid h-9 w-9 place-items-center rounded-md bg-secondary text-muted"><Icon size={17} /></span>}
    <p className="text-sm font-medium text-ink">{title}</p>
    {detail && <p className="mt-1 max-w-md text-xs leading-5 text-muted">{detail}</p>}
  </div>;
}

export function StatusBadge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "success" | "warning" | "danger" }) {
  const colors = { neutral: "border-line bg-secondary text-muted", success: "border-[#cce5d6] bg-[#f3faf5] text-[#267346]", warning: "border-[#eadbb8] bg-[#fcf8ee] text-[#805a00]", danger: "border-[#efc7c2] bg-[#fff5f3] text-danger" };
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] ${colors[tone]}`}>{children}</span>;
}

export function formatFcfa(value: string | number) { return `${Number(value).toLocaleString("fr-FR", { maximumFractionDigits: 0 })} FCFA`; }
export function formatDate(value: string) { return new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }
