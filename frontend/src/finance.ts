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
export function exactDollars(value: number): string {
  return (
    (value < 0 ? "−" : "") +
    "$" +
    Math.abs(value).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
  );
}
/** 1.0847 as a ratio becomes "108.5%". */
export function pct(ratio: number): string {
  return (
    (ratio * 100).toLocaleString("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }) + "%"
  );
}
/** Whole units keep their digits: 1475 becomes "1,475". */
export function count(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
/** "2026-10-31" becomes "Oct 2026". */
export function monthYear(iso: string): string {
  const m = /^(\d{4})-(\d{2})-\d{2}$/.exec(iso.trim());
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : iso;
}
/** "2026-07-01" becomes "Jul 1, 2026". Other text is returned unchanged. */
export function day(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}` : iso;
}
/** "2026-07-01 – 2026-09-30" becomes "Jul 1 – Sep 30, 2026". */
export function dateRange(range: string): string {
  const parts = range.split(/\s+[–-]\s+/);
  if (parts.length !== 2) return range;
  const [a, b] = parts.map(day);
  return a.slice(-4) === b.slice(-4) && a !== parts[0]
    ? a.slice(0, -6) + " – " + b
    : a + " – " + b;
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
    )
    .replace(/(\d+\.\d{2,})%/g, (_, n) => Number(n).toFixed(1) + "%")
    .replace(/\b\d{4}-\d{2}-\d{2}\b/g, day);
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
type Trace = Record<string, unknown>;
const num = (v: unknown): v is number => typeof v === "number";
function pointText(
  chart: Chart,
  t: Trace,
  index: number,
  v: number,
  label: (id: string) => string,
) {
  const c = (t.customdata as unknown[][] | undefined)?.[index] || [];
  const suffix = (t.meta as { suffix?: string } | undefined)?.suffix;
  let text = dollars(v);
  if (chart.key === "regions" && t.name === "Actual sales" && num(c[3]))
    text += " · " + pct(c[3]) + " of target";
  if (chart.key === "regions" && t.name === "Target" && num(c[4]))
    text += " · " + c[4] + (c[4] === 1 ? " dealer" : " dealers");
  if (chart.key === "gaps")
    text =
      `Below target by ${dollars(v)}<br>${label(String(c[1]))}` +
      (num(c[2]) && num(c[3])
        ? `<br>Sales ${dollars(c[2])} against target ${dollars(c[3])}`
        : "") +
      (num(c[4]) ? ` · ${pct(c[4])}` : "");
  if (chart.key === "aging" && num(c[1]))
    text = `${count(v)} aged · ${count(c[1])} on hand`;
  return suffix ? text + "<br>" + suffix : text;
}
// Only modify a presentation copy. Plotly receives the original numeric arrays.
/** Replace territory IDs on category axes. Horizontal charts get one line, vertical ones two. */
export function relabel(chart: Chart, label: (id: string) => string) {
  for (const t of chart.data) {
    const horizontal = t.orientation === "h";
    const swap = (a: unknown) =>
      Array.isArray(a)
        ? a.map((v) =>
            typeof v === "string" && label(v) !== v
              ? horizontal
                ? label(v)
                : label(v).replace(" (", "<br>(")
              : v,
          )
        : a;
    t.x = swap(t.x);
    t.y = swap(t.y);
  }
  for (const key of ["xaxis", "yaxis"]) {
    const axis = chart.layout[key] as { categoryarray?: unknown[] } | undefined;
    const first = chart.data[0];
    if (axis?.categoryarray && first) {
      const source = key === "xaxis" ? first.x : first.y;
      if (Array.isArray(source) && source.length === axis.categoryarray.length)
        axis.categoryarray = source;
    }
  }
}
export function moneyPlot(
  chart: Chart,
  label: (id: string) => string = (id) => id,
) {
  const meta = (chart.layout.meta || {}) as {
    money?: "x" | "y";
    labels?: boolean;
  };
  const legacy = chart.layout.yaxis as Record<string, unknown> | undefined;
  const side =
    meta.money ||
    (legacy &&
    (legacy.tickprefix === "$" ||
      chart.key === "bridge" ||
      /USD|\$/.test(JSON.stringify(legacy.title)) ||
      chart.data.some((t) => /USD|\$%\{y/.test(String(t.hovertemplate))))
      ? "y"
      : undefined);
  const named = chart.key === "aging";
  if (!side && !named) return;
  const unified = chart.layout.hovermode === "x unified";
  const axis = (chart.layout[(side || "y") + "axis"] ||
    (chart.layout[(side || "y") + "axis"] = {})) as Record<string, unknown>;
  const values = (t: Trace) =>
    t[side || (t.orientation === "h" ? "x" : "y")] as unknown[] | undefined;
  if (side) {
    axis.tickformat = "~s";
    axis.tickprefix = "$";
    // D3 uses G for billions. Explicit ticks keep product notation.
    const all = chart.data.flatMap((t) => (values(t) || []).filter(num));
    if (
      all.length &&
      chart.data.every(
        (t) =>
          ["bar", "scatter", "waterfall"].includes(String(t.type)) &&
          !t.error_y,
      )
    ) {
      const min = Math.min(0, ...all),
        max = Math.max(0, ...all);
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
  }
  for (const t of chart.data) {
    if (t.type === "waterfall") {
      t.hovertemplate = "%{x} · $%{y:,.2f}<extra></extra>";
      continue;
    }
    const v = values(t);
    const vk = t.orientation === "h" ? "x" : "y";
    const other = vk === "x" ? "y" : "x";
    if (!Array.isArray(v) || !["bar", "scatter"].includes(String(t.type)))
      continue;
    if ((t.text && !named) || t.error_y) continue;
    t.hovertext = v.map((n, i) =>
      num(n) ? pointText(chart, t, i, n, label) : "",
    );
    const exact = side ? `<br>Exact $%{${vk}:,.2f}` : "";
    t.hovertemplate =
      (unified ? "" : `<b>%{${other}}</b><br>`) +
      "%{hovertext}" +
      exact +
      "<extra>" +
      (unified || chart.data.length > 1 ? "%{fullData.name}" : "") +
      "</extra>";
    if (side && meta.labels) {
      // Compact value at the end of each bar.
      t.text = v.map((n) => (num(n) ? dollars(n) : ""));
      t.textposition = "outside";
      t.cliponaxis = false;
    }
  }
  if (side && meta.labels) {
    const top = Math.max(
      0,
      ...chart.data.flatMap((t) => (values(t) || []).filter(num)),
    );
    if (top > 0) axis.range = [0, top * (side === "x" ? 1.22 : 1.12)];
  }
}
