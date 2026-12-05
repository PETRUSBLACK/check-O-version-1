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

export interface DaySummary {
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
    staff?: string;
    unit_price: string;
    quantity: number;
  }[];
  payments: { method: PayMethod; amount: string; reference?: string }[];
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

  summary: async (date?: string) => (await api.get<DaySummary>("/salon/summary/", { params: date ? { date } : {} })).data,
};

/** Refresh everything on screen that depends on the till. */
export const salonKeys = ["salon-summary", "salon-jobs"] as const;

export const methodLabel: Record<PayMethod, string> = { cash: "Cash", transfer: "Transfer", card: "Card / POS" };
