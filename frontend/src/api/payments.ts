import { api } from "./client";
import type { ExamTicket } from "./tickets";

export type PaymentIntent = {
  id: number;
  public_id: string;
  purpose: string;
  amount_cents: number;
  currency: string;
  status: string;
  driver: string;
  external_id: string | null;
  checkout_url: string | null;
  course_id: number | null;
  ticket_order_id: number | null;
  buyer_email: string | null;
  paid_at: string | null;
  created_at: string;
};

export type CheckoutResponse = {
  intent: PaymentIntent;
  checkout_url: string;
  driver: string;
};

export type ProviderStatus = {
  id: string;
  label: string;
  configured: boolean;
  enabled: boolean;
};

export type PayriffCredentials = {
  merchant_id: string | null;
  secret_configured: boolean;
  secret_hint: string | null;
  api_base: string | null;
  source: string | null;
};

export type EpointCredentials = {
  public_key: string | null;
  private_configured: boolean;
  private_hint: string | null;
  source: string | null;
};

export type KapitalCredentials = {
  username: string | null;
  password_configured: boolean;
  password_hint: string | null;
  test_mode: boolean;
  source: string | null;
};

export type PaymentSettings = {
  active_driver: string;
  drivers: string[];
  enabled_drivers: string[];
  providers: ProviderStatus[];
  config: Record<string, unknown>;
  wallet_enabled: boolean;
  payriff_configured: boolean;
  payriff?: PayriffCredentials | null;
  epoint_configured: boolean;
  epoint?: EpointCredentials | null;
  kapital_configured: boolean;
  kapital?: KapitalCredentials | null;
  mock_available: boolean;
  web_checkout_base: string | null;
};

export async function createWalletTopup(payload: {
  course_id: number;
  amount: number;
  return_url?: string;
  cancel_url?: string;
}) {
  const { data } = await api.post<CheckoutResponse>("/api/payments/wallet-topup", payload);
  return data;
}

export async function fetchPaymentIntent(publicId: string) {
  const { data } = await api.get<PaymentIntent>(`/api/payments/intents/${publicId}`);
  return data;
}

export async function syncPaymentIntent(publicId: string) {
  const { data } = await api.post<PaymentIntent>(`/api/payments/intents/${publicId}/sync`);
  return data;
}

export async function mockCompletePayment(publicId: string) {
  const { data } = await api.post<PaymentIntent>(`/api/payments/mock/complete/${publicId}`);
  return data;
}

export async function getPaymentSettings() {
  const { data } = await api.get<PaymentSettings>("/api/admin/settings/payments");
  return data;
}

export async function updatePaymentSettings(payload: {
  active_driver: string;
  config?: Record<string, unknown>;
  wallet_enabled?: boolean;
  enabled_drivers?: string[];
  payriff_merchant_id?: string | null;
  payriff_secret_key?: string | null;
  payriff_api_base?: string | null;
  epoint_public_key?: string | null;
  epoint_private_key?: string | null;
  kapital_username?: string | null;
  kapital_password?: string | null;
  kapital_test_mode?: boolean | null;
}) {
  const { data } = await api.put<PaymentSettings>("/api/admin/settings/payments", payload);
  return data;
}

export async function fetchPublicTicket(ticketId: number) {
  const { data } = await api.get<ExamTicket>(`/api/public/tickets/${ticketId}`);
  return data;
}

export async function publicTicketCheckout(
  ticketId: number,
  payload: {
    buyer_name: string;
    buyer_email: string;
    buyer_phone?: string;
    quantity?: number;
    notes?: string;
    return_url?: string;
    cancel_url?: string;
  }
) {
  const { data } = await api.post<CheckoutResponse>(`/api/public/tickets/${ticketId}/checkout`, payload);
  return data;
}

export async function studentTicketCheckout(
  ticketId: number,
  payload?: { quantity?: number; notes?: string; return_url?: string; cancel_url?: string }
) {
  const { data } = await api.post<CheckoutResponse>(`/api/student/tickets/${ticketId}/checkout`, payload ?? {});
  return data;
}
