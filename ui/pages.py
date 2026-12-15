"""The three workspaces. Each function renders one page from shared services; none computes a business number."""
import uuid
from datetime import date, datetime, timezone

import streamlit as st

from contracts.models import ChartSpec, Column, Scope, ToolResult
from services.metrics import ScopeError, SnapshotUnavailable
from services.ops_store import IllegalTransition, OpsStore, RequestConflict, proposal_id_for
from ui.outlook import outlook
from ui import copilot, data, health
from ui.charts import ChartError
from ui.charts_extra import render_before_after, render_heatmap
from ui.components import (copilot_panel, dealer_cards, empty_state, export_buttons, fmt_value, health_panel, kpi_row,
                           review_panel, trend_panel)

TOP_N = 20
SUGGESTED = ["Which dealers are furthest behind plan?", "What is the outlook for the tractor market?",
             "What could explain a dealer’s shortfall?"]


@st.cache_data(show_spinner=False, max_entries=64)
def _cached(fn_name: str, scope_json: str, build_id: str):
    result = getattr(data, fn_name)(Scope.model_validate_json(scope_json))
    if result.data_build_id != build_id:
        raise ValueError("Published snapshot changed. Refresh to continue.")
    return result


def _get(fn_name: str, scope: Scope, build_id: str) -> ToolResult | None:
    try:
        return _cached(fn_name, scope.model_dump_json(), build_id)
    except (ScopeError, SnapshotUnavailable, ValueError) as e:
        st.error(f"{fn_name} unavailable for this scope: {e}")
        return None


def _scope_line(scope: Scope) -> str:
    parts = [f"{k.replace('_id', '')}={v}" for k, v in scope.model_dump(exclude={"as_of_date"}).items() if v]
    return f"Scope: US · as of {scope.as_of_date} · " + (", ".join(parts) or "all dealers and products")


# ------------------------------------------------------------------------------------------------ Command Center
def territory_comparison(dealers):
    """Keep one row per returned dealer. Do not average ratios or infer geography."""
    if not dealers.rows:
        empty_state("No territories in this scope.")
        return
    territories = sorted({r["territory_id"] for r in dealers.rows})
    chosen = st.multiselect("Compare territories", territories, default=territories[:2])
    rows = [r for r in dealers.rows if r["territory_id"] in chosen]
    if not rows:
        empty_state("Select at least one territory.")
        return
    result = dealers.model_copy(update={"rows": rows})
    st.caption("Dealer attainment by territory · missing targets stay blank. Select a territory in Market filters to drill down.")
    fig = render_heatmap(result, "territory_id", "dealer_id", "retail_attainment", "Territory attainment")
    fig.update_traces(hovertemplate="%{y} · %{x}<br>Attainment %{z:.1%}<extra></extra>",
                      colorbar=dict(tickformat=".0%", title="Plan"), reversescale=True)
    st.plotly_chart(fig, theme=None, width="stretch")
    export_buttons("territory", result, fig)


def drill_down(rows):
    selection = st.session_state.dealer_grid.selection.rows
    if selection:
        row = rows[selection[0]]
        st.session_state.update(f_dealer=row["dealer_id"], f_territory=row["territory_id"],
                                workspace="Dealer Performance")


def command_center(active, scope: Scope, workspace: str) -> None:
    build = active.data_build_id
    try:
        h = health.load()
        if h and h.build_id != build:
            st.warning("Publication changed. Refresh to load the new snapshot.")
            return
    except (OSError, ValueError, AttributeError):
        h = None
        st.warning("Provenance is unreadable. Validation status is unknown.")
    freshness = f" · Stale · {h.freshness_days} days since cutoff" if h and h.stale else ""
    st.caption(_scope_line(scope) + freshness)
    if workspace == "Data Health":
        health_panel(h)
        return
    if workspace == "Market Intelligence":
        st.caption("Investigate dated public evidence separately from synthetic sales records.")
        st.button("Ask about competitive signals", on_click=lambda: st.session_state.update(
            workspace="AI Copilot", question="What market and competitive signals have dated public evidence?"))
        return
    start, end = data.window(scope.as_of_date)
    st.caption(f"Headline: {start:%b %Y} to {end:%b %Y} (last 3 complete months)")
    k = _get("kpis", scope, build)
    if k is not None:
        kpi_row(k)
    d = _get("dealers", scope, build)
    defaults = {"Inventory Intelligence": "Inventory", "Dealer Performance": "Dealers",
                "Growth Opportunities": "Growth", "Sales Intelligence": "Sales"}
    summary = st.empty()
    if not (active.risk_model_id and active.forecast_model_id):
        with st.container(key="forecast_status", horizontal=True, vertical_alignment="center"):
            outlook(active, scope, d)
    else:
        summary.caption("Projected shortfall unavailable · check Forecasts for coverage.")
    sales, risks, ranking, stock, growth = st.tabs(
        ["Sales", "Forecasts", "Dealers", "Inventory", "Growth"], default=defaults.get(workspace, "Sales"),
        key="analysis_" + workspace)
    with sales:
        chart, priorities = st.columns([3, 2])
        with chart:
            tr = _get("trend", scope, build)
            if tr is not None:
                with st.container(horizontal=True, vertical_alignment="center", key="range"):
                    st.subheader("Retail revenue: actual vs target")
                    period = st.segmented_control("Completed months or full series including plans",
                                                  ["3m", "6m", "12m", "All"], default="All",
                                                  label_visibility="collapsed", key="sales_period")
                window = None
                if period and period != "All":
                    first = data.add_months(end.replace(day=1), 1 - int(period[:-1]))
                    window = [first, end]
                spec = ChartSpec(chart_type="line", title="Monthly retail · USD", result_ref="trend",
                                 x="period_start", y=["retail_revenue_usd", "target_retail_usd"])
                trend_panel(spec, tr, build, date_range=window)
                st.caption("Future targets are plans. Dealer forecasts cover a rolling three-month window.")
        with priorities:
            if d is not None:
                with st.container(key="priorities"):
                    st.subheader("Top commercial priorities")
                    st.caption("Up to three dealers with the lowest observed attainment. Gaps are historical, not recoverable revenue.")
                    dealer_cards(d)
            st.caption("Growth potential · unavailable until approved customer scores are published.")
    with risks:
        if active.risk_model_id and active.forecast_model_id:
            outlook(active, scope, d, summary=summary)
        else:
            st.info("Rankings, forecast bands and explanations require published risk and revenue models.")
    with ranking:
        if d is not None:
            with st.expander("Territory comparison"):
                territory_comparison(d)
            if scope.dealer_id and len(d.rows) == 1:
                row = d.rows[0]
                with st.container(key="dealer_summary", horizontal=True, vertical_alignment="center"):
                    st.subheader(f"{row['territory_id']}  ›  {row['dealer_id']}")
                    st.caption(f"Observed gap {fmt_value(row['realized_gap_usd'], 'USD')} · "
                               f"{fmt_value(row['retail_attainment'], 'ratio')} of plan")
                    st.button("Review with Copilot", icon=":material/forum:", on_click=st.session_state.update,
                              kwargs=dict(workspace="AI Copilot",
                                          question=f"Explain performance and next steps for dealer {scope.dealer_id}."))
                if tr is not None:
                    trend_panel(spec, tr, build, key="dealer_history")
                st.caption("Review Forecasts for model evidence and Inventory for stock. CRM stage counts are unavailable.")
            else:
                st.subheader("Dealer comparison")
                ranked = ToolResult(data_build_id=d.data_build_id, columns=[c for c in d.columns if c.name in ("dealer_id", "retail_attainment", "realized_gap_usd")],
                                    rows=[], evidence=d.evidence)
                metric = st.radio("Rank dealers by", ["realized_gap_usd", "retail_attainment"], horizontal=True, key="rank_by",
                                  format_func=lambda name: "Revenue gap" if name == "realized_gap_usd" else "Attainment")
                pool = [r for r in d.rows if r[metric] is not None]       # worst first: largest gap, or lowest attainment
                pool.sort(key=lambda r: -r[metric] if metric == "realized_gap_usd" else r[metric])
                ranked = ranked.model_copy(update={"rows": [{k: r[k] for k in ("dealer_id", "retail_attainment", "realized_gap_usd")} for r in pool[:TOP_N]]})
                bar = ChartSpec(chart_type="bar", title=f"{len(ranked.rows)} dealers · {metric.replace('_usd', '').replace('_', ' ')}", result_ref="dealers",
                                x="dealer_id", y=[metric])
                trend_panel(bar, ranked, build)

    with stock:
        inv = _get("inventory", scope, build)
        with st.expander("Inventory health", expanded=True):
            if inv is not None:
                from ui.charts import table_fallback
                st.dataframe(table_fallback(inv))
                for w in inv.warnings:
                    st.caption(f"⚠ {w}")
                if inv.rows:
                    heat = None
                    try:
                        heat = render_heatmap(inv, "product_family", "dealer_id", "aged_units", "Aged units by dealer and family")
                        st.plotly_chart(heat, width="stretch", theme=None)
                    except ChartError as exc:
                        st.warning(f"Heatmap unavailable · {exc}")
                    trend_panel(ChartSpec(chart_type="scatter", title="Inventory age vs demand",
                                          result_ref="inventory", x="avg_days_in_stock", y=["units_sold_trailing_3m"]), inv, build)
                    export_buttons("inventory", inv, heat)
    with growth:
        st.info("Growth potential unavailable. No approved replacement, cross-sell or win-back scores.")
        st.caption("Observed shortfalls identify review candidates only. They do not measure potential growth.")
    if d is not None:
        with st.expander("Dealer detail and export", expanded=workspace == "Dealer Performance"):
            st.caption("Select a dealer to scope the workspace. Review Sales, Inventory and Forecasts for this dealer.")
            st.dataframe(d.rows, hide_index=True, row_height=32, key="dealer_grid", selection_mode="single-row",
                         on_select=lambda: drill_down(d.rows))
            export_buttons("dealers", d)
    with st.expander("Other analyses and their status"):
        no_model = "not available: no risk model is published" if h is None or not h.models.get("risk model") else "see Forecasts and ranked risks"
        st.caption("Customer growth · replacement, cross-sell and win-back scores await approved customer models.")
        if st.button("Explore market and competitor evidence", key="market_question", on_click=lambda: st.session_state.update(
                workspace="AI Copilot", question="What market and competitive signals have dated public evidence?")):
            return
        st.markdown("- **Regional heatmap, inventory scatter, ranked bars, trend line:** shown above, from the metric service.\n"
                    "- **CRM funnel:** not available: no metric-service function exposes the CRM stage events yet.\n"
                    f"- **SHAP plot:** {no_model}.\n- **Revenue shortfall waterfall:** {no_model}; it is drawn only when the parts add up to the total.\n"
                    "- **Before/after action trend:** shown in Decision & Impact once an outcome is recorded.")
    with st.expander("Data health and provenance"):
        health_panel(h)


# ------------------------------------------------------------------------------------------------ Copilot
def copilot_workspace(active, scope: Scope, store: OpsStore | None) -> None:
    invest = copilot.load_investigate()
    st.caption(_scope_line(scope))
    with st.container(key="questions"):
        st.subheader("Start an investigation")
        for i, (slot, q) in enumerate(zip(st.columns(3), SUGGESTED)):
            slot.button(q, key=f"sugg_{i}", width="stretch", on_click=lambda q=q: st.session_state.update(question=q))
        composer, action = st.columns([6, 1], vertical_alignment="bottom")
        question = composer.text_input("Ask a question", key="question", placeholder="Ask about a dealer, territory or market signal")
        submit = action.button("Ask", width="stretch", key="ask", type="primary", disabled=invest is None)
    if invest is None:
        copilot_panel(None)
        return
    retry = st.session_state.pop("retry", False)
    if submit or retry:
        with st.status("Investigation in progress", expanded=True) as status:
            progress = st.empty()
            outcome = copilot.run(question, scope, investigate=invest, on_progress=progress.text)
            progress.empty()
            status.update(label={"ok": f"Finished in {outcome.elapsed_s:.1f} s", "timeout": "Timed out",
                                 "error": "Failed", "unavailable": "Unavailable"}[outcome.status],
                          state="complete" if outcome.status == "ok" else "error")
        st.session_state["last_outcome"] = (question, scope.model_dump_json(), outcome)
        if outcome.status == "ok":
            st.session_state.setdefault("history", []).append((question, outcome.result, scope.model_dump_json()))
    if st.session_state.get("history"):
        with st.expander("Conversation history · this session"):
            for i, (query, answer, filters) in reversed(list(enumerate(st.session_state["history"]))):
                st.button(query, key=f"recall_{i}", on_click=lambda q=query: st.session_state.update(question=q))
                st.caption(f"{answer.mode} · {answer.route} · {_scope_line(Scope.model_validate_json(filters))}")
                if answer is not st.session_state["last_outcome"][2].result:
                    st.write(answer.answer)
    last = st.session_state.get("last_outcome")
    if last is None:
        empty_state("Ask a question to start an investigation.")
        return
    q, scope_json, out = last
    if out.status in ("timeout", "error", "unavailable"):
        st.error(out.message)
        st.button("Retry", key="retry_btn", on_click=lambda: st.session_state.update(retry=True))
        return
    if scope_json != scope.model_dump_json():
        st.warning("The filters changed after this answer was produced. Ask again to use the new scope.")
    res = out.result
    st.markdown(f"**Question:** {q}")
    stale = copilot.stale_reason(res, active.data_build_id)
    copilot_panel(res, stale)
    if (res.recommendation and res.validation.passed and store is not None and not stale
            and scope_json == scope.model_dump_json() and res.recommendation.data_build_id == active.data_build_id):
        pid = proposal_id_for(res.recommendation)
        nonce = st.session_state.setdefault(f"sub_{pid}", uuid.uuid4().hex[:8])
        if st.button("Send to Decision & Impact", key="send", type="primary"):
            try:
                store.submit(f"ui-submit-{pid}-{nonce}", res.recommendation, "copilot")
                st.success("Added to the approval queue.")
            except (IllegalTransition, ValueError) as e:
                st.info(str(e))


# ------------------------------------------------------------------------------------------------ Decision & Impact
LIFECYCLE = {"Approved": [("assign_owner", "Assign owner and start")], "InProgress": [("complete", "Record simulated completion"), ("cancel", "Cancel")],
             "Completed": [("review_outcome", "Open outcome review")], "OutcomeReview": [("close", "Close")],
             "Rejected": [("close", "Close")], "Cancelled": [("close", "Close")], "Deferred": [("reassess", "Reassess")]}


def decision_center(store: OpsStore | None, build_id=None) -> None:
    if store is None:
        empty_state("Decision store not available: no snapshot is published, so no recommendation can be reviewed.")
        return
    props = store.proposals()
    if not props:
        empty_state("No proposals yet. A validated Copilot recommendation can be sent here.")
        return
    with st.container(key="workflow_counts"):
        for slot, (name, states) in zip(st.columns(4), [
                ("Awaiting review", {"Proposed"}), ("Deferred", {"Deferred"}),
                ("Assigned or approved", {"Approved", "InProgress"}), ("Outcome review", {"Completed", "OutcomeReview"})]):
            slot.metric(name, sum(p.to_state in states for p in props))
    st.subheader("Approval queue and action tracker")
    if message := st.session_state.pop("decision_saved", None):
        st.success(message)
    st.dataframe([{"proposal": p.proposal_id, "action": p.recommendation.action_id, "subjects": ", ".join(p.recommendation.subject_ids),
                   "state": p.to_state, "owner": p.owner or "", "last change": p.decided_at.isoformat(timespec="minutes"),
                   "build": p.data_build_id} for p in props], hide_index=True, row_height=32)
    pick = st.selectbox("Proposal", [p.proposal_id for p in props], key="proposal",
                        format_func=lambda i: next(f"{p.recommendation.action_id} · {', '.join(p.recommendation.subject_ids)} · {p.data_build_id}"
                                                   for p in props if p.proposal_id == i))
    cur = next(p for p in props if p.proposal_id == pick)
    rec, pid, state = cur.recommendation, cur.proposal_id, cur.to_state
    with st.expander("Replay decision history"):
        now = datetime.now(timezone.utc)
        day = st.date_input("Ledger date (UTC)", value=now.date(), max_value=now.date())
        cutoff = min(now, datetime.combine(day, datetime.max.time(), tzinfo=timezone.utc))
        events, measured = store.replay(pid, cutoff)
        st.caption(f"Read-only through {cutoff.isoformat()} · only mature, recorded outcomes")
        if events:
            st.dataframe([{"When": e.decided_at, "Event": e.event, "State": e.to_state,
                           "Build": e.data_build_id} for e in events], hide_index=True)
        else:
            st.info("No events recorded by this cutoff.")
        if measured:
            st.dataframe([m.model_dump(mode="json") for m in measured], hide_index=True)
    if build_id and rec.data_build_id != build_id:
        st.warning("Earlier snapshot · read-only decision history")
        st.dataframe([d.model_dump(mode="json", exclude={"recommendation"}) for d in store.history(pid)])
        return
    if state in ("Proposed",):
        review_panel(rec, store, "regional_manager", refresh=True)
    else:
        st.markdown(f"**{rec.action_id}** for {', '.join(rec.subject_ids)} · state **{state}** · feasibility {rec.feasibility}  \n{rec.rationale}")
    nonce = st.session_state.setdefault(f"nonce_{pid}", uuid.uuid4().hex[:8])
    owner = why = ""
    if LIFECYCLE.get(state):
        if state == "Approved":
            owner = st.text_input("Owner (for assignment)", key=f"owner_{pid}")
        why = st.text_input("Note", key=f"why_{pid}")
    for event, label in LIFECYCLE.get(state, []):
        if st.button(label, key=f"{event}_{pid}"):
            try:
                store.advance(f"ui-{pid}-{event}-{nonce}", pid, event, "regional_manager", why or label, owner=owner or None)
                st.rerun()
            except (IllegalTransition, ValueError, RequestConflict) as e:
                st.error(str(e))
    if state == "OutcomeReview":
        st.markdown("**Record the measured outcome** (simulated before/after observation)")
        c = st.columns(4)
        metric = c[0].text_input("Metric", key=f"om_{pid}", value=rec.outcome_metric or "")
        base = c[1].number_input("Baseline", key=f"ob_{pid}", value=None, format="%.4f")
        follow = c[2].number_input("Follow-up", key=f"of_{pid}", value=None, format="%.4f")
        unit = c[3].text_input("Unit", key=f"ou_{pid}")
        measured = st.date_input("Observed on", max_value=date.today(), key=f"observed_{pid}")
        horizon = st.number_input("Outcome horizon in days", min_value=1, value=rec.outcome_horizon_days or 30)
        if st.button("Save outcome", key=f"osave_{pid}", disabled=base is None or follow is None or not unit.strip()):
            try:
                store.record_outcome(f"ui-out-{pid}-{nonce}", pid, metric, base, follow, unit, measured,
                                     horizon, "analyst", why or "recorded in the UI")
                st.rerun()
            except (IllegalTransition, ValueError, RequestConflict) as e:
                st.error(str(e))
    ledger, impact, feedback, notices_tab = st.tabs(
        ["History", "Impact", "Feedback", "Alerts"], key=f"decision_tabs_{pid}")
    with ledger:
        st.subheader("Decision history")
        for h in store.history(pid):
            st.markdown(f"- {h.decided_at.isoformat(timespec='seconds')} · **{h.event}** {h.from_state} → {h.to_state} · {h.actor_role}"
                        + (f" · {h.reason}" if h.reason else "") + (f" · review at {h.next_review_at.isoformat(timespec='minutes')}" if h.next_review_at else "")
                        + (f" · owner {h.owner}" if h.owner else ""))
    with impact:
        outs = store.outcomes(pid)
        if outs:
            st.subheader("Outcomes (before / after)")
            for o in outs:
                st.markdown(f"{o.metric}: {o.baseline_value:g} → {o.follow_up_value:g} {o.unit} (change {o.change:+g}) · observed "
                            f"{o.observed_on} · horizon {o.horizon_days} days  \n_{o.basis}_")
            chart = ToolResult(data_build_id=rec.data_build_id, columns=[Column(name="phase", type="string"), Column(name="value", type="number", unit=outs[-1].unit or None)],
                               rows=[{"phase": "before", "value": outs[-1].baseline_value}, {"phase": "after", "value": outs[-1].follow_up_value}])
            fig = render_before_after(chart, "phase", "value", "Before and after (simulated observation)")
            st.plotly_chart(fig, width="stretch", theme=None)
            export_buttons("outcome", chart, fig)
        else:
            st.caption("No measured outcome has been recorded for this proposal.")
    with feedback:
        st.subheader("Feedback")
        rating = st.radio("Was this recommendation useful?", ["helpful", "not_helpful"], horizontal=True, key=f"rate_{pid}")
        comment = st.text_input("Why", key=f"fc_{pid}")
        change = st.text_input("Proposed ranking change (optional; reviewed before any use)", key=f"fch_{pid}")
        if st.button("Submit feedback", key=f"fsave_{pid}"):
            try:
                store.record_feedback(f"ui-fb-{pid}-{nonce}", pid, "regional_manager", rating, comment, change or None)
                st.success("Saved for review. It does not change any ranking by itself.")
            except (IllegalTransition, ValueError, RequestConflict) as e:
                st.error(str(e))
        for f in store.feedback(pid):
            st.caption(f"Feedback ({f.status}) {f.rating}: {f.comment}" + (f" · proposed: {f.proposed_change}" if f.proposed_change else ""))
    with notices_tab:
        st.subheader("Related alerts and notifications")
        notices = [n for subject in rec.subject_ids for n in store.notifications(subject)
                   if n["data_build_id"] == rec.data_build_id]
        if notices:
            st.dataframe(notices, hide_index=True)
        else:
            st.caption("No alerts for these subjects on this build.")


def monitoring(active, scope, store, expanded=False):
    from automation.alerts import detect
    from automation.briefing import morning_brief

    with st.expander("Morning briefing and alerts", expanded=expanded):
        if st.button("Prepare scoped briefing"):
            try:
                brief = morning_brief(scope, expected_build=active.data_build_id)
                alerts = detect(scope)
                if any(a.data_build_id != active.data_build_id for a in alerts):
                    raise ValueError("Build changed")
                st.text(brief)
                st.download_button("Download briefing", brief, "briefing.txt")
                st.caption("Assumed thresholds · warning below 80% attainment, critical below 50%.")
                if alerts:
                    st.dataframe([vars(a) for a in alerts], hide_index=True)
                else:
                    st.info("No threshold breaches in this scope.")
            except (ValueError, RuntimeError, OSError):
                st.warning("Briefing unavailable for this scope. Refresh the snapshot and retry.")
        if store:
            st.markdown("**Delivery history · all scopes**")
            history = store.notifications()
            if history:
                st.dataframe(history[::-1], hide_index=True)
            else:
                st.caption("No delivery attempts recorded.")
    with st.expander("Historical replay · observations only"):
        st.caption("Read-only replay. Uses the last three complete months known at the selected cutoff. No notifications.")
        cutoff = st.date_input("Replay cutoff", value=scope.as_of_date, max_value=scope.as_of_date)
        if st.button("Replay period"):
            earlier = scope.model_copy(update={"as_of_date": cutoff})
            result = _get("dealers", earlier, active.data_build_id)
            if result and result.rows:
                st.caption(f"Simulated history through {cutoff} · run at {datetime.now(timezone.utc).isoformat()}")
                st.dataframe(result.rows, hide_index=True)
                export_buttons("replay", result)
            else:
                st.info("No comparable dealer observations for this period.")
