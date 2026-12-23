import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "KuroAI — API unifiée pour les modèles d'IA",
  description: "Une API pour intégrer et piloter plusieurs modèles d'intelligence artificielle.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fr"><body><Providers>{children}</Providers></body></html>;
}
