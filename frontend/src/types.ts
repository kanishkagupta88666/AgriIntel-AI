export type Cell = string | number | null | boolean;
export type Row = Record<string, Cell>;
export type Chart = {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
};
export type Feed = { rows: Row[]; warnings: string[] };
export type Scope = {
  through: string;
  months: number;
  territory: string;
  dealer: string;
  family: string;
};
export type Rec = {
  action_id: string;
  rationale: string;
  owner_role: string;
  subject_ids: string[];
  feasibility: string;
  unresolved_approvals: string[];
  evidence_ids: string[];
  playbook_version: string;
};
export type Proposal = {
  plan?: {
    metric: string;
    unit: string;
    expected: number;
    days: number;
    due?: string;
  };
  territory?: string;
  investigation?: string;
  evidence?: Row[];
  proposal_id: string;
  to_state: string;
  recommendation: Rec;
  needs_revalidation: boolean;
  history: Row[];
  outcomes: Row[];
  feedback: Row[];
  chart?: Chart;
};
export type Dashboard = {
  identity?: string;
  automation?: {
    zone: string;
    next: Row[];
    runs: Row[];
    briefs: Array<{
      at: string;
      guidance: string;
      warnings: string[];
      actions: Row[];sources: Row[];risks: Row[];
      priorities: Row[];
      shortfalls: Row[];
      opportunities: Row[];
      trades: Row[];
      market: Row[];
      demand: Row[];
    }>;
  };
  ends: string[];
  build: string;
  date: string;
  period: string;
  sample: boolean;
  stale: boolean;
  validation: string;
  provenance?: Record<string, string>;
  available: boolean;
  options: Record<"territory" | "dealer" | "family", string[]>;
  feeds: Record<string, Feed>;
  charts: Record<string, Chart>;
  alerts: Row[];
  notifications: Row[];
  queue: Proposal[];
  issues: Record<string, string>;
};
export type Answer = {
  tables?: Record<string, Feed>;
  review_options?: Array<{ rec: Rec; ticket: string }>;
  answer: string;
  route: string;
  mode: string;
  validation: { passed: boolean; failures: string[] };
  trace: Row[];
  evidence: Row[];
  passages: {
    title: string;
    url: string;
    text: string;
    publisher: string;
    published_on: string;
  }[];
  recommendation?: Rec;
  ticket?: string;
  charts: Chart[];
};
declare global {
  interface Window {
    AGRI_REVIEW?: { records: Record<string, Dashboard>; answer: Answer };
  }
}
export const review = window.AGRI_REVIEW;
export async function api<T>(action: string, args: object): Promise<T> {
  if (review) {
    if (action !== "dashboard")
      throw Error(
        "Read-only review. Launch the Python adapter for interactive decisions.",
      );
    const { months, territory, dealer, family } = (args as { scope: Scope })
      .scope;
    const data = review.records[[months, territory, dealer, family].join("|")];
    if (!data) throw Error("No saved review for this filter.");
    return data as T;
  }
  const res = await fetch("/api/" + action, {
    signal: AbortSignal.timeout(95000),
    method: "POST",
    headers: { "Content-Type": "application/json", "X-AgriIntel": "product" },
    body: JSON.stringify(args),
  });
  const obj = await res.json();
  if (!res.ok) throw Error(obj.error || "Request failed");
  return obj;
}
export const initial: Scope = {
  through: "",
  months: 3,
  territory: "",
  dealer: "",
  family: "",
};
export const title = (s: string) =>
  s
    .replaceAll("_", " ")
    .replace(/ usd$/, " (USD)")
    .replace(/^./, (c) => c.toUpperCase());
export function format(key: string, v: Cell | undefined) {
  if (v == null) return "—";
  if (typeof v !== "number") return String(v);
  if (key === "expected_shortfall_usd" || key === "expected_shortfall_score")
    return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (/attainment|probability|win_rate/.test(key))
    return v.toLocaleString("en-US", {
      style: "percent",
      maximumFractionDigits: 1,
    });
  return v.toLocaleString(
    "en-US",
    key.endsWith("_usd")
      ? { style: "currency", currency: "USD", maximumFractionDigits: 0 }
      : { maximumFractionDigits: 2 },
  );
}
