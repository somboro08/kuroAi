"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { AuthLayout, fieldClass, primaryButtonClass } from "@/components/auth-layout";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => { if (localStorage.getItem("kuroai_token")) router.replace("/dashboard"); }, [router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await api.login(email, password);
      localStorage.setItem("kuroai_token", result.access_token);
      router.push("/dashboard");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Connexion impossible.");
    } finally {
      setLoading(false);
    }
  }

  return <AuthLayout eyebrow="Connexion" title="Bon retour." description="Connectez-vous à votre espace KuroAI." footer={<>Pas encore de compte ? <Link className="font-medium text-ink hover:text-accent" href="/register">Créer un compte</Link></>}>
    <form onSubmit={submit} className="mt-6 space-y-4">
      <label className="block text-xs font-medium text-ink" htmlFor="email">Adresse e-mail<input id="email" required type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} className={fieldClass} placeholder="vous@entreprise.com" /></label>
      <label className="block text-xs font-medium text-ink" htmlFor="password">Mot de passe<input id="password" required type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} className={fieldClass} /></label>
      {error && <p role="alert" className="rounded-md border border-[#efc7c2] bg-[#fff5f3] px-3 py-2 text-xs text-danger">{error}</p>}
      <button disabled={loading} className={`${primaryButtonClass} w-full`}>{loading ? "Connexion..." : "Se connecter"}<ArrowRight size={14} /></button>
    </form>
  </AuthLayout>;
}
