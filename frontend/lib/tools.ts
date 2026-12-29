/** API calls for samples, file conversion, customers, transactions, invoices, reminders and the PDF. */
import { AnalysisOptions, ApiError, Mapping, ReviewDecision, User, json, request } from '@/lib/api';

export type UploadFile = { filename: string; content_b64: string };
export type Sample = { id: string; name: string; kind: string; story: string; shows: string; options: AnalysisOptions };
export type SampleFiles = Sample & { files: { financials: UploadFile; invoices: UploadFile; transactions: UploadFile } };
export type Converted = { kind: 'monthly' | 'converted' | 'unknown'; csv?: string; notes?: string[]; opening_cash?: number | null; header_row?: number; files?: { filename: string; kind: string }[] };

export type Ranked = { name: string; revenue: number; invoices: number; share: number; profit: number | null; margin: number | null };
export type OpenInvoice = { invoice_id: string; customer: string; amount: number; due_date: string; days_overdue: number; late_probability: number; typical_days_late: number; expected_date: string | null; action: string };
export type Payments = {
  as_of: string; learned_from: number; late_rate: number | null; method: string; notes: string[];
  evaluation: { trained_on: number; tested_on: number; accuracy: number; baseline_accuracy: number; auc: number; history_auc: number; precision: number | null; recall: number } | null;
  open: OpenInvoice[]; open_count: number; open_total: number; overdue_total: number; at_risk_total: number;
  customers: { name: string; invoices: number; late_rate: number; average_days_late: number }[];
};
export type CustomerInsights = { period: { from: string; to: string }; invoices: number; revenue: number; customers: Ranked[]; products: Ranked[]; payments: Payments | null; findings: string[]; notes: string[] };

export type ScreenedRow = { row_id: string; date?: string; amount: number; description: string; vendor: string; category: string; possible_duplicate: boolean; review_reason: string; decision: ReviewDecision; notes: string };
export type Screening = { total: number; flagged: number; duplicates: number; rows: ScreenedRow[]; metrics: Record<string, number | null>; notes: string[] };
export type InvoiceRead = { text: string; notes: string[]; fields: { invoice_id: string; due_date: string; amount: number | null; description: string } };
export type Reminder = { date: string; title: string; detail: string; kind: string; days_left: number };
export type ReminderSettings = { gst: 'monthly' | 'quarterly' | 'none'; state_group: '22' | '24'; tds: boolean; advance_tax: 'regular' | 'presumptive' | 'none' };

const post = (data: unknown): RequestInit => ({ method: 'POST', ...json(data) });

export const tools = {
  demo: () => request<{ user: User }>('/auth/demo', { method: 'POST' }),
  samples: () => request<{ samples: Sample[] }>('/samples'),
  sample: (id: string) => request<SampleFiles>(`/samples/${id}`),
  convert: (files: UploadFile[]) => request<Converted>('/tools/convert', post({ files })),
  customers: (file: UploadFile) => request<CustomerInsights>('/tools/customers', post(file)),
  transactions: (businessId: number, file: UploadFile) => request<Screening>(`/businesses/${businessId}/transactions`, post(file)),
  invoice: (file: UploadFile) => request<InvoiceRead>('/tools/invoice', post(file)),
  reminders: (s: ReminderSettings) =>
    request<{ today: string; items: Reminder[] }>(`/tools/reminders?gst=${s.gst}&state_group=${s.state_group}&tds=${s.tds}&advance_tax=${s.advance_tax}`),
  report: async (body: UploadFile & { business: string; mapping: Mapping; options: AnalysisOptions }) => {
    const response = await fetch('/api/tools/report', { ...post(body), credentials: 'same-origin', headers: { 'Content-Type': 'application/json' } });
    if (!response.ok) {
      const detail = (await response.json().catch(() => null))?.detail;
      throw new ApiError(response.status, typeof detail === 'string' ? detail : 'The report could not be created.');
    }
    return response.blob();
  },
};
