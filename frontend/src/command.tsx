import { attainment } from "./finance";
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
import { Panel, Figure, Grid, Empty } from "./shared";
import { api, format } from "./types";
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
            {d.issues[key] ||
              "This service is unavailable for the selected snapshot."}
          </Empty>
        ) : (
          <>
            <Grid rows={f.rows} build={d.build} open={dealer} />
            {f.warnings.map((w) => (
              <p key={w}>{w}</p>
            ))}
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
  const hasProjection = !!d.charts.forecast;
  const series = hasProjection
    ? ["Retail", "Wholesale", "Forecast"]
    : ["Retail", "Wholesale"];
  const sales = (
    <Tabs value={view} onValueChange={setView} className="panel">
      <div className="between">
        <div>
          <h2>
            {view === "Retail"
              ? "Sales vs. Target"
              : view === "Wholesale"
                ? "Wholesale Sales"
                : "Revenue Forecast"}
          </h2>
          <p>
            {view === "Forecast"
              ? (d.charts.forecast?.period || "Next three months") +
                " · Provisional USD"
              : d.period + " · USD"}
          </p>
        </div>
        <TabsList aria-label="Revenue series">
          {series.map((v) => (
            <TabsTrigger key={v} value={v}>
              {v}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {series.map((v) => (
        <TabsContent key={v} value={v}>
          <Figure
            chart={d.charts[v === "Forecast" ? "forecast" : v]}
            build={d.build}
          />
          {v === "Forecast" && (
            <p>
              Next three complete months · provisional 80% interval where
              available. See Risk and forecasts for limitations.
            </p>
          )}
        </TabsContent>
      ))}
      <details>
        <summary>Monthly records & export</summary>
        <Grid rows={d.feeds.sales?.rows || []} build={d.build} />
      </details>
    </Tabs>
  );
  const table = (
    <Panel
      name="Dealer performance"
      note={d.period + " · Select a dealer for details"}
    >
      <Grid rows={rows} columns={dealerKeys} build={d.build} open={dealer} />
    </Panel>
  );
  function comparison(keys: string[], note: string) {
    const shown = keys.filter((k) => d.charts[k]);
    return shown.length ? (
      <div className="split equal">
        {shown.map((k) => (
          <Panel
            key={k}
            name={(d.charts[k].layout.title as { text: string }).text}
            note={d.date + " · " + note + " · Up to 10 records"}
          >
            <Figure chart={d.charts[k]} build={d.build} />
          </Panel>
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
            <Panel
              name="Dealers Below Sales Target"
              note="Historical gaps · USD"
            >
              <Figure chart={d.charts.gaps} build={d.build} />
            </Panel>
            <Panel
              name="Regional Sales Performance"
              note="Dealer attainment by territory · blank cells have no comparable target"
            >
              <Figure chart={d.charts.map} build={d.build} />
            </Panel>
          </div>
        )}
        {table}
      </>
    );
  if (page === "Inventory")
    return (
      <>
        <div className="split equal">
          <Panel
            name="Inventory Risk"
            note="Average days in stock and trailing three-month sales"
          >
            <Figure chart={d.charts.stock} build={d.build} />
          </Panel>
          <Panel
            name="Ageing Inventory"
            note="Units by dealer and product family"
          >
            <Figure chart={d.charts.aging} build={d.build} />
          </Panel>
        </div>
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
          Expected shortfall is a provisional ordering score. Projected
          shortfall is the monetary estimate. Estimates are synthetic and carry
          uncertainty.
        </div>
        {!scope.dealer &&
          comparison(
            ["risk", "probability"],
            "Next three months · Provisional ranking",
          )}
        {feed(
          "risks",
          "Financial risk ranking",
          "Next three complete months · Select a dealer to scope its forecast",
        )}
        {d.charts.forecast && (
          <Panel
            name="Dealer forecast"
            note={
              (d.charts.forecast.period || "Next three months") +
              " · USD · Nominal 80% interval where available"
            }
          >
            <Figure chart={d.charts.forecast} build={d.build} />
          </Panel>
        )}
        {scope.dealer &&
          feed(
            "forecast",
            "Dealer forecast records",
            "Provisional. The nominal 80% interval covered 78.75% in the inspected synthetic test, with lower coverage for small dealers.",
          )}
        {feed(
          "drivers",
          "Key Drivers of Dealer Risk",
          "Signed SHAP contributions describe the model, not causes.",
          "shap",
        )}
        {d.charts.bridge && (
          <Panel name="Projected shortfall" note="Target less forecast · USD">
            <Figure chart={d.charts.bridge} build={d.build} />
          </Panel>
        )}
        {feed(
          "priorities",
          "Actionable review queue",
          "Gate status first, then provisional order score. Human review required.",
        )}
        {feed(
          "demand",
          "Demand forecast",
          "Provisional units by territory and family. Sales may be supply constrained. The nominal 80% interval covered 75.03% in the inspected synthetic test.",
        )}
        {d.provenance && <Scenario d={d} scope={scope} />}
      </>
    );
  if (page === "Growth")
    return (
      <>
        {comparison(["parts", "history"], "Separate cohorts · Review only")}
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
        {feed(
          "crm",
          "Conversion intelligence",
          "Open opportunities by stage, win rate and median days to win. Stage counts are not cumulative conversions.",
          "funnel",
        )}
        {feed(
          "conversion",
          "CRM win ranking",
          d.date + " · First 10 ranked quotes where available · Review only",
          "quotes",
        )}
      </>
    );
  if (page === "Market")
    return (
      <>
        {comparison(["territories", "units"], "Synthetic territories")}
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
              ? "Actionability and provisional exposure"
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
                  {r.gate_status || r.territory_id} ·{" "}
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
          <div className="risk">
            <div className="between">
              <h3>Forecast outlook</h3>
              <Badge>{d.feeds.risks ? "Provisional" : "Unavailable"}</Badge>
            </div>
            <p>
              {d.feeds.risks
                ? "Projected shortfall is an estimate. Review uncertainty before acting."
                : "No matched forecast for this scope. Dealers Below Sales Target are historical."}
            </p>
          </div>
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
        <Panel
          name="Dealers Below Sales Target"
          note={d.period + " · Historical gaps in USD"}
        >
          <Figure chart={d.charts.gaps} build={d.build} />
        </Panel>
        <Panel
          name="Regional Sales Performance"
          note={d.period + " · Dealer attainment by territory"}
        >
          <Figure chart={d.charts.map} build={d.build} />
        </Panel>
      </div>
      {d.charts.stock && (
        <div className="split equal">
          <Panel
            name="Inventory Risk"
            note={
              (d.charts.stock.period || d.date) +
              " · Days in stock and trailing three-month unit sales"
            }
          >
            <Figure chart={d.charts.stock} build={d.build} />
          </Panel>
          <Panel
            name="Ageing Inventory"
            note={
              (d.charts.aging.period || d.date) +
              " · Units by dealer and family"
            }
          >
            <Figure chart={d.charts.aging} build={d.build} />
          </Panel>
        </div>
      )}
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
