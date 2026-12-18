import { useEffect, useRef, useState } from "react";
import { Activity, ChevronDown } from "lucide-react";
import { api, type Progress } from "./types";
import type { Msg } from "./chat";

type Turn = Extract<Msg, { role: "assistant" }>;

function seconds(ms: number) {
  return (Math.max(ms, 0) / 1000).toFixed(1) + "s";
}

/** One panel for the active conversation's latest turn. Only the server names stages. */
export function ActivityPanel({ turn, build }: { turn: Turn; build: string }) {
  const { request, startedAt, result } = turn;
  const pending = turn.status === "pending";
  const [snapshot, setSnapshot] = useState<Progress>();
  const [now, setNow] = useState(Date.now);
  const [offline, setOffline] = useState(false);
  const list = useRef<HTMLOListElement>(null);
  const progress = result?.progress ?? snapshot;
  const stages = progress?.stages ?? [];

  useEffect(() => {
    if (!pending) return;
    const clock = setInterval(() => setNow(Date.now()), 500);
    const controller = new AbortController();
    const { signal } = controller;
    // Let short queries finish without issuing any extra requests.
    let timer = setTimeout(poll, 550);
    async function poll() {
      try {
        const data = await api<Progress>(
          "progress",
          { build, request },
          "",
          AbortSignal.any([signal, AbortSignal.timeout(3500)]),
        );
        if (signal.aborted) return;
        setSnapshot(data);
        setOffline(false);
        if (data.status !== "running" && data.status !== "pending") return;
      } catch {
        if (signal.aborted) return;
        // An unavailable progress feed must never retry or abort the question.
        setOffline(true);
      }
      timer = setTimeout(poll, 1250);
    }
    return () => {
      controller.abort();
      clearInterval(clock);
      clearTimeout(timer);
    };
  }, [pending, request, build]);

  useEffect(() => {
    if (pending && list.current)
      list.current.scrollTop = list.current.scrollHeight;
  }, [pending, stages.length]);

  if (startedAt == null) return null;
  const state =
    turn.status === "cancelled" || result?.progress?.status === "cancelled"
      ? "Cancelled"
      : turn.status === "error" ||
          result?.validation?.passed === false ||
          result?.progress?.status === "failed"
        ? "Failed"
        : pending
          ? "Working"
          : "Completed";
  return (
    <details className="investigation" open={pending}>
      <summary>
        <Activity size={15} aria-hidden />
        Activity
        <span role="status">{state}</span>
        <time>{seconds(turn.elapsedMs ?? now - startedAt)}</time>
        <ChevronDown size={14} aria-hidden />
      </summary>
      {stages.length > 0 && (
        <ol ref={list} aria-label="Investigation stages">
          {stages.map((stage, i) => (
            <li key={i}>
              <span>{stage.label}</span>
              <time>{seconds(stage.elapsed_ms)}</time>
            </li>
          ))}
        </ol>
      )}
      {pending && offline && (
        <p>Live updates unavailable. Waiting for the answer.</p>
      )}
      {pending && !offline && !stages.length && <p>Waiting for an update…</p>}
      {!pending && !stages.length && <p>No stages were reported.</p>}
    </details>
  );
}
