"use client";

import { useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Button, Card, ErrorBanner, PageHeader, StatusBadge } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import type { JobStatus, JobSubmitted } from "@/lib/types";

const TASKS = [
  {
    key: "expire_approvals",
    label: "Expire timed-out approvals",
    description: "Marks pending approvals past their deadline as expired and records the audit event.",
  },
  {
    key: "refresh_knowledge_index",
    label: "Rebuild knowledge index",
    description: "Re-embeds the curated policy, FAQ and product documents into Qdrant.",
  },
  {
    key: "plan_daily_deliveries",
    label: "Plan daily deliveries",
    description: "Runs OR-Tools route planning for tomorrow's planned deliveries.",
  },
] as const;

export default function JobsPage() {
  const { api } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<Record<string, JobSubmitted>>({});
  const [statuses, setStatuses] = useState<Record<string, JobStatus>>({});

  const submit = async (task: string) => {
    setBusy(task);
    setError(null);
    try {
      const result = await api<JobSubmitted>("/jobs", {
        method: "POST",
        body: JSON.stringify({ task }),
      });
      setSubmitted((current) => ({ ...current, [task]: result }));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  const refreshStatus = async (task: string) => {
    const job = submitted[task];
    if (!job) {
      return;
    }
    setBusy(`status-${task}`);
    setError(null);
    try {
      const result = await api<JobStatus>(`/jobs/${job.job_id}`);
      setStatuses((current) => ({ ...current, [task]: result }));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Background jobs"
        subtitle="Celery tasks with explicit status tracking. Redis and a worker must be running."
      />
      {error ? (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        {TASKS.map((task) => {
          const job = submitted[task.key];
          const status = statuses[task.key];
          return (
            <Card key={task.key} className="flex flex-col">
              <h2 className="text-base font-semibold text-slate-900">{task.label}</h2>
              <p className="mt-1 flex-1 text-sm text-slate-500">{task.description}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button disabled={busy === task.key} onClick={() => void submit(task.key)}>
                  {busy === task.key ? "Queuing…" : "Run task"}
                </Button>
                {job ? (
                  <Button
                    variant="secondary"
                    disabled={busy === `status-${task.key}`}
                    onClick={() => void refreshStatus(task.key)}
                  >
                    Check status
                  </Button>
                ) : null}
              </div>
              {job ? (
                <p className="mt-3 text-xs text-slate-500">
                  Job <span className="font-mono">{job.job_id}</span>
                </p>
              ) : null}
              {status ? (
                <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600 ring-1 ring-inset ring-slate-200">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={status.status.toLowerCase()} />
                    <span>{status.ready ? "finished" : "pending"}</span>
                  </div>
                  {status.error ? <p className="mt-2 text-rose-600">{status.error}</p> : null}
                  {status.result !== null && status.result !== undefined ? (
                    <pre className="mt-2 max-h-40 overflow-auto text-[11px]">
                      {JSON.stringify(status.result, null, 2)}
                    </pre>
                  ) : null}
                </div>
              ) : null}
            </Card>
          );
        })}
      </div>
    </>
  );
}
