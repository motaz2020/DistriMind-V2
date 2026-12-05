"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Button, Card, ErrorBanner, Field, Input } from "@/components/ui";
import { errorMessage } from "@/lib/api";

export default function LoginPage() {
  const { user, ready, login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (ready && user) {
      router.replace("/dashboard");
    }
  }, [ready, user, router]);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      router.replace("/dashboard");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-ink-900 p-12 text-slate-200 lg:flex">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-500 text-xl font-bold text-white">
            D
          </span>
          <div>
            <p className="text-lg font-semibold text-white">DistriMind</p>
            <p className="text-sm text-slate-400">Retail & distribution intelligence</p>
          </div>
        </div>
        <div className="max-w-md">
          <h1 className="text-3xl font-semibold leading-tight text-white">
            Five agents. One approval gate. Your business, in control.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-400">
            Forecast demand, protect stock, optimise delivery routes and price with margin
            guardrails. Every state-changing action waits for a manager decision.
          </p>
          <ul className="mt-8 space-y-3 text-sm">
            {[
              "Forecasting · inventory · routing · pricing · retailer",
              "LangGraph human-in-the-loop approvals",
              "Role-scoped data for managers, reps and retailers",
            ].map((item) => (
              <li key={item} className="flex items-center gap-3">
                <span className="grid h-5 w-5 place-items-center rounded-full bg-brand-500/20 text-xs text-brand-300">
                  ✓
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-slate-500">FastAPI · LangGraph · PostgreSQL · Qdrant</p>
      </div>

      <div className="flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-600 text-xl font-bold text-white">
              D
            </span>
            <h1 className="mt-4 text-2xl font-semibold text-slate-900">DistriMind</h1>
          </div>
          <Card className="p-6">
            <h2 className="text-xl font-semibold text-slate-900">Sign in</h2>
            <p className="mt-1 text-sm text-slate-500">Use your work account to continue.</p>
            {error ? (
              <div className="mt-4">
                <ErrorBanner message={error} />
              </div>
            ) : null}
            <form className="mt-5 space-y-4" onSubmit={onSubmit}>
              <Field label="Work email">
                <Input
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="manager@distrimind.com"
                />
              </Field>
              <Field label="Password">
                <Input
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="••••••••••"
                />
              </Field>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Signing in…" : "Sign in"}
              </Button>
            </form>
            <p className="mt-5 text-center text-sm text-slate-500">
              New retailer?{" "}
              <Link href="/register" className="font-medium text-brand-700 hover:underline">
                Create an account
              </Link>
            </p>
          </Card>
          <div className="mt-4 rounded-xl border border-slate-200 bg-white/60 p-4 text-xs text-slate-500">
            <p className="font-medium text-slate-600">Seeded demo accounts</p>
            <p className="mt-1">manager@distrimind.com · ManagerDemo123!</p>
            <p>rep@distrimind.com · RepDemo123!</p>
            <p>retailer@distrimind.com · RetailerDemo123!</p>
          </div>
        </div>
      </div>
    </div>
  );
}
