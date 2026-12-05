---
title: About DistriMind Operations
category: business
---

# About DistriMind Operations

DistriMind is a retail and distribution management platform that combines five
specialised AI agents with human approval gates.

## The five agents

- **Forecasting Agent** projects demand per product and horizon using sales history,
  seasonality, and machine learning with a deterministic fallback.
- **Inventory Agent** applies ABC/XYZ classification, reorder points, safety stock, and
  replenishment proposals. Reorders require manager approval.
- **Routing Agent** optimises delivery stops with OR-Tools and falls back to a
  nearest-neighbour heuristic. Route dispatch requires manager approval.
- **Pricing Agent** recommends margin-safe prices within guardrails. Price updates
  require manager approval.
- **Retailer Agent** answers retailer questions using the curated knowledge base and
  retailer-scoped SQL data.

## Human-in-the-loop

Any action that changes business state is persisted as an approval request. A manager
approves or rejects it with a reason. Approvals expire automatically, decisions are
audited, and an approved action can be executed only once.

## Operating hours

The platform is available 24/7. Warehouse operations and delivery dispatch follow the
regional business hours described in the delivery policy. Support requests are answered
within one business day.
