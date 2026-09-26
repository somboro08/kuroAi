import { LoaderCircle } from "lucide-react";

export function PageHeader({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: React.ReactNode }) { return <div className="mb-8 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div>{eyebrow && <p className="mb-2 text-[11px] font-semibold uppercase tracking-[.18em] text-cyan">{eyebrow}</p>}<h1 className="text-2xl font-semibold tracking-tight text-white lg:text-3xl">{title}</h1>{description && <p className="mt-2 max-w-2xl text-sm text-muted">{description}</p>}</div>{action}</div>; }
export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) { return <section className={`rounded-lg border border-line bg-panel ${className}`}>{children}</section>; }
export function Loading({ label = "Chargement" }: { label?: string }) { return <div className="flex items-center gap-2 py-12 text-sm text-muted"><LoaderCircle size={16} className="animate-spin" />{label}</div>; }
export function ErrorState({ message }: { message: string }) { return <div className="rounded-md border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">{message}</div>; }
export function formatFcfa(value: string | number) { return `${Number(value).toLocaleString("fr-FR", { maximumFractionDigits: 0 })} FCFA`; }
export function formatDate(value: string) { return new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }
