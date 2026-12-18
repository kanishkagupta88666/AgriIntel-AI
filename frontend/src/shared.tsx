import { moneyPlot, relabel, dateRange, day } from "./finance";
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ArrowUpRight,
  ArrowUpDown,
  Download,
  Search,
  Inbox,
  Maximize2,
  MessageCircleQuestion,
} from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from "./ui/table";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "./ui/dialog";
import {
  format,
  title,
  chartTitle,
  territoryLabel,
  type Row,
  type Chart,
} from "./types";

export function Modal({
  name,
  hint,
  close,
  children,
}: {
  name: string;
  hint: string;
  close: () => void;
  children: ReactNode;
}) {
  const [trigger] = useState(() => document.activeElement);
  return (
    <Dialog open onOpenChange={(v) => !v && close()}>
      <DialogContent
        className="max-h-[88dvh] overflow-auto sm:max-w-2xl"
        onCloseAutoFocus={(event) => {
          if (trigger instanceof HTMLElement && trigger.isConnected) {
            event.preventDefault();
            trigger.focus();
          }
        }}
      >
        <DialogTitle>{name}</DialogTitle>
        <DialogDescription>{hint}</DialogDescription>
        {children}
      </DialogContent>
    </Dialog>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox aria-hidden />
      {children}
    </div>
  );
}
export function Panel({
  name,
  note,
  tools,
  children,
}: {
  name: string;
  note?: string;
  tools?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      <div className="between">
        <div>
          <h2>{name}</h2>
          {note && <p>{note}</p>}
        </div>
        {tools}
      </div>
      {children}
    </section>
  );
}
const names: Record<string, string> = {
  dealer_id: "Dealer",
  territory_id: "Territory",
  customer_id: "Customer",
  opportunity_id: "Opportunity",
  product_family: "Product family",
  retail_revenue_usd: "Retail sales",
  wholesale_revenue_usd: "Wholesale sales",
  target_retail_usd: "Target",
  target_usd: "Target",
  realized_gap_usd: "Observed gap",
  retail_attainment: "Attainment",
  retail_units: "Retail units",
  risk_probability: "Chance of missing target",
  forecast_revenue_usd: "Forecast revenue",
  forecast_low_80_usd: "Low estimate (80% range)",
  forecast_high_80_usd: "High estimate (80% range)",
  projected_shortfall_usd: "Projected shortfall",
  expected_shortfall_usd: "Review order score",
  expected_shortfall_score: "Review order score",
  review_status: "Review status",
  review_reasons: "Why it is queued",
  window_start: "Forecast starts",
  window_end: "Forecast ends",
  urgency: "Urgency",
  actionability: "Actionability",
  forecast_units: "Expected units",
  low_80_units: "Low estimate",
  high_80_units: "High estimate",
  seasonal_naive_units: "Simple baseline",
  realized_units: "Actual units",
  horizon: "Months ahead",
  month: "Month",
  units_on_hand: "Units on hand",
  aged_units: "Aged units (over 180 days)",
  avg_days_in_stock: "Average days in stock",
  avg_days_at_dealer: "Average days at dealer",
  months_of_supply: "Months of supply",
  floorplan_expiring_units: "Floor-plan expiring",
  units_sold_trailing_3m: "Sold, last 3 months",
  snapshot_date: "Snapshot date",
  probability: "Likelihood",
  applicability: "Eligibility",
  applicability_reason: "Eligibility note",
  value_usd: "Potential value",
  expected_value_usd: "Expected value",
  quoted_value_usd: "Quoted value",
  value_36m_usd: "Spend, last 36 months",
  months_inactive: "Months inactive",
  inactivity_ratio: "Inactivity ratio",
  retail_usd_12m: "Retail sales, 12 months",
  retail_units_12m: "Units sold, 12 months",
  yoy_change: "Change on last year",
  forecast_units_3m: "Forecast units, 3 months",
  units_per_1000_acres: "Units per 1,000 acres",
  customer_acres: "Customer acres",
  contribution_logodds: "Effect on risk",
  feature_value: "Value",
  feature: "Factor",
};
// Columns kept out of the main view of a plain table. They stay in "All columns" and in the CSV.
const technical = new Set([
  "rank",
  "prediction_id",
  "as_of",
  "window_start",
  "window_end",
  "forecast_low_80_usd",
  "forecast_high_80_usd",
  "expected_shortfall_usd",
  "expected_shortfall_score",
  "realized_revenue_usd",
  "realized_shortfall_usd",
  "evaluation_role",
  "urgency",
  "actionability",
  "review_reasons",
  "horizon",
  "seasonal_naive_units",
  "applicability_reason",
  "ranker",
  "family_open_quotes",
  "open_opps",
  "unit_id",
  "upgrade_product_id",
  "kind",
  "avg_days_at_dealer",
  "floorplan_expiring_units",
  "units_sold_trailing_3m",
  "inactivity_ratio",
  "size_band",
  "period_start",
  "period_end",
  "is_complete",
  "name",
  "units_per_1000_acres",
  "customer_acres",
]);
/** A table for a manager: plain headers and the useful columns, with every column one click away. */
export function PlainGrid({
  rows,
  build,
  open,
  main,
  hide = technical,
}: {
  rows: Row[];
  build: string;
  open?: (id: string) => void;
  main?: string[];
  hide?: Set<string>;
}) {
  if (!rows.length) return <Empty>No records for this selection.</Empty>;
  const keys = Object.keys(rows[0]);
  const shown = main || keys.filter((k) => !hide.has(k));
  return (
    <>
      <Grid rows={rows} build={build} open={open} columns={shown} />
      {shown.length < keys.length && (
        <details>
          <summary>All columns</summary>
          <Grid rows={rows} build={build} open={open} />
        </details>
      )}
    </>
  );
}
export function Grid({
  rows,
  build,
  open,
  columns,
}: {
  rows: Row[];
  build: string;
  open?: (id: string) => void;
  columns?: string[];
}) {
  const [query, setQuery] = useState(""),
    [order, sort] = useState({ key: "", dir: 1 });
  if (!rows.length) return <Empty>No records for this selection.</Empty>;
  const keys = columns || Object.keys(rows[0]);
  const filtered = rows.filter((r) =>
    keys.some((k) =>
      String(r[k] ?? "")
        .toLowerCase()
        .includes(query.toLowerCase()),
    ),
  );
  if (order.key)
    filtered.sort((a, b) => {
      const x = a[order.key],
        y = b[order.key];
      return x == null
        ? y == null
          ? 0
          : 1
        : y == null
          ? -1
          : order.dir *
            (typeof x === "number" && typeof y === "number"
              ? x - y
              : String(x).localeCompare(String(y)));
    });
  function download() {
    const csv = [
      [
        "data_build_id",
        ...keys.map((k) =>
          k === "expected_shortfall_usd" ? "expected_shortfall_score" : k,
        ),
      ],
      ...filtered.map((r) => [build, ...keys.map((k) => r[k])]),
    ]
      .map((line) =>
        line
          .map(
            (v) =>
              '"' +
              (typeof v === "string" && /^[\s=+@-]/.test(v) ? "'" : "") +
              String(v ?? "").replaceAll('"', '""') +
              '"',
          )
          .join(","),
      )
      .join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "AgriIntel-" + build + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <>
      <div className="between py-3">
        <label className="relative">
          <Search className="absolute left-3 top-2.5" size={16} />
          <Input
            aria-label="Search table"
            className="pl-9"
            placeholder="Search records"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <Button variant="outline" onClick={download}>
          <Download />
          CSV
        </Button>
      </div>
      <Table>
        <TableHeader>
          <TableRow>
            {keys.map((k) => (
              <TableHead
                className={
                  rows.some((r) => typeof r[k] === "number") ? "text-right" : ""
                }
                key={k}
                aria-sort={
                  order.key === k
                    ? order.dir === 1
                      ? "ascending"
                      : "descending"
                    : "none"
                }
              >
                <button
                  onClick={() =>
                    sort({ key: k, dir: order.key === k ? -order.dir : 1 })
                  }
                >
                  {names[k] || title(k)} <ArrowUpDown size={12} />
                </button>
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {filtered.map((r, i) => (
            <TableRow key={i}>
              {keys.map((k) => (
                <TableCell
                  title={String(r[k] ?? "")}
                  className={typeof r[k] === "number" ? "text-right" : ""}
                  key={k}
                >
                  {k === "dealer_id" && open ? (
                    <button className="link" onClick={() => open(String(r[k]))}>
                      {r[k]} <ArrowUpRight className="inline" size={14} />
                    </button>
                  ) : (
                    format(k, r[k])
                  )}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {!filtered.length && <Empty>No matching records.</Empty>}
    </>
  );
}
declare global {
  interface Window {
    Plotly: {
      newPlot: (
        el: HTMLElement,
        d: Chart["data"],
        l: Chart["layout"],
        config: object,
      ) => Promise<void>;
      purge: (el: HTMLElement) => void;
      Plots: { resize: (el: HTMLElement) => void };
    };
  }
}
export type FocusPick = { id: string; kind: "dealer" | "territory" };
export const AskChart = createContext<
  (chart: Chart, focus?: FocusPick) => void
>(() => {});
const classes: Record<string, string> = {
  outlook: "Observed history · Provisional forecast",
};
function moneyAxes(layout: Chart["layout"]) {
  // Charts are read, not explored: no zoom or drag, so ticks stay as designed.
  layout.dragmode = false;
  for (const key of Object.keys(layout))
    if (/^[xy]axis\d*$/.test(key))
      (layout[key] as Record<string, unknown>).fixedrange = true;
}
export function Figure({
  chart,
  build,
  large = false,
  bare = false,
  empty = "Chart unavailable for these records.",
}: {
  chart?: Chart;
  build: string;
  large?: boolean;
  bare?: boolean;
  empty?: string;
}) {
  const ask = useContext(AskChart);
  const ref = useRef<HTMLDivElement>(null),
    [wide, set] = useState(false),
    [failed, fail] = useState(false),
    [picked, pick] = useState<FocusPick>();
  const kind = (chart?.layout.meta as { focus?: FocusPick["kind"] } | undefined)
    ?.focus;
  useEffect(() => {
    const el = ref.current;
    if (!el || !chart) return;
    const plot = window.Plotly;
    const figure = structuredClone(chart);
    relabel(figure, territoryLabel);
    moneyPlot(figure, territoryLabel);
    moneyAxes(figure.layout);
    if (bare)
      for (const k of ["xaxis", "yaxis"])
        (figure.layout[k] as Record<string, unknown> | undefined) &&
          ((figure.layout[k] as Record<string, unknown>).title = "");
    delete figure.layout.title; // the panel header carries the business title
    plot
      .newPlot(el, figure.data, figure.layout, {
        displaylogo: false,
        responsive: true,
        displayModeBar: false,
      })
      .then(() => {
        (el as unknown as PlotlyEvents).on?.("plotly_click", (event) => {
          const id = event.points?.[0]?.customdata?.[0];
          if (kind && typeof id === "string") pick({ id, kind });
        });
      })
      .catch(() => fail(true));
    const observer = new ResizeObserver(() => {
      if (el.clientWidth) plot.Plots.resize(el);
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      plot.purge(el);
    };
  }, [chart, kind, bare]);
  useEffect(() => pick(undefined), [chart]);
  if (!chart?.data.length || failed) return <Empty>{empty}</Empty>;
  const name = chartTitle(chart);
  const ids = kind
    ? [
        ...new Set(
          chart.data.flatMap((t) =>
            ((t.customdata as unknown[][] | undefined) || []).map((c) =>
              String(c[0]),
            ),
          ),
        ),
      ]
    : [];
  const note = (chart.layout.meta as { note?: string } | undefined)?.note;
  return (
    <>
      <div
        ref={ref}
        className="figure"
        data-key={chart.key}
        role="group"
        aria-label={name}
      />
      {note && !bare && <p className="figure-note">{note}</p>}
      {picked && !bare && (
        <div className="pick" role="status">
          <span>
            {picked.kind === "dealer" ? "Dealer" : "Territory"}{" "}
            <strong>{picked.id}</strong> selected
          </span>
          <Button
            size="xs"
            onClick={() => {
              ask(chart, picked);
              pick(undefined);
            }}
          >
            Ask about {picked.id}
          </Button>
          <Button size="xs" variant="ghost" onClick={() => pick(undefined)}>
            Clear
          </Button>
        </div>
      )}
      {!bare && (
        <div className="figure-foot">
          <small title={build}>
            {classes[chart.key || ""] || chart.classification || "Source"}
          </small>
          {!!ids.length && (
            <select
              aria-label={`Select a ${kind} in ${name}`}
              value=""
              onChange={(e) =>
                e.target.value && kind && pick({ id: e.target.value, kind })
              }
            >
              <option value="">Select a {kind}…</option>
              {ids.map((id) => (
                <option key={id}>{id}</option>
              ))}
            </select>
          )}
          {chart.ref && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={`Ask about this chart: ${name}`}
              onClick={() => {
                set(false);
                ask(chart);
              }}
            >
              <MessageCircleQuestion /> Ask about this chart
            </Button>
          )}
          {!large && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={`Expand chart: ${name}`}
              onClick={() => set(true)}
            >
              <Maximize2 />
              Expand
            </Button>
          )}
        </div>
      )}
      {wide && (
        <Modal
          name={name}
          hint="Hover over a bar or point for exact values."
          close={() => set(false)}
        >
          <Figure chart={chart} build={build} large />
        </Modal>
      )}
    </>
  );
}
type PlotlyEvents = {
  on?: (
    name: string,
    handler: (e: { points?: { customdata?: unknown[] }[] }) => void,
  ) => void;
};
/** A panel with the chart's business title, its date range and its one unit. */
export function ChartPanel({
  chart,
  name,
  build,
  period,
  empty,
}: {
  chart?: Chart;
  name: string;
  build: string;
  period: string;
  empty?: string;
}) {
  const meta = (chart?.layout.meta || {}) as { period?: string; unit?: string };
  const when = meta.period
    ? meta.period
    : chart?.period
      ? /^\d{4}-\d{2}-\d{2}$/.test(chart.period)
        ? "Snapshot " + day(chart.period)
        : dateRange(chart.period)
      : dateRange(period);
  return (
    <Panel name={name} note={[when, meta.unit].filter(Boolean).join(" · ")}>
      <Figure chart={chart} build={build} empty={empty} />
    </Panel>
  );
}
