/**
 * API layer: every call to the Python backend goes through here.
 * Requests are same-origin (/api/*, proxied by next.config.mjs) so the HttpOnly session
 * cookie is sent automatically; the token is never readable from JavaScript.
 */
export type User = { id: number; username: string };
export type Business = { id: number; name: string };
export type RunSummary = {
  id: number;
  label: string;
  created_at: string;
  digest: string;
  summary: string;
};
export type ReviewDecision = "Unreviewed" | "Valid" | "Confirmed anomaly" | "Needs investigation";

export type Mapping = Partial<Record<"date" | "revenue" | "expenses" | "cash_received" | "cash_paid", string>>;
export type Preview = { columns: string[]; rows: number; sample: Record<string, string>[]; suggested_mapping: Mapping };
export type Point = { date: string; value: number };
export type ForecastRow = { date: string; prediction: number; lower: number | null; upper: number | null };
export type Series = {
  model: string;
  actual: Point[];
  forecast: ForecastRow[];
  comparison: { Model: string; Status: string; "CV MAE": number | null; "CV RMSE": number | null }[];
  notes: string[];
  holdout: { mae: number; rmse: number } | null;
};
export type CashRow = { date: string; cash_received: number; cash_paid: number; net_cash: number; closing_cash: number; lower: number | null; upper: number | null };
export type CashProjection = {
  rows: CashRow[];
  summary: Record<string, number | string | null>;
  receipts_shifted_beyond_horizon: number;
};
export type Analysis = {
  ok: boolean;
  errors: string[];
  warnings: string[];
  period?: { from: string; to: string; months: number };
  kpis?: Record<string, number | null>;
  forecasts?: Record<string, Series>;
  cash?: { buffer: number; opening_cash: number; projections: Record<string, CashProjection> } | null;
  loan?: { emi: number; total_interest: number; schedule: { month: number; date: string; payment: number; interest: number; principal: number; remaining: number }[] } | null;
  health?: { score: number; band: string; note: string; checks: { name: string; weight: number; score: number; evidence: string; target: string; action: string }[] };
  loan_readiness?: { verdict: string; dscr: number | null; average_surplus: number; affordable_emi: number; affordable_principal: number; rate: number; months: number; note: string; checks: { name: string; status: "pass" | "watch" | "fail"; evidence: string; action: string }[] };
  alerts?: { Priority: string; Finding: string; Evidence: string; Action: string }[];
};
export type AnalysisOptions = {
  opening_cash?: number | null;
  buffer?: number;
  cash_basis?: boolean;
  scenario?: { receipts_pct?: number; payments_pct?: number; extra_monthly_cost?: number; delay_months?: number };
  loan?: { principal: number; annual_rate: number; months: number; upfront_spend?: number; existing_emi?: number; existing_in_paid?: boolean };
};

export type AiSource = "gemini" | "offline";
export type AiStatus = { enabled: boolean; model: string | null };
export type ChatTurn = { question: string; answer: string };
export type ChatReply = { answer: string; source: AiSource; notice: string | null };
export type Recommendation = { priority: string; title: string; action: string; reason: string; evidence: string[] };
export type RecommendationReply = { items: Recommendation[]; source: AiSource; notice: string | null };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      credentials: "same-origin",
      ...init,
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the Python API running?");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    // FastAPI returns a string for our errors and a list for request-validation errors.
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? "Please check the values you entered."
          : `Request failed (${response.status}).`;
    throw new ApiError(response.status, message);
  }
  return body as T;
}

export const json = (data: unknown): RequestInit => ({ body: JSON.stringify(data) });

// Only what the advisor needs: no file name, business name or uploaded rows.
export const advisorView = ({ forecasts, cash, loan, alerts }: Analysis) => ({
  forecasts: Object.fromEntries(
    Object.entries(forecasts ?? {}).map(([k, { model, actual, forecast }]) => [k, { model, actual, forecast }])
  ),
  cash,
  loan: loan && { emi: loan.emi, total_interest: loan.total_interest },
  alerts,
});

export const api = {
  ai: {
    status: () => request<AiStatus>("/ai/status"),
    chat: (analysis: Analysis, question: string, history: ChatTurn[]) =>
      request<ChatReply>("/ai/chat", { method: "POST", ...json({ analysis: advisorView(analysis), question, history }) }),
    recommendations: (analysis: Analysis) =>
      request<RecommendationReply>("/ai/recommendations", { method: "POST", ...json({ analysis: advisorView(analysis) }) }),
  },
  analysis: {
    preview: (filename: string, content_b64: string) =>
      request<Preview>("/analysis/preview", { method: "POST", ...json({ filename, content_b64 }) }),
    run: (filename: string, content_b64: string, mapping: Mapping, options: AnalysisOptions) =>
      request<Analysis>("/analysis/run", { method: "POST", ...json({ filename, content_b64, mapping, options }) }),
  },
  auth: {
    register: (username: string, password: string) =>
      request<{ user: User }>("/auth/register", { method: "POST", ...json({ username, password }) }),
    login: (username: string, password: string) =>
      request<{ user: User }>("/auth/login", { method: "POST", ...json({ username, password }) }),
    forgot: (email: string) => request<{ ok: true }>("/auth/forgot", { method: "POST", ...json({ email }) }),
    reset: (email: string, code: string, password: string) =>
      request<{ user: User }>("/auth/reset", { method: "POST", ...json({ email, code, password }) }),
    logout: () => request<{ ok: true }>("/auth/logout", { method: "POST" }),
    me: () => request<{ user: User }>("/auth/me"),
  },
  businesses: {
    list: () => request<{ businesses: Business[] }>("/businesses"),
    create: (name: string) => request<Business>("/businesses", { method: "POST", ...json({ name }) }),
    rename: (id: number, name: string) => request<Business>(`/businesses/${id}`, { method: "PUT", ...json({ name }) }),
    remove: (id: number) => request<{ ok: true }>(`/businesses/${id}`, { method: "DELETE" }),
    runs: (id: number) => request<{ runs: RunSummary[] }>(`/businesses/${id}/runs`),
    saveRun: (id: number, run: { label: string; digest: string; payload: object; summary: object }) =>
      request<{ id: number }>(`/businesses/${id}/runs`, { method: "POST", ...json(run) }),
    loadRun: (id: number, runId: number) =>
      request<{ payload: unknown }>(`/businesses/${id}/runs/${runId}`),
    reviews: (id: number) =>
      request<{ reviews: Record<string, { decision: ReviewDecision; notes: string }> }>(
        `/businesses/${id}/reviews`
      ),
    saveReviews: (id: number, reviews: { row_id: string; decision: ReviewDecision; notes?: string }[]) =>
      request<{ ok: true }>(`/businesses/${id}/reviews`, { method: "PUT", ...json({ reviews }) }),
  },
};
