"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, BookOpen, Boxes, CreditCard, KeyRound, LayoutDashboard, LogOut, Menu, Receipt, X, Zap } from "lucide-react";
import { useEffect, useState } from "react";

const primary = [
  { href: "/dashboard", label: "Vue d’ensemble", icon: LayoutDashboard },
  { href: "/usage", label: "Usage analytics", icon: BarChart3 },
  { href: "/models", label: "Modèles", icon: Boxes },
];
const finance = [
  { href: "/wallet", label: "Wallet", icon: CreditCard },
  { href: "/transactions", label: "Transactions", icon: Receipt },
  { href: "/api-keys", label: "Clés API", icon: KeyRound },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  useEffect(() => { if (!localStorage.getItem("kuroai_token")) router.replace("/login"); }, [router]);
  function logout() { localStorage.removeItem("kuroai_token"); router.push("/login"); }
  const links = (items: typeof primary) => items.map(({ href, label, icon: Icon }) => {
    const active = pathname === href || pathname.startsWith(`${href}/`);
    return <Link key={href} href={href} onClick={() => setOpen(false)} className={`flex items-center gap-3 rounded-md px-3 py-2.5 text-sm transition ${active ? "bg-cyan/10 text-cyan" : "text-muted hover:bg-white/[.04] hover:text-white"}`}><Icon size={17} strokeWidth={1.8} />{label}</Link>;
  });
  return <div className="min-h-screen bg-ink">
    <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-line bg-[#0c111a] px-4 py-5 transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
      <div className="flex items-center justify-between px-2"><Link href="/dashboard" className="flex items-center gap-2.5 font-semibold tracking-tight"><span className="grid h-8 w-8 place-items-center rounded-md bg-cyan text-ink"><Zap size={17} fill="currentColor" /></span><span className="text-lg">Kuro<span className="text-cyan">AI</span></span></Link><button className="text-muted lg:hidden" onClick={() => setOpen(false)} aria-label="Fermer le menu"><X size={19} /></button></div>
      <div className="mt-10"><p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[.18em] text-muted/70">Workspace</p><nav className="space-y-1">{links(primary)}</nav></div>
      <div className="mt-8"><p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[.18em] text-muted/70">Gestion</p><nav className="space-y-1">{links(finance)}</nav></div>
      <div className="mt-auto space-y-1"><Link href="/documentation" className="flex items-center gap-3 rounded-md px-3 py-2.5 text-sm text-muted hover:bg-white/[.04] hover:text-white"><BookOpen size={17} />Documentation</Link><button onClick={logout} className="flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-sm text-muted hover:bg-white/[.04] hover:text-danger"><LogOut size={17} />Déconnexion</button><div className="mt-4 flex items-center gap-3 border-t border-line px-3 pt-4"><div className="grid h-8 w-8 place-items-center rounded-full bg-[#253142] text-xs font-semibold text-cyan">KA</div><div className="min-w-0"><p className="truncate text-xs font-medium">KuroAI Admin</p><p className="truncate text-[11px] text-muted">Workspace principal</p></div></div></div>
    </aside>
    {open && <button aria-label="Fermer le menu" className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}
    <main className="min-h-screen lg:pl-64"><header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-line/80 bg-ink/90 px-5 backdrop-blur lg:px-9"><button onClick={() => setOpen(true)} className="text-muted lg:hidden" aria-label="Ouvrir le menu"><Menu size={21} /></button><div className="hidden text-sm text-muted lg:block">Console <span className="px-2 text-line">/</span><span className="text-white">{pathname === "/dashboard" ? "Vue d’ensemble" : pathname.replace("/", "").replaceAll("-", " ")}</span></div><div className="ml-auto flex items-center gap-4"><span className="hidden items-center gap-2 text-xs text-muted sm:flex"><span className="h-2 w-2 rounded-full bg-cyan shadow-[0_0_8px_#53d6c7]" />API opérationnelle</span><div className="h-7 w-px bg-line" /><button onClick={logout} className="grid h-8 w-8 place-items-center rounded-full bg-[#253142] text-xs font-semibold text-cyan" aria-label="Se déconnecter">KA</button></div></header><div className="mx-auto max-w-[1480px] px-5 py-7 lg:px-9">{children}</div></main>
  </div>;
}
