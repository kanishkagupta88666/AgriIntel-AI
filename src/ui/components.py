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
    if name == "wholesale_revenue_usd":
        return "Manufacturer wholesale"
    return name.removesuffix("_usd").replace("_", " ").capitalize()


def disclosure() -> None:
    st.caption(DISCLOSURE)


def empty_state(message: str) -> None:
    st.info(message)


def as_of_banner(build_id: str | None, as_of: date | None) -> None:
    if build_id is None:
        st.caption("Independent prototype · As of: no snapshot published")
    else:
        st.caption(f"As of {as_of} · data build `{build_id}` · synthetic enterprise data · independent prototype")


def scope_filters(as_of: date, territories: list[str], dealers: list[str], families: list[str]) -> Scope:
    """Shared filters. Options come from the snapshot; 'All' means unfiltered."""
    def pick(title, opts, key):
        value = st.selectbox(title, ["All", *opts], key=key)
        return None if value == "All" else value

    with st.container(key="filters", horizontal=True, vertical_alignment="bottom"):
        territory = pick("Territory", territories, "f_territory")
        dealer = pick("Dealer", dealers, "f_dealer")
        family = pick("Product family", families, "f_family")
        st.button("Reset filters", icon=":material/restart_alt:",
                  on_click=lambda: st.session_state.update(f_dealer="All", f_territory="All", f_family="All"))
    return Scope(as_of_date=as_of, territory_id=territory, dealer_id=dealer, product_family=family)


def kpi_row(result: ToolResult) -> None:
    if result.error:
        st.error(f"Metrics unavailable: {result.error}")
        return
    if not result.rows:
        empty_state("No data for this scope.")
        return
    row, cols = result.rows[0], result.columns
    with st.container(key="kpis"):
        for st_col, col in zip(st.columns(len(cols)), cols):
            st_col.metric(label(col.name), fmt_value(row[col.name], col.unit))
    if result.warnings:
        with st.expander(f"Coverage notes ({len(result.warnings)})"):
            for w in result.warnings:
                st.caption(w)


def trend_panel(spec: ChartSpec, result: ToolResult, expected_build_id: str | None = None, *, key=None, date_range=None) -> None:
    try:
        fig = render(spec, result, expected_build_id)
    except ChartError as e:
        st.error(f"Chart not drawn: {e}")
        st.dataframe(table_fallback(result))
        return
    if date_range:
        fig.update_xaxes(type="date", range=date_range)
    st.plotly_chart(fig, width="stretch", key=key, theme=None, config={"displaylogo": False})
    if result.rows:
        with st.expander("Data table"):
            export_buttons(key or "chart_" + spec.result_ref, result, fig)
            st.json(spec.model_dump(), expanded=False)
            st.dataframe(table_fallback(result))


def unavailable_tile(label_: str, reason: str) -> None:
    st.metric(label_, "Unavailable", help=reason)
    st.caption(f"{label_}: {reason}")


def select_dealer(dealer_id: str) -> None:
    """Callback: carry a dealer into the shared filters and open the Copilot with a question about it."""
    st.session_state["selected_subject"] = dealer_id
    st.session_state["f_dealer"] = dealer_id
    st.session_state["workspace"] = "AI Copilot"
    st.session_state["question"] = f"Why is dealer {dealer_id} below its sales target and what should we do?"


def dealer_cards(result: ToolResult, limit: int = 3) -> None:
    """The dealers furthest behind target in the window: observations, not recommendations."""
    ranked = [r for r in result.rows if r.get("retail_attainment") is not None and r["retail_attainment"] < 1][:limit]
    if not ranked:
        empty_state("No dealer with a usable target is below plan in this window.")
        return
    for r in ranked:
        left, right = st.columns([2, 1], vertical_alignment="center")
        dealer = r["dealer_id"]
        left.button(f"{dealer}  ·  {r['territory_id']}", key=f"detail_{dealer}", type="tertiary",
                    on_click=lambda d=dealer, t=r["territory_id"]: st.session_state.update(
                        workspace="Dealer Performance", f_dealer=d, f_territory=t))
        attainment = r["retail_attainment"]
        left.caption(f"{fmt_value(r['realized_gap_usd'], 'USD')} gap · {fmt_value(attainment, 'ratio')} of plan")
        filled = max(0, min(10, int(attainment * 10)))
        left.html(f'<div class="plan" role="img" aria-label="{attainment:.1%} of target">'
                  + '<i></i>' * filled + '<b></b>' * (10 - filled) + '</div>')
        right.button("Investigate", key=f"inv_{r['dealer_id']}", on_click=select_dealer, args=(r["dealer_id"],))


def export_buttons(key: str, result: ToolResult, fig=None) -> None:
    """CSV of the table and HTML of the figure, both stamped with the build ID."""
    sources = ", ".join(sorted({e.source_kind for e in result.evidence})) or "unspecified"
    cols = st.columns(2)
    cols[0].download_button("Download data (CSV)", table_fallback(result).assign(data_build_id=result.data_build_id, source_kind=sources).to_csv(index=False),
                            file_name=f"{key}_{result.data_build_id}.csv", mime="text/csv", key=f"csv_{key}")
    if fig is not None:
        cols[1].download_button("Download chart (HTML)", fig.to_html(include_plotlyjs="cdn"),
                                file_name=f"{key}_{result.data_build_id}.html", mime="text/html", key=f"html_{key}")


def health_panel(h) -> None:
    if h is None:
        empty_state("No snapshot published, so there is no data health to report.")
        return
    st.markdown("**Active snapshot**")
    st.code(h.build_id, language=None)
    a, b, c = st.columns(3)
    a.metric("Dataset version", h.generator_version or "Unknown")
    b.metric("As of", str(h.as_of_date), help=f"{h.history_start} to {h.history_end}")
    b.caption(f"{h.freshness_days} days old" + (" · STALE" if h.stale else ""))
    c.metric("Independent validation", h.validation_status, help=h.validated_by or "")
    st.caption(f"Coverage · {h.history_start or 'unknown'} to {h.history_end or 'unknown'} · "
               f"published {h.published_at or 'unknown'} · checks {h.validation_checks or 'unknown'}")
    if h.stale:
        st.warning("Stale snapshot · review the reporting cutoff before using these observations.")
    st.markdown(f"**Source:** {h.source_kind or 'unknown'} commercial records ({h.profile or 'unknown'} profile), "
                f"{h.total_rows if h.total_rows is not None else 'unknown'} rows; generated {h.generated_at or 'unknown'}.")
    st.markdown("**Models and index:** " + "; ".join(f"{k}: {v or 'not available'}" for k, v in h.models.items()))
    st.markdown("**Model approval and statistical realism**")
    st.info("Structural validation covers data integrity. It does not establish forecasting accuracy. "
            "Synthetic CRM generation can encode later sales in earlier pipeline records. "
            "Risk estimates are provisional. No commercial approval is established by the publication pointer.")
    if h.public_documents is None:
        st.caption("Public document manifest unavailable. Public coverage is unknown.")
    if h.row_counts:
        st.dataframe([{"Table": name, "Rows": count} for name, count in h.row_counts.items()], hide_index=True)
    if h.public_documents is not None:
        st.markdown(f"**Genuine public sources:** {h.public_documents} documents"
                    + (f" ({h.public_documents_undated} undated)" if h.public_documents_undated else "")
                    + (f", {h.public_series} market series" if h.public_series is not None else "")
                    + ". Kept separate from the synthetic records above.")
    for lim in h.limitations:
        st.caption(f"Limitation: {lim}")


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


def copilot_panel(res: InvestigationResult | None, stale: str | None = None) -> None:
    if res is None:
        empty_state("Copilot not available: no investigation has run (it needs a published snapshot and the agent workflow).")
        return
    if res.mode == "deterministic_fallback":
        st.warning("Mode: deterministic_fallback. No live model answered this; it is not an AI result.")
    else:
        st.caption("Mode: llm")
    if stale:
        st.warning(stale)
    if res.route == "abstain":
        st.info("This build could not answer the question, and says why:")
    st.subheader("Executive summary")
    st.text(res.answer)
    if not res.validation.passed:
        st.error("Evidence validation failed: " + "; ".join(res.validation.failures) + " The recommendation is withheld.")
    for i, spec in enumerate(res.chart_specs):
        source = res.results.get(spec.result_ref)
        if source is None:
            st.error(f"Chart '{spec.title}' needs result '{spec.result_ref}', which the answer does not include.")
            continue
        if spec.chart_type == "waterfall":
            pred = res.results.get("predict_dealer_risk")
            if pred and pred.rows and pred.data_build_id == source.data_build_id:
                try:
                    st.plotly_chart(render(spec, source, total=pred.rows[0]["projected_shortfall_usd"]),
                                    key=f"copilot_chart_{i}")
                    continue
                except (ChartError, KeyError):
                    pass
        trend_panel(spec, source, key=f"copilot_chart_{i}")
    if res.passages:
        st.subheader("Citations")
        for p in res.passages:
            when = p.published_on.isoformat() if p.published_on else "date not stated"
            st.markdown(f"- [{p.title}]({p.url}), {p.publisher}, {when} (public source)")
    if res.evidence:
        st.subheader("Supporting evidence")
        for card, record in zip(st.columns(min(3, len(res.evidence))), res.evidence):
            with card.container(border=True):
                st.caption(f"{record.evidence_class} · {record.source_kind}")
                st.write((record.metric or record.doc_id or "Source").replace("_", " "))
                if record.value is not None:
                    st.write(fmt_value(record.value, record.unit) if isinstance(record.value, (int, float)) else str(record.value))
                st.caption(f"{record.scope.as_of_date} · {record.model_id or record.data_build_id}")
        with st.expander(f"Evidence ({len(res.evidence)})"):
            st.code("\n".join(f"{e.evidence_id}  {e.evidence_class}  {e.metric}  {e.source_kind}" for e in res.evidence))
    if res.recommendation and res.validation.passed and not stale:
        r = res.recommendation
        st.subheader("Recommendation")
        st.caption("Human review required · no action has been executed")
        st.markdown(f"**{r.action_id}** for {', '.join(r.subject_ids)}: {r.rationale}  \nFeasibility: **{r.feasibility}** · "
                    f"owner role: {r.owner_role}" + (f" · unresolved approvals: {', '.join(r.unresolved_approvals)}"
                                                      if r.unresolved_approvals else ""))
    with st.expander(f"Execution trace ({len(res.trace)} calls)", expanded=False):
        st.caption(f"Route: {res.route}")
        st.code(json.dumps([t.model_dump() for t in res.trace], indent=2, default=str), language="json")


def review_panel(rec: Recommendation | None, store: OpsStore | None, actor_role: str, *, refresh=False) -> None:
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
    pending = bool(store and state and store.history(pid)[-1].needs_revalidation)
    if pending:
        st.warning("Approval locked until the modified proposal passes a fresh feasibility check.")
    open_ = store is not None and state in (None, "Proposed")
    reason = st.text_input("Reason", key=f"reason_{pid}")
    review = st.date_input("Next review (for Defer)", value=date.today() + timedelta(days=14), key=f"review_{pid}")
    nonce = st.session_state.setdefault(f"nonce_{pid}", uuid.uuid4().hex[:8])
    for col, (name, event) in zip(st.columns(4), (("Approve", "approve"), ("Reject", "reject"), ("Defer", "defer"), ("Modify", "modify"))):
        blocked = not open_ or (event == "approve" and (pending or rec.feasibility == "infeasible"))
        if col.button(name, type="primary" if event == "approve" else "secondary", width="stretch", key=f"{event}_{pid}", disabled=blocked):
            try:
                d = store.record_decision(f"ui-{pid}-{event}-{nonce}", rec, event, actor_role, reason,
                                          next_review_date=review if event == "defer" else None)
                st.session_state[f"nonce_{pid}"] = uuid.uuid4().hex[:8]
                message = f"Saved: {d.from_state} → {d.to_state}" + (" · revalidate before approval" if d.needs_revalidation else "")
                if refresh:
                    st.session_state["decision_saved"] = message
                    st.rerun()
                st.success(message)
            except (ValueError, IllegalTransition, RequestConflict) as e:
                st.error(str(e))
