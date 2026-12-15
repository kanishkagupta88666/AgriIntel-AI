"""Workspace components. Each takes types from contracts/models.py and never computes a business number.

Empty or failed inputs render an explicit state: no snapshot, no result, no data. Nothing here loads sample values.
"""
import json
import uuid
from datetime import date, timedelta

import streamlit as st

from contracts.models import ChartSpec, InvestigationResult, Recommendation, Scope, ToolResult
from services.ops_store import IllegalTransition, OpsStore, RequestConflict, proposal_id_for
from ui.charts import ChartError, render, table_fallback
from ui.theme import DISCLOSURE


def fmt_value(value, unit: str | None) -> str:
    """Display format. A null stays 'n/a'; it is never shown as zero."""
    if value is None:
        return "n/a"
    if unit in ("ratio", "probability"):
        return f"{value * 100:.1f}%"
    if unit == "USD":
        a = abs(value)
        for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if a >= div:
                return f"${value / div:.1f}{suffix}"
        return f"${value:,.0f}"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.2f}"


def label(name: str) -> str:
    return name.replace("_", " ").capitalize()


def disclosure() -> None:
    st.caption(DISCLOSURE)


def empty_state(message: str) -> None:
    st.info(message)


def as_of_banner(build_id: str | None, as_of: date | None) -> None:
    if build_id is None:
        st.caption("As of: no snapshot published")
    else:
        st.caption(f"As of {as_of} · data build `{build_id}` · synthetic enterprise data")


def scope_filters(as_of: date, territories: list[str], dealers: list[str], families: list[str]) -> Scope:
    """Shared filters. Options come from the snapshot; 'All' means unfiltered."""
    pick = lambda title, opts, key: (None if (v := st.sidebar.selectbox(title, ["All", *opts], key=key)) == "All" else v)
    territory = pick("Territory", territories, "f_territory")
    selected = st.session_state.get("selected_subject")
    dealer_opts = ["All", *dealers]
    dealer = st.sidebar.selectbox("Dealer", dealer_opts, key="f_dealer",
                                  index=dealer_opts.index(selected) if selected in dealer_opts else 0)
    family = pick("Product family", families, "f_family")
    return Scope(as_of_date=as_of, territory_id=territory, dealer_id=None if dealer == "All" else dealer,
                 product_family=family)


def kpi_row(result: ToolResult) -> None:
    if result.error:
        st.error(f"Metrics unavailable: {result.error}")
        return
    if not result.rows:
        empty_state("No data for this scope.")
        return
    row, cols = result.rows[0], result.columns
    for st_col, col in zip(st.columns(len(cols)), cols):
        st_col.metric(label(col.name), fmt_value(row[col.name], col.unit))
    for w in result.warnings:
        st.caption(f"⚠ {w}")


def trend_panel(spec: ChartSpec, result: ToolResult, expected_build_id: str | None = None) -> None:
    try:
        fig = render(spec, result, expected_build_id)
    except ChartError as e:
        st.error(f"Chart not drawn: {e}")
        st.dataframe(table_fallback(result))
        return
    st.plotly_chart(fig, width="stretch")
    if result.rows:
        with st.expander("Data table"):
            st.dataframe(table_fallback(result))


def priorities(recs: list[Recommendation]) -> None:
    """Ranked priority cards. Clicking one stores its subject so the other workspaces inherit the scope."""
    if not recs:
        empty_state("No priorities for this scope.")
        return
    for i, rec in enumerate(recs, 1):
        left, right = st.columns([5, 1])
        left.markdown(f"**{i:02d} · {rec.action_id}** · {', '.join(rec.subject_ids)}  \n{rec.rationale}  \n"
                      f"_Feasibility: {rec.feasibility} · build `{rec.data_build_id}`_")
        if right.button("Investigate", key=f"prio_{i}_{rec.action_id}_{rec.subject_ids[0]}"):
            st.session_state["selected_subject"] = rec.subject_ids[0]
            st.session_state["selected_build"] = rec.data_build_id
    if (s := st.session_state.get("selected_subject")):
        st.caption(f"Selected: {s}. Filters and the Copilot start from this subject.")


def copilot_panel(res: InvestigationResult | None) -> None:
    if res is None:
        empty_state("Copilot not available: no investigation has run (it needs a published snapshot and the agent workflow).")
        return
    if res.mode == "deterministic_fallback":
        st.warning("Mode: deterministic_fallback. No live model answered this; it is not an AI result.")
    else:
        st.caption("Mode: llm")
    st.markdown(res.answer)
    if not res.validation.passed:
        st.error("Validation failed: " + "; ".join(res.validation.failures))
    for spec in res.chart_specs:
        source = res.results.get(spec.result_ref)
        if source is None:
            st.error(f"Chart '{spec.title}' needs result '{spec.result_ref}', which the answer does not include.")
            continue
        trend_panel(spec, source)
    if res.passages:
        st.subheader("Citations")
        for p in res.passages:
            when = p.published_on.isoformat() if p.published_on else "date not stated"
            st.markdown(f"- [{p.title}]({p.url}), {p.publisher}, {when} (public source)")
    if res.evidence:
        with st.expander(f"Evidence ({len(res.evidence)})"):
            st.code("\n".join(f"{e.evidence_id}  {e.evidence_class}  {e.metric}  {e.source_kind}" for e in res.evidence))
    with st.expander(f"Execution trace ({len(res.trace)} calls)", expanded=False):
        st.code(json.dumps([t.model_dump() for t in res.trace], indent=2, default=str), language="json")


def review_panel(rec: Recommendation | None, store: OpsStore | None, actor_role: str) -> None:
    """Approve, reject, modify or defer. Saved through the decision store; a retry is idempotent."""
    if rec is None:
        empty_state("No recommendation to review.")
        return
    pid = proposal_id_for(rec)
    state = store.state_of(pid) if store else None
    st.markdown(f"**{rec.action_id}** for {', '.join(rec.subject_ids)} · feasibility **{rec.feasibility}**  \n{rec.rationale}")
    if rec.unresolved_approvals:
        st.warning("Unresolved approvals: " + ", ".join(rec.unresolved_approvals))
    if store is None:
        st.info("Decision store not available.")
    st.caption(f"State: {state or 'Proposed'}")
    open_ = store is not None and state in (None, "Proposed")
    reason = st.text_input("Reason", key=f"reason_{pid}")
    review = st.date_input("Next review (for Defer)", value=date.today() + timedelta(days=14), key=f"review_{pid}")
    nonce = st.session_state.setdefault(f"nonce_{pid}", uuid.uuid4().hex[:8])
    for col, (name, event) in zip(st.columns(4), (("Approve", "approve"), ("Reject", "reject"), ("Defer", "defer"), ("Modify", "modify"))):
        blocked = not open_ or (event == "approve" and rec.feasibility == "infeasible")
        if col.button(name, key=f"{event}_{pid}", disabled=blocked):
            try:
                d = store.record_decision(f"ui-{pid}-{event}-{nonce}", rec, event, actor_role, reason,
                                          next_review_date=review if event == "defer" else None)
                st.success(f"Saved: {d.from_state} → {d.to_state}" + (" · revalidate before approval" if d.needs_revalidation else ""))
            except (ValueError, IllegalTransition, RequestConflict) as e:
                st.error(str(e))
