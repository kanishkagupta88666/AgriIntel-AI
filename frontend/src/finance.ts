import type { Chart } from "./types";

export function dollars(value: number): string {
  const n = Math.abs(value);
  const [scale, suffix] =
    n >= 999_950_000
      ? [1e9, "B"]
      : n >= 999_950
        ? [1e6, "M"]
        : n >= 1000
          ? [1000, "K"]
          : [1, ""];
  const amount = n / scale;
  const digits =
    scale === 1 ? (Number.isInteger(n) ? 0 : 2) : amount < 10 ? 2 : 1;
  return (value < 0 ? "−" : "") + "$" + amount.toFixed(digits) + suffix;
}
export function compactText(text: string) {
  return text
    .replace(/\bUSD\s+(-?\d[\d,]*(?:\.\d+)?)/gi, "$$$1")
    .replace(/(-?\d[\d,]*(?:\.\d+)?)\s+USD\b/gi, "$$$1")
    .replace(
      /([-−]?)\$(-?\d+(?:,\d{3})*(?:\.\d+)?)(?![\d,.]*\d|[KMB]|\s+(?:million|billion|thousand)\b)/gi,
      (match, sign, n) => {
        const v = Number(n.replaceAll(",", ""));
        return Number.isFinite(v) ? dollars(sign ? -v : v) : match;
      },
    );
}
export function attainment(v: unknown) {
  if (typeof v !== "number") return "No comparable target";
  if (v === 1) return "Sales met target";
  const delta = Math.abs(v - 1) * 100;
  return (
    (delta < 0.05 ? "<0.1" : delta.toFixed(1)) +
    "% " +
    (v > 1 ? "above" : "below") +
    " target"
  );
}
// Only modify a presentation copy. Plotly receives the original numeric arrays.
export function moneyPlot(chart: Chart) {
  const axis = chart.layout.yaxis as Record<string, unknown> | undefined;
  if (
    !axis ||
    !(
      axis.tickprefix === "$" ||
      chart.key === "bridge" ||
      /USD|\$/.test(JSON.stringify(axis.title)) ||
      chart.data.some((t) => /USD|\$%\{y/.test(String(t.hovertemplate)))
    )
  )
    return;
  axis.tickformat = "~s";
  axis.tickprefix = "$";
  // D3 uses G for billions. Explicit ticks keep product notation.
  const ys = chart.data.flatMap((t) =>
    Array.isArray(t.y) ? t.y.filter(Number.isFinite) : [],
  );
  if (
    ys.length &&
    chart.data.every(
      (t) =>
        ["bar", "scatter", "waterfall"].includes(String(t.type)) && !t.error_y,
    )
  ) {
    const min = Math.min(0, ...ys),
      max = Math.max(0, ...ys);
    if (max > min) {
      const step = 10 ** Math.floor(Math.log10((max - min) / 4));
      const inc =
        ([1, 2, 2.5, 5, 10].find((x) => x * step >= (max - min) / 5) ?? 10) *
        step;
      const ticks: number[] = [];
      for (let i = Math.ceil(min / inc); i <= Math.floor(max / inc); i++)
        ticks.push(i * inc);
      axis.tickmode = "array";
      axis.tickvals = ticks;
      axis.ticktext = ticks.map(dollars);
      delete axis.tickprefix;
    }
  }
  for (const t of chart.data) {
    if (t.type === "waterfall") {
      t.hovertemplate = "%{x} · USD %{y:,.2f}<extra></extra>";
      continue;
    }
    if (
      !Array.isArray(t.y) ||
      !["bar", "scatter"].includes(String(t.type)) ||
      t.text ||
      t.error_y
    )
      continue;
    t.hovertext = t.y.map((v) => (typeof v === "number" ? dollars(v) : ""));
    t.hovertemplate =
      "%{x} · %{hovertext}<br>USD %{y:,.2f}<extra>%{fullData.name}</extra>";
  }
}
