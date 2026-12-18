import { dollars, pct, day } from "./finance";
export type Cell = string | number | null | boolean;
export type Row = Record<string, Cell>;
export type Chart = {
  key?: string;
  ref?: string;
  label?: string;
  period?: string;
  classification?: string;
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
export type Approval = string | { name: string; status?: string };
export type Explanation = {
  why?: string;
  evidence?: {
    label: string;
    value?: string | number | null;
    source?: string;
  }[];
  benefit?: {
    text?: string;
    projected?: boolean | string;
    amount_usd?: number | null;
  } | null;
  feasibility?: { status?: string; detail?: string };
  approvals?: Approval[];
  limitations?: string[];
};
export type Rec = {
  // Optional fields of the review contract. A server that predates it omits them.
  action_name?: string;
  explanation?: Explanation;
  reviewable?: boolean;
  review_blockers?: string[];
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
  // Optional queue fields of the review contract. Older servers send only the rest.
  dealer_id?: string;
  dealer_name?: string;
  issue?: string;
  action_id?: string;
  action_name?: string;
  explanation?: Explanation;
  priority?: string | number;
  estimated_impact?: { amount_usd?: number | null; label?: string } | null;
  status?: string;
  approvals?: { name: string; status?: string }[];
  outcome?: Record<string, unknown> | null;
  sandbox?: boolean;
  allowed_events?: string[];
  proposal_id: string;
  to_state: string;
  recommendation: Rec;
  needs_revalidation: boolean;
  history: Row[];
  outcomes: Row[];
  feedback: Row[];
  chart?: Chart;
};
export type BriefingStatus = {
  timezone?: string;
  schedule?: string;
  last_run?: string | null;
  last_status?: string | null;
  delivered_to_slack?: boolean | null;
  delivery_detail?: string | null;
  latest_brief?: string | { text?: string; summary?: string } | null;
  next_scheduled?: string | null;
  next_scheduled_text?: string | null;
};
export type Dashboard = {
  briefing?: string;
  briefing_status?: BriefingStatus | null;
  decision_mode?: string;
  actions?: Record<string, string>;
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
  readOnly?: boolean;
  queue: Proposal[];
  issues: Record<string, string>;
};
export type AnswerContext = Partial<
  Record<
    | "page"
    | "chart"
    | "metric"
    | "period"
    | "territory"
    | "dealer"
    | "family"
    | "forecast_window"
    | "data_date",
    string | null
  >
>;
export type Progress = {
  status: "running" | "completed" | "cancelled" | "failed" | "pending";
  stages: { label: string; elapsed_ms: number }[];
};
export type Answer = {
  progress?: Progress;
  // Optional contract fields. Older responses and saved fixtures omit them.
  conversation?: string;
  context?: AnswerContext;
  scope_changed?: boolean;
  clarification?: { question: string; options: string[] } | null;
  suggestions?: string[];
  usage?: {
    tokens_in: number | null;
    tokens_out: number | null;
    latency_ms: number | null;
    estimated_cost_usd: number | null;
  } | null;
  brief?: string;
  summary?: {
    agents_invoked: string[];
    investigation_id: string;
    execution_order: string[];
  };
  tables?: Record<string, Row[]>;
  limitations?: string[];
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
    chunk_id?: string;
    page?: number;
    published_on: string;
  }[];
  recommendation?: Rec;
  explanation?: Explanation;
  reviewable?: boolean;
  review_blockers?: string[];
  ticket?: string;
  charts: Chart[];
};
declare global {
  interface Window {
    AGRI_REVIEW?: { records: Record<string, Dashboard>; answer: Answer };
  }
}
export const review = window.AGRI_REVIEW;
export async function api<T>(
  action: string,
  args: object,
  credential = "",
  signal?: AbortSignal,
): Promise<T> {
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
    method: "POST",
    signal: signal
      ? AbortSignal.any([
          signal,
          AbortSignal.timeout(action === "cancel" ? 5000 : 100000),
        ])
      : AbortSignal.timeout(action === "cancel" ? 5000 : 100000),
    headers: {
      "Content-Type": "application/json",
      "X-AgriIntel": "product",
      ...(credential ? { "X-Review-Key": credential } : {}),
    },
    body: JSON.stringify(args),
  });
  const obj = await res.json();
  if (!res.ok) throw Error(obj.error || "Request failed");
  return obj;
}
/** Territory names, remembered from every unfiltered or filtered load, because a filter narrows the feed. */
export const territoryNames: Record<string, string> = {};
export function learnTerritories(rows: Row[] | undefined) {
  for (const r of rows || [])
    if (typeof r.territory_id === "string" && typeof r.name === "string")
      territoryNames[r.territory_id] = r.name;
}
export const territoryLabel = (id: string) =>
  territoryNames[id] ? `${territoryNames[id]} (${id})` : id;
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
  if (typeof v === "string" && /^T\d+$/.test(v) && /territory/.test(key))
    return territoryLabel(v);
  if (
    typeof v === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(v) &&
    /date|_on$|_at$|period|window|as_of|month/.test(key)
  )
    return day(v);
  if (
    typeof v === "string" &&
    (/^[a-z][a-z0-9]*(_[a-z0-9]+)+$/.test(v) || /family$/.test(key))
  )
    return title(v);
  if (typeof v !== "number") return String(v);
  if (key === "expected_shortfall_usd" || key === "expected_shortfall_score")
    return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (/attainment|probability|win_rate|change$/.test(key)) return pct(v);
  if (/_usd(?:_|$)/.test(key)) return dollars(v);
  return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
}
export const chartTitles: Record<string, string> = {
  Retail: "Sales vs. Target",
  Wholesale: "Wholesale Sales",
  regions: "Regional Sales Performance",
  gaps: "Dealers Below Target",
  outlook: "Revenue Outlook",
  aging: "Ageing Inventory",
  forecast: "Dealer Revenue Forecast",
  bridge: "Projected Shortfall",
  shap: "Key Drivers of Dealer Risk",
  funnel: "Open Opportunities",
};
export const chartTitle = (c: Chart) =>
  chartTitles[c.key || ""] ||
  c.label ||
  String((c.layout.title as { text?: string } | undefined)?.text || "Chart");

/** Option lists only narrow when a filter is applied, so every load adds to what is remembered. */
export const known = {
  dealers: new Set<string>(),
  families: new Set<string>(),
  dealerTerritory: {} as Record<string, string>,
};
export function learnOptions(d: Dashboard) {
  d.options.dealer.forEach((x) => known.dealers.add(x));
  d.options.family.forEach((x) => known.families.add(x));
  for (const r of d.feeds.dealers?.rows || [])
    if (typeof r.dealer_id === "string" && typeof r.territory_id === "string")
      known.dealerTerritory[r.dealer_id] = r.territory_id;
}
/** Dealers a territory contains, decided locally. Without a known mapping all dealers stay listed. */
export function dealersFor(territory: string, listed: string[]) {
  const all = [...new Set([...listed, ...known.dealers])].sort();
  if (!territory || !Object.keys(known.dealerTerritory).length) return all;
  return all.filter((x) => known.dealerTerritory[x] === territory);
}
