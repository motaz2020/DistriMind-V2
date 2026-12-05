"use client";

import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Button,
  Card,
  ErrorBanner,
  PageHeader,
  SectionTitle,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import type { Delivery, Page, Vehicle } from "@/lib/types";

export default function DeliveriesPage() {
  const { api } = useAuth();
  const [deliveries, setDeliveries] = useState<Delivery[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [deliveryPage, vehicleList] = await Promise.all([
        api<Page<Delivery>>("/business/deliveries?limit=200"),
        api<Vehicle[]>("/business/vehicles"),
      ]);
      setDeliveries(deliveryPage.items);
      setVehicles(vehicleList);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void load();
  }, [load]);

  const markDelivered = async (delivery: Delivery) => {
    setBusy(delivery.id);
    setError(null);
    try {
      await api(`/business/deliveries/${delivery.id}/deliver`, { method: "POST" });
      await load();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Deliveries"
        subtitle="Route plans are computed by the Routing Agent and dispatched only after approval."
      />
      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <Spinner label="Loading deliveries…" />
      ) : (
        <div className="space-y-6">
          <Card>
            <SectionTitle
              title="Delivery board"
              subtitle={`${deliveries.length} planned or completed deliveries`}
            />
            {deliveries.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">No deliveries planned.</p>
            ) : (
              <div className="space-y-3">
                {deliveries.map((delivery) => (
                  <details
                    key={delivery.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/60 p-3"
                  >
                    <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-3">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-slate-800">
                          {delivery.vehicle_code ?? delivery.vehicle_id.slice(0, 8)}
                        </span>
                        <StatusBadge status={delivery.status} />
                        <span className="text-sm text-slate-500">
                          {formatDate(delivery.planned_date)}
                        </span>
                      </span>
                      <span className="text-xs text-slate-500">
                        {delivery.total_distance_km
                          ? `${Number(delivery.total_distance_km).toFixed(1)} km`
                          : "Distance pending"}
                      </span>
                    </summary>
                    <div className="mt-3 grid gap-3 text-sm text-slate-600 sm:grid-cols-2">
                      <p>
                        <span className="font-medium text-slate-700">Driver:</span>{" "}
                        {delivery.driver_name || "—"}
                      </p>
                      <p>
                        <span className="font-medium text-slate-700">Order:</span>{" "}
                        {delivery.order_id ? delivery.order_id.slice(0, 8) : "—"}
                      </p>
                    </div>
                    {delivery.route_data ? (
                      <pre className="mt-3 max-h-56 overflow-auto rounded-lg bg-white p-3 text-xs text-slate-700 ring-1 ring-inset ring-slate-200">
                        {JSON.stringify(delivery.route_data, null, 2)}
                      </pre>
                    ) : null}
                    {delivery.status !== "delivered" ? (
                      <Button
                        size="sm"
                        className="mt-3"
                        disabled={busy === delivery.id}
                        onClick={() => void markDelivered(delivery)}
                      >
                        {busy === delivery.id ? "Updating…" : "Mark delivered"}
                      </Button>
                    ) : null}
                  </details>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <SectionTitle title="Fleet" subtitle={`${vehicles.length} active vehicles`} />
            <Table>
              <thead>
                <tr>
                  <Th>Code</Th>
                  <Th>Vehicle</Th>
                  <Th className="text-right">Capacity</Th>
                  <Th className="text-right">Cost / km</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {vehicles.map((vehicle) => (
                  <tr key={vehicle.id}>
                    <Td className="font-medium text-slate-800">{vehicle.code}</Td>
                    <Td>{vehicle.name}</Td>
                    <Td className="text-right tabular-nums">{vehicle.capacity_units}</Td>
                    <Td className="text-right tabular-nums">{formatMoney(vehicle.cost_per_km)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </div>
      )}
    </>
  );
}
