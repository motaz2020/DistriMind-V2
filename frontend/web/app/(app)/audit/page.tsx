"use client";

import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Button,
  Card,
  ErrorBanner,
  Input,
  PageHeader,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { AuditLog, Page } from "@/lib/types";

export default function AuditPage() {
  const { api } = useAuth();
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [action, setAction] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const query = action.trim() ? `&action=${encodeURIComponent(action.trim())}` : "";
      const result = await api<Page<AuditLog>>(`/users/audit-logs?limit=200${query}`);
      setLogs(result.items);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [api, action]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Authentication, approval and administrative events. Sensitive values are never logged."
      />
      {error ? <ErrorBanner message={error} /> : null}

      <Card className="mb-6">
        <form
          className="flex flex-col gap-3 sm:flex-row sm:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            void load();
          }}
        >
          <div className="flex-1">
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-500">
              Filter by action
            </label>
            <Input
              value={action}
              onChange={(event) => setAction(event.target.value)}
              placeholder="approval.approved"
            />
          </div>
          <Button type="submit" variant="secondary">
            Refresh
          </Button>
        </form>
      </Card>

      {loading ? (
        <Spinner label="Loading audit events…" />
      ) : logs.length === 0 ? (
        <Card>
          <p className="py-10 text-center text-sm text-slate-500">No audit entries match.</p>
        </Card>
      ) : (
        <Card>
          <Table>
            <thead>
              <tr>
                <Th>When</Th>
                <Th>Action</Th>
                <Th>Resource</Th>
                <Th>Status</Th>
                <Th>User</Th>
                <Th>IP</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((log) => (
                <tr key={log.id}>
                  <Td className="whitespace-nowrap">{formatDateTime(log.created_at)}</Td>
                  <Td className="font-medium text-slate-800">{log.action}</Td>
                  <Td>
                    <span className="block">{log.resource_type}</span>
                    <span className="block text-xs text-slate-400">{log.resource_id ?? "—"}</span>
                  </Td>
                  <Td>
                    <StatusBadge status={log.status} />
                  </Td>
                  <Td className="text-xs text-slate-500">{log.user_id ?? "system"}</Td>
                  <Td className="text-xs text-slate-500">{log.ip_address ?? "—"}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </>
  );
}
