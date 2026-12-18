import { compactText } from "./finance";
import type { BriefingStatus } from "./types";

const central = (iso: string) => {
  const t = new Date(iso);
  return isNaN(+t)
    ? iso
    : t.toLocaleString("en-US", {
        timeZone: "America/Chicago",
        dateStyle: "medium",
        timeStyle: "short",
      }) + " (US Central)";
};

/** The latest daily briefing and what happened to its delivery. Failures are shown as they are. */
export function BriefingPanel({ status }: { status?: BriefingStatus | null }) {
  if (!status) return null;
  const { last_run, last_status, delivered_to_slack, delivery_detail } = status;
  const brief =
    typeof status.latest_brief === "string"
      ? status.latest_brief
      : status.latest_brief?.text || status.latest_brief?.summary || "";
  return (
    <section className="briefing" aria-label="Daily briefing status">
      <h2>Daily briefing</h2>
      <p className="muted">
        {status.schedule
          ? `Schedule: ${status.schedule} (US Central)`
          : "Runs each weekday at 8:00 AM (US Central)"}
        {status.next_scheduled_text &&
          ` · Next briefing: ${status.next_scheduled_text} (US Central)`}
      </p>
      {!last_run ? (
        <p>No briefing has run yet.</p>
      ) : (
        <>
          <p>
            Last run: {central(last_run)}
            {last_status && ` · Status: ${last_status.replaceAll("_", " ")}`}
          </p>
          <p>
            {delivered_to_slack === true
              ? "Delivered to Slack."
              : delivered_to_slack === false
                ? "Not delivered to Slack."
                : "Slack delivery not recorded."}
            {delivery_detail ? " " + delivery_detail : ""}
          </p>
          {brief && (
            <details open>
              <summary>Latest briefing</summary>
              <p className="answer">{compactText(brief)}</p>
            </details>
          )}
        </>
      )}
    </section>
  );
}
