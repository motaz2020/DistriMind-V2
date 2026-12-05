import type { Role } from "./types";

export const ROLE_LABELS: Record<Role, string> = {
  manager: "Manager",
  sales_rep: "Sales representative",
  retailer: "Retailer",
};

export const ROLE_AGENTS: Record<Role, string[]> = {
  manager: ["forecasting", "inventory", "routing", "pricing", "retailer"],
  sales_rep: ["forecasting", "inventory", "routing", "retailer"],
  retailer: ["retailer"],
};

export interface NavItem {
  href: string;
  label: string;
  roles: Role[];
  icon: string;
}

export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", roles: ["manager", "sales_rep", "retailer"], icon: "▦" },
  { href: "/chat", label: "Agent chat", roles: ["manager", "sales_rep", "retailer"], icon: "✦" },
  { href: "/retailers", label: "Retailers", roles: ["manager", "sales_rep"], icon: "◉" },
  { href: "/orders", label: "Orders", roles: ["manager", "sales_rep", "retailer"], icon: "▤" },
  { href: "/inventory", label: "Inventory", roles: ["manager", "sales_rep"], icon: "▣" },
  { href: "/approvals", label: "Approvals", roles: ["manager"], icon: "✓" },
  { href: "/deliveries", label: "Deliveries", roles: ["manager"], icon: "➜" },
  { href: "/audit", label: "Audit log", roles: ["manager"], icon: "≡" },
  { href: "/jobs", label: "Background jobs", roles: ["manager"], icon: "⚙" },
];

export function navForRole(role: Role): NavItem[] {
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}
