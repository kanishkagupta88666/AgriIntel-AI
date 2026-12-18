"""The execution record of one investigation, read from its trace events. No model reasoning is kept.

`summarize(result)` is what a product API or a store can persist; `result.trace` stays the raw event list.
"""
from pydantic import BaseModel

from contracts.models import InvestigationResult


class InvestigationTrace(BaseModel):
    investigation_id: str = ""
    route: str
    mode: str
    agents_invoked: list[str] = []
    execution_order: list[str] = []            # graph nodes, in the order they finished
    transitions: list[tuple[str, str]] = []
    agent_steps: list[dict] = []               # per agent node: evidence it read and evidence it added
    tool_calls: list[dict] = []
    evidence_ids: list[str] = []
    models: dict[str, str] = {}                # agent -> model that actually answered
    tokens_in: int = 0
    tokens_out: int = 0
    estimated_cost_usd: float | None = 0.0     # 0 when no model was called, None (unknown) otherwise
    latency_ms: float = 0.0                    # sum of node times; side-by-side nodes overlap
    validation_passed: bool = True
    failures: list[str] = []
    retries: dict[str, int] = {}
    abstention_reason: str | None = None


def summarize(result: InvestigationResult) -> InvestigationTrace:
    nodes = [t for t in result.trace if t.tool == "graph.node"]
    layers: list[list[str]] = []
    for i, t in enumerate(nodes):  # two side-by-side nodes form one layer
        if layers and t.arguments.get("parallel") and nodes[i - 1].arguments.get("parallel"):
            layers[-1].append(t.arguments["node"])
        else:
            layers.append([t.arguments["node"]])
    models, tokens_in, tokens_out, calls, asked = {}, 0, 0, [], False
    for t in result.trace:
        a = t.arguments
        asked = asked or bool(a.get("model")) or (t.tool == "gemini.generate" and not (t.error or "").startswith("not started"))
        if a.get("model") and a.get("agent") and not t.error:
            models[a["agent"]] = a["model"]
        tokens_in += a.get("tokens_in") or 0
        tokens_out += a.get("tokens_out") or 0
        if "." not in t.tool:
            calls.append({"tool": t.tool, "agent": a.get("agent"), "ms": t.duration_ms, "error": t.error})
    order = [t.arguments["node"] for t in nodes]
    abstained = result.route == "abstain"
    return InvestigationTrace(
        investigation_id=next((t.arguments["request_id"] for t in result.trace if "request_id" in t.arguments), ""),
        route=result.route, mode=result.mode,
        agents_invoked=list(dict.fromkeys(t.arguments["agent"] for t in nodes if t.arguments.get("agent"))),
        execution_order=order, transitions=[(a, b) for x, y in zip(layers, layers[1:]) for a in x for b in y],
        agent_steps=[{k: v for k, v in t.arguments.items() if k != "parallel"} for t in nodes
                     if t.arguments.get("agent")],
        tool_calls=calls, evidence_ids=[e.evidence_id for e in result.evidence], models=models,
        tokens_in=tokens_in, tokens_out=tokens_out,
        estimated_cost_usd=None if asked else 0.0, latency_ms=round(sum(t.duration_ms for t in nodes), 1),
        validation_passed=result.validation.passed, failures=result.validation.failures,
        retries={"generation": max(0, sum(
            t.tool == "gemini.generate" and bool(t.arguments.get("attempt")) for t in result.trace) - 1),
                 "analytics_requests": max(0, order.count("query") - 1),
                 "context_requests": max(0, order.count("context") - 1)},
        abstention_reason=result.answer.removeprefix("NOT ANSWERED. ").split("\n")[0] if abstained else None)
