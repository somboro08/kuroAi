import Link from "next/link";
import { Zap } from "lucide-react";

export function AuthLayout({ eyebrow, title, description, children, footer }: { eyebrow: string; title: string; description: string; children: React.ReactNode; footer: React.ReactNode }) {
  return <main className="grid min-h-screen place-items-center bg-canvas px-4 py-10">
    <div className="w-full max-w-[400px]">
      <Link href="/" className="mb-8 inline-flex items-center gap-2.5 text-[15px] font-medium text-ink"><span className="grid h-7 w-7 place-items-center rounded-md bg-accent text-white"><Zap size={14} fill="currentColor" /></span>KuroAI</Link>
      <section className="rounded-lg border border-line bg-white p-6 sm:p-7">
        <p className="text-xs font-medium text-accent">{eyebrow}</p>
        <h1 className="mt-2 text-[26px] font-normal leading-tight text-ink">{title}</h1>
        <p className="mt-2 text-sm leading-6 text-muted">{description}</p>
        {children}
      </section>
      <div className="mt-5 text-center text-xs text-muted">{footer}</div>
    </div>
  </main>;
}

export const fieldClass = "mt-1.5 h-10 w-full rounded-md border border-line bg-white px-3 text-sm text-ink placeholder:text-[#a1a1a1] outline-none transition-colors focus:border-accent";
export const primaryButtonClass = "inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-4 text-[13px] font-medium text-white hover:bg-[#e63500] disabled:cursor-not-allowed disabled:opacity-50";
