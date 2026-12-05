"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Button, Card, ErrorBanner, Field, Input, Textarea } from "@/components/ui";
import { errorMessage } from "@/lib/api";

export default function RegisterPage() {
  const { user, ready, signup } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    retailer_name: "",
    city: "Riyadh",
    phone: "",
    address: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (ready && user) {
      router.replace("/dashboard");
    }
  }, [ready, user, router]);

  const update = (key: keyof typeof form, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await signup({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
        retailer_name: form.retailer_name.trim() || null,
        city: form.city.trim() || "Riyadh",
        phone: form.phone.trim() || null,
        address: form.address.trim() || null,
      });
      router.replace("/dashboard");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-2xl">
        <div className="mb-6 flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-600 text-lg font-bold text-white">
            D
          </span>
          <div>
            <p className="font-semibold text-slate-900">DistriMind</p>
            <p className="text-xs text-slate-500">Retailer self-registration</p>
          </div>
        </div>
        <Card className="p-6">
          <h1 className="text-xl font-semibold text-slate-900">Create your retailer account</h1>
          <p className="mt-1 text-sm text-slate-500">
            Public sign-up only creates retailer accounts. Staff accounts are created by a manager.
          </p>
          {error ? (
            <div className="mt-4">
              <ErrorBanner message={error} />
            </div>
          ) : null}
          <form className="mt-5 grid gap-4 sm:grid-cols-2" onSubmit={onSubmit}>
            <Field label="Full name">
              <Input
                required
                minLength={2}
                value={form.full_name}
                onChange={(event) => update("full_name", event.target.value)}
              />
            </Field>
            <Field label="Email">
              <Input
                type="email"
                required
                autoComplete="email"
                value={form.email}
                onChange={(event) => update("email", event.target.value)}
              />
            </Field>
            <Field label="Business name">
              <Input
                value={form.retailer_name}
                onChange={(event) => update("retailer_name", event.target.value)}
                placeholder="Al Noor Market"
              />
            </Field>
            <Field label="City">
              <Input
                value={form.city}
                onChange={(event) => update("city", event.target.value)}
              />
            </Field>
            <Field label="Phone">
              <Input
                value={form.phone}
                onChange={(event) => update("phone", event.target.value)}
                placeholder="+9665…"
              />
            </Field>
            <Field label="Password" hint="At least 10 characters with a letter and a digit.">
              <Input
                type="password"
                required
                minLength={10}
                autoComplete="new-password"
                value={form.password}
                onChange={(event) => update("password", event.target.value)}
              />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Address">
                <Textarea
                  value={form.address}
                  onChange={(event) => update("address", event.target.value)}
                />
              </Field>
            </div>
            <div className="sm:col-span-2 flex items-center justify-between gap-4">
              <p className="text-sm text-slate-500">
                Already registered?{" "}
                <Link href="/login" className="font-medium text-brand-700 hover:underline">
                  Sign in
                </Link>
              </p>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Creating account…" : "Create account"}
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
}
