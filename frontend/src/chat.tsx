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
import { Figure, Grid } from "./shared";
import { Recommendation } from "./workspaces";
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
      key: string;
      result?: Answer;
      error?: string;
    }
  | { id: string; role: "notice"; text: string };

const abort: { controller: AbortController } = {
  controller: new AbortController(),
};
// A backend without the new request fields is learned once per tab, so the console shows one 409 at most.
const asker = createAsker(
  (body) => browserSend(abort.controller.signal)(body),
  {
    get: () =>
      sessionStorage.getItem("agri-contract") === "off" ? "off" : "unknown",
    set: (m) => m === "off" && sessionStorage.setItem("agri-contract", m),
  },
);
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

export type Chat = ReturnType<typeof useChat>;
export function useChat(seed: Msg[] = []) {
  const [messages, setMessages] = useState<Msg[]>(seed),
    [conversation, setConversation] = useState(""),
    [draft, setDraft] = useState(""),
    cancelled = useRef(new Set<string>());
  const busy = messages.some(
    (m) => m.role === "assistant" && m.status === "pending",
  );
  function patch(msgId: string, change: Partial<Msg>) {
    setMessages((all) =>
      all.map((m) => (m.id === msgId ? ({ ...m, ...change } as Msg) : m)),
    );
  }
  async function send(
    question: string,
    ws: Workspace,
    opts: { chart?: Chart; focus?: Focus; page: Page; retry?: string },
  ) {
    question = question.trim();
    if (!question || busy) return;
    const request = id(),
      assistant = id(),
      key = JSON.stringify(ws.scope);
    const users = messages.filter((m) => m.role === "user");
    const previous = opts.retry ? users.at(-2) : users.at(-1);
    setMessages((all) => [
      ...all.filter((m) => m.id !== opts.retry),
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
        role: "assistant",
        status: "pending",
        question,
        request,
        key,
      },
    ]);
    setDraft("");
    abort.controller = new AbortController();
    const timer = setTimeout(() => abort.controller.abort(), 100000);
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
          conversation,
          page: opts.page,
          focus: opts.focus?.id,
        },
      )) as unknown as Answer;
      if (cancelled.current.has(request)) return;
      if (typeof result.conversation === "string")
        setConversation(result.conversation);
      patch(assistant, { status: "done", result });
    } catch (e) {
      if (cancelled.current.has(request)) return;
      patch(assistant, {
        status: "error",
        error:
          abort.controller.signal.aborted && !(e instanceof AskError)
            ? "The answer took too long. Try again."
            : e instanceof AskError
              ? e.message
              : "The question could not be sent. Check the connection and retry.",
      });
    } finally {
      clearTimeout(timer);
    }
  }
  function cancel(msg: Extract<Msg, { role: "assistant" }>, build: string) {
    cancelled.current.add(msg.request);
    abort.controller.abort();
    api("cancel", { build, request: msg.request }).catch(() => {});
    patch(msg.id, { status: "cancelled" });
  }
  return {
    messages,
    conversation,
    draft,
    setDraft,
    busy,
    send,
    cancel,
    reset() {
      setMessages([]);
      setConversation("");
      setDraft("");
    },
    scopeChanged(text: string) {
      setMessages((all) =>
        !all.length
          ? all
          : [
              ...(all.at(-1)?.role === "notice" ? all.slice(0, -1) : all),
              { id: id(), role: "notice", text },
            ],
      );
    },
  };
}

function provenance(r: Answer, sample: boolean) {
  if (r.route === "abstain") return "No answer available from the data";
  if (sample) return "Fixed test answer";
  if (r.mode === "llm")
    return r.validation?.passed === false
      ? "AI-assisted answer"
      : "AI-assisted answer · checked against dashboard data";
  return "Rule-based answer from dashboard data";
}

function Details({ r, build }: { r: Answer; build: string }) {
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
              : "Passed"}
          </dd>
        </div>
        <div>
          <dt>Method</dt>
          <dd>
            {r.route} · {r.mode === "llm" ? "language model" : "deterministic"}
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
  review: (ticket: string) => void;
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
      {r.recommendation && (
        <>
          <Recommendation
            rec={r.recommendation}
            names={ws.d.actions}
            hideEvidence
          />
          <Button
            size="sm"
            disabled={
              chat.busy ||
              !r.ticket ||
              !last ||
              m.key !== JSON.stringify(ws.scope)
            }
            onClick={() => r.ticket && toReview(r.ticket)}
          >
            Send for decision review
          </Button>
        </>
      )}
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
      <small className="caption">{provenance(r, ws.d.sample)}</small>
      <Details r={r} build={ws.d.build} />
      {last && !!r.suggestions?.length && (
        <div className="chips">
          {r.suggestions.slice(0, 3).map((q) => (
            <Button
              key={q}
              size="sm"
              variant="outline"
              disabled={chat.busy}
              onClick={() => ask(q)}
            >
              {q}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

// At most three suggestions, chosen for the chart being discussed or else for the page.
const explain = "Explain this chart";
const chartStarters: Record<string, string[]> = {
  Retail: [
    explain,
    "How far above or below target are we?",
    "Which dealers are behind target?",
  ],
  Wholesale: [explain, "How do wholesale shipments compare with retail sales?"],
  regions: [
    explain,
    "Which territory is furthest behind target?",
    "Which dealers drive that gap?",
  ],
  gaps: [
    explain,
    "Why are these dealers behind target?",
    "Which dealer needs attention first?",
  ],
  outlook: [
    explain,
    "Is the forecast below recent sales?",
    "How many dealers does the forecast cover?",
  ],
  aging: [
    explain,
    "Which product family has the most aged stock?",
    "Where is aged inventory concentrated?",
  ],
  risk: [explain, "Which dealers are most likely to miss target?"],
  probability: [explain, "Which dealers are most likely to miss target?"],
  forecast: [explain, "Is this dealer forecast below target?"],
  shap: [explain, "What pushes this dealer's risk up?"],
};
const pageStarters: Partial<Record<Page, string[]>> = {
  Overview: [
    "Which dealers are furthest behind target?",
    "How are sales against target?",
    "Where is ageing inventory concentrated?",
  ],
  Dealers: [
    "Which dealers are furthest behind target?",
    "Which territory is weakest?",
    "How is this dealer doing against target?",
  ],
  Forecasts: [
    "Which dealers are most likely to miss target?",
    "What is driving the projected shortfall?",
    "How reliable are these forecasts?",
  ],
  Inventory: [
    "Where is ageing inventory concentrated?",
    "Which product family has the most aged stock?",
  ],
};
// A starter the current filters cannot answer is left out: no territory ranking inside one territory or dealer, no
// "this dealer" without one, and no dealer forecast or risk with a product filter.
export function fits(q: string, scope?: Scope) {
  if (!scope) return true;
  if ((scope.territory || scope.dealer) && /\b(territor|region)/i.test(q))
    return false;
  if (!scope.dealer && /\bthis dealer\b/i.test(q)) return false;
  return !(
    scope.family &&
    /\b(forecast|likely|shortfall|risk|attention first)\b/i.test(q)
  );
}
export function startersFor(page: Page, chart?: Chart, scope?: Scope) {
  const listed = (
    (chart?.key && chartStarters[chart.key]) ||
    pageStarters[page] || [
      "Which dealers are furthest behind target?",
      "What is driving the projected shortfall?",
      "Where is ageing inventory concentrated?",
    ]
  ).filter((q) => fits(q, scope));
  const spare = [
    "How are sales against target?",
    "Which dealers are furthest behind target?",
  ];
  return [...listed, ...spare.filter((q) => !listed.includes(q))].slice(
    0,
    Math.max(2, Math.min(3, listed.length)),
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
    input = useRef<HTMLInputElement>(null),
    [problem, fail] = useState("");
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
  async function toReview(ticket: string) {
    fail("");
    try {
      await api("submit", { build: d.build, scope, ticket });
      ws.go("Decisions");
      ws.refresh();
    } catch (e) {
      fail(e instanceof Error ? e.message : String(e));
    }
  }
  return (
    <section className={"chat" + (embedded ? " embedded" : " page")}>
      <div className="chat-head">
        <p className="scope-line" title={scopeLine(scope, d.period)}>
          {scopeLine(scope, d.period)}
        </p>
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
            <p>
              Ask about sales, dealers, forecasts or inventory in the current
              view.
            </p>
            {unavailable ? (
              <p>
                Chat is unavailable for this snapshot. Dashboard figures remain
                available.
              </p>
            ) : (
              startersFor(page, selected, ws.scope).map((q) => (
                <Button
                  key={q}
                  variant="outline"
                  className="question"
                  disabled={!!review}
                  onClick={() => {
                    chat.setDraft(q);
                    input.current?.focus();
                  }}
                >
                  {q}
                </Button>
              ))
            )}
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
                <small>{[m.about, m.focus].filter(Boolean).join(" · ")}</small>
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
      {problem && <p role="alert">{problem}</p>}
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
        <Button
          size="xs"
          variant="ghost"
          disabled={!chat.messages.length || chat.busy}
          onClick={() => chat.reset()}
        >
          <Plus /> New conversation
        </Button>
        {embedded && (
          <Button size="xs" variant="ghost" onClick={() => ws.go("Copilot")}>
            Open full Copilot
          </Button>
        )}
      </div>
    </section>
  );
}
