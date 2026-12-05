"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import {
  Card,
  ErrorBanner,
  PageHeader,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDate, formatMoney, formatNumber } from "@/lib/format";
import type { Order, Page } from "@/lib/types";

export default function OrdersPage() {
  const { api } = useAuth();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = await api<Page<Order>>("/business/orders?limit=200");
        if (active) {
          setOrders(result.items);
        }
      } catch (caught) {
        if (active) {
          setError(errorMessage(caught));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [api]);

  if (loading) {
    return <Spinner label="Loading orders…" />;
  }

  return (
    <>
      <PageHeader
        title="Orders"
        subtitle={`${formatNumber(orders.length)} orders in your scope.`}
      />
      {error ? <ErrorBanner message={error} /> : null}
      {orders.length === 0 ? (
        <Card>
          <p className="py-10 text-center text-sm text-slate-500">No orders in scope.</p>
        </Card>
      ) : (
        <Card>
          <Table>
            <thead>
              <tr>
                <Th>Order</Th>
                <Th>Retailer</Th>
                <Th>Status</Th>
                <Th>Date</Th>
                <Th className="text-right">Total</Th>
                <Th className="text-right">Items</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {orders.map((order) => (
                <tr key={order.id}>
                  <Td className="font-medium text-slate-800">{order.order_number}</Td>
                  <Td>{order.retailer_name ?? "—"}</Td>
                  <Td>
                    <StatusBadge status={order.status} />
                  </Td>
                  <Td>{formatDate(order.order_date)}</Td>
                  <Td className="text-right tabular-nums">{formatMoney(order.total_amount)}</Td>
                  <Td className="text-right">
                    <details>
                      <summary className="cursor-pointer text-xs font-medium text-brand-700">
                        View lines
                      </summary>
                      <div className="mt-2 min-w-[320px] rounded-lg bg-slate-50 p-2">
                        {(order.items ?? []).map((item) => (
                          <div
                            key={item.id}
                            className="flex items-center justify-between gap-3 py-1 text-xs text-slate-600"
                          >
                            <span className="truncate">
                              {item.sku ?? ""} · {item.name ?? "Product"}
                            </span>
                            <span className="shrink-0 tabular-nums">
                              {item.quantity} × {formatMoney(item.unit_price)} ={" "}
                              {formatMoney(item.line_total)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </details>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
    </>
  );
}
