"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, BookOpen, Boxes, Building2, CreditCard, KeyRound, LayoutDashboard, LogOut, Menu, Receipt, X, Zap, FolderKanban, Settings, SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";

const groups = [
  { label: "Vue générale", items: [
    { href: "/dashboard", label: "Accueil", icon: LayoutDashboard },
    { href: "/projects", label: "Projets", icon: FolderKanban },
    { href: "/usage", label: "Consommation", icon: BarChart3 },
    { href: "/models", label: "Modèles", icon: Boxes },
  ] },
  { label: "Gestion", items: [
    { href: "/organizations", label: "Organisations", icon: Building2 },
    { href: "/wallet", label: "Portefeuille", icon: CreditCard },
    { href: "/transactions", label: "Transactions", icon: Receipt },
    { href: "/api-keys", label: "Clés API", icon: KeyRound },
  ] },
];

const pageNames: Record<string, string> = {
  dashboard: "Accueil", projects: "Projets", usage: "Consommation", models: "Modèles", admin: "Administration",
  organizations: "Organisations", wallet: "Portefeuille", transactions: "Transactions", "api-keys": "Clés API", documentation: "Documentation",
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false });
  const health = useQuery({ queryKey: ["api-health"], queryFn: api.health, staleTime: 15_000, retry: false, refetchInterval: 30_000 });
  const adminAccess = useQuery({ queryKey: ["admin-access"], queryFn: api.adminAccess, retry: false });

  useEffect(() => {
    if (!localStorage.getItem("kuroai_token")) router.replace("/login");
  }, [router]);

  useEffect(() => { setOpen(false); }, [pathname]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previousOverflow; };
  }, [open]);

  function logout() {
    localStorage.removeItem("kuroai_token");
    queryClient.clear();
    router.push("/login");
  }

  return <div className="min-h-screen bg-canvas">
    <aside id="kuroai-sidebar" aria-label="Navigation principale" className={`fixed inset-y-0 left-0 z-40 flex w-[232px] flex-col border-r border-line bg-white px-3 py-4 transition-transform duration-[180ms] ease-out lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
      <div className="flex h-10 items-center justify-between px-2">
        <Link href="/dashboard" onClick={() => setOpen(false)} className="flex items-center gap-2.5 text-[15px] font-medium text-ink">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-accent text-white"><Zap size={14} fill="currentColor" /></span>KuroAI
        </Link>
        <button className="grid h-8 w-8 place-items-center rounded-md text-muted hover:bg-secondary lg:hidden" onClick={() => setOpen(false)} aria-label="Fermer le menu"><X size={17} /></button>
      </div>

      <div className="mt-8 space-y-6">
        {groups.map(group => <div key={group.label}>
          <p className="px-2 pb-2 text-[11px] font-medium text-muted">{group.label}</p>
          <nav aria-label={group.label} className="space-y-0.5">
            {group.items.map(({ href, label, icon: Icon }) => {
              const active = pathname === href || pathname.startsWith(`${href}/`);
              return <Link key={href} href={href} aria-current={active ? "page" : undefined} onClick={() => setOpen(false)} className={`flex h-9 items-center gap-2.5 rounded-md px-2.5 text-[13px] ${active ? "bg-[#fff0eb] font-medium text-accent" : "text-muted hover:bg-secondary hover:text-ink"}`}>
                <Icon size={16} strokeWidth={1.8} />{label}
              </Link>;
            })}
          </nav>
        </div>)}
      </div>

      <div className="mt-auto space-y-1 border-t border-line pt-3">
        {adminAccess.data?.is_admin && <><Link href="/admin/models" onClick={() => setOpen(false)} className={`flex h-9 items-center gap-2.5 rounded-md px-2.5 text-[13px] ${pathname === "/admin/models" ? "bg-[#fff0eb] font-medium text-accent" : "text-muted hover:bg-secondary hover:text-ink"}`}><Boxes size={16} />Catalogue admin</Link><Link href="/admin/pricing" onClick={() => setOpen(false)} className={`flex h-9 items-center gap-2.5 rounded-md px-2.5 text-[13px] ${pathname === "/admin/pricing" ? "bg-[#fff0eb] font-medium text-accent" : "text-muted hover:bg-secondary hover:text-ink"}`}><Settings size={16} />Tarification</Link></>}
        <Link href="/documentation" onClick={() => setOpen(false)} className={`flex h-9 items-center gap-2.5 rounded-md px-2.5 text-[13px] ${pathname === "/documentation" ? "bg-secondary text-ink" : "text-muted hover:bg-secondary hover:text-ink"}`}><BookOpen size={16} />Documentation</Link>
        <button onClick={logout} className="flex h-9 w-full items-center gap-2.5 rounded-md px-2.5 text-left text-[13px] text-muted hover:bg-secondary hover:text-danger"><LogOut size={16} />Déconnexion</button>
        <div className="mt-3 flex items-center gap-2.5 border-t border-line px-2 pt-3">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-secondary text-[11px] font-medium text-ink">{me.data?.fullname.split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase() || "KA"}</div>
          <div className="min-w-0"><p className="truncate text-xs font-medium text-ink">{me.data?.fullname || "Votre compte"}</p><p className="truncate text-[11px] text-muted">{me.data?.email || "KuroAI"}</p></div>
        </div>
      </div>
    </aside>

    {open && <button aria-label="Fermer le menu" className="fixed inset-0 z-30 bg-[#353535]/20 lg:hidden" onClick={() => setOpen(false)} />}
    <div className="min-h-screen lg:pl-[232px]">
      <a href="#main-content" className="absolute left-4 top-2 z-[60] -translate-y-20 rounded-md bg-white px-3 py-2 text-xs font-medium text-ink shadow-soft transition-transform focus:translate-y-0">Aller au contenu</a>
      <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-white/95 px-4 backdrop-blur-sm sm:px-6 lg:px-8">
        <button onClick={() => setOpen(true)} aria-expanded={open} aria-controls="kuroai-sidebar" className="grid h-8 w-8 place-items-center rounded-md text-muted hover:bg-secondary lg:hidden" aria-label="Ouvrir le menu"><Menu size={18} /></button>
        <div className="text-[13px] text-muted"><span className="hidden sm:inline">Console</span><span className="hidden px-2 text-line sm:inline">/</span><span className="text-ink">{pageNames[pathname.split("/")[1]] || "KuroAI"}</span></div>
        <div className="ml-auto flex items-center gap-2 text-[11px] text-muted" role="status" aria-live="polite" aria-label={["ok", "ready", "healthy"].includes(health.data?.status || "") ? "API connectée" : health.isError ? "API indisponible" : "Vérification de l’API"}>
          <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${["ok", "ready", "healthy"].includes(health.data?.status || "") ? "bg-[#3b8f5a]" : health.isError ? "bg-danger" : "bg-[#c8a34a]"}`} />
          <span className="hidden sm:inline">{["ok", "ready", "healthy"].includes(health.data?.status || "") ? "API connectée" : health.isError ? "API indisponible" : "Vérification de l’API"}</span>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="page-enter mx-auto max-w-[1320px] px-4 py-6 outline-none focus-visible:outline-none sm:px-6 sm:py-8 lg:px-9">{children}</main>
    </div>
  </div>;
}
