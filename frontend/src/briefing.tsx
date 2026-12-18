import { useState } from "react";
import type { Workspace } from "./main";
import { api, title } from "./types";
import { Panel, Grid } from "./shared";
import { Button } from "./ui/button";

export function Briefing({ d, refresh }: Pick<Workspace, "d" | "refresh">) {
  const [busy, set] = useState(false),
    [error, report] = useState("");
  const a = d.automation!;
  const b = a.briefs[0];
  async function run(job: string) {
    set(true);
    report("");
    try {
      await api("run", { build: d.build, job, request: crypto.randomUUID() });
      refresh();
    } catch {
      report("Replay unavailable. Check run history and retry.");
    } finally {
      set(false);
    }
  }
  return (
    <Panel
      name="Daily commercial briefing"
      note={"Network · Frozen snapshot replay · " + a.zone}
    >
      <Button disabled={busy} onClick={() => run("briefing")}>
        {busy ? "Preparing…" : "Run Daily Briefing Now"}
      </Button>
      {error && <p role="alert">{error}</p>}
      {b && (
        <>
          <p>
            {b.at} · Data through {d.date}
          </p>
          <p>{b.guidance}</p>
          {(
            [
              "risks",
              "actions",
              "sources",
              "shortfalls",
              "opportunities",
              "priorities",
              "trades",
              "demand",
              "market",
            ] as const
          ).map((k) => (
            <details key={k} open={k === "risks"}>
              <summary>{title(k)}</summary>
              <Grid build={d.build} rows={b[k]||[]} />
            </details>
          ))}
          <details>
            <summary>Model limits and evidence</summary>
            {b.warnings.map((w) => (
              <p key={w}>{w}</p>
            ))}
            <p>{Object.values(d.provenance || {}).join(" · ")}</p>
          </details>
        </>
      )}
      <details>
        <summary>Schedule and run history</summary>
        <p>
          Data refresh replays the frozen snapshot. Models are loaded from
          sealed predictions. Investigations are available on demand.
        </p>
        {a.next.map((j) => (
          <Button
            key={String(j.job)}
            disabled={busy}
            variant="outline"
            onClick={() => run(String(j.job))}
          >
            Run {String(j.job)}
          </Button>
        ))}
        <Grid rows={a.next} build={d.build} />
        <Grid rows={a.runs} build={d.build} />
      </details>
      <details>
        <summary>
          Slack previews and delivery history ({d.notifications.length})
        </summary>
        {d.notifications
          .slice(-15)
          .reverse()
          .map((n, i) => (
            <article key={i}>
              <strong>{n.status}</strong>
              <p>{n.detail}</p>
            </article>
          ))}
      </details>
    </Panel>
  );
}
