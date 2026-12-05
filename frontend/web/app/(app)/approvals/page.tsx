"use client";

import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Button,
  Card,
  ErrorBanner,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Textarea,
  cx,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Approval, ApprovalStats, Page } from "@/lib/types";

const STATUS_OPTIONS = [
  "all",
  "pending",
  "approved",
  "executing",
  "executed",
  "rejected",
  "expired",
  "failed",
];

export default function ApprovalsPage() {
  const { api } = useAuth();
  const [stats, setStats] = useState<ApprovalStats | null>(null);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [status, setStatus] = useState("pending");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const query = status === "all" ? "" : `&status=${status}`;
      const [statsResult, listResult] = await Promise.all([
        api<ApprovalStats>("/approvals/stats"),
        api<Page<Approval>>(`/approvals?limit=100${query}`),
      ]);
      setStats(statsResult);
      setApprovals(listResult.items);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [api, status]);

  useEffect(() => {
    void load();
  }, [load]);

  const decide = async (approval: Approval, decision: "approve" | "reject") => {
    setBusy(approval.id);
    setError(null);
    setNotice(null);
    try {
      await api(`/approvals/${approval.id}/${decision}`, {
        method: "POST",
        body: JSON.stringify({ reason: reasons[approval.id]?.trim() || null }),
      });
      setNotice(
        decision === "approve"
          ? "Approval accepted and the action was executed once."
          : "Approval rejected. No business state was changed.",
      );
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
      await load();
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Approvals"
        subtitle="Human-in-the-loop queue. Approved actions are re-validated and executed exactly once."
        action={
          <Select value={status} onChange={(event) => setStatus(event.target.value)}>
            {STATUS_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {option === "all" ? "All statuses" : option}
              </option>
            ))}
          </Select>
        }
      />

      {stats ? (
        <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {(["pending", "approved", "executed", "rejected", "expired", "failed"] as const).map(
            (key) => (
              <Card key={key} className="p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{key}</p>
                <p className="mt-1 text-2xl font-semibold text-slate-900">{stats[key]}</p>
              </Card>
            ),
          )}
        </div>
      ) : null}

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
        <Spinner label="Loading approvals…" />
      ) : approvals.length === 0 ? (
        <Card>
          <p className="py-10 text-center text-sm text-slate-500">
            No approvals match this filter.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {approvals.map((approval) => {
            const pending = approval.status === "pending";
            return (
              <details
                key={approval.id}
                className={cx(
                  "group rounded-2xl border bg-white shadow-card",
                  pending ? "border-amber-200" : "border-slate-200",
                )}
              >
                <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-3 px-5 py-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={approval.status} />
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                        {approval.action_type}
                      </span>
                      <span className="text-xs text-slate-400">
                        {formatDateTime(approval.created_at)}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-sm font-medium text-slate-800">
                      {approval.summary}
                    </p>
                  </div>
                  <span className="text-xs text-slate-400">
                    Expires {formatDateTime(approval.expires_at)}
                  </span>
                </summary>

                <div className="border-t border-slate-100 px-5 py-4">
                  <p className="text-sm text-slate-700">{approval.summary}</p>
                  <div className="mt-3 grid gap-4 lg:grid-cols-2">
                    <div>
                      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Payload
                      </p>
                      <pre className="max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
                        {JSON.stringify(approval.payload, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Execution
                      </p>
                      {approval.execution_result ? (
                        <pre className="max-h-72 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700 ring-1 ring-inset ring-slate-200">
                          {JSON.stringify(approval.execution_result, null, 2)}
                        </pre>
                      ) : (
                        <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-500 ring-1 ring-inset ring-slate-200">
                          {pending
                            ? "No action has run yet. A decision is required."
                            : `Execution status: ${approval.execution_status ?? "n/a"}`}
                        </p>
                      )}
                      {approval.decision_reason ? (
                        <p className="mt-2 text-xs text-slate-500">
                          Decision reason: {approval.decision_reason}
                        </p>
                      ) : null}
                    </div>
                  </div>

                  {pending ? (
                    <div className="mt-4 flex flex-col gap-3 rounded-xl bg-slate-50 p-3 sm:flex-row sm:items-end">
                      <div className="flex-1">
                        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
                          Reason (optional)
                        </p>
                        <Textarea
                          value={reasons[approval.id] ?? ""}
                          onChange={(event) =>
                            setReasons((current) => ({
                              ...current,
                              [approval.id]: event.target.value,
                            }))
                          }
                          placeholder="Why is this decision being made?"
                          className="min-h-[44px]"
                        />
                      </div>
                      <div className="flex gap-2">
                        <Button
                          disabled={busy === approval.id}
                          onClick={() => void decide(approval, "approve")}
                        >
                          {busy === approval.id ? "Working…" : "Approve & execute"}
                        </Button>
                        <Button
                          variant="danger"
                          disabled={busy === approval.id}
                          onClick={() => void decide(approval, "reject")}
                        >
                          Reject
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </div>
              </details>
            );
          })}
        </div>
      )}
    </>
  );
}
