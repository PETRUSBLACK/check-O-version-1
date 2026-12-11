import { api } from "../config/api";

export type PayMethod = "cash" | "transfer" | "card";

export interface SalonProfile {
  cash_allowed: boolean;
  bank_name: string;
  account_number: string;
  account_name: string;
}

export interface Staff {
  id: string;
  name: string;
  phone: string;
  role: string;
  is_active: boolean;
  product_commission_percent: string;
}

export interface SalonServiceItem {
  id: string;
  name: string;
  price: string;
  duration_minutes: number;
  is_active: boolean;
}

export interface Commissions {
  default_percent: string;
  services: { service: string; service_name: string; percent: string }[];
}

export interface JobLine {
  id: string;
  kind: "service" | "product";
  description: string;
  staff: string | null;
  staff_name: string | null;
  unit_price: string;
  quantity: number;
  line_total: string;
  commission_percent: string;
  commission_amount: string;
}

export interface Job {
  id: string;
  created_at: string;
  customer_name: string;
  customer_phone: string;
  note: string;
  total: string;
  status: "done" | "void";
  void_reason: string;
  lines: JobLine[];
  payments: { method: PayMethod; amount: string; reference: string }[];
}

export interface StockItem {
  id: string;
  name: string;
  sku: string;
  price: string;
  stock: number;
  available: number;
  low_stock_threshold: number;
  is_low: boolean;
  is_active: boolean;
  /** Owner only. Staff are never sent the cost price. */
  cost_price?: string;
}

export interface DaySummary {
  low_stock?: number;
  date: string;
  jobs: number;
  total: string;
  by_method: Record<PayMethod, string>;
  commission_owed_to_staff: string;
  salon_keeps: string;
  staff: { staff: string; name: string; sales: string; commission: string }[];
}

export interface NewJob {
  customer_name?: string;
  lines: {
    service?: string;
    product?: string;
    /** A product from the shop's own catalogue: it comes off the stock. */
    catalog_product?: string;
    staff?: string;
    unit_price: string;
    quantity: number;
  }[];
  payments: { method: PayMethod; amount: string; reference?: string }[];
}

export type ExpenseCategory = "rent" | "stock" | "supplies" | "power" | "transport" | "other";

export interface Expense {
  id: string;
  spent_on: string;
  category: ExpenseCategory;
  description: string;
  amount: string;
  method: PayMethod;
  status: "done" | "void";
  void_reason: string;
}

export interface ClosePreview {
  date: string;
  cash_sales: string;
  cash_expenses: string;
  cash_paid_to_staff: string;
  expected_cash: string;
  transfer_to_check: string;
  card_to_check: string;
  closed: { counted_cash: string; difference: string; note: string } | null;
  recent: { id: string; day: string; expected_cash: string; counted_cash: string; difference: string; note: string }[];
}

export interface PayOverview {
  staff: { staff: string; name: string; earned: string; paid: string; owed: string }[];
  total_owed: string;
  payouts: { id: string; created_at: string; staff: string; staff_name: string; amount: string; method: PayMethod; note: string }[];
}

export interface Report {
  from: string;
  to: string;
  sales: number;
  takings: string;
  by_method: Record<PayMethod, string>;
  commission: string;
  salon_keeps: string;
  cost_of_goods?: string;
  expenses: string;
  profit: string;
  top_products?: { name: string; count: number; revenue: string }[];
  expenses_by_category: { category: ExpenseCategory; total: string }[];
  staff: { staff: string; name: string; sales: string; commission: string }[];
  top_services: { name: string; count: number; revenue: string }[];
}

export interface ActivityItem {
  id: string;
  created_at: string;
  action: string;
  detail: string;
  who: string;
}

export interface MyDashboard {
  name: string;
  salon: string;
  today: { sales: string; commission: string; lines: number };
  this_month: { sales: string; commission: string; lines: number };
  balance: { earned: string; paid: string; owed: string };
  recent: { id: string; when: string; description: string; quantity: number; line_total: string; commission_percent: string; commission_amount: string }[];
  payouts: { id: string; when: string; amount: string; method: PayMethod; note: string }[];
}

export const salonService = {
  profile: async () => (await api.get<SalonProfile>("/salon/profile/")).data,
  saveProfile: async (body: Partial<SalonProfile>) => (await api.patch<SalonProfile>("/salon/profile/", body)).data,

  staff: async () => (await api.get<Staff[]>("/salon/staff/")).data,
  addStaff: async (body: Partial<Staff>) => (await api.post<Staff>("/salon/staff/", body)).data,
  saveStaff: async (id: string, body: Partial<Staff>) => (await api.patch<Staff>(`/salon/staff/${id}/`, body)).data,
  removeStaff: async (id: string) => {
    await api.delete(`/salon/staff/${id}/`);
  },
  commissions: async (id: string) => (await api.get<Commissions>(`/salon/staff/${id}/commissions/`)).data,
  saveCommissions: async (id: string, body: { default_percent: string; services: { service: string; percent: string }[] }) =>
    (await api.put<Commissions>(`/salon/staff/${id}/commissions/`, body)).data,

  services: async () => (await api.get<SalonServiceItem[]>("/salon/services/")).data,
  addService: async (body: Partial<SalonServiceItem>) => (await api.post<SalonServiceItem>("/salon/services/", body)).data,
  saveService: async (id: string, body: Partial<SalonServiceItem>) =>
    (await api.patch<SalonServiceItem>(`/salon/services/${id}/`, body)).data,
  removeService: async (id: string) => {
    await api.delete(`/salon/services/${id}/`);
  },

  jobs: async (date?: string) => (await api.get<Job[]>("/salon/jobs/", { params: date ? { date } : {} })).data,
  record: async (body: NewJob) => (await api.post<Job>("/salon/jobs/", body)).data,
  voidJob: async (id: string, reason: string) => (await api.post<Job>(`/salon/jobs/${id}/void/`, { reason })).data,

  closePreview: async (date?: string) => (await api.get<ClosePreview>("/salon/close/", { params: date ? { date } : {} })).data,
  closeDay: async (body: { counted_cash: string; note?: string; date?: string }) => (await api.post("/salon/close/", body)).data,

  expenses: async () => (await api.get<Expense[]>("/salon/expenses/")).data,
  addExpense: async (body: { amount: string; category: ExpenseCategory; description?: string; method: PayMethod }) =>
    (await api.post<Expense>("/salon/expenses/", body)).data,
  voidExpense: async (id: string, reason: string) => (await api.post<Expense>(`/salon/expenses/${id}/void/`, { reason })).data,

  payOverview: async () => (await api.get<PayOverview>("/salon/pay/")).data,
  payStaff: async (body: { staff: string; amount: string; method: PayMethod; note?: string }) => (await api.post("/salon/pay/", body)).data,

  report: async (from?: string, to?: string) => (await api.get<Report>("/salon/report/", { params: { ...(from ? { from } : {}), ...(to ? { to } : {}) } })).data,
  activity: async () => (await api.get<ActivityItem[]>("/salon/activity/")).data,

  loginStatus: async (id: string) => (await api.get<{ has_login: boolean; email: string }>(`/salon/staff/${id}/login/`)).data,
  giveLogin: async (id: string, body: { email: string; password: string }) =>
    (await api.post<{ has_login: boolean; email: string }>(`/salon/staff/${id}/login/`, body)).data,

  my: async () => (await api.get<MyDashboard>("/salon/my/")).data,
  myCatalog: async (q?: string) => (await api.get<StockItem[]>("/salon/my/catalog/", { params: q ? { q } : {} })).data,
  mySell: async (body: {
    customer_name?: string;
    lines: { catalog_product: string; quantity: number }[];
    payments: { method: PayMethod; amount: string; reference?: string }[];
  }) => (await api.post<Job>("/salon/my/sell/", body)).data,

  // Owner: the receptionist logins
  frontDesk: async () => (await api.get<FrontDeskPerson[]>("/salon/desk-users/")).data,
  addFrontDesk: async (body: { name: string; phone?: string; email: string; password: string }) =>
    (await api.post<FrontDeskPerson>("/salon/desk-users/", body)).data,
  resetFrontDesk: async (id: string, body: { email: string; password: string }) =>
    (await api.post<FrontDeskPerson>(`/salon/desk-users/${id}/login/`, body)).data,
  removeFrontDesk: async (id: string) => {
    await api.delete(`/salon/desk-users/${id}/`);
  },

  // Receptionist: sell and read her own sales, nothing else
  deskHome: async () => (await api.get<DeskHome>("/salon/desk/")).data,
  deskStaff: async () => (await api.get<DeskStaff[]>("/salon/desk/staff/")).data,
  deskServices: async () => (await api.get<DeskService[]>("/salon/desk/services/")).data,
  deskCatalog: async () => (await api.get<StockItem[]>("/salon/desk/catalog/")).data,
  deskSales: async () => (await api.get<DeskJob[]>("/salon/desk/sales/")).data,
  deskSell: async (body: {
    customer_name?: string;
    lines: { service?: string; catalog_product?: string; staff?: string; quantity: number }[];
    payments: { method: PayMethod; amount: string; reference?: string }[];
  }) => (await api.post<DeskJob>("/salon/desk/sell/", body)).data,

  stock: async (params?: { q?: string; low?: boolean }) =>
    (await api.get<StockItem[]>("/salon/stock/", { params: { ...(params?.q ? { q: params.q } : {}), ...(params?.low ? { low: "1" } : {}) } })).data,
  restock: async (id: string, body: { quantity: number; note?: string }) =>
    (await api.post<StockItem>(`/salon/stock/${id}/restock/`, body)).data,
  countStock: async (id: string, body: { counted: number; reason?: string }) =>
    (await api.post<StockItem>(`/salon/stock/${id}/count/`, body)).data,
  stockLimits: async (id: string, body: { low_stock_threshold?: number; cost_price?: string; price?: string }) =>
    (await api.patch<StockItem>(`/salon/stock/${id}/`, body)).data,

  summary: async (date?: string) => (await api.get<DaySummary>("/salon/summary/", { params: date ? { date } : {} })).data,
};

/** Refresh everything on screen that depends on the till. */
/** The two kinds of shop that get the salon extras (services, staff commission). */
export const isSalonCategory = (category?: string) => category === "beauty_hair" || category === "salon_spa";

export interface FrontDeskPerson {
  id: string;
  name: string;
  phone: string;
  email: string;
  is_active: boolean;
}

export interface DeskHome {
  name: string;
  salon: string;
  cash_allowed: boolean;
  today: { sales: number; total: string };
}

export interface DeskStaff {
  id: string;
  name: string;
  role: string;
}

export interface DeskService {
  id: string;
  name: string;
  price: string;
  duration_minutes: number | null;
}

/** A sale as the front desk sees it. Deliberately has no commission anywhere. */
export interface DeskJob {
  id: string;
  created_at: string;
  customer_name: string;
  total: string;
  status: "done" | "voided";
  lines: { id: string; kind: string; description: string; staff_name: string | null; unit_price: string; quantity: number; line_total: string }[];
  payments: { id: string; method: PayMethod; amount: string; reference: string }[];
}

export const salonKeys = ["salon-summary", "salon-jobs", "shop-stock", "salon-my", "salon-my-catalog", "salon-desk", "salon-desk-sales", "salon-frontdesk"] as const;

export const methodLabel: Record<PayMethod, string> = { cash: "Cash", transfer: "Transfer", card: "Card / POS" };

export const categoryLabel: Record<ExpenseCategory, string> = {
  rent: "Rent",
  stock: "Stock and products",
  supplies: "Supplies",
  power: "Power and fuel",
  transport: "Transport",
  other: "Other",
};

/** A date as YYYY-MM-DD in the phone's own time zone (Nigeria, for a Nigerian salon). */
export const isoDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
