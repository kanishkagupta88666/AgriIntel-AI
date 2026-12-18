import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  CircleAlert,
  MessageCircleQuestion,
  Plus,
  RefreshCw,
  X,
} from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { LoadingIndicator } from "./ui/loading";
import { ActivityPanel } from "./activity";
import { Figure, Grid } from "./shared";
import { Recommendation } from "./workspaces";
import {
  RecommendationCard,
  ReviewAction,
  reviewState,
  limitationRows,
} from "./recommendation";
import { compactText, dateRange } from "./finance";
import { createAsker, browserSend, AskError } from "./ask";
import {
  api,
  review,
  title,
  chartTitle,
  territoryLabel,
  type Answer,
  type Chart,
  type Scope,
} from "./types";
import {
  load,
  save,
  titleOf,
  MAX_CONVERSATIONS,
  type Conversation,
} from "./store";
import type { Page, Workspace } from "./main";

export type Focus = { id: string; kind: "dealer" | "territory" };
export type Msg =
  | { id: string; role: "user"; text: string; about?: string; focus?: string }
  | {
      id: string;
      role: "assistant";
      status: "pending" | "done" | "error" | "cancelled";
      question: string;
      request: string;
      startedAt?: number;
      elapsedMs?: number;
      key: string;
      result?: Answer;
      error?: string;
      submitted?: boolean;
    }
  | { id: string; role: "notice"; text: string };

// A backend without the new request fields is learned once per tab, so the console shows one 409 at most.
const asker = createAsker(browserSend, {
  get: () =>
    sessionStorage.getItem("agri-contract") === "off" ? "off" : "unknown",
  set: (m) => m === "off" && sessionStorage.setItem("agri-contract", m),
});
const id = () => crypto.randomUUID();

export function scopeLine(scope: Scope, period?: string) {
  return [
    period
      ? dateRange(period)
      : `Last ${scope.months} month${scope.months > 1 ? "s" : ""}`,
    scope.territory ? territoryLabel(scope.territory) : "All territories",
    scope.dealer || "All dealers",
    scope.family ? title(scope.family) : "All families",
  ].join(" · ");
}

const blank = (): Conversation => ({
  id: id(),
  server: "",
  title: "New chat",
  updated: Date.now(),
  messages: [],
});
export type Chat = ReturnType<typeof useChat>;
export function useChat(seed: Msg[] = []) {
  const [state, setState] = useState(() => {
    if (seed.length)
      return {
        convs: [
          {
            ...blank(),
            title: titleOf(
              (
                seed.find((m) => m.role === "user") as
                  { text: string } | undefined
              )?.text ?? "",
            ),
            messages: seed,
          },
        ],
        active: "",
      };
    const saved = load();
    const fresh = blank();
    const keep = saved.list.find((c) => c.id === saved.active);
    return {
      convs: keep ? saved.list : [fresh, ...saved.list],
      active: keep ? keep.id : fresh.id,
    };
  });
  const [draft, setDraft] = useState(""),
    inFlight = useRef<AbortController | null>(null);
  const { convs } = state;
  const activeId = convs.some((c) => c.id === state.active)
    ? state.active
    : convs[0].id;
  const current = convs.find((c) => c.id === activeId)!;
  const messages = current.messages;
  const conversation = current.server;
  useEffect(() => {
    if (!review) save(convs, activeId);
  }, [convs, activeId]);
  const busy = messages.some(
    (m) => m.role === "assistant" && m.status === "pending",
  );
  function edit(cid: string, change: (c: Conversation) => Conversation) {
    setState((s) => ({
      ...s,
      convs: s.convs.map((c) => (c.id === cid ? change(c) : c)),
    }));
  }
  function patch(cid: string, msgId: string, change: Partial<Msg>) {
    edit(cid, (c) => ({
      ...c,
      messages: c.messages.map((m) =>
        m.id === msgId ? ({ ...m, ...change } as Msg) : m,
      ),
    }));
  }
  async function send(
    question: string,
    ws: Workspace,
    opts: { chart?: Chart; focus?: Focus; page: Page; retry?: string },
  ) {
    question = question.trim();
    if (!question || busy) return;
    const cid = activeId,
      sent = conversation,
      request = id(),
      startedAt = Date.now(),
      assistant = id(),
      key = JSON.stringify(ws.scope);
    const users = messages.filter((m) => m.role === "user");
    const previous = opts.retry ? users.at(-2) : users.at(-1);
    edit(cid, (c) => ({
      ...c,
      updated: Date.now(),
      title: c.messages.some((m) => m.role === "user")
        ? c.title
        : titleOf(question),
      messages: [
        ...c.messages.filter((m) => m.id !== opts.retry),
        ...(opts.retry
          ? []
          : [
              {
                id: id(),
                role: "user" as const,
                text: question,
                about: opts.chart && chartTitle(opts.chart),
                focus: opts.focus?.id,
              },
            ]),
        {
          id: assistant,
          role: "assistant" as const,
          status: "pending" as const,
          question,
          request,
          startedAt,
          key,
        },
      ],
    }));
    setDraft("");
    const controller = new AbortController();
    inFlight.current = controller;
    const timer = setTimeout(() => {
      controller.abort("timeout");
      api("cancel", { build: ws.d.build, request }).catch(() => {});
    }, 35000);
    try {
      const result = (await asker.ask(
        {
          scope: ws.scope,
          build: ws.d.build,
          question,
          chart: opts.chart?.ref,
          previous: previous && "text" in previous ? previous.text : undefined,
          request,
        },
        {
          conversation: sent,
          page: opts.page,
          focus: opts.focus?.id,
        },
        controller.signal,
      )) as unknown as Answer;
      controller.signal.throwIfAborted();
      const elapsedMs = Date.now() - startedAt;
      const token =
        typeof result.conversation === "string" ? result.conversation : sent;
      // A different token for a token we sent means the server no longer knew it (it restarted).
      const restarted = !!sent && !!token && token !== sent;
      edit(cid, (c) => ({
        ...c,
        server: token,
        updated: Date.now(),
        messages: [
          ...c.messages.map((m) =>
            m.id === assistant
              ? ({ ...m, status: "done", result, elapsedMs } as Msg)
              : m,
          ),
          ...(restarted
            ? [
                {
                  id: id(),
                  role: "notice" as const,
                  text: "The server no longer had the earlier context, so this answer started fresh. Your history above is kept.",
                },
              ]
            : []),
        ],
      }));
    } catch (e) {
      if (controller.signal.reason === "cancelled") return;
      patch(cid, assistant, {
        status: "error",
        elapsedMs: Date.now() - startedAt,
        error: controller.signal.aborted
          ? "The answer took too long. Try again."
          : e instanceof AskError
            ? e.message
            : "The question could not be sent. Check the connection and retry.",
      });
    } finally {
      clearTimeout(timer);
      if (inFlight.current === controller) inFlight.current = null;
    }
  }
  function cancel(msg: Extract<Msg, { role: "assistant" }>, build: string) {
    inFlight.current?.abort("cancelled");
    api("cancel", { build, request: msg.request }).catch(() => {});
    patch(activeId, msg.id, {
      status: "cancelled",
      elapsedMs: msg.startedAt == null ? undefined : Date.now() - msg.startedAt,
    });
  }
  return {
    messages,
    conversation,
    conversations: [...convs]
      .filter((c) => c.messages.length)
      .sort((a, b) => b.updated - a.updated),
    activeId,
    draft,
    setDraft,
    busy,
    send,
    cancel,
    /** Starts a fresh conversation with its own server context. Earlier ones stay in the history. */
    newChat() {
      if (busy) return;
      setDraft("");
      if (!messages.length) return;
      const fresh = blank();
      setState((s) => ({
        convs: [
          fresh,
          ...s.convs
            .filter((c) => c.messages.length)
            .sort((x, y) => y.updated - x.updated)
            .slice(0, MAX_CONVERSATIONS - 1),
        ],
        active: fresh.id,
      }));
    },
    open(cid: string) {
      if (busy || cid === activeId) return;
      setDraft("");
      setState((s) => ({ ...s, active: cid }));
    },
    markSent(msgId: string) {
      patch(activeId, msgId, { submitted: true } as Partial<Msg>);
    },
    scopeChanged(text: string) {
      edit(activeId, (c) => ({
        ...c,
        messages: !c.messages.length
          ? c.messages
          : [
              ...(c.messages.at(-1)?.role === "notice"
                ? c.messages.slice(0, -1)
                : c.messages),
              { id: id(), role: "notice", text },
            ],
      }));
    },
  };
}

function provenance(r: Answer, sample: boolean) {
  if (sample) return "Fixed test answer";
  if (r.mode === "llm") return "Gemini-assisted";
  if (r.mode?.startsWith("deterministic")) return "Deterministic";
  return "Method unavailable";
}

function Details({
  r,
  build,
  sample,
}: {
  r: Answer;
  build: string;
  sample: boolean;
}) {
  const evidence = r.evidence ?? [];
  return (
    <details className="more">
      <summary>Details</summary>
      <dl>
        <div>
          <dt>Validation</dt>
          <dd>
            {r.validation?.passed === false
              ? "Failed · " + r.validation.failures.join(", ")
              : r.validation?.passed
                ? "Passed"
                : "Not reported"}
          </dd>
        </div>
        <div>
          <dt>Method</dt>
          <dd>
            {provenance(r, sample)} · {title(r.route)}
            {r.summary
              ? " · " +
                r.summary.agents_invoked.join(" → ") +
                " · " +
                r.summary.investigation_id
              : ""}
          </dd>
        </div>
        {r.context && (
          <div>
            <dt>Answer used</dt>
            <dd>
              {Object.entries(r.context)
                .filter(([, v]) => v)
                .map(([k, v]) => title(k) + ": " + v)
                .join(" · ") || "No context reported"}
            </dd>
          </div>
        )}
        {r.usage && (
          <div>
            <dt>Usage</dt>
            <dd>
              {r.usage.tokens_in == null
                ? "No model tokens"
                : `${r.usage.tokens_in} in, ${r.usage.tokens_out} out`}
              {r.usage.latency_ms != null && ` · ${r.usage.latency_ms} ms`}
            </dd>
          </div>
        )}
        {evidence.length > 0 && (
          <div>
            <dt>Evidence IDs</dt>
            <dd>
              {evidence.map((e) => String(e.evidence_id ?? "")).join(", ")}
            </dd>
          </div>
        )}
      </dl>
      {r.answer && r.answer !== r.brief && (
        <details>
          <summary>Full answer</summary>
          <p className="answer">{r.answer}</p>
        </details>
      )}
      {limitationRows(r.limitations).length > 0 && (
        <details>
          <summary>
            Limitations ({limitationRows(r.limitations).length})
          </summary>
          {limitationRows(r.limitations).map((w, i) => (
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
          <Grid rows={rows} build={build} />
        </details>
      ))}
      {!!r.trace?.length && (
        <details>
          <summary>Tool trace ({r.trace.length})</summary>
          <Grid
            rows={r.trace.map((t) => ({
              ...t,
              arguments: JSON.stringify(t.arguments),
            }))}
            build={build}
          />
        </details>
      )}
      {evidence.length > 0 && (
        <details>
          <summary>Full evidence record</summary>
          {evidence.map((record, i) => (
            <pre key={i}>{JSON.stringify(record, null, 2)}</pre>
          ))}
        </details>
      )}
    </details>
  );
}

function Reply({
  m,
  chat,
  ws,
  last,
  ask,
  review: toReview,
}: {
  m: Extract<Msg, { role: "assistant" }>;
  chat: Chat;
  ws: Workspace;
  last: boolean;
  ask: (q: string) => void;
  review: (ticket: string, msgId: string) => Promise<string | void>;
}) {
  const r = m.result;
  if (m.status === "pending")
    return (
      <div className="bubble" role="status">
        <LoadingIndicator label="Working on it…" />
        <Button
          size="sm"
          variant="outline"
          onClick={() => chat.cancel(m, ws.d.build)}
        >
          Cancel
        </Button>
      </div>
    );
  if (m.status === "cancelled" || m.status === "error")
    return (
      <div className="bubble" role={m.status === "error" ? "alert" : undefined}>
        <p>
          <CircleAlert size={15} className="inline" aria-hidden />{" "}
          {m.status === "cancelled" ? "Cancelled." : m.error}
        </p>
        <Button
          size="sm"
          variant="outline"
          onClick={() => ask(m.question)}
          disabled={chat.busy}
        >
          <RefreshCw /> Try again
        </Button>
      </div>
    );
  if (!r) return null;
  // Only a small chart helps in a chat. Long series stay in the full record.
  const chart = r.charts?.find(
    (c) =>
      c.data?.length &&
      c.data.every((t) =>
        [t.x, t.y].every((a) => !Array.isArray(a) || a.length <= 16),
      ),
  );
  const passages = r.passages ?? [];
  const text = compactText(r.brief || r.answer || "");
  return (
    <div className="bubble">
      {r.scope_changed && (
        <p className="scope-note">
          Filters changed since your last question. Earlier figures were not
          reused.
        </p>
      )}
      <p className="answer" aria-live="polite">
        {text}
      </p>
      {r.validation?.passed === false && (
        <p role="alert" className="scope-note">
          This answer did not pass its checks. No action is available.
        </p>
      )}
      {r.clarification && (
        <div className="clarify">
          <p>
            <strong>{r.clarification.question}</strong>
          </p>
          <div className="chips">
            {r.clarification.options.map((o) => (
              <Button
                key={o}
                size="sm"
                variant="outline"
                disabled={chat.busy || !last}
                onClick={() => ask(o)}
              >
                {o}
              </Button>
            ))}
          </div>
        </div>
      )}
      {chart && <Figure chart={chart} build={ws.d.build} bare />}
      {r.recommendation &&
        (() => {
          const state = reviewState(r);
          const context = !last
            ? "Only the latest answer can be sent for review. Ask again."
            : m.key !== JSON.stringify(ws.scope)
              ? "Filters changed since this answer. Ask again with the current filters."
              : "";
          const send = async () =>
            r.ticket ? toReview(r.ticket, m.id) : undefined;
          return state.explanation ? (
            <RecommendationCard
              r={r}
              names={ws.d.actions}
              context={context}
              sent={!!m.submitted}
              send={send}
              open={() => ws.go("Decisions")}
            />
          ) : (
            <>
              <Recommendation
                rec={r.recommendation}
                names={ws.d.actions}
                hideEvidence
              />
              <ReviewAction
                label="Send for decision review"
                disabled={chat.busy || !state.can || !!context}
                why={context || state.reason}
                sent={!!m.submitted}
                send={send}
                open={() => ws.go("Decisions")}
              />
            </>
          );
        })()}
      {passages.length > 0 && (
        <details className="more">
          <summary>Sources ({passages.length})</summary>
          {passages.map((p, i) => (
            <blockquote key={i}>
              <strong>{p.title}</strong>
              <p>
                {p.publisher} · {p.published_on || "Undated"}
                {p.page ? " · p. " + p.page : ""}
              </p>
              <p>{p.text}</p>
              {/^https?:\/\//.test(p.url) && (
                <a href={p.url} target="_blank" rel="noreferrer">
                  Open source
                </a>
              )}
            </blockquote>
          ))}
        </details>
      )}
      <Details r={r} build={ws.d.build} sample={ws.d.sample} />
    </div>
  );
}

export function ChatView({
  ws,
  chat,
  selected,
  attach,
  focus,
  setFocus,
  page,
  embedded,
}: {
  ws: Workspace;
  chat: Chat;
  selected?: Chart;
  attach: (c?: Chart) => void;
  focus?: Focus;
  setFocus: (f?: Focus) => void;
  page: Page;
  embedded?: boolean;
}) {
  const { d, scope } = ws;
  const list = useRef<HTMLDivElement>(null),
    input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const box = list.current;
    // Start at the newest question, so a long answer is read from its first line.
    const asked = box && [...box.querySelectorAll<HTMLElement>(".mine")].at(-1);
    if (box && asked)
      box.scrollTop +=
        asked.getBoundingClientRect().top - box.getBoundingClientRect().top - 8;
  }, [chat.messages]);
  useEffect(() => {
    if (embedded) input.current?.focus();
  }, [embedded]);
  const unavailable = !d.available && !selected;
  const send = (q: string) =>
    chat.send(q, ws, { chart: selected, focus, page });
  const lastAssistant = chat.messages
    .filter((m) => m.role === "assistant")
    .at(-1);
  async function toReview(ticket: string, msgId: string) {
    try {
      await api("submit", { build: d.build, scope, ticket });
      chat.markSent(msgId);
      ws.refresh();
    } catch (e) {
      return e instanceof Error ? e.message : String(e);
    }
  }
  const newChat = (
    <Button
      size="sm"
      variant="outline"
      className="new-chat"
      disabled={chat.busy || !chat.messages.length}
      title={
        chat.busy
          ? "Wait for the answer or cancel it first"
          : "Start a new conversation. Earlier ones stay in your history."
      }
      onClick={() => chat.newChat()}
    >
      <Plus /> New Chat
    </Button>
  );
  const panel = (
    <section className={"chat" + (embedded ? " embedded" : " page")}>
      <div className="chat-head">
        <div className="between">
          <p className="scope-line" title={scopeLine(scope, d.period)}>
            {scopeLine(scope, d.period)}
          </p>
          {newChat}
        </div>
        {(selected || focus) && (
          <div className="chips">
            {selected && (
              <span className="chip">
                About: {chartTitle(selected)}
                <button
                  aria-label={`Remove chart ${chartTitle(selected)}`}
                  onClick={() => attach()}
                >
                  <X size={13} />
                </button>
              </span>
            )}
            {focus && (
              <span className="chip">
                {focus.kind === "dealer"
                  ? "Dealer " + focus.id
                  : territoryLabel(focus.id)}
                <button
                  aria-label={`Remove focus ${focus.id}`}
                  onClick={() => setFocus()}
                >
                  <X size={13} />
                </button>
              </span>
            )}
          </div>
        )}
      </div>
      <div className="chat-body">
        <div
          className="thread"
          ref={list}
          role="log"
          aria-label="Conversation"
          tabIndex={0}
        >
          {!chat.messages.length && (
            <div className="starter">
              <MessageCircleQuestion aria-hidden />
              <h3>Hi! How can I help you today?</h3>
              <p>
                {unavailable
                  ? "Chat is unavailable for this snapshot. Dashboard figures remain available."
                  : "Ask me anything about sales performance, dealer risks, inventory or business opportunities."}
              </p>
            </div>
          )}
          {chat.messages.map((m) =>
            m.role === "notice" ? (
              <p key={m.id} className="divider">
                <span>{m.text}</span>
              </p>
            ) : m.role === "user" ? (
              <div key={m.id} className="mine">
                <p>{m.text}</p>
                {(m.about || m.focus) && (
                  <small>
                    {[m.about, m.focus].filter(Boolean).join(" · ")}
                  </small>
                )}
              </div>
            ) : (
              <Reply
                key={m.id}
                m={m}
                chat={chat}
                ws={ws}
                last={m === lastAssistant}
                ask={(q) =>
                  chat.send(q, ws, {
                    chart: selected,
                    focus,
                    page,
                    retry: m.status === "done" ? undefined : m.id,
                  })
                }
                review={toReview}
              />
            ),
          )}
        </div>
        {lastAssistant && (
          <ActivityPanel
            key={lastAssistant.request}
            turn={lastAssistant}
            build={d.build}
          />
        )}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(chat.draft);
        }}
      >
        <Input
          ref={input}
          aria-label="Question"
          value={chat.draft}
          onChange={(e) => chat.setDraft(e.target.value)}
          placeholder={
            unavailable ? "Chat is unavailable" : "Ask about this view…"
          }
          maxLength={1200}
          disabled={unavailable}
        />
        <Button
          aria-label="Ask"
          disabled={chat.busy || !!review || unavailable || !chat.draft.trim()}
        >
          <ArrowUp />
        </Button>
      </form>
      <div className="chat-foot">
        {embedded && (
          <Button size="xs" variant="ghost" onClick={() => ws.go("Copilot")}>
            Open full Copilot
          </Button>
        )}
      </div>
    </section>
  );
  if (embedded) return panel;
  return (
    <div className="chat-layout">
      <nav className="history" aria-label="Conversation history">
        <h3>Conversations</h3>
        {!chat.conversations.length && (
          <p className="muted">Your conversations appear here.</p>
        )}
        <ul>
          {chat.conversations.map((c) => (
            <li key={c.id}>
              <button
                aria-current={c.id === chat.activeId ? "true" : undefined}
                disabled={chat.busy && c.id !== chat.activeId}
                title={c.title}
                onClick={() => chat.open(c.id)}
              >
                <span>{c.title}</span>
                <small>{new Date(c.updated).toLocaleDateString()}</small>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      {panel}
    </div>
  );
}
