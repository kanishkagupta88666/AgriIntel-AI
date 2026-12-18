import { compactText, day, monthYear } from "./finance";
import { Dialog as Side } from "radix-ui";
import { useState, useEffect, useRef, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import {
  Sprout,
  LayoutDashboard,
  MessagesSquare,
  ListChecks,
  PanelLeft,
  ChevronRight,
  Bell,
  X,
  Search,
  Database,
  Menu,
  ChartNoAxesCombined,
  Boxes,
  Target,
  Globe2,
  FileChartColumn,
  ArrowRight,
  Users,
  RotateCcw,
  CalendarDays,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "./ui/dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { LoadingIndicator } from "./ui/loading";
import { BadgeWithDot as Badge } from "./ui/badge";
import { AskChart, Grid, Modal, Panel, Empty } from "./shared";
import {
  api,
  review,
  initial,
  type Chart,
  type Dashboard,
  type Scope,
  learnTerritories,
  learnOptions,
  dealersFor,
  known,
  territoryLabel,
} from "./types";
import { Command } from "./command";
import { Decisions } from "./workspaces";
import { ChatView, useChat, scopeLine, type Focus } from "./chat";
import { BriefingPanel } from "./briefing";
import "./style.css";
import palette from "./palette.json";
for (const [name, value] of Object.entries(palette))
  document.documentElement.style.setProperty("--color-" + name, value);

const routes = {
  Overview: LayoutDashboard,
  Copilot: MessagesSquare,
  Decisions: ListChecks,
  Dealers: Users,
  Forecasts: ChartNoAxesCombined,
  Inventory: Boxes,
  Growth: Target,
  CRM: FileChartColumn,
  Market: Globe2,
};
export type Page = keyof typeof routes;
export const pages = Object.keys(routes) as Page[];
const labels: Record<Page, string> = {
  Overview: "Commercial Command Center",
  Copilot: "AI Copilot",
  Decisions: "Decision and Impact Center",
  Dealers: "Dealer performance",
  Forecasts: "Risk and forecasts",
  Inventory: "Inventory health",
  Growth: "Growth opportunities",
  CRM: "CRM conversion",
  Market: "Market intelligence",
};
export type Workspace = {
  d: Dashboard;
  scope: Scope;
  go: (p: Page) => void;
  filter: (s: Scope) => void;
  refresh: () => void;
};
function App() {
  const [selected, attach] = useState<Chart>(),
    [focus, setFocus] = useState<Focus>();
  const [page, go] = useState<Page>("Overview"),
    // The scope a request is made for, the unapplied choices in the dropdowns, and the dashboard on screen.
    [requested, request] = useState(initial),
    [draft, setDraft] = useState(initial),
    [view, setView] = useState<{ d: Dashboard; scope: Scope }>(),
    [loading, setLoading] = useState(false),
    [error, setError] = useState(""),
    [version, reload] = useState(0);
  const cache = useRef(new Map<string, { d: Dashboard; at: number }>());
  const d = view?.d,
    scope = view?.scope ?? requested;
  // Programmatic moves (a dealer link, search, reset) apply at once. Dropdowns only edit the draft.
  const filter = (s: Scope) => {
    setDraft(s);
    request(s);
  };
  const [dialog, show] = useState(""),
    [q, search] = useState(""),
    [compact, collapse] = useState(false),
    chat = useChat(
      review
        ? [
            {
              id: "saved-question",
              role: "user",
              text: "Which dealers are furthest behind target?",
            },
            {
              id: "saved-answer",
              role: "assistant",
              status: "done",
              question: "Which dealers are furthest behind target?",
              request: "saved",
              key: "",
              result: review.answer,
            },
          ]
        : [],
    );
  const wide = useSyncExternalStore(
    (notify) => {
      const query = matchMedia("(min-width: 1100px)");
      query.addEventListener("change", notify);
      return () => query.removeEventListener("change", notify);
    },
    () => matchMedia("(min-width: 1100px)").matches,
  );
  const refresh = () => {
    cache.current.clear();
    reload((v) => v + 1);
  };
  useEffect(() => {
    const key = JSON.stringify(requested);
    const hit = cache.current.get(key);
    setError("");
    if (hit && Date.now() - hit.at < 300000) {
      setView({ d: hit.d, scope: requested });
      setLoading(false);
      return;
    }
    // Only the newest request counts. Leaving an older one running would be wasted work.
    const ctl = new AbortController();
    setLoading(true);
    api<Dashboard>("dashboard", { scope: requested }, "", ctl.signal)
      .then((data) => {
        learnTerritories(data.feeds.market?.rows);
        learnOptions(data);
        cache.current.set(key, { d: data, at: Date.now() });
        while (cache.current.size > 12)
          cache.current.delete(cache.current.keys().next().value!);
        setView({ d: data, scope: requested });
        setLoading(false);
      })
      .catch((e) => {
        if (ctl.signal.aborted) return;
        setError(e.message);
        setLoading(false);
      });
    return () => ctl.abort();
  }, [version, requested]);
  const shown = view && JSON.stringify(view.scope);
  const previous = useRef<string | undefined>(undefined);
  useEffect(() => {
    attach(undefined);
  }, [view]);
  useEffect(() => {
    // Keep the conversation, say plainly that the filters moved, and drop the old focus.
    if (!shown || !view) return;
    if (previous.current === undefined) {
      previous.current = shown;
      return;
    }
    if (previous.current === shown) return;
    previous.current = shown;
    setFocus(undefined);
    chat.scopeChanged(
      "Filters changed to " +
        scopeLine(view.scope) +
        ". Answers above used the earlier filters.",
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        show("Search");
      }
    }
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);
  function visit(p: Page) {
    go(p);
    show("");
    search("");
    window.scrollTo(0, 0);
  }
  const ws = d && { d, scope, go: visit, filter, refresh };
  const pending = JSON.stringify(draft) !== JSON.stringify(requested);
  const chatView = (embedded?: boolean) =>
    ws && (
      <ChatView
        ws={ws}
        chat={chat}
        selected={selected}
        attach={attach}
        focus={focus}
        setFocus={setFocus}
        page={page}
        embedded={embedded}
      />
    );
  const navigation = (
    <nav>
      {pages.map((p, i) => {
        const Icon = routes[p];
        return (
          <div key={p}>
            {(i === 0 || i === 3) && (
              <small>{i ? "Intelligence" : "Workspaces"}</small>
            )}
            <button
              aria-label={labels[p]}
              title={labels[p]}
              aria-current={p === page ? "page" : undefined}
              onClick={() => visit(p)}
            >
              <Icon />
              <span>
                {p === "Overview"
                  ? "Command Center"
                  : p === "Decisions"
                    ? "Decisions & impact"
                    : labels[p]}
              </span>
            </button>
          </div>
        );
      })}
    </nav>
  );
  return (
    <AskChart.Provider
      value={(chart, pick) => {
        attach(chart);
        setFocus(pick);
        if (pick)
          chat.setDraft(
            pick.kind === "dealer"
              ? `Why is dealer ${pick.id} below target?`
              : `How is territory ${pick.id} performing?`,
          );
        show("Ask Copilot");
      }}
    >
      <div
        className={
          "shell " +
          (compact ? "compact " : "") +
          (wide && dialog === "Ask Copilot" ? "chat-open" : "")
        }
      >
        <a className="sr-only focus:not-sr-only" href="#content">
          Skip to content
        </a>
        <aside>
          <div className="brand">
            <b>
              <Sprout />
            </b>
            <span>
              AgriIntel <strong>AI</strong>
            </span>
          </div>
          {navigation}
          <div className="mt-auto">
            <button
              onClick={() => show("Data sources")}
              title="Data sources and about"
              aria-label="Data sources and about"
            >
              <Database />
              <span>Data sources</span>
            </button>
          </div>
        </aside>
        <div className="min-w-0">
          <header>
            <Button
              variant="ghost"
              size="icon"
              className="desktop"
              aria-label="Toggle sidebar"
              aria-expanded={!compact}
              onClick={() => collapse(!compact)}
            >
              <PanelLeft />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="mobile"
              aria-label="Navigation"
              onClick={() => show("Navigation")}
            >
              <Menu />
            </Button>
            <button className="crumb" onClick={() => visit("Overview")}>
              AgriIntel AI
            </button>
            <ChevronRight size={14} />
            <strong className="truncate">
              {page === "Copilot" ? "AI Copilot" : page}
            </strong>
            <Button
              className="search ml-auto"
              variant="outline"
              aria-label="Global search"
              onClick={() => {
                search("");
                show("Search");
              }}
            >
              <Search />
              <span>
                Search <kbd>⌘ K</kbd>
              </span>
            </Button>
            <Button
              className="relative"
              size="icon"
              variant="ghost"
              aria-label="Notifications"
              onClick={() => show("Notifications")}
            >
              <Bell />
              {!!d?.alerts.length && <i />}
            </Button>
          </header>
          <main id="content">
            {d?.readOnly && (
              <p className="notice">
                Private sample review · Decision writes disabled
              </p>
            )}
            {review && (
              <p className="notice">
                Offline review · Saved test records at a fixed cutoff. Run the
                local app for new investigations and decisions.
              </p>
            )}
            <div className="between heading">
              <div>
                <small className="eyebrow">US commercial intelligence</small>
                <h1>{labels[page]}</h1>
              </div>
              {d && (
                <button
                  title="View data sources"
                  className="stamp"
                  onClick={() => show("Data sources")}
                >
                  {d.sample && <Badge color="warning">Test fixture</Badge>}
                  <CalendarDays size={15} />
                  Data through {day(d.date)}
                </button>
              )}
            </div>
            {error && !ws ? (
              <Empty>
                {error}
                <Button onClick={refresh}>Retry</Button>
                <Button variant="outline" onClick={() => filter(initial)}>
                  Clear filters
                </Button>
              </Empty>
            ) : !ws ? (
              <div role="status" className="py-24">
                <LoadingIndicator label="Reading snapshot" />
              </div>
            ) : (
              <>
                {error && (
                  <p role="alert" className="notice">
                    {error} Still showing the last filters that loaded.{" "}
                    <Button size="xs" variant="outline" onClick={refresh}>
                      Retry
                    </Button>
                  </p>
                )}
                {page !== "Decisions" && (
                  <>
                    <form
                      className="filters"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (pending && !loading) request(draft);
                      }}
                    >
                      <label>
                        Through
                        <select
                          aria-label="Through"
                          value={draft.through}
                          onChange={(e) =>
                            setDraft({ ...draft, through: e.target.value })
                          }
                        >
                          {ws.d.ends.map((v, i) => (
                            <option key={v} value={i ? v : ""}>
                              {monthYear(v)}
                            </option>
                          ))}
                        </select>
                      </label>
                      {(
                        ["months", "territory", "dealer", "family"] as const
                      ).map((k, i) => {
                        const name = [
                          "Reporting window",
                          "Territory",
                          "Dealer",
                          "Product family",
                        ][i];
                        const options =
                          k === "dealer"
                            ? dealersFor(draft.territory, ws.d.options.dealer)
                            : k === "family"
                              ? [
                                  ...new Set([
                                    ...ws.d.options.family,
                                    ...known.families,
                                  ]),
                                ].sort()
                              : k === "territory"
                                ? ws.d.options.territory
                                : [];
                        return (
                          <label key={k}>
                            {name}
                            <select
                              aria-label={name}
                              value={draft[k]}
                              onChange={(e) => {
                                const next = {
                                  ...draft,
                                  [k]: i
                                    ? e.target.value
                                    : Number(e.target.value),
                                } as Scope;
                                // Narrow the dealer list locally. A dealer outside the territory is dropped.
                                if (
                                  k === "territory" &&
                                  next.dealer &&
                                  !dealersFor(
                                    next.territory,
                                    ws.d.options.dealer,
                                  ).includes(next.dealer)
                                )
                                  next.dealer = "";
                                setDraft(next);
                              }}
                            >
                              {i ? (
                                <>
                                  <option value="">
                                    All{" "}
                                    {
                                      [
                                        "",
                                        "territories",
                                        "dealers",
                                        "families",
                                      ][i]
                                    }
                                  </option>
                                  {options.map((o) => (
                                    <option key={o} value={o}>
                                      {k === "territory"
                                        ? territoryLabel(o)
                                        : o.replaceAll("_", " ")}
                                    </option>
                                  ))}
                                </>
                              ) : (
                                [1, 3, 6, 12].map((n) => (
                                  <option key={n} value={n}>
                                    Last {n} month{n > 1 ? "s" : ""}
                                  </option>
                                ))
                              )}
                            </select>
                          </label>
                        );
                      })}
                      <div className="filter-actions">
                        <Button
                          type="submit"
                          aria-label="Apply filters"
                          disabled={!pending || loading}
                        >
                          Apply Filters
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          title="Reset filters"
                          aria-label="Reset filters"
                          onClick={() => filter(initial)}
                        >
                          <RotateCcw />
                          <span className="reset-label">Reset</span>
                        </Button>
                      </div>
                    </form>
                    <p className="applied" aria-live="polite">
                      <strong>Showing:</strong>{" "}
                      {scopeLine(ws.scope, ws.d.period)}
                      {loading ? (
                        <span role="status" className="pending-note">
                          <LoadingIndicator label="Applying filters" />
                        </span>
                      ) : (
                        pending && (
                          <span className="pending-note">
                            Changes not applied yet. Choose Apply Filters.
                          </span>
                        )
                      )}
                    </p>
                  </>
                )}
                <div
                  className={loading ? "scope-loading" : undefined}
                  aria-busy={loading}
                >
                  {page === "Copilot" ? (
                    <Panel
                      name="Ask AgriIntel"
                      note="Uses the filters above. The same conversation is available from the Chat button."
                    >
                      <ChatView
                        ws={ws}
                        chat={chat}
                        selected={selected}
                        attach={attach}
                        focus={focus}
                        setFocus={setFocus}
                        page={page}
                      />
                    </Panel>
                  ) : page === "Decisions" ? (
                    <Decisions {...ws} />
                  ) : (
                    <Command key={page} {...ws} page={page} />
                  )}
                </div>
              </>
            )}
            <footer>
              <button onClick={() => show("Data sources")}>
                AgriIntel AI · Data sources &amp; about
              </button>
            </footer>
            {ws && page !== "Copilot" && !dialog && (
              <Button
                className="chat-launch"
                onClick={() => show("Ask Copilot")}
              >
                <MessagesSquare /> Chat
              </Button>
            )}
          </main>
        </div>
        {dialog === "Ask Copilot" && ws && wide && (
          <Side.Root open modal={false} onOpenChange={() => show("")}>
            <Side.Portal>
              <Side.Content
                className="side-panel"
                aria-describedby={undefined}
                onInteractOutside={(event) => event.preventDefault()}
                onOpenAutoFocus={(event) => event.preventDefault()}
                onCloseAutoFocus={(event) => {
                  event.preventDefault();
                  requestAnimationFrame(() =>
                    document
                      .querySelector<HTMLElement>(".chat-launch")
                      ?.focus(),
                  );
                }}
              >
                <Side.Title>Ask AgriIntel</Side.Title>
                <Side.Close className="panel-close" aria-label="Close chat">
                  <X size={18} />
                </Side.Close>
                {chatView(true)}
              </Side.Content>
            </Side.Portal>
          </Side.Root>
        )}
        {dialog === "Ask Copilot" && ws && !wide && (
          <Dialog open onOpenChange={() => show("")}>
            <DialogContent
              className="drawer"
              aria-describedby={undefined}
              onCloseAutoFocus={(event) => {
                event.preventDefault();
                requestAnimationFrame(() =>
                  document.querySelector<HTMLElement>(".chat-launch")?.focus(),
                );
              }}
            >
              <DialogTitle>Ask AgriIntel</DialogTitle>
              <DialogDescription className="sr-only">
                Ask a question about the figures on this page
              </DialogDescription>
              {chatView(true)}
            </DialogContent>
          </Dialog>
        )}
        {dialog && dialog !== "Ask Copilot" && (
          <Modal
            name={dialog}
            hint={
              dialog === "Search"
                ? "Jump to a workspace or dealer."
                : dialog === "Navigation"
                  ? "Choose a workspace"
                  : dialog === "Data sources"
                    ? "Where the figures come from"
                    : d?.build || "No dataset"
            }
            close={() => {
              show("");
              search("");
            }}
          >
            {dialog === "Navigation" ? (
              navigation
            ) : dialog === "Search" ? (
              <>
                <Input
                  autoFocus
                  placeholder="Search destinations or dealer ID"
                  aria-label="Search destinations"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
                {pages
                  .filter((p) =>
                    labels[p].toLowerCase().includes(q.toLowerCase()),
                  )
                  .map((p) => (
                    <Button
                      key={p}
                      variant="ghost"
                      className="justify-between"
                      onClick={() => visit(p)}
                    >
                      {labels[p]}
                      <ArrowRight />
                    </Button>
                  ))}
                {d?.options.dealer
                  .filter((s) => s.toLowerCase().includes(q.toLowerCase()))
                  .slice(0, 6)
                  .map((id) => (
                    <Button
                      key={id}
                      variant="outline"
                      onClick={() => {
                        filter({ ...scope, territory: "", dealer: id });
                        visit("Dealers");
                      }}
                    >
                      {id}
                    </Button>
                  ))}
              </>
            ) : !d ? null : dialog === "Notifications" ? (
              <>
                <BriefingPanel status={d.briefing_status} />
                {d.briefing && (
                  <details>
                    <summary>Daily briefing · synthetic snapshot</summary>
                    <p className="answer">{compactText(d.briefing)}</p>
                  </details>
                )}
                <h2>Observed attainment alerts</h2>
                <Grid rows={d.alerts} build={d.build} />
                <h2>Notification history</h2>
                <Grid rows={d.notifications} build={d.build} />
              </>
            ) : (
              <>
                <p>
                  Synthetic commercial data. AgriIntel AI is an independent
                  project and is not affiliated with AGCO. <br />
                  Data through {day(d.date)}
                  {d.provenance?.["Snapshot age"]
                    ? " · " + d.provenance["Snapshot age"] + " old"
                    : ""}{" "}
                  ·{" "}
                  {d.stale
                    ? "Older than the expected refresh (stale)"
                    : "Within the expected refresh"}{" "}
                  · Validation {d.validation}
                </p>
                <p>
                  Territory names (Corn Belt, Great Plains and so on) are
                  synthetic geography. Dealers have IDs only.
                </p>
                <p>
                  {d.sample
                    ? "Isolated test warehouse. No live models or agent calls."
                    : "Sales, targets and inventory are simulated enterprise records. Forecasts are estimates."}
                </p>
                {d.provenance && (
                  <dl>
                    {Object.entries(d.provenance).map(([name, value]) => (
                      <div key={name}>
                        <dt>
                          <strong>{name}</strong>
                        </dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {Object.entries(d.issues).map(([k, v]) => (
                  <p key={k}>
                    {k} · {v}
                  </p>
                ))}
              </>
            )}
          </Modal>
        )}
      </div>
    </AskChart.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
