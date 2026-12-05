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
import { formatMoney, formatNumber } from "@/lib/format";
import type { InventoryItem, Page, Product } from "@/lib/types";

export default function InventoryPage() {
  const { api } = useAuth();
  const [lowOnly, setLowOnly] = useState(false);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inventoryPage, productPage] = await Promise.all([
        api<Page<InventoryItem>>(
          `/business/inventory?limit=200&low_stock_only=${lowOnly ? "true" : "false"}`,
        ),
        api<Page<Product>>("/business/products?limit=200"),
      ]);
      setInventory(inventoryPage.items);
      setProducts(productPage.items);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [api, lowOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <>
      <PageHeader
        title="Inventory"
        subtitle="Deterministic stock health. Replenishment is proposed through approvals."
        action={
          <Button
            variant={lowOnly ? "primary" : "secondary"}
            onClick={() => setLowOnly((value) => !value)}
          >
            {lowOnly ? "Showing low stock" : "Show low stock only"}
          </Button>
        }
      />
      {error ? <ErrorBanner message={error} /> : null}

      {loading ? (
        <Spinner label="Loading inventory…" />
      ) : (
        <div className="space-y-6">
          <Card>
            <SectionTitle
              title="Stock positions"
              subtitle={`${formatNumber(inventory.length)} position(s) in the selected view`}
            />
            {inventory.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                No inventory positions match the filter.
              </p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>SKU</Th>
                    <Th>Product</Th>
                    <Th>Warehouse</Th>
                    <Th className="text-right">On hand</Th>
                    <Th className="text-right">Reorder point</Th>
                    <Th className="text-right">Safety stock</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {inventory.map((item) => (
                    <tr key={item.id}>
                      <Td className="font-medium text-slate-800">{item.sku ?? "—"}</Td>
                      <Td>{item.product_name ?? "—"}</Td>
                      <Td>{item.warehouse_name ?? "—"}</Td>
                      <Td className="text-right tabular-nums">{formatNumber(item.quantity)}</Td>
                      <Td className="text-right tabular-nums">
                        {formatNumber(item.reorder_point)}
                      </Td>
                      <Td className="text-right tabular-nums">
                        {formatNumber(item.safety_stock)}
                      </Td>
                      <Td>
                        <StatusBadge status={item.low_stock ? "reorder" : "healthy"} />
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>

          <Card>
            <SectionTitle
              title="Catalogue"
              subtitle={`${formatNumber(products.length)} active products`}
            />
            <Table>
              <thead>
                <tr>
                  <Th>SKU</Th>
                  <Th>Product</Th>
                  <Th>Category</Th>
                  <Th className="text-right">Unit price</Th>
                  <Th className="text-right">Cost</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {products.map((product) => (
                  <tr key={product.id}>
                    <Td className="font-medium text-slate-800">{product.sku}</Td>
                    <Td>{product.name}</Td>
                    <Td>{product.category ?? "—"}</Td>
                    <Td className="text-right tabular-nums">{formatMoney(product.unit_price)}</Td>
                    <Td className="text-right tabular-nums">{formatMoney(product.cost_price)}</Td>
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
