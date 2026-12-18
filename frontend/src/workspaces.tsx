import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { ArrowUp, MessageSquare, Plus, MessagesSquare } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "./ui/tabs";
import { BadgeWithDot as Badge } from "./ui/badge";
import { Modal, Panel, Figure, Empty, Grid } from "./shared";
import { api, review, title, type Answer, type Rec } from "./types";
import type { Workspace } from "./main";

type Stored = {
  id: string;
  question: string;
  scope: Workspace["scope"];
  result?: Answer;
  stages: string[];
  at: string;
};
const stage: Record<string, string> = {
  route: "Routing",
  query_agent: "Query and analytics",
  context_agent: "Context and research",
  recommendation_agent: "Commercial recommendation",
  answer: "Answer construction",
  validate: "Validation",
  done: "Complete",
};
export type Thread = {
  id?: string;
  stages?: string[];
  scope?: Workspace["scope"];
  question: string;
  context: string;
  result: Answer;
};
function Recommendation({ rec }: { rec: Rec }) {
  return (
    <div className="recommendation">
      <div className="between">
        <h2>
          {rec.action_id} · {rec.subject_ids.join(", ")}
        </h2>
        <Badge color={rec.feasibility === "verified" ? "success" : "warning"}>
          {rec.feasibility}
        </Badge>
      </div>
      <p>{rec.rationale}</p>
      <p>
        Owner · {rec.owner_role} · Playbook {rec.playbook_version}
      </p>
      {rec.unresolved_approvals.length > 0 && (
        <p>Outstanding · {rec.unresolved_approvals.join(", ")}</p>
      )}
      <small>Evidence · {rec.evidence_ids.join(", ")}</small>
    </div>
  );
}

export function Copilot({
  scope,
  d,
  threads,
  setThreads,
  go,
  refresh,
}: Workspace & {
  threads: Thread[];
  setThreads: Dispatch<SetStateAction<Thread[]>>;
}) {
  const [question, ask] = useState(""),
    [index, select] = useState(0),
    [busy, wait] = useState(false),
    [error, report] = useState("");
  const context = [
    d.build,
    scope.territory || "All territories",
    scope.dealer || "All dealers",
    scope.family || "All families",
    d.period,
  ].join(" · ");
  const thread = threads[index],
    r = thread?.result;
  const sameScope = thread?.scope
    ? Object.entries(scope).every(
        ([k, v]) => thread.scope?.[k as keyof typeof scope] === v,
      )
    : thread?.context === context;
  const [steps, progress] = useState<string[]>([]);
  useEffect(() => {
    if (d.sample || !d.available || review) return;
    let active = true;
    api<Stored[]>("history", { build: d.build })
      .then((rows) => {
        if (active)
          setThreads((current) => [
            ...current,
            ...rows
              .filter((t) => !current.some((v) => v.id === t.id))
              .map((t) => ({
                question: t.question,
                context:
                  d.build +
                  " · " +
                  t.at +
                  " · " +
                  [
                    t.scope.territory,
                    t.scope.dealer,
                    t.scope.family,
                    t.scope.through || d.date,
                  ]
                    .filter(Boolean)
                    .join(" · "),
                result: t.result!,
                id: t.id,
                scope: t.scope,
                stages: t.stages,
              })),
          ]);
      })
      .catch(() => report("Saved conversations unavailable."));
    return () => {
      active = false;
    };
  }, [d.build]);
  async function run() {
    if (busy || !question.trim()) return;
    progress([]);
    wait(true);
    report("");
    try {
      const request = crypto.randomUUID();
      const args = { scope, build: d.build, question, request };
      const started = Date.now();
      await api("start", args);
      let row: Stored;
      do {
        await new Promise((resolve) => setTimeout(resolve, 350));
        row = await api<Stored>("progress", { request, build: d.build });
        progress(row.stages);
        if (Date.now() - started > 90000)
          throw Error(
            "Investigation timed out. Check saved history before retrying.",
          );
      } while (!row.result);
      setThreads((t) => [
        {
          question,
          context,
          result: row.result!,
          id: request,
          scope,
          stages: row.stages,
        },
        ...t,
      ]);
      select(0);
      ask("");
    } catch (e) {
      report(String(e));
    } finally {
      wait(false);
    }
  }
  async function send(ticket?: string) {
    wait(true);
    try {
      await api("submit", { build: d.build, scope, ticket });
      go("Decisions");
      refresh();
    } catch (e) {
      report(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="workspace">
      <Panel
        name="Conversations"
        note={d.sample ? "This browser session" : "Saved locally · Latest 12"}
      >
        <Button
          variant="outline"
          onClick={() => {
            select(-1);
            ask("");
            report("");
          }}
        >
          <Plus />
          New investigation
        </Button>
        {threads.map((t, i) => (
          <button
            key={i}
            className="conversation"
            aria-current={index === i}
            onClick={() => select(i)}
          >
            <MessageSquare size={15} />
            {t.question}
          </button>
        ))}
        {!threads.length && <p>No questions yet.</p>}
      </Panel>
      <section className="panel">
        <div className="between">
          <h2 className="flex items-center gap-2">
            <MessagesSquare size={19} />
            Commercial investigation
          </h2>
          <Badge color="gray">
            {d.sample
              ? "Test provider"
              : d.available
                ? "Workflow connected"
                : "Unavailable"}
          </Badge>
        </div>
        <p>{context}</p>
        {d.sample && (
          <p className="notice">
            Browser fixture · Fixed test response for interface review. No
            model, retrieval or MCP calls.
          </p>
        )}
        {!d.available && (
          <Empty>
            The investigation service is unavailable. Dashboard observations
            remain accessible.
          </Empty>
        )}
        {r && (
          <article>
            <strong>{thread.question}</strong>
            <p>{thread.context}</p>
            <Badge color="warning">
              {d.sample
                ? "Test fixture"
                : r.route === "abstain"
                  ? "Abstained"
                  : r.mode === "llm"
                    ? "Model response"
                    : "Deterministic fallback"}
            </Badge>
            {!!thread.stages?.length && (
              <p>{thread.stages.map((x) => stage[x]).join(" → ")}</p>
            )}
            <p className="answer">{r.answer}</p>
            {!r.validation.passed && (
              <p role="alert">
                Validation failed · {r.validation.failures.join(", ")}
              </p>
            )}
            {r.charts.map((chart, i) => (
              <Figure
                key={i}
                chart={chart}
                build={thread.context.split(" · ")[0]}
              />
            ))}
            {Object.entries(r.tables || {}).map(([name, f]) => (
              <details key={name}>
                <summary>
                  {title(name)} · {f.rows.length} rows
                </summary>
                <Grid build={d.build} rows={f.rows} />
                {f.warnings.map((w) => (
                  <p key={w}>{w}</p>
                ))}
              </details>
            ))}
            {r.recommendation && (
              <>
                <Recommendation rec={r.recommendation} />
                <Button
                  disabled={busy || !r.ticket || !sameScope}
                  onClick={() => send(r.ticket)}
                >
                  Send for decision review
                </Button>
              </>
            )}
            {!!r.review_options?.length && (
              <details>
                <summary>
                  Conditional options · Additional approval required
                </summary>
                {r.review_options.map((o) => (
                  <article key={o.ticket}>
                    <Recommendation rec={o.rec} />
                    <Button
                      variant="outline"
                      disabled={busy || !sameScope}
                      onClick={() => send(o.ticket)}
                    >
                      Request review only
                    </Button>
                  </article>
                ))}
              </details>
            )}
            <details>
              <summary>
                Evidence and citations ({r.evidence.length + r.passages.length})
              </summary>
              {r.passages.map((p, i) => (
                <blockquote key={i}>
                  <strong>{p.title}</strong>
                  <p>
                    {p.publisher} · {p.published_on || "Undated"}
                  </p>
                  <p>{p.text}</p>
                  {/^https?:\/\//.test(p.url) && (
                    <a href={p.url} target="_blank" rel="noreferrer">
                      Open source
                    </a>
                  )}
                </blockquote>
              ))}
              {r.evidence.map((record, i) => (
                <pre key={i}>{JSON.stringify(record, null, 2)}</pre>
              ))}
            </details>
            <details>
              <summary>
                {d.sample ? "Fixture trace" : "Tool execution"} · {r.route}
              </summary>
              <Grid rows={r.trace} build={d.build} />
            </details>
          </article>
        )}
        {!r && (
          <>
            <h3>Suggested questions</h3>
            {[
              "Which dealers are furthest behind target?",
              "Why is D0015 at risk of missing its target and what should management do?",
              "What did AGCO report about its third quarter 2026 net sales?",
              "Compare dealers D0015 and D0049.",
              "What is the combine demand forecast for territory T02?",
              "Which dealers should trade aged stock?",
              "What if we cut price by 5%?",
              "Where is aging inventory concentrated?",
            ].map((q) => (
              <Button
                variant="outline"
                className="question"
                key={q}
                onClick={() => ask(q)}
              >
                {q}
              </Button>
            ))}
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <Input
            aria-label="Question"
            value={question}
            onChange={(e) => ask(e.target.value)}
            placeholder="Ask about this scope…"
            maxLength={1200}
          />
          <Button
            aria-label="Ask"
            disabled={busy || !d.available || !question.trim()}
          >
            <ArrowUp />
          </Button>
        </form>
        {busy && (
          <span role="status">
            {steps.map((x) => stage[x]).join(" → ") ||
              "Starting investigation…"}
          </span>
        )}
      </section>
    </div>
  );
}
const actions: Record<string, string[]> = {
  Proposed: ["approve", "reject", "defer", "modify"],
  Deferred: ["reassess"],
  Approved: ["assign_owner"],
  InProgress: ["complete", "cancel"],
  Completed: ["review_outcome"],
  OutcomeReview: ["outcome", "close"],
  Cancelled: ["close"],
  Rejected: ["close"],
};
export function Decisions({ d, refresh }: Workspace) {
  const [idx, pick] = useState(0),
    [event, choose] = useState(""),
    [busy, wait] = useState(false),
    [error, report] = useState(""),
    [request, key] = useState("");
  const [match, setMatch] = useState("");
  const [since, setSince] = useState("");
  const items = d.queue.filter(
    (p) =>
      [
        p.recommendation.action_id,
        p.recommendation.subject_ids.join(" "),
        p.to_state,
        p.territory,
      ]
        .join(" ")
        .toLowerCase()
        .includes(match.toLowerCase()) &&
      String(p.history[0].decided_at) >= since,
  );
  const item = items[idx];
  const count = (event: string) =>
    d.queue.filter((p) => p.history.some((h) => h.event === event)).length;
  const completed = count("complete"),
    accepted = count("approve");
  const rate = (a: number, b: number) =>
    b ? Math.round((100 * a) / b) + "%" : "—";
  function action(v: string) {
    report("");
    choose(v);
    key(crypto.randomUUID());
  }
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    report("");
    try {
      await api("decision", {
        ...Object.fromEntries(new FormData(e.currentTarget)),
        build: d.build,
        event,
        proposal: item.proposal_id,
        request,
      });
      choose("");
      refresh();
    } catch (err) {
      report(String(err));
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <div className="notice">
        {d.identity} · Human review · Simulated internal records only. No
        outreach, transfers or commercial execution.
      </div>
      <div className="workspace">
        <Panel
          name="Review queue"
          note={d.queue.length + " proposals · current snapshot"}
        >
          {d.automation && (
            <>
              <Input
                aria-label="Filter decisions"
                placeholder="Dealer, territory, action or status"
                value={match}
                onChange={(e) => {
                  setMatch(e.target.value);
                  pick(0);
                }}
              />
              <label>
                Submitted since
                <Input
                  type="date"
                  value={since}
                  onChange={(e) => {
                    setSince(e.target.value);
                    pick(0);
                  }}
                />
              </label>
              <p>
                Approved {accepted} · Rejected {count("reject")} · Blocked{" "}
                {
                  d.queue.filter(
                    (p) => p.recommendation.feasibility !== "verified",
                  ).length
                }
              </p>
              <p>
                Completion {rate(completed, accepted)} · Reviewed{" "}
                {rate(
                  d.queue.filter((p) => p.outcomes.length > 0).length,
                  completed,
                )}
              </p>
            </>
          )}
          {items.map((p, i) => (
            <button
              className="queue"
              key={p.proposal_id}
              aria-current={i === idx}
              onClick={() => pick(i)}
            >
              <strong>
                {p.recommendation.action_id} ·{" "}
                {p.recommendation.subject_ids.join(", ")}
              </strong>
              <Badge>{p.to_state}</Badge>
            </button>
          ))}
          {!item && <p>No proposals for review.</p>}
        </Panel>
        {!item ? (
          <Panel name="Action details">
            <Empty>
              Send a validated recommendation from Copilot to begin review.
            </Empty>
          </Panel>
        ) : (
          <Panel name="Action details" note={item.to_state}>
            <Recommendation rec={item.recommendation} />
            {!!item.evidence?.length && (
              <details>
                <summary>Supporting evidence · {item.investigation}</summary>
                {item.evidence.map((r, i) => (
                  <pre key={i}>{JSON.stringify(r, null, 2)}</pre>
                ))}
              </details>
            )}
            {item.to_state === "Proposed" &&
              item.recommendation.feasibility === "conditional" && (
                <Button onClick={() => action("request_review")}>
                  Request additional review
                </Button>
              )}
            {item.plan && (
              <p>
                Manager estimate · {item.plan.metric} change{" "}
                {item.plan.expected} {item.plan.unit} over {item.plan.days} days
                ·{" "}
                {item.plan.due
                  ? "Review " + item.plan.due
                  : "Review after completion"}
              </p>
            )}
            {item.needs_revalidation && (
              <p className="notice">
                Approval locked until a trusted evaluator verifies this
                modification.
              </p>
            )}
            <div className="flex gap-2 flex-wrap">
              {(actions[item.to_state] || []).map((a) => (
                <Button
                  key={a}
                  variant={a === "approve" ? "default" : "outline"}
                  disabled={
                    !!review ||
                    (a === "approve" &&
                      (item.needs_revalidation ||
                        item.recommendation.feasibility !== "verified"))
                  }
                  onClick={() => action(a)}
                >
                  {title(a)}
                </Button>
              ))}
            </div>
            <Tabs defaultValue="history" key={item.proposal_id}>
              <TabsList variant="line">
                {["history", "impact", "feedback"].map((v) => (
                  <TabsTrigger key={v} value={v}>
                    {title(v)}
                  </TabsTrigger>
                ))}
              </TabsList>
              <TabsContent value="history">
                {item.history.map((h, i) => (
                  <article key={i}>
                    <strong>
                      {title(String(h.event))} · {h.to_state}
                    </strong>
                    <p>
                      {h.reason} {h.owner} {h.next_review_at}
                    </p>
                    <small>
                      {h.actor_role} · {h.decided_at}
                    </small>
                  </article>
                ))}
              </TabsContent>
              <TabsContent value="impact">
                {item.chart && <Figure chart={item.chart} build={d.build} />}
                {item.plan &&
                  item.outcomes.map((o, i) => (
                    <p key={i}>
                      Expected change {item.plan?.expected} · Simulated change{" "}
                      {(
                        Number(o.follow_up_value) - Number(o.baseline_value)
                      ).toFixed(2)}{" "}
                      {o.unit} · {o.note}
                    </p>
                  ))}
                <Grid rows={item.outcomes} build={d.build} />
                <p>Simulated measurements do not establish causal uplift.</p>
              </TabsContent>
              <TabsContent value="feedback">
                <p>
                  Feedback is recorded for review. It does not retrain models.
                </p>
                <Button
                  variant="outline"
                  disabled={!!review}
                  onClick={() => action("feedback")}
                >
                  Add feedback
                </Button>
                <Grid rows={item.feedback} build={d.build} />
              </TabsContent>
            </Tabs>
          </Panel>
        )}
      </div>
      {event && (
        <Modal
          name={title(event)}
          hint="Record a simulated decision in the audit ledger."
          close={() => choose("")}
        >
          <form className="decision" onSubmit={save}>
            {event === "approve" && d.automation && (
              <>
                <p>Simulated review plan · Manager assumption only</p>
                <label>
                  Metric
                  <Input
                    name="metric"
                    required
                    defaultValue="Retail attainment"
                  />
                </label>
                <label>
                  Unit
                  <Input
                    name="unit"
                    required
                    defaultValue="percentage points"
                  />
                </label>
                <label>
                  Expected change
                  <Input name="expected" type="number" step="any" required />
                </label>
                <label>
                  Review window
                  <select name="horizon_days">
                    <option value="30">30 days</option>
                    <option value="60">60 days</option>
                  </select>
                </label>
              </>
            )}
            {event === "defer" && (
              <label>
                Review date
                <Input type="date" name="review" required />
              </label>
            )}
            {event === "assign_owner" && (
              <label>
                Owner
                <Input name="owner" required />
              </label>
            )}
            {event === "feedback" && (
              <label>
                Rating
                <select name="rating">
                  <option value="helpful">Helpful</option>
                  <option value="not_helpful">Not helpful</option>
                </select>
              </label>
            )}
            {event === "outcome" &&
              [
                "metric",
                "baseline",
                "follow_up",
                "unit",
                "observed_on",
                "horizon_days",
              ].map((n) => (
                <label key={n}>
                  {title(n)}
                  <Input
                    readOnly={
                      !!item.plan &&
                      ["horizon_days", "metric", "unit"].includes(n)
                    }
                    defaultValue={
                      n === "horizon_days"
                        ? item.plan?.days || 30
                        : n === "unit"
                          ? item.plan?.unit
                          : n === "metric"
                            ? item.plan?.metric
                            : undefined
                    }
                    min={n === "horizon_days" ? 30 : undefined}
                    max={n === "horizon_days" ? 60 : undefined}
                    name={n}
                    required
                    type={
                      n === "observed_on"
                        ? "date"
                        : ["baseline", "follow_up", "horizon_days"].includes(n)
                          ? "number"
                          : "text"
                    }
                    step={n === "horizon_days" ? 30 : "any"}
                  />
                </label>
              ))}
            <label>
              Reason and business context
              <textarea name="reason" required maxLength={2000} />
            </label>
            {event === "approve" && (
              <label className="flex gap-2">
                <input type="checkbox" name="consent" required />I confirm
                required checks and consent for this simulation.
              </label>
            )}
            {error && <p role="alert">{error}</p>}
            <Button disabled={busy}>
              Confirm {title(event).toLowerCase()}
            </Button>
          </form>
        </Modal>
      )}
    </>
  );
}
