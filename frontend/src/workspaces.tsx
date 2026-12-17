import { compactText } from "./finance";
import {
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
} from "react";
import { ArrowUp, MessageSquare, Plus, MessagesSquare } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "./ui/tabs";
import { BadgeWithDot as Badge } from "./ui/badge";
import { Modal, Panel, Figure, Empty, Grid } from "./shared";
import { api, review, title, type Chart, type Answer, type Rec } from "./types";
import type { Workspace } from "./main";

export type Thread = {
  chart?: Chart;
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
      <p>{compactText(rec.rationale)}</p>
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
  selected,
  attach,
  embedded,
  scope,
  d,
  threads,
  setThreads,
  go,
  refresh,
}: Workspace & {
  selected?: Chart;
  attach: (chart?: Chart) => void;
  embedded?: boolean;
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
    selected?.label || "",
    selected?.classification || "",
    selected?.period || "",
  ]
    .filter(Boolean)
    .join(" · ");
  const matching = threads.filter(
    (t) => t.context === context && t.chart?.ref === selected?.ref,
  );
  const messages = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = messages.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [threads, context]);
  const thread = threads[index],
    r = thread?.result;
  const [pending, setPending] = useState("");
  async function run() {
    if (busy || !question.trim()) return;
    const request = crypto.randomUUID();
    setPending(request);
    wait(true);
    report("");
    try {
      const result = await api<Answer>("ask", {
        scope,
        build: d.build,
        question,
        chart: selected?.ref,
        previous:
          selected &&
          (thread?.context === context
            ? thread
            : threads.find(
                (t) => t.context === context && t.chart?.ref === selected.ref,
              )
          )?.question,
        request,
      });
      setThreads((t) => [{ question, context, result, chart: selected }, ...t]);
      select(0);
      ask("");
    } catch (e) {
      report(String(e));
    } finally {
      setPending("");
      wait(false);
    }
  }
  async function send() {
    wait(true);
    try {
      await api("submit", { build: d.build, scope, ticket: r.ticket });
      go("Decisions");
      refresh();
    } catch (e) {
      report(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className={embedded ? "mini" : "workspace"}>
      {!embedded && (
        <Panel name="Conversations" note="This browser session">
          <Button
            variant="outline"
            onClick={() => {
              select(-1);
              attach();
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
              onClick={() => {
                select(i);
                attach(t.chart);
              }}
            >
              <MessageSquare size={15} />
              {t.question}
            </button>
          ))}
          {!threads.length && <p>No questions yet.</p>}
        </Panel>
      )}
      <section className={embedded ? "flex flex-col gap-4" : "panel"}>
        <div className="between">
          <h2 className="flex items-center gap-2">
            <MessagesSquare size={19} />
            {embedded ? "Current scope" : "Commercial investigation"}
          </h2>
          <Badge color="gray">
            {d.sample
              ? "Test provider"
              : d.available
                ? "Workflow connected"
                : "Unavailable"}
          </Badge>
        </div>
        <p>{context.split(" · ").slice(1).join(" · ")}</p>
        {selected && (
          <Button size="sm" variant="outline" onClick={() => attach()}>
            Clear chart
          </Button>
        )}
        {d.sample && (
          <p className="notice">
            {selected
              ? "Test records · Calculated from the selected fixture. No live AI."
              : "Browser fixture · Fixed test response. No model, retrieval or MCP calls."}
          </p>
        )}
        {!d.available && (
          <Empty>
            The investigation service is unavailable. Dashboard observations
            remain accessible.
          </Empty>
        )}
        {embedded && (
          <div className="chart-messages" ref={messages}>
            {matching
              .slice(0, 5)
              .reverse()
              .map(({ question, result }, i) => (
                <article key={i}>
                  <strong>{question}</strong>
                  {!result.validation.passed && (
                    <p role="alert">Validation failed · no action available</p>
                  )}
                  <p className="mt-2">
                    {d.sample
                      ? selected
                        ? "Test data"
                        : "Fixed test response"
                      : result.route === "abstain"
                        ? "Abstained"
                        : result.mode === "llm"
                          ? "Model response"
                          : "Deterministic fallback"}{" "}
                    · Evidence (
                    {result.evidence.length + result.passages.length})
                  </p>
                  <p className="answer" aria-live="polite">
                    {compactText(
                      result.brief ||
                        (result.answer.length > 500
                          ? result.answer.slice(0, 500) + "…"
                          : result.answer),
                    )}
                  </p>
                </article>
              ))}
          </div>
        )}
        {!embedded && r && (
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
            <p className="answer">{compactText(r.brief || r.answer)}</p>
            {(r.brief !== r.answer || compactText(r.answer) !== r.answer) && (
              <details>
                <summary>Full answer and assumptions</summary>
                <p className="answer">{r.answer}</p>
              </details>
            )}
            {!!r.limitations?.length && (
              <details>
                <summary>Limitations ({r.limitations.length})</summary>
                {r.limitations.map((w, i) => (
                  <p key={i}>{w}</p>
                ))}
              </details>
            )}
            {Object.entries(r.tables || {}).map(([name, rows]) => (
              <details key={name}>
                <summary>
                  {name === "action_assessment"
                    ? "Alternative actions and prerequisites"
                    : title(name)}{" "}
                  ({rows.length})
                </summary>
                <Grid rows={rows} build={d.build} />
              </details>
            ))}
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
            {r.recommendation && (
              <>
                <Recommendation rec={r.recommendation} />
                <Button
                  disabled={busy || !r.ticket || thread.context !== context}
                  onClick={send}
                >
                  Send for decision review
                </Button>
              </>
            )}
            <details>
              <summary>
                Evidence and citations ({r.evidence.length + r.passages.length})
              </summary>
              {r.passages.map((p, i) => (
                <blockquote key={i}>
                  <strong>{p.title}</strong>
                  <p>
                    {p.chunk_id} {p.page ? "p. " + p.page : ""} · {p.publisher}{" "}
                    · {p.published_on || "Undated"}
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
              {r.summary && (
                <p>
                  {r.summary.agents_invoked.join(" → ")} ·{" "}
                  {r.summary.investigation_id}
                </p>
              )}
              <Grid
                rows={r.trace.map((t) => ({
                  ...t,
                  arguments: JSON.stringify(t.arguments),
                }))}
                build={d.build}
              />
            </details>
          </article>
        )}
        {(embedded ? !matching.length : !r) && (
          <>
            <h3>Suggested questions</h3>
            {(selected
              ? [
                  "Explain this chart",
                  "Which dealers are behind target?",
                  "What is the forecast for the next available period?",
                ]
              : [
                  "Which dealers are furthest behind target?",
                  "What is driving the projected shortfall?",
                  "Where is aging inventory concentrated?",
                ]
            ).map((q) => (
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
            disabled={
              busy ||
              !!review ||
              (!d.available && !selected) ||
              !question.trim()
            }
          >
            <ArrowUp />
          </Button>
        </form>
        {busy && <span role="status">Waiting for response…</span>}
        {pending && !d.sample && (
          <Button
            variant="outline"
            onClick={() =>
              api("cancel", { build: d.build, request: pending }).catch((e) =>
                report(String(e)),
              )
            }
          >
            Cancel request
          </Button>
        )}
        {embedded && (
          <Button variant="outline" onClick={() => go("Copilot")}>
            Open full Copilot
          </Button>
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
  const credential = useRef<HTMLInputElement>(null);
  const item = d.queue[idx];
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
      await api(
        "decision",
        {
          ...Object.fromEntries(new FormData(e.currentTarget)),
          build: d.build,
          event,
          proposal: item.proposal_id,
          request,
        },
        credential.current?.value.trim(),
      );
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
        Human review · Simulated internal records only. No outreach, transfers
        or commercial execution.
      </div>
      <div className="workspace">
        <Panel
          name="Review queue"
          note={d.queue.length + " proposals · current snapshot"}
        >
          {d.queue.map((p, i) => (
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
            {item.to_state === "Proposed" &&
              item.recommendation.action_id === "ACT-10" &&
              item.recommendation.feasibility === "conditional" &&
              item.recommendation.unresolved_approvals.join(",") ===
                "sales_finance_target_approval" &&
              (item.history.at(-1)?.event === "resolve_approval" ? (
                <Button variant="outline" onClick={() => action("revalidate")}>
                  Revalidate with tools
                </Button>
              ) : (
                !item.needs_revalidation && (
                  <Button
                    variant="outline"
                    onClick={() => action("resolve_approval")}
                  >
                    Record finance resolution
                  </Button>
                )
              ))}
            {item.needs_revalidation && (
              <p className="notice">
                Approval locked until a trusted evaluator verifies this
                proposal.
              </p>
            )}
            <div className="flex gap-2 flex-wrap">
              {(actions[item.to_state] || []).map((a) => (
                <Button
                  key={a}
                  variant={a === "approve" ? "default" : "outline"}
                  disabled={
                    !!review ||
                    (["approve", "assign_owner", "complete"].includes(a) &&
                      (item.needs_revalidation ||
                        item.recommendation.unresolved_approvals.length > 0 ||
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
            {!d.sample && (
              <label>
                {event === "resolve_approval"
                  ? "Finance review key"
                  : "Manager review key"}
                <Input
                  type="password"
                  autoComplete="off"
                  required
                  ref={credential}
                />
                <small>
                  Local simulation · use the private key from the launch
                  instructions.
                </small>
              </label>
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
                    name={n}
                    required
                    type={
                      n === "observed_on"
                        ? "date"
                        : ["baseline", "follow_up", "horizon_days"].includes(n)
                          ? "number"
                          : "text"
                    }
                    step={n === "horizon_days" ? 1 : "any"}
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
