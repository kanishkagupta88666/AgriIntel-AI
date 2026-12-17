import { attainment, dateRange } from "./finance";
import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ChartColumn,
  Truck,
  Target,
  CircleGauge,
  MessagesSquare,
  TriangleAlert,
  UsersRound,
} from "lucide-react";
import { Button } from "./ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "./ui/tabs";
import { BadgeWithDot as Badge } from "./ui/badge";
import { Panel, Figure, ChartPanel, Grid, PlainGrid, Empty } from "./shared";
import { api, format, chartTitle, title, territoryLabel } from "./types";
import type { Feed, Row } from "./types";
import type { Page, Workspace } from "./main";
const metrics = [
  ["Retail revenue", "retail_revenue_usd", ChartColumn, "Dealer sales"],
  [
    "Wholesale revenue",
    "wholesale_revenue_usd",
    Truck,
    "Manufacturer shipments",
  ],
  ["Retail target", "target_retail_usd", Target, "Planned sales"],
  ["Target attainment", "retail_attainment", CircleGauge, "Retail vs. plan"],
] as const;
const dealerKeys = [
  "dealer_id",
  "territory_id",
  "retail_revenue_usd",
  "target_retail_usd",
  "retail_attainment",
  "realized_gap_usd",
];
export function Command({
  d,
  page,
  scope,
  filter,
  go,
}: Workspace & { page: Page }) {
  const [view, setView] = useState("Retail");
  const rows = d.feeds.dealers?.rows || [],
    kpis = d.feeds.kpis?.rows[0],
    focus = d.feeds.priorities?.rows || d.feeds.behind?.rows || [];
  function dealer(id: string) {
    filter({ ...scope, dealer: id });
    go("Dealers");
  }
  function feed(key: string, name: string, note?: string, chart?: string) {
    const f = d.feeds[key];
    return (
      <Panel name={name} note={note}>
        {chart && d.charts[chart] && (
          <Figure chart={d.charts[chart]} build={d.build} />
        )}
        {!f ? (
          <Empty>
            {key === "drivers" && !scope.dealer
              ? "Select a dealer to see what drives its risk."
              : d.issues[key] ||
                "This service is unavailable for the selected snapshot."}
          </Empty>
        ) : (
          <>
            <PlainGrid rows={f.rows} build={d.build} open={dealer} />
            {!!f.warnings.length && (
              <details>
                <summary>Data notes ({f.warnings.length})</summary>
                {f.warnings.map((w) => (
                  <p key={w}>{w}</p>
                ))}
              </details>
            )}
          </>
        )}
      </Panel>
    );
  }
  const kpiStrip = (
    <div className="kpis">
      {metrics.map(([label, key, Icon, hint]) => (
        <section key={key}>
          <div className="flex items-center gap-2">
            <span>
              <Icon size={17} />
            </span>
            {label}
          </div>
          <strong title={String(kpis?.[key] ?? "")}>
            {format(key, kpis?.[key])}
          </strong>
          <p>{key === "retail_attainment" ? attainment(kpis?.[key]) : hint}</p>
        </section>
      ))}
    </div>
  );
  const unitNote = dateRange(d.period) + " · US dollars";
  const sales = (
    <Tabs value={view} onValueChange={setView} className="panel">
      <div className="between">
        <div>
          <h2>{view === "Retail" ? "Sales vs. Target" : "Wholesale Sales"}</h2>
          <p>{unitNote}</p>
        </div>
        {scope.dealer && (
          <TabsList aria-label="Revenue series">
            {["Retail", "Wholesale"].map((v) => (
              <TabsTrigger key={v} value={v}>
                {v === "Retail" ? "Sales vs. target" : "Wholesale"}
              </TabsTrigger>
            ))}
          </TabsList>
        )}
      </div>
      {["Retail", "Wholesale"].map((v) => (
        <TabsContent key={v} value={v}>
          <Figure chart={d.charts[v]} build={d.build} />
        </TabsContent>
      ))}
      <details>
        <summary>Monthly records &amp; export</summary>
        <Grid
          rows={d.feeds.sales?.rows || []}
          build={d.build}
          columns={[
            "period_start",
            "period_end",
            "retail_units",
            "retail_revenue_usd",
            "wholesale_revenue_usd",
            "target_retail_usd",
            "retail_attainment",
          ]}
        />
      </details>
    </Tabs>
  );
  const chartPanel = (key: string, name: string, empty: string) => (
    <ChartPanel
      chart={d.charts[key]}
      name={name}
      build={d.build}
      period={d.period}
      empty={empty}
    />
  );
  const regions = chartPanel(
    "regions",
    "Regional Sales Performance",
    "Territory sales are not available for these filters.",
  );
  const gaps = chartPanel(
    "gaps",
    "Dealers Below Target",
    "No dealers are below target for these filters.",
  );
  const outlook = chartPanel(
    "outlook",
    "Revenue Outlook",
    scope.family
      ? "The revenue outlook is not available for one product family. Clear the product family filter."
      : "The revenue outlook needs a forecast for every dealer in this view. It is not available for these filters.",
  );
  const aging = chartPanel(
    "aging",
    "Ageing Inventory",
    "No inventory snapshot is available for these filters.",
  );
  const table = (
    <Panel
      name="Dealer performance"
      note={dateRange(d.period) + " · Select a dealer for details"}
    >
      <Grid rows={rows} columns={dealerKeys} build={d.build} open={dealer} />
    </Panel>
  );
  function comparison(keys: string[]) {
    const shown = keys.filter((k) => d.charts[k]);
    return shown.length ? (
      <div className={shown.length > 1 ? "split equal" : ""}>
        {shown.map((k) => (
          <ChartPanel
            key={k}
            chart={d.charts[k]}
            name={chartTitle(d.charts[k])}
            build={d.build}
            period={d.period}
          />
        ))}
      </div>
    ) : null;
  }
  if (page === "Dealers")
    return (
      <>
        {scope.dealer && (
          <div className="between">
            <h2>Dealer {scope.dealer}</h2>
            <Button onClick={() => go("Copilot")}>
              <MessagesSquare />
              Investigate
            </Button>
          </div>
        )}
        {kpiStrip}
        {scope.dealer ? (
          sales
        ) : (
          <div className="split equal">
            {gaps}
            {regions}
          </div>
        )}
        {table}
      </>
    );
  if (page === "Inventory")
    return (
      <>
        {aging}
        {feed(
          "inventory",
          "Stock ledger",
          "Latest available inventory at snapshot cutoff",
        )}
      </>
    );
  if (page === "Forecasts")
    return (
      <>
        <div className="notice">
          <TriangleAlert />
          Forecasts are estimates from synthetic data and can be wrong,
          especially for small dealers. Full limitations are in Data notes.
        </div>
        <div className="split equal">
          {outlook}
          {!scope.dealer && d.charts.risk && comparison(["risk"])}
        </div>
        <RiskTable d={d} dealer={dealer} />
        {d.charts.forecast && (
          <ChartPanel
            chart={d.charts.forecast}
            name="Dealer Revenue Forecast"
            build={d.build}
            period={d.period}
          />
        )}
        {scope.dealer &&
          feed(
            "forecast",
            "Dealer forecast records",
            "Estimates. The range shown is where about 80% of past outcomes landed in testing; small dealers are less reliable.",
          )}
        {feed(
          "drivers",
          "What drives this dealer's risk",
          "Factors that push the dealer's risk up or down, as the model sees it. They are not proven causes.",
          "shap",
        )}
        {feed(
          "demand",
          "Demand forecast",
          "Expected units by territory and product family for the next three months. Actual sales may be limited by supply.",
        )}
        {d.provenance && <Scenario d={d} scope={scope} />}
      </>
    );
  if (page === "Growth")
    return (
      <>
        {comparison(["parts"])}
        {feed(
          "growth",
          "Parts potential",
          "Parts only · gross potential is not incremental revenue.",
        )}
        {feed(
          "replacement",
          "Replacement review",
          "Review only. No uplift inference.",
        )}
        {d.provenance && (
          <details className="panel">
            <summary>Replacement prospecting cohorts</summary>
            {feed(
              "replacement_no_family",
              "No same-family quote",
              "Review only. This cohort has weaker ranking evidence than the full population.",
            )}
            {feed(
              "replacement_no_open",
              "No open opportunity",
              "Review only. Full-cohort performance does not apply to prospecting.",
            )}
          </details>
        )}
        {feed(
          "ptx",
          "Precision upgrades",
          "Compatibility only. Unknown compatibility abstains.",
        )}
        {feed(
          "inactive",
          "Customer win-back",
          "Historical review only for withheld customers. Other likelihoods are exploratory.",
        )}
        {d.provenance &&
          feed(
            "historical",
            "Withheld win-back review",
            "Ordered by historical spend. Likelihood is withheld.",
          )}
      </>
    );
  if (page === "CRM")
    return (
      <>
        <CrmSummary d={d} />
        {feed(
          "conversion",
          "Quotes most likely to close",
          d.date + " · First 20 ranked quotes where available · Review only",
        )}
      </>
    );
  if (page === "Market")
    return (
      <>
        {comparison(["territories"])}
        {feed(
          "market",
          "Market signals",
          "Check publication dates and availability before interpreting observations.",
        )}
        <Panel name="Competitor research">
          <p>
            Public claims require dated sources.{" "}
            {d.available
              ? "Ask Copilot to retrieve evidence."
              : "Retrieval is unavailable for this snapshot."}
          </p>
          <Button variant="outline" onClick={() => go("Copilot")}>
            Open Copilot <ArrowRight />
          </Button>
        </Panel>
      </>
    );
  return (
    <>
      {kpiStrip}
      <div className="split">
        {sales}
        <Panel
          name="Priority review"
          note={
            d.feeds.priorities
              ? "Ordered by review priority, not by amount"
              : "Observed performance below plan"
          }
          tools={<UsersRound className="text-muted-foreground" size={19} />}
        >
          {focus.length ? (
            focus.slice(0, 3).map((r) => (
              <button
                key={String(r.dealer_id)}
                className="priority"
                onClick={() => dealer(String(r.dealer_id))}
              >
                <div className="between">
                  <strong>{r.dealer_id}</strong>
                  <ArrowUpRight size={16} />
                </div>
                <p>
                  {r.gate_status
                    ? statusWords[String(r.gate_status)] ||
                      title(String(r.gate_status))
                    : r.territory_id}{" "}
                  ·{" "}
                  {d.feeds.priorities
                    ? "Projected shortfall " +
                      format(
                        "projected_shortfall_usd",
                        r.projected_shortfall_usd,
                      )
                    : format("retail_attainment", r.retail_attainment) +
                      " of target"}
                </p>
                {!d.feeds.priorities && (
                  <strong>
                    {format("realized_gap_usd", r.realized_gap_usd)} observed
                    gap
                  </strong>
                )}
              </button>
            ))
          ) : (
            <Empty>No priorities in this scope.</Empty>
          )}
          <Button
            className="w-full"
            variant="outline"
            onClick={() => go("Forecasts")}
          >
            Risk and forecasts <ArrowRight />
          </Button>
        </Panel>
      </div>
      <div className="split equal">
        {regions}
        {gaps}
      </div>
      <div className="split equal">
        {outlook}
        {aging}
      </div>
      {table}
      {!!d.feeds.kpis?.warnings.length && (
        <details>
          <summary>Coverage notes</summary>
          {d.feeds.kpis.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </details>
      )}
    </>
  );
}

function Scenario({ d, scope }: Pick<Workspace, "d" | "scope">) {
  const [result, setResult] = useState<(Feed & { evidence: Row[] }) | null>(
    null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = new FormData(e.currentTarget);
    setResult(null);
    setError("");
    setBusy(true);
    try {
      setResult(
        await api("scenario", {
          build: d.build,
          scope,
          price_change: Number(values.get("price_change")),
          rate_change: Number(values.get("rate_change")),
        }),
      );
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel
      name="Price and financing scenario"
      note="Three-month what-if using assumed elasticities."
    >
      <form className="filters" onSubmit={run} onChange={() => setResult(null)}>
        <label>
          Price change (%)
          <input
            name="price_change"
            type="number"
            min={-15}
            max={15}
            step="any"
            defaultValue={0}
            required
            disabled={busy}
          />
        </label>
        <label>
          Rate change (points)
          <input
            name="rate_change"
            type="number"
            min={-3}
            max={3}
            step="any"
            defaultValue={0}
            required
            disabled={busy}
          />
        </label>
        <Button disabled={busy}>
          {busy ? "Calculating…" : "Run scenario"}
        </Button>
      </form>
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <Grid rows={result.rows} build={d.build} />
          {result.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          <p>Payment figures illustrate one financing example per family.</p>
          <details>
            <summary>Scenario evidence</summary>
            {result.evidence.map((e) => (
              <p key={String(e.evidence_id)}>
                {e.metric} · {e.source_kind} · {e.evidence_id}
              </p>
            ))}
          </details>
        </>
      )}
    </Panel>
  );
}

const statusWords: Record<string, string> = {
  actionable: "Ready for review",
  monitor: "Keep watching",
};
/** One ranking for a sales manager. Risk and review-queue records are joined by dealer. */
function RiskTable({
  d,
  dealer,
}: {
  d: Workspace["d"];
  dealer: (id: string) => void;
}) {
  const risks = d.feeds.risks,
    queue = d.feeds.priorities;
  if (!risks)
    return (
      <Panel name="Dealers most at risk of missing target">
        <Empty>
          {d.issues.risks || "Forecasts are unavailable for this selection."}
        </Empty>
      </Panel>
    );
  const status = new Map(
    (queue?.rows || []).map((r) => [String(r.dealer_id), r]),
  );
  const rows = risks.rows
    .map((r) => {
      const q = status.get(String(r.dealer_id));
      return {
        dealer_id: r.dealer_id,
        territory_id: r.territory_id,
        risk_probability: r.risk_probability,
        forecast_revenue_usd: r.forecast_revenue_usd,
        target_usd: r.target_usd,
        projected_shortfall_usd: r.projected_shortfall_usd,
        review_status: q
          ? statusWords[String(q.gate_status)] || title(String(q.gate_status))
          : "Not in review queue",
        window_start: r.window_start,
        window_end: r.window_end,
        forecast_low_80_usd: r.forecast_low_80_usd,
        forecast_high_80_usd: r.forecast_high_80_usd,
        expected_shortfall_score: q?.expected_shortfall_score ?? null,
        urgency: q?.urgency ?? null,
        actionability: q?.actionability ?? null,
        review_reasons: q?.review_reasons ?? null,
      };
    })
    .sort(
      (a, b) =>
        Number(b.projected_shortfall_usd ?? -1) -
        Number(a.projected_shortfall_usd ?? -1),
    );
  const first = risks.rows[0];
  const notes = [...risks.warnings, ...(queue?.warnings || [])];
  return (
    <Panel
      name="Dealers most at risk of missing target"
      note={
        (first?.window_start && first?.window_end
          ? dateRange(`${first.window_start} – ${first.window_end}`) + " · "
          : "") +
        "Sorted by projected shortfall. Review status shows which dealers are ready for a manager's review. Select a dealer for details."
      }
    >
      <PlainGrid
        rows={rows}
        build={d.build}
        open={dealer}
        main={[
          "dealer_id",
          "territory_id",
          "risk_probability",
          "forecast_revenue_usd",
          "target_usd",
          "projected_shortfall_usd",
          "review_status",
        ]}
      />
      {!!notes.length && (
        <details>
          <summary>Data notes ({notes.length})</summary>
          {notes.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </details>
      )}
    </Panel>
  );
}
function CrmSummary({ d }: { d: Workspace["d"] }) {
  const f = d.feeds.crm;
  if (!f)
    return (
      <Panel name="Open opportunities">
        <Empty>{d.issues.crm || "Unavailable for this snapshot."}</Empty>
      </Panel>
    );
  const order = ["lead", "quote", "negotiation"];
  const stages = order.map((stage) => ({
    stage: title(stage),
    open_opportunities:
      f.rows.find((r) => r.stage === stage && r.metric === "open_opportunities")
        ?.value ?? null,
    open_quoted_value_usd:
      f.rows.find(
        (r) => r.stage === stage && r.metric === "open_quoted_value_usd",
      )?.value ?? null,
  }));
  const one = (m: string) => f.rows.find((r) => r.metric === m)?.value;
  const win = one("win_rate_closed_12m"),
    closed = one("closed_12m"),
    days = one("median_days_to_win_12m");
  return (
    <Panel
      name="Open opportunities"
      note="Deals currently open at each stage. Counts are stocks, not conversions between stages."
    >
      {d.charts.funnel && <Figure chart={d.charts.funnel} build={d.build} />}
      <Grid
        rows={stages}
        build={d.build}
        columns={["stage", "open_opportunities", "open_quoted_value_usd"]}
      />
      <p>
        {typeof win === "number" && "Won " + format("win_rate", win) + " of "}
        {typeof closed === "number" &&
          format("closed", closed) + " deals closed in the last 12 months"}
        {typeof days === "number" &&
          ` · median ${format("days", days)} days to win`}
        . Quoted value is potential, not expected revenue.
      </p>
      {!!f.warnings.length && (
        <details>
          <summary>Data notes ({f.warnings.length})</summary>
          {f.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </details>
      )}
    </Panel>
  );
}
