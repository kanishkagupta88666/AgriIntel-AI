import assert from "node:assert/strict";
import {
  dollars,
  exactDollars,
  pct,
  count,
  day,
  dateRange,
  compactText,
  moneyPlot,
  relabel,
  monthYear,
  attainment,
} from "./src/finance.ts";

assert.equal(dollars(480583753.58), "$480.6M");
assert.equal(dollars(3899109.48), "$3.90M");
assert.equal(dollars(-1150000000), "−$1.15B");
assert.equal(
  compactText("Revenue $480,583,753.58, gap $3,899,109.48."),
  "Revenue $480.6M, gap $3.90M.",
);
assert.equal(
  compactText("$2.3 billion, 17 units, 5%"),
  "$2.3 billion, 17 units, 5%",
);
assert.equal(attainment(1.085), "8.5% above target");
assert.equal(attainment(0.85), "15.0% below target");
const fig = {
  data: [{ type: "bar", y: [480583753.58] }],
  layout: { yaxis: { tickprefix: "$" } },
};
moneyPlot(fig);
assert.equal(fig.data[0].y[0], 480583753.58);
assert.equal(fig.data[0].hovertext[0], "$480.6M");
assert.ok(fig.layout.yaxis.ticktext.includes("$400.0M"));

assert.equal(exactDollars(480583753.58), "$480,583,753.58");
assert.equal(pct(1.0847), "108.5%");
assert.equal(pct(0.85), "85.0%");
assert.equal(count(1475), "1,475");
assert.equal(day("2026-07-01"), "Jul 1, 2026");
assert.equal(dateRange("2026-07-01 – 2026-09-30"), "Jul 1 – Sep 30, 2026");
assert.equal(dateRange("2025-11-01 – 2026-01-31"), "Nov 1, 2025 – Jan 31, 2026");
assert.equal(
  compactText("Attainment was 108.47% on 1,475 units, 5% elsewhere."),
  "Attainment was 108.5% on 1,475 units, 5% elsewhere.",
);
assert.equal(attainment(1.0847), "8.5% above target");
assert.equal(attainment(null), "No comparable target");

// Horizontal bars format the x axis and keep original numbers.
const gaps = {
  key: "gaps",
  data: [
    {
      type: "bar",
      orientation: "h",
      name: "Gap to target",
      y: ["D1", "D2"],
      x: [3899109.48, 900000],
      customdata: [
        ["D1", "T01", 10000000, 13899109.48, 0.7195],
        ["D2", "T02", 100, 900100, 0.0001],
      ],
    },
  ],
  layout: { meta: { money: "x" } },
};
moneyPlot(gaps);
assert.equal(gaps.data[0].x[0], 3899109.48);
assert.match(gaps.data[0].hovertext[0], /Below target by \$3\.90M/);
assert.match(gaps.data[0].hovertext[0], /72\.0%/);
assert.ok(gaps.data[0].hovertemplate.includes("Exact $%{x:,.2f}"));
assert.ok(gaps.layout.xaxis.ticktext.every((t) => t.startsWith("$")));
// Outlook tooltips label the forecast as provisional.
const outlook = {
  key: "outlook",
  data: [
    { type: "bar", name: "Actual sales", x: ["a", "b"], y: [1e6, null] },
    {
      type: "bar",
      name: "Forecast (provisional)",
      x: ["a", "b"],
      y: [null, 1.2e6],
      meta: { suffix: "Provisional · sum of 3 dealer forecasts, no interval" },
    },
  ],
  layout: { hovermode: "x unified", meta: { money: "y" } },
};
moneyPlot(outlook);
assert.match(outlook.data[1].hovertext[1], /\$1\.20M<br>Provisional/);
assert.equal(outlook.data[1].hovertext[0], "");

// Chat adapter: new request fields can be removed, and an older backend still answers.
import { createAsker, requestBody } from "./src/ask.ts";
const base = { question: "Why?", scope: {} };
const extra = { conversation: "tok", page: "Overview", focus: "D0001" };
assert.deepEqual(requestBody(base, extra, false), base);
assert.deepEqual(requestBody(base, { conversation: "", page: "Overview" }, true), {
  ...base,
  page: "Overview",
});
const seen = [];
const legacy = createAsker(async (body) => {
  seen.push(Object.keys(body));
  return "page" in body
    ? { ok: false, status: 409, json: { error: "Request unavailable." } }
    : { ok: true, status: 200, json: { answer: "ok" } };
});
assert.deepEqual(await legacy.ask(base, extra), { answer: "ok" });
assert.equal(legacy.contract, "off");
await legacy.ask(base, extra);
assert.ok(!seen.at(-1).includes("page"), "stays without the new fields");
assert.equal(seen.length, 3);
const modern = createAsker(async () => ({
  ok: true,
  status: 200,
  json: { answer: "ok", conversation: "t" },
}));
await modern.ask(base, extra);
assert.equal(modern.contract, "on");
const limited = createAsker(async () => ({
  ok: false,
  status: 429,
  retryAfter: 12,
  json: {},
}));
await assert.rejects(limited.ask(base, {}), /Try again in 12 seconds/);
const genuine = createAsker(async () => ({
  ok: false,
  status: 409,
  json: { error: "Chart scope changed." },
}));
await assert.rejects(genuine.ask(base, {}), /Chart scope changed/);
assert.equal(
  compactText("from 2026-08-01 to 2026-10-31"),
  "from Aug 1, 2026 to Oct 31, 2026",
);

// Bar-end labels, compact, with room on the axis.
const shortfall = {
  key: "risk",
  data: [
    {
      type: "bar",
      orientation: "h",
      name: "Largest Projected Shortfalls",
      y: ["D1", "D2"],
      x: [3899109.48, 2600000],
    },
  ],
  layout: { meta: { money: "x", labels: true } },
};
moneyPlot(shortfall);
assert.deepEqual(shortfall.data[0].text, ["$3.90M", "$2.60M"]);
assert.equal(shortfall.data[0].textposition, "outside");
assert.ok(shortfall.layout.xaxis.range[1] > 3899109.48);
assert.equal(shortfall.data[0].x[0], 3899109.48);
assert.equal(monthYear("2026-10-31"), "Oct 2026");
// Territory names replace IDs on axes, not in the data behind them.
const names = { T01: "Corn Belt" };
const label = (id) => (names[id] ? `${names[id]} (${id})` : id);
const regions = {
  key: "regions",
  data: [
    { type: "bar", name: "Actual sales", x: ["T01", "T09"], y: [1, 2], customdata: [["T01"], ["T09"]] },
  ],
  layout: { xaxis: { categoryarray: ["T01", "T09"] }, meta: { money: "y" } },
};
relabel(regions, label);
assert.deepEqual(regions.data[0].x, ["Corn Belt<br>(T01)", "T09"]);
assert.deepEqual(regions.layout.xaxis.categoryarray, regions.data[0].x);
assert.deepEqual(regions.data[0].customdata[0], ["T01"]);
const sideways = { data: [{ type: "bar", orientation: "h", y: ["T01"], x: [1] }], layout: {} };
relabel(sideways, label);
assert.deepEqual(sideways.data[0].y, ["Corn Belt (T01)"]);
