import { compactText } from "./finance";
import { useRef, useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "./ui/tabs";
import { BadgeWithDot as Badge } from "./ui/badge";
import { Modal, Panel, Figure, Empty, Grid } from "./shared";
import { api, review, title, type Rec } from "./types";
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
                {d.actions?.[p.recommendation.action_id] ||
                  p.recommendation.action_id}{" "}
                · {p.recommendation.subject_ids.join(", ")}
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
            <Recommendation rec={item.recommendation} names={d.actions} />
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
