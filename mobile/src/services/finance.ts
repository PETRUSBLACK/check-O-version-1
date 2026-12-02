import { api } from "../config/api";

/** Where an order's money stands for the shop. */
export type EarningState = "waiting" | "payable" | "settled";

export interface EarningItem {
  order_id: string;
  state: EarningState;
  order_status: string;
  goods_total: string;
  commission: string;
  delivery_fee: string;
  /** What Check-O pays the shop for this order. */
  amount: string;
  paid_at: string | null;
}

export interface Payout {
  id: string;
  date: string;
  order_count: number;
  net_amount: string;
  status: "pending" | "paid";
  transfer_reference: string;
  paid_at: string | null;
}

export interface Earnings {
  business: { id: string; name: string };
  /** Collected or delivered: Check-O owes this and pays it at midnight. */
  ready_to_be_paid: string;
  /** Paid by the shopper, but not collected or delivered yet. */
  waiting_for_collection: string;
  /** In a midnight batch that has not been transferred yet. */
  payout_on_its_way: string;
  paid_out_total: string;
  /** Refunds and fees that will come off the next payout. */
  pending_deductions: string;
  next_payout_at: string;
  bank_details_set: boolean;
  items: EarningItem[];
  settlements: Payout[];
}

export interface BankDetails {
  bank_name: string;
  account_number: string;
  account_name: string;
  complete: boolean;
}

export const financeService = {
  earnings: async () => (await api.get<Earnings>("/vendor/earnings/")).data,
  bank: async () => (await api.get<BankDetails>("/vendor/bank-details/")).data,
  saveBank: async (body: Omit<BankDetails, "complete">) =>
    (await api.put<BankDetails>("/vendor/bank-details/", body)).data,
};

export const earningLook = (state: EarningState) =>
  ({
    waiting: { label: "Waiting for collection", tone: "waiting" as const },
    payable: { label: "Ready to be paid", tone: "done" as const },
    settled: { label: "In a payout", tone: "active" as const },
  })[state];
