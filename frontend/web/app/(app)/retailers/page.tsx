"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Button,
  Card,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import type { Invitation, Page, Retailer, SalesRepProfile } from "@/lib/types";

export default function RetailersPage() {
  const { user, api } = useAuth();
  const [retailers, setRetailers] = useState<Retailer[]>([]);
  const [reps, setReps] = useState<SalesRepProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [createForm, setCreateForm] = useState({
    email: "",
    password: "",
    full_name: "",
    retailer_name: "",
    city: "Riyadh",
    phone: "",
    credit_limit: "20000",
  });
  const [inviteForm, setInviteForm] = useState({
    email: "",
    role: "sales_rep",
    full_name: "",
    region: "",
    city: "Riyadh",
  });
  const [assignForm, setAssignForm] = useState({ retailer_id: "", sales_rep_id: "" });

  const isManager = user?.role === "manager";

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const retailerPage = await api<Page<Retailer>>("/business/retailers?limit=200");
      setRetailers(retailerPage.items);
      if (isManager) {
        const repList = await api<SalesRepProfile[]>("/users/sales-reps");
        setReps(repList);
        setAssignForm((current) => ({
          retailer_id: current.retailer_id || retailerPage.items[0]?.id || "",
          sales_rep_id: current.sales_rep_id || repList[0]?.id || "",
        }));
      }
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [api, isManager]);

  useEffect(() => {
    void load();
  }, [load]);

  const submitCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api("/users/retailers", {
        method: "POST",
        body: JSON.stringify({
          ...createForm,
          email: createForm.email.trim(),
          full_name: createForm.full_name.trim(),
          retailer_name: createForm.retailer_name.trim(),
          city: createForm.city.trim() || "Riyadh",
          phone: createForm.phone.trim() || null,
          credit_limit: Number(createForm.credit_limit) || 0,
        }),
      });
      setNotice("Retailer account created.");
      setCreateForm((current) => ({
        ...current,
        email: "",
        password: "",
        full_name: "",
        retailer_name: "",
        phone: "",
      }));
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  const submitInvite = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const invitation = await api<Invitation>("/users/invitations", {
        method: "POST",
        body: JSON.stringify({
          email: inviteForm.email.trim(),
          role: inviteForm.role,
          full_name: inviteForm.full_name.trim() || null,
          region: inviteForm.region.trim() || null,
          city: inviteForm.city.trim() || null,
        }),
      });
      setNotice(
        invitation.invitation_token
          ? `Invitation created. Token: ${invitation.invitation_token}`
          : "Invitation created and sent to the user.",
      );
      setInviteForm((current) => ({ ...current, email: "", full_name: "", region: "" }));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  const submitAssign = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api("/users/assignments", {
        method: "POST",
        body: JSON.stringify(assignForm),
      });
      setNotice("Retailer assigned to the sales representative.");
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Retailers"
        subtitle={
          isManager
            ? "Create accounts, invite staff and manage retailer ownership."
            : "Retailers assigned to you."
        }
      />

      {error ? (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      ) : null}
      {notice ? (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {notice}
        </div>
      ) : null}

      {loading ? (
        <Spinner label="Loading retailers…" />
      ) : (
        <Card>
          {retailers.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">No retailers in scope.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Code</Th>
                  <Th>Business</Th>
                  <Th>City</Th>
                  <Th>Contact</Th>
                  <Th className="text-right">Credit limit</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {retailers.map((retailer) => (
                  <tr key={retailer.id}>
                    <Td className="font-medium text-slate-800">{retailer.code}</Td>
                    <Td>
                      <span className="font-medium text-slate-800">{retailer.name}</span>
                      <span className="block text-xs text-slate-400">{retailer.address ?? "—"}</span>
                    </Td>
                    <Td>{retailer.city}</Td>
                    <Td>
                      <span className="block">{retailer.contact_email ?? "—"}</span>
                      <span className="block text-xs text-slate-400">{retailer.phone ?? "—"}</span>
                    </Td>
                    <Td className="text-right tabular-nums">{formatMoney(retailer.credit_limit)}</Td>
                    <Td>
                      <StatusBadge status={retailer.is_active ? "active" : "inactive"} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      )}

      {isManager ? (
        <div className="mt-6 grid gap-6 xl:grid-cols-3">
          <Card>
            <h2 className="text-base font-semibold text-slate-900">Create retailer</h2>
            <p className="mt-1 text-sm text-slate-500">
              Creates the retailer profile and login in one step.
            </p>
            <form className="mt-4 space-y-3" onSubmit={submitCreate}>
              <Field label="Email">
                <Input
                  type="email"
                  required
                  value={createForm.email}
                  onChange={(event) =>
                    setCreateForm({ ...createForm, email: event.target.value })
                  }
                />
              </Field>
              <Field label="Temporary password">
                <Input
                  type="password"
                  required
                  minLength={10}
                  value={createForm.password}
                  onChange={(event) =>
                    setCreateForm({ ...createForm, password: event.target.value })
                  }
                />
              </Field>
              <Field label="Contact name">
                <Input
                  required
                  value={createForm.full_name}
                  onChange={(event) =>
                    setCreateForm({ ...createForm, full_name: event.target.value })
                  }
                />
              </Field>
              <Field label="Business name">
                <Input
                  required
                  value={createForm.retailer_name}
                  onChange={(event) =>
                    setCreateForm({ ...createForm, retailer_name: event.target.value })
                  }
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="City">
                  <Input
                    value={createForm.city}
                    onChange={(event) =>
                      setCreateForm({ ...createForm, city: event.target.value })
                    }
                  />
                </Field>
                <Field label="Credit limit">
                  <Input
                    type="number"
                    min={0}
                    value={createForm.credit_limit}
                    onChange={(event) =>
                      setCreateForm({ ...createForm, credit_limit: event.target.value })
                    }
                  />
                </Field>
              </div>
              <Field label="Phone">
                <Input
                  value={createForm.phone}
                  onChange={(event) =>
                    setCreateForm({ ...createForm, phone: event.target.value })
                  }
                />
              </Field>
              <Button type="submit" disabled={busy} className="w-full">
                Create retailer
              </Button>
            </form>
          </Card>

          <Card>
            <h2 className="text-base font-semibold text-slate-900">Invite a user</h2>
            <p className="mt-1 text-sm text-slate-500">
              Invitations expire automatically and can only be accepted once.
            </p>
            <form className="mt-4 space-y-3" onSubmit={submitInvite}>
              <Field label="Email">
                <Input
                  type="email"
                  required
                  value={inviteForm.email}
                  onChange={(event) =>
                    setInviteForm({ ...inviteForm, email: event.target.value })
                  }
                />
              </Field>
              <Field label="Role">
                <Select
                  value={inviteForm.role}
                  onChange={(event) =>
                    setInviteForm({ ...inviteForm, role: event.target.value })
                  }
                >
                  <option value="sales_rep">Sales representative</option>
                  <option value="retailer">Retailer</option>
                </Select>
              </Field>
              <Field label="Full name (optional)">
                <Input
                  value={inviteForm.full_name}
                  onChange={(event) =>
                    setInviteForm({ ...inviteForm, full_name: event.target.value })
                  }
                />
              </Field>
              <Field label="Region (sales reps)">
                <Input
                  value={inviteForm.region}
                  onChange={(event) =>
                    setInviteForm({ ...inviteForm, region: event.target.value })
                  }
                />
              </Field>
              <Button type="submit" disabled={busy} className="w-full">
                Send invitation
              </Button>
            </form>
          </Card>

          <Card>
            <h2 className="text-base font-semibold text-slate-900">Assign retailer</h2>
            <p className="mt-1 text-sm text-slate-500">
              Sales representatives only see retailers assigned here.
            </p>
            <form className="mt-4 space-y-3" onSubmit={submitAssign}>
              <Field label="Retailer">
                <Select
                  required
                  value={assignForm.retailer_id}
                  onChange={(event) =>
                    setAssignForm({ ...assignForm, retailer_id: event.target.value })
                  }
                >
                  {retailers.map((retailer) => (
                    <option key={retailer.id} value={retailer.id}>
                      {retailer.code} · {retailer.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Sales representative">
                <Select
                  required
                  value={assignForm.sales_rep_id}
                  onChange={(event) =>
                    setAssignForm({ ...assignForm, sales_rep_id: event.target.value })
                  }
                >
                  {reps.map((rep) => (
                    <option key={rep.id} value={rep.id}>
                      {rep.employee_code} · {rep.full_name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Button
                type="submit"
                disabled={busy || !assignForm.retailer_id || !assignForm.sales_rep_id}
                className="w-full"
              >
                Assign
              </Button>
              {reps.length === 0 ? (
                <p className="text-xs text-amber-600">
                  Create a sales representative account before assigning retailers.
                </p>
              ) : null}
            </form>
          </Card>
        </div>
      ) : null}
    </>
  );
}
