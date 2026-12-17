import assert from "node:assert/strict";
import { dollars, compactText, moneyPlot, attainment } from "./src/finance.ts";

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
