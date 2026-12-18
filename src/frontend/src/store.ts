// Conversation history kept in this browser only. It holds visible text and the server's
// opaque conversation token. No credentials, review tickets or review keys are stored.
import type { Msg } from "./chat";
import type { Answer } from "./types";

export type Conversation = {
  id: string;
  /** The server's conversation token. Empty until the first answer. */
  server: string;
  title: string;
  updated: number;
  messages: Msg[];
};
export const MAX_CONVERSATIONS = 20;
const KEY = "agri-conversations-v1";
const MAX_TEXT = 6000;

export const titleOf = (question: string) => {
  const t = question.replace(/\s+/g, " ").trim();
  return t.length > 48 ? t.slice(0, 47).trimEnd() + "…" : t || "New chat";
};

/** Keeps the readable parts of an answer. Charts, tables, traces and tickets are dropped. */
function slim(r: Answer): Answer {
  const { brief, answer, route, mode, validation, limitations, context } = r;
  return {
    brief: brief?.slice(0, MAX_TEXT),
    answer: (answer || "").slice(0, MAX_TEXT),
    route,
    mode,
    validation,
    limitations,
    context,
    recommendation: r.recommendation,
    explanation: r.explanation,
    reviewable: r.reviewable,
    review_blockers: r.review_blockers,
    passages: (r.passages || []).slice(0, 5),
    evidence: [],
    trace: [],
    charts: [],
  } as Answer;
}
function slimMessage(m: Msg): Msg | null {
  if (m.role !== "assistant") return m;
  if (m.status === "pending")
    return {
      ...m,
      status: "error",
      error: "This answer was interrupted. Try again.",
    };
  return { ...m, result: m.result && slim(m.result) };
}
export function trim(list: Conversation[]) {
  return list
    .filter((c) => c.messages.length)
    .sort((a, b) => b.updated - a.updated)
    .slice(0, MAX_CONVERSATIONS);
}
export function save(
  list: Conversation[],
  active: string,
  storage = localStorage,
) {
  const cut = trim(list).map((c) => ({
    ...c,
    messages: c.messages.map(slimMessage).filter(Boolean),
  }));
  try {
    storage.setItem(KEY, JSON.stringify({ active, list: cut }));
  } catch {
    // Storage full or blocked. The history then lasts for this tab only.
  }
}
export function load(storage = localStorage): {
  list: Conversation[];
  active: string;
} {
  try {
    const raw = JSON.parse(storage.getItem(KEY) || "null");
    if (!raw || !Array.isArray(raw.list)) return { list: [], active: "" };
    const list = raw.list.filter(
      (c: Conversation) =>
        c && typeof c.id === "string" && Array.isArray(c.messages),
    );
    return { list: trim(list), active: String(raw.active || "") };
  } catch {
    return { list: [], active: "" };
  }
}
