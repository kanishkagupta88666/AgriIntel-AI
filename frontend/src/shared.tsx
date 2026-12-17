import { moneyPlot } from "./finance";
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
import { format, title, type Row, type Chart } from "./types";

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
  retail_revenue_usd: "Retail sales",
  target_retail_usd: "Target",
  realized_gap_usd: "Observed gap",
  retail_attainment: "Attainment",
  expected_shortfall_usd: "Provisional order score",
  expected_shortfall_score: "Provisional order score",
  projected_shortfall_usd: "Projected shortfall (USD)",
};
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
export const AskChart = createContext<(chart: Chart) => void>(() => {});
export function Figure({
  chart,
  build,
  large = false,
}: {
  chart?: Chart;
  build: string;
  large?: boolean;
}) {
  const ask = useContext(AskChart);
  const ref = useRef<HTMLDivElement>(null),
    [wide, set] = useState(false),
    [failed, fail] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || !chart) return;
    const plot = window.Plotly;
    const figure = structuredClone(chart);
    moneyPlot(figure);
    plot
      .newPlot(el, figure.data, figure.layout, {
        displaylogo: false,
        responsive: true,
        displayModeBar: "hover",
        modeBarButtonsToRemove: ["lasso2d", "select2d"],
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
  }, [chart]);
  if (!chart?.data.length || failed)
    return <Empty>Chart unavailable for these records.</Empty>;
  return (
    <>
      <div
        ref={ref}
        className="figure"
        role="group"
        aria-label={String(
          (chart.layout.title as { text: string })?.text || "Analytical chart",
        )}
      />
      <div className="between">
        <small title={build}>{chart.classification || "Source"}</small>
        {chart.ref && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              set(false);
              ask(chart);
            }}
          >
            Ask about this chart
          </Button>
        )}
        {!large && (
          <Button variant="ghost" size="sm" onClick={() => set(true)}>
            <Maximize2 />
            Expand
          </Button>
        )}
      </div>
      {wide && (
        <Modal
          name="Chart detail"
          hint="Drag to zoom. Double-click to reset. Use the camera to download."
          close={() => set(false)}
        >
          <Figure chart={chart} build={build} large />
        </Modal>
      )}
    </>
  );
}
