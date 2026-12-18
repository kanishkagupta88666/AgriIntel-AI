import { useState } from "react";
import { CircleCheck } from "lucide-react";
import { Button } from "./ui/button";
import { BadgeWithDot as Badge } from "./ui/badge";
import { compactText, dollars } from "./finance";
import { title, type Approval, type Answer } from "./types";

export const approvalText = (a: Approval) =>
  typeof a === "string"
    ? a.replaceAll("_", " ")
    : a.name.replaceAll("_", " ") + (a.status ? " · " + title(a.status) : "");

type Item = Record<string, unknown> | string | null | undefined;
const text = (x: unknown) =>
  x == null
    ? ""
    : typeof x === "number"
      ? x.toLocaleString("en-US", { maximumFractionDigits: 2 })
      : typeof x === "string"
        ? x.trim()
        : "";
/** One evidence entry as label, value, period and source, for any server version or stored chat.
 * Entries with nothing to show are dropped, so no empty bullets appear. */
export function evidenceRows(list: unknown) {
  return (Array.isArray(list) ? (list as Item[]) : [])
    .map((e) => {
      if (typeof e === "string")
        return { label: e.trim(), value: "", period: "", source: "" };
      const o = (e ?? {}) as Record<string, unknown>;
      const label =
        text(o.label) ||
        text(o.metric).replaceAll("_", " ") ||
        text(o.statement) ||
        text(o.text) ||
        text(o.evidence_id);
      const value =
        text(o.value) || (label === text(o.statement) ? "" : text(o.statement));
      const span = [text(o.period_start), text(o.period_end)]
        .filter(Boolean)
        .join(" – ");
      const period = text(o.period) || span || text(o.as_of);
      const source =
        text(o.source) ||
        [text(o.evidence_class), text(o.source_kind)]
          .filter(Boolean)
          .join(" · ");
      return {
        label,
        value,
        period: label.includes(period) ? "" : period,
        source,
      };
    })
    .filter((e) => e.label || e.value);
}
/** Limitations as text, whatever shape they were stored in. Empty ones are dropped. */
export function limitationRows(list: unknown) {
  return (Array.isArray(list) ? (list as Item[]) : [])
    .map((l) => {
      if (typeof l === "string") return l.trim();
      const o = (l ?? {}) as Record<string, unknown>;
      return text(o.text) || text(o.statement);
    })
    .filter(Boolean);
}

/** What a recommendation can show and whether it can go to review, for any server version. */
export function reviewState(r: Answer) {
  const rec = r.recommendation;
  const explanation = rec?.explanation ?? r.explanation;
  const reviewable = rec?.reviewable ?? r.reviewable;
  const blockers = rec?.review_blockers ?? r.review_blockers ?? [];
  const reason =
    reviewable === false
      ? blockers.length
        ? blockers.join(" ")
        : "This recommendation cannot be sent for review yet."
      : !r.ticket
        ? "Sending for review is not available here. Hosted previews are read-only, or this answer's review link has expired. Ask again for a fresh one."
        : "";
  return { explanation, can: reviewable !== false && !!r.ticket, reason };
}

/** The review button and its confirmation. Shared by the new card and the older compact layout. */
export function ReviewAction({
  label,
  disabled,
  why,
  sent,
  send,
  open,
}: {
  label: string;
  disabled: boolean;
  /** Plain-words reason the button is off. */
  why: string;
  sent: boolean;
  send: () => Promise<string | void>;
  open: () => void;
}) {
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  if (sent)
    return (
      <p className="review-done" role="status">
        <CircleCheck size={16} aria-hidden /> Sent for review.{" "}
        <Button size="xs" variant="outline" onClick={open}>
          Open Decision Center
        </Button>
      </p>
    );
  return (
    <div className="review-action">
      <Button
        size="sm"
        disabled={disabled || busy}
        onClick={async () => {
          wait(true);
          fail("");
          const problem = await send();
          if (problem) fail(problem);
          wait(false);
        }}
      >
        {label}
      </Button>
      {disabled && why && <small className="review-why">{why}</small>}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export function RecommendationCard({
  r,
  names,
  context,
  sent,
  send,
  open,
}: {
  r: Answer;
  names?: Record<string, string>;
  /** A reason from the chat itself (older answer, filters changed). Empty when the answer is current. */
  context: string;
  sent: boolean;
  send: () => Promise<string | void>;
  open: () => void;
}) {
  const rec = r.recommendation!;
  const { explanation: ex, can, reason } = reviewState(r);
  const name =
    rec.action_name || names?.[rec.action_id] || title(rec.action_id);
  const why = context || reason;
  const evidence = evidenceRows(ex?.evidence);
  const limits = limitationRows(ex?.limitations);
  return (
    <div className="recommendation rec-card">
      <div className="between">
        <h2>
          {name}
          {rec.subject_ids?.length ? " · " + rec.subject_ids.join(", ") : ""}
        </h2>
        {ex?.feasibility?.status && (
          <Badge
            color={ex.feasibility.status === "verified" ? "success" : "warning"}
          >
            {ex.feasibility.status === "verified"
              ? "Can go to review"
              : title(ex.feasibility.status)}
          </Badge>
        )}
      </div>
      <p>Nothing happens until a person decides.</p>
      <details open>
        <summary>Why this was suggested</summary>
        <p>{compactText(ex?.why || rec.rationale || "")}</p>
      </details>
      {evidence.length > 0 && (
        <details>
          <summary>Evidence ({evidence.length})</summary>
          <ul>
            {evidence.map((e, i) => (
              <li key={i}>
                <strong>{e.label}</strong>
                {e.value && <>{(e.label ? ": " : "") + e.value}</>}
                {e.period && <> ({e.period})</>}
                {e.source && <small> · {e.source}</small>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {ex?.benefit && (
        <p>
          <strong>Expected benefit (projected)</strong>
          {": "}
          {ex.benefit.text}
          {ex.benefit.amount_usd != null && (
            <> · {dollars(ex.benefit.amount_usd)}</>
          )}
        </p>
      )}
      {ex?.feasibility?.detail && (
        <p>
          <strong>Feasibility</strong>
          {": "}
          {ex.feasibility.detail}
        </p>
      )}
      {!!ex?.approvals?.length && (
        <p>
          <strong>Required approvals</strong>
          {": "}
          {ex.approvals.map(approvalText).join(", ")}
        </p>
      )}
      {limits.length > 0 && (
        <details>
          <summary>Limitations ({limits.length})</summary>
          {limits.map((l, i) => (
            <p key={i}>{l}</p>
          ))}
        </details>
      )}
      <ReviewAction
        label="Review recommendation"
        disabled={!can || !!context}
        why={why}
        sent={sent}
        send={send}
        open={open}
      />
    </div>
  );
}
