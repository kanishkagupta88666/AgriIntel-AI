// The one place that knows about the chat contract's new request fields.
// A backend that predates the contract rejects unknown fields with a generic 409.
// The asker then repeats the question once without them and remembers that choice.
export const CONTRACT_FIELDS = ["conversation", "page", "focus"] as const;
export type Extra = Partial<Record<(typeof CONTRACT_FIELDS)[number], string>>;
export type Reply = {
  ok: boolean;
  status: number;
  retryAfter?: number;
  json: Record<string, unknown>;
};
export type Send = (body: object, signal?: AbortSignal) => Promise<Reply>;
export class AskError extends Error {
  status: number;
  constructor(message: string, status = 0) {
    super(message);
    this.status = status;
  }
}
export function requestBody(base: object, extra: Extra, withContract: boolean) {
  const sent = withContract
    ? Object.fromEntries(
        CONTRACT_FIELDS.filter((k) => extra[k]).map((k) => [k, extra[k]]),
      )
    : {};
  return { ...base, ...sent };
}
export function failure(reply: Reply): AskError {
  const { status, retryAfter, json } = reply;
  if (status === 429)
    return new AskError(
      retryAfter
        ? `Too many questions in a short time. Try again in ${retryAfter} seconds.`
        : "Too many questions in a short time. Try again shortly.",
      status,
    );
  if (status === 413)
    return new AskError(
      String(json.error || "That question is too long. Shorten it and retry."),
      status,
    );
  return new AskError(
    String(json.error || "The question could not be answered right now."),
    status,
  );
}
type Mode = "unknown" | "on" | "off";
export function createAsker(
  send: Send,
  memory?: { get: () => Mode; set: (m: Mode) => void },
) {
  let mode: Mode = memory?.get() ?? "unknown";
  return {
    get contract() {
      return mode;
    },
    async ask(base: object, extra: Extra, signal?: AbortSignal) {
      const wants = CONTRACT_FIELDS.some((k) => extra[k]);
      let reply = await send(requestBody(base, extra, mode !== "off"), signal);
      if (
        !reply.ok &&
        reply.status === 409 &&
        (reply.json.error === "Request unavailable." ||
          reply.json.error ===
            "Request unavailable. Check filters, snapshot, evidence or decision state and retry.") &&
        mode === "unknown" &&
        wants
      ) {
        const retry = await send(requestBody(base, extra, false), signal);
        if (retry.ok) {
          mode = "off";
          memory?.set(mode);
        }
        reply = retry;
      } else if (reply.ok && mode === "unknown" && wants) {
        mode = "on";
        memory?.set(mode);
      }
      if (!reply.ok) throw failure(reply);
      return reply.json;
    },
  };
}
export const browserSend: Send = async (body, signal) => {
  const res = await fetch("/api/ask", {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json", "X-AgriIntel": "product" },
    body: JSON.stringify(body),
  });
  const json = await res.json().catch(() => {
    if (res.ok) throw new AskError("The answer was interrupted. Try again.");
    return {};
  });
  const wait = Number(res.headers.get("Retry-After"));
  return {
    ok: res.ok,
    status: res.status,
    retryAfter: Number.isFinite(wait) && wait > 0 ? wait : undefined,
    json,
  };
};
