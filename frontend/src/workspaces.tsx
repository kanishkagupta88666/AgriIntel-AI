import { compactText, dollars } from "./finance";
import { useRef, useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "./ui/tabs";
import { BadgeWithDot as Badge } from "./ui/badge";
import { Modal, Panel, Figure, Empty, Grid } from "./shared";
import { api, review, title, type Rec, type Proposal } from "./types";
import { approvalText, evidenceRows, limitationRows } from "./recommendation";
import type { Workspace } from "./main";

export function Recommendation({
  rec,
  names,
  hideEvidence = false,
}: {
  rec: Rec;
  names?: Record<string, string>;
  hideEvidence?: boolean;
}) {
  return (
    <div className="recommendation">
      <div className="between">
        <h2>
          {names?.[rec.action_id] || rec.action_id} ·{" "}
          {rec.subject_ids.join(", ")}
        </h2>
        <Badge color={rec.feasibility === "verified" ? "success" : "warning"}>
          {rec.feasibility === "verified"
            ? "Can go to review"
            : title(rec.feasibility)}
        </Badge>
      </div>
      <p>
        Suggested lead: {rec.owner_role.replaceAll("_", " ")}. Nothing happens
        until a person decides.
      </p>
      {rec.unresolved_approvals.length > 0 && (
        <p>
          Still needed:{" "}
          {rec.unresolved_approvals
            .map((a) => a.replaceAll("_", " "))
            .join(", ")}
        </p>
      )}
      <details>
        <summary>Why this was suggested</summary>
        <p>{compactText(rec.rationale)}</p>
        <p>
          {rec.action_id} · Playbook {rec.playbook_version}
        </p>
        {!hideEvidence && (
          <small>Evidence · {rec.evidence_ids.join(", ")}</small>
        )}
      </details>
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
const stateText: Record<string, string> = {
  Proposed: "Pending review",
  Deferred: "Deferred",
  Approved: "Approved",
  InProgress: "In progress",
  Completed: "Completed",
  OutcomeReview: "Outcome review",
  Cancelled: "Cancelled",
  Rejected: "Rejected",
  Closed: "Closed",
};
/** One queue item in the shape the screen needs, whether the server sent the review fields or not. */
export function describe(p: Proposal, names?: Record<string, string>) {
  const rec = p.recommendation;
  const action_id = p.action_id ?? rec?.action_id ?? "";
  const dealer = p.dealer_id ?? rec?.subject_ids?.join(", ") ?? "";
  const legacyEvents = (actions[p.to_state] || []).filter(
    (a) =>
      !(
        ["approve", "assign_owner", "complete"].includes(a) &&
        (p.needs_revalidation ||
          (rec?.unresolved_approvals?.length ?? 0) > 0 ||
          rec?.feasibility !== "verified")
      ),
  );
  const outcome =
    p.outcome ??
    ((p.outcomes?.length ? p.outcomes.at(-1) : null) as Record<
      string,
      unknown
    > | null);
  const status = p.status ?? stateText[p.to_state] ?? title(p.to_state ?? "");
  const code = (p.to_state || p.status || "").toString();
  const section: "pending" | "decided" | "outcome" = outcome
    ? "outcome"
    : /^(proposed|deferred|pending)/i.test(code) ||
        /pending|deferred/i.test(status)
      ? "pending"
      : "decided";
  return {
    id: p.proposal_id,
    dealer,
    dealerName: p.dealer_name,
    issue: p.issue ?? "",
    action: p.action_name ?? names?.[action_id] ?? title(action_id),
    why: p.explanation?.why ?? rec?.rationale ?? "",
    evidence: evidenceRows(
      p.explanation?.evidence ??
        (rec?.evidence_ids || []).map((label) => ({ label })),
    ),
    limitations: limitationRows(p.explanation?.limitations),
    priority: p.priority,
    impact: p.estimated_impact,
    status,
    approvals:
      p.approvals ??
      (rec?.unresolved_approvals || []).map((name) => ({
        name,
        status: "pending",
      })),
    outcome,
    events: p.allowed_events ?? legacyEvents,
    locked: !!p.needs_revalidation,
    section,
  };
}

function Item({
  p,
  names,
  build,
  start,
}: {
  p: Proposal;
  names?: Record<string, string>;
  build: string;
  start: (event: string, p: Proposal) => void;
}) {
  const v = describe(p, names);
  const rec = p.recommendation;
  return (
    <article className="decision-item" aria-label={v.action + " " + v.dealer}>
      <div className="between">
        <strong>
          {v.dealer}
          {v.dealerName ? " · " + v.dealerName : ""} · {v.action}
        </strong>
        <Badge>{v.status}</Badge>
      </div>
      {v.issue && <p>{v.issue}</p>}
      <p className="meta">
        {v.priority != null && v.priority !== "" && (
          <span>Priority: {String(v.priority)}</span>
        )}
        {v.impact?.amount_usd != null && (
          <span>
            Estimated impact ({v.impact.label || "Projected"}):{" "}
            {dollars(v.impact.amount_usd)}
          </span>
        )}
      </p>
      {!!v.approvals.length && (
        <p className="meta">
          <span>Required approvals:</span>
          {v.approvals.map((a, i) => (
            <span key={i} className="pill">
              {approvalText(a)}
            </span>
          ))}
        </p>
      )}
      {v.outcome && (
        <div className="outcome-box">
          <strong>Simulated outcome (entered by reviewer)</strong>
          <p>
            {Object.entries(v.outcome)
              .filter(([, x]) => x != null && x !== "")
              .map(([k, x]) => title(k) + ": " + String(x))
              .join(" · ")}
          </p>
          <small>
            Not a measured result. It does not establish causal uplift.
          </small>
        </div>
      )}
      <details>
        <summary>Evidence and explanation</summary>
        {v.why && <p>{compactText(v.why)}</p>}
        {!!v.evidence.length && (
          <ul>
            {v.evidence.map((e, i) => (
              <li key={i}>
                {e.label}
                {e.value ? (e.label ? ": " : "") + e.value : ""}
                {e.period ? " (" + e.period + ")" : ""}
                {e.source ? " · " + e.source : ""}
              </li>
            ))}
          </ul>
        )}
        {v.limitations.map((l, i) => (
          <p key={i}>{l}</p>
        ))}
      </details>
      {v.locked && (
        <p className="notice">
          Approval locked until a trusted evaluator verifies this proposal.
        </p>
      )}
      {rec &&
        p.to_state === "Proposed" &&
        !p.allowed_events &&
        rec.action_id === "ACT-10" &&
        rec.feasibility === "conditional" &&
        rec.unresolved_approvals.join(",") ===
          "sales_finance_target_approval" &&
        (p.history.at(-1)?.event === "resolve_approval" ? (
          <Button variant="outline" onClick={() => start("revalidate", p)}>
            Revalidate with tools
          </Button>
        ) : (
          !p.needs_revalidation && (
            <Button
              variant="outline"
              onClick={() => start("resolve_approval", p)}
            >
              Record finance resolution
            </Button>
          )
        ))}
      {!review && (
        <div className="flex gap-2 flex-wrap">
          {v.events.map((a) => (
            <Button
              key={a}
              variant={a === "approve" ? "default" : "outline"}
              onClick={() => start(a, p)}
            >
              {title(a)}
            </Button>
          ))}
        </div>
      )}
      {(p.history?.length || p.outcomes?.length || p.chart) && (
        <details>
          <summary>History, impact and feedback</summary>
          <Tabs defaultValue="history" key={p.proposal_id}>
            <TabsList variant="line">
              {["history", "impact", "feedback"].map((t) => (
                <TabsTrigger key={t} value={t}>
                  {title(t)}
                </TabsTrigger>
              ))}
            </TabsList>
            <TabsContent value="history">
              {p.history.map((h, i) => (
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
              {p.chart && <Figure chart={p.chart} build={build} />}
              <Grid rows={p.outcomes} build={build} />
              <p>Simulated measurements do not establish causal uplift.</p>
            </TabsContent>
            <TabsContent value="feedback">
              <p>
                Feedback is recorded for review. It does not retrain models.
              </p>
              <Button
                variant="outline"
                disabled={!!review}
                onClick={() => start("feedback", p)}
              >
                Add feedback
              </Button>
              <Grid rows={p.feedback} build={build} />
            </TabsContent>
          </Tabs>
        </details>
      )}
    </article>
  );
}

export function Decisions({ d, go, refresh }: Workspace) {
  const [target, aim] = useState<{ event: string; p: Proposal }>(),
    [busy, wait] = useState(false),
    [error, report] = useState(""),
    [request, key] = useState("");
  const credential = useRef<HTMLInputElement>(null);
  const sandbox = d.decision_mode === "sandbox";
  const event = target?.event ?? "";
  const items = d.queue.map((p) => ({ p, v: describe(p, d.actions) }));
  function start(e: string, p: Proposal) {
    report("");
    aim({ event: e, p });
    key(crypto.randomUUID());
  }
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!target) return;
    wait(true);
    report("");
    try {
      await api(
        "decision",
        {
          ...Object.fromEntries(new FormData(e.currentTarget)),
          build: d.build,
          event,
          proposal: target.p.proposal_id,
          request,
        },
        credential.current?.value.trim(),
      );
      aim(undefined);
      refresh();
    } catch (err) {
      report(String(err));
    } finally {
      wait(false);
    }
  }
  const sections = [
    [
      "pending",
      "Pending review",
      "Waiting for a reviewer to approve, reject or defer.",
    ],
    [
      "decided",
      "Decisions made",
      "Approved, rejected, deferred or in progress.",
    ],
    ["outcome", "Outcomes", "Simulated outcomes entered by a reviewer."],
  ] as const;
  return (
    <>
      <p className="intro">
        Recommendations sent from the Copilot are reviewed here. Every action
        and outcome is simulated.
      </p>
      <div className="notice">
        Human review · Simulated internal records only. No outreach, transfers
        or commercial execution.
      </div>
      {sandbox && (
        <p className="notice">
          Your private practice workspace · simulated reviewer, resets after 2
          hours.
        </p>
      )}
      {!items.length ? (
        <Panel name="No recommendations yet">
          <Empty>
            <p>
              Nothing is waiting for review. To send one, open the AI Copilot,
              ask about a dealer at risk or a sales gap, and choose Review
              recommendation on an answer that offers one.
              {d.readOnly
                ? " Decisions are turned off in this read-only preview."
                : ""}
            </p>
            <Button variant="outline" onClick={() => go("Copilot")}>
              Open AI Copilot
            </Button>
          </Empty>
        </Panel>
      ) : (
        sections.map(([name, label, note]) => {
          const rows = items.filter((x) => x.v.section === name);
          return (
            <Panel
              key={name}
              name={label}
              note={rows.length ? `${rows.length} · ${note}` : note}
            >
              {rows.length ? (
                rows.map(({ p }) => (
                  <Item
                    key={p.proposal_id}
                    p={p}
                    names={d.actions}
                    build={d.build}
                    start={start}
                  />
                ))
              ) : (
                <p className="muted">None yet.</p>
              )}
            </Panel>
          );
        })
      )}
      {target && (
        <Modal
          name={title(event)}
          hint="Record a simulated decision in the audit ledger."
          close={() => aim(undefined)}
        >
          <form className="decision" onSubmit={save}>
            {!d.sample && !sandbox && (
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
                  {n === "observed_on"
                    ? "Observed date"
                    : n === "horizon_days"
                      ? "Horizon (days)"
                      : title(n)}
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
