export type Role = "manager" | "sales_rep" | "retailer";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface Tokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  refresh_expires_in: number;
  user: User;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Conversation {
  id: string;
  title: string;
  mode: "auto" | "direct";
  selected_agent: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  agent_name: string | null;
  execution_id: string | null;
  meta: Record<string, unknown> | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface SendMessageResponse {
  execution_id: string;
  conversation_id: string;
  status: string;
  message: Message;
  approval_id: string | null;
  selected_agents: string[];
}

export interface StreamEvent {
  event?: string;
  agent?: string | null;
  payload?: Record<string, unknown>;
  at?: string;
  status?: string;
  execution_id?: string;
  output?: string | null;
  raw?: string;
}

export interface Approval {
  id: string;
  execution_id: string;
  thread_id: string;
  action_type: string;
  status: string;
  summary: string;
  payload: Record<string, unknown>;
  requested_by_id: string | null;
  decided_by_id: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  expires_at: string;
  executed_at: string | null;
  execution_result: Record<string, unknown> | null;
  created_at: string;
  execution_status: string | null;
}

export interface ApprovalStats {
  pending: number;
  approved: number;
  rejected: number;
  expired: number;
  executed: number;
  failed: number;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  description: string | null;
  category_id: string;
  category: string | null;
  unit_price: string;
  cost_price: string;
  currency: string;
  unit: string;
  is_active: boolean;
}

export interface Category {
  id: string;
  name: string;
  description: string | null;
}

export interface InventoryItem {
  id: string;
  product_id: string;
  warehouse_id: string;
  quantity: number;
  reorder_point: number;
  safety_stock: number;
  updated_at: string;
  sku: string | null;
  product_name: string | null;
  warehouse_name: string | null;
  low_stock: boolean;
}

export interface Retailer {
  id: string;
  user_id: string | null;
  name: string;
  code: string;
  contact_email: string | null;
  phone: string | null;
  address: string | null;
  city: string;
  latitude: string;
  longitude: string;
  credit_limit: string;
  is_active: boolean;
  assigned_sales_rep_id: string | null;
}

export interface OrderItem {
  id: string;
  product_id: string;
  sku: string | null;
  name: string | null;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface Order {
  id: string;
  order_number: string;
  retailer_id: string;
  retailer_name: string | null;
  sales_rep_id: string | null;
  status: string;
  order_date: string;
  total_amount: string;
  notes: string | null;
  items: OrderItem[];
}

export interface Delivery {
  id: string;
  order_id: string | null;
  vehicle_id: string;
  driver_name: string;
  status: string;
  planned_date: string;
  route_data: Record<string, unknown> | null;
  total_distance_km: string | null;
  vehicle_code: string | null;
}

export interface Vehicle {
  id: string;
  code: string;
  name: string;
  capacity_units: number;
  cost_per_km: string;
  is_active: boolean;
}

export interface SalesRepProfile {
  id: string;
  user_id: string;
  employee_code: string;
  full_name: string;
  region: string;
  phone: string | null;
  is_active: boolean;
}

export interface RetailerProfile {
  id: string;
  user_id: string | null;
  name: string;
  code: string;
  contact_email: string | null;
  phone: string | null;
  address: string | null;
  city: string;
  credit_limit: string;
  is_active: boolean;
}

export interface Assignment {
  id: string;
  retailer_id: string;
  sales_rep_id: string;
  assigned_at: string;
  is_active: boolean;
}

export interface Invitation {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
  invitation_token: string | null;
}

export interface AuditLog {
  id: string;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  ip_address: string | null;
  user_agent: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface JobStatus {
  job_id: string;
  task: string | null;
  status: string;
  ready: boolean;
  successful: boolean | null;
  result: unknown;
  error: string | null;
}

export interface JobSubmitted {
  job_id: string;
  task: string;
  status: string;
  accepted: boolean;
  external_worker_required: boolean;
}

export interface RevenuePoint {
  month: string;
  revenue: number;
  transactions: number;
}

export interface TopProduct {
  product_id: string;
  sku: string;
  name: string;
  units: number;
  revenue: number;
}

export interface CategoryMix {
  category: string;
  revenue: number;
  units: number;
}

export interface InventoryHealthItem {
  inventory_id: string;
  product_id: string;
  sku: string;
  name: string;
  warehouse_id: string;
  warehouse_name: string;
  quantity: number;
  reorder_point: number;
  safety_stock: number;
  recommended_reorder_point: number;
  avg_daily_demand: number;
  days_of_cover: number | null;
  projected_after_lead_time: number;
  status: string;
  abc_xyz: string;
  turnover_proxy: number;
}

export interface InventoryHealth {
  status_counts: Record<string, number>;
  items: InventoryHealthItem[];
  summary: string;
  policy?: Record<string, number>;
}

export interface OrdersSummary {
  total: number;
  by_status: Record<string, number>;
}

export interface RecentOrder {
  order_id: string;
  order_number: string;
  retailer: string | null;
  status: string;
  order_date: string;
  total_amount: number;
}

export interface DashboardOverview {
  revenue_30d: number;
  revenue_previous_30d: number;
  revenue_change_pct: number;
  orders_30d: number;
  units_30d: number;
  active_retailers_30d: number;
  product_count: number;
  low_stock_positions: number;
  pending_approvals: number;
  active_executions: number;
  generated_at: string;
  scope: string;
}

export interface DashboardData {
  overview: DashboardOverview;
  revenue_trend: RevenuePoint[];
  top_products: TopProduct[];
  category_mix: CategoryMix[];
  inventory_health: InventoryHealth;
  orders: OrdersSummary;
  recent_orders: RecentOrder[];
}
