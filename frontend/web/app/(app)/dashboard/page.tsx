"use client";

import { useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { BarList, TrendChart } from "@/components/Charts";
import {
  Card,
  ErrorBanner,
  PageHeader,
  SectionTitle,
  Spinner,
  StatCard,
  StatusBadge,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatDate, formatMoney, formatNumber, titleCase } from "@/lib/format";
import type { DashboardData } from "@/lib/types";

export default function DashboardPage() {
  const { user, api } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = await api<DashboardData>("/analytics/dashboard");
        if (active) {
          setData(result);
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

  const trend = useMemo(
    () => (data?.revenue_trend ?? []).map((point) => ({ label: point.month, value: point.revenue })),
    [data],
  );
  const categoryMix = useMemo(
    () =>
      (data?.category_mix ?? []).map((item) => ({
        label: item.category,
        value: item.revenue,
      })),
    [data],
  );
  const pipeline = useMemo(
    () =>
      Object.entries(data?.orders.by_status ?? {}).map(([status, count]) => ({
        label: titleCase(status),
        value: count,
      })),
    [data],
  );

  if (loading) {
    return <Spinner label="Loading dashboard…" />;
  }
  if (error) {
    return <ErrorBanner message={error} />;
  }
  if (!data || !user) {
    return null;
  }

  const overview = data.overview;

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle={`Live business snapshot · scope: ${overview.scope} · updated ${formatDate(overview.generated_at)}`}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Revenue · 30 days"
          value={formatMoney(overview.revenue_30d)}
          hint={`${overview.revenue_change_pct >= 0 ? "+" : ""}${overview.revenue_change_pct}% vs previous 30 days`}
          tone="brand"
        />
        <StatCard label="Orders · 30 days" value={formatNumber(overview.orders_30d)} hint="Confirmed sales orders" />
        <StatCard label="Units sold · 30 days" value={formatNumber(overview.units_30d)} hint="Across all categories" />
        <StatCard
          label="Active retailers · 30 days"
          value={formatNumber(overview.active_retailers_30d)}
          hint={`${formatNumber(overview.product_count)} active products`}
          tone="slate"
        />
      </div>

      {user.role === "manager" ? (
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Pending approvals"
            value={formatNumber(overview.pending_approvals)}
            hint="Awaiting a manager decision"
            tone="amber"
          />
          <StatCard
            label="Low-stock positions"
            value={formatNumber(overview.low_stock_positions)}
            hint="At or below reorder point"
            tone="rose"
          />
          <StatCard
            label="Active agent runs"
            value={formatNumber(overview.active_executions)}
            hint="Running or awaiting approval"
            tone="slate"
          />
        </div>
      ) : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <SectionTitle title="Revenue trend" subtitle="Monthly revenue from recorded sales" />
          <TrendChart data={trend} />
        </Card>
        <Card>
          <SectionTitle title="Category mix" subtitle="Last 30 days by revenue" />
          <BarList data={categoryMix} money />
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <SectionTitle title="Top products" subtitle="Best sellers by revenue · last 30 days" />
          {data.top_products.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No product sales yet.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Product</Th>
                  <Th className="text-right">Units</Th>
                  <Th className="text-right">Revenue</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.top_products.map((product) => (
                  <tr key={product.product_id}>
                    <Td>
                      <span className="font-medium text-slate-800">{product.name}</span>
                      <span className="block text-xs text-slate-400">{product.sku}</span>
                    </Td>
                    <Td className="text-right tabular-nums">{formatNumber(product.units)}</Td>
                    <Td className="text-right tabular-nums">{formatMoney(product.revenue)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <Card>
          <SectionTitle title="Inventory health" subtitle={data.inventory_health.summary} />
          <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {Object.entries(data.inventory_health.status_counts).map(([status, count]) => (
              <div key={status} className="rounded-lg bg-slate-50 p-3 text-center">
                <p className="text-lg font-semibold text-slate-900">{formatNumber(count)}</p>
                <p className="text-xs capitalize text-slate-500">{status}</p>
              </div>
            ))}
          </div>
          <Table>
            <thead>
              <tr>
                <Th>Product</Th>
                <Th className="text-right">On hand</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.inventory_health.items.slice(0, 8).map((item) => (
                <tr key={item.inventory_id}>
                  <Td>
                    <span className="font-medium text-slate-800">{item.name}</span>
                    <span className="block text-xs text-slate-400">{item.sku}</span>
                  </Td>
                  <Td className="text-right tabular-nums">{formatNumber(item.quantity)}</Td>
                  <Td>
                    <StatusBadge status={item.status} />
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <SectionTitle title="Order pipeline" subtitle={`${formatNumber(data.orders.total)} total orders`} />
          <BarList data={pipeline} emptyLabel="No orders yet." />
        </Card>
        <Card className="lg:col-span-2">
          <SectionTitle title="Recent orders" subtitle="Latest orders in your scope" />
          {data.recent_orders.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No orders yet.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Order</Th>
                  <Th>Retailer</Th>
                  <Th>Status</Th>
                  <Th>Date</Th>
                  <Th className="text-right">Total</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_orders.map((order) => (
                  <tr key={order.order_id}>
                    <Td className="font-medium text-slate-800">{order.order_number}</Td>
                    <Td>{order.retailer ?? "—"}</Td>
                    <Td>
                      <StatusBadge status={order.status} />
                    </Td>
                    <Td>{formatDate(order.order_date)}</Td>
                    <Td className="text-right tabular-nums">{formatMoney(order.total_amount)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>
    </>
  );
}
