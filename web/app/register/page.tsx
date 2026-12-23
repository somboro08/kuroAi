"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { AuthLayout, fieldClass, primaryButtonClass } from "@/components/auth-layout";

export default function RegisterPage() {
  const router = useRouter();
  const [fullname, setFullname] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await api.register(fullname.trim(), email, password);
      const result = await api.login(email, password);
      localStorage.setItem("kuroai_token", result.access_token);
      router.push("/dashboard");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Création du compte impossible.");
    } finally {
      setLoading(false);
    }
  }

  return <AuthLayout eyebrow="Créer un compte" title="Commencez avec KuroAI." description="Votre espace et son portefeuille seront créés à l’inscription." footer={<>Vous avez déjà un compte ? <Link className="font-medium text-ink hover:text-accent" href="/login">Se connecter</Link></>}>
    <form onSubmit={submit} className="mt-6 space-y-4">
      <label className="block text-xs font-medium text-ink" htmlFor="fullname">Nom complet<input id="fullname" required minLength={2} maxLength={150} autoComplete="name" value={fullname} onChange={event => setFullname(event.target.value)} className={fieldClass} /></label>
      <label className="block text-xs font-medium text-ink" htmlFor="email">Adresse e-mail<input id="email" required type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} className={fieldClass} placeholder="vous@entreprise.com" /></label>
      <label className="block text-xs font-medium text-ink" htmlFor="password">Mot de passe<input id="password" required type="password" minLength={8} maxLength={128} autoComplete="new-password" value={password} onChange={event => setPassword(event.target.value)} className={fieldClass} /></label>
      {error && <p role="alert" className="rounded-md border border-[#efc7c2] bg-[#fff5f3] px-3 py-2 text-xs text-danger">{error}</p>}
      <button disabled={loading} className={`${primaryButtonClass} w-full`}>{loading ? "Création..." : "Créer mon compte"}<ArrowRight size={14} /></button>
    </form>
  </AuthLayout>;
}
