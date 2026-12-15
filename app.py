"""AgriIntel AI: three workspaces over one published snapshot. Empty states until real data exists."""
import sqlite3

import streamlit as st

from services.ops_store import OpsStore, default_path
from ui import data, pages
from ui.components import as_of_banner, copilot_panel, disclosure, empty_state, scope_filters
from ui.theme import apply_theme, navigation
from ui.snapshot import load_active

st.set_page_config(page_title="AgriIntel AI", layout="wide")
apply_theme()
workspace = navigation()

try:
    active = load_active()
except (OSError, ValueError, AttributeError):
    st.error("The snapshot pointer cannot be read. Restore a verified publication and retry.")
    st.button("Retry publication")
    st.stop()
as_of_banner(active.data_build_id if active else None, active.as_of_date if active else None)

if active is None:
    if workspace not in ("AI Copilot", "Decision & Impact"):
        empty_state("No snapshot published. Run the data build to publish one; the dashboard shows only published metrics.")
    elif workspace == "AI Copilot":
        copilot_panel(None)
    else:
        pages.decision_center(None)
    st.stop()

try:
    opts = data.options()
except Exception:  # noqa: BLE001
    st.error("The published snapshot could not be opened. Verify the warehouse and permissions.")
    st.button("Retry snapshot")
    st.stop()
scope = scope_filters(active.as_of_date, opts["territory"], opts["dealer"], opts["family"])

try:
    store = OpsStore(default_path())
except (OSError, sqlite3.Error):
    store = None
    st.warning("Operational storage offline. Decision writes are disabled.")
    st.button("Retry storage")
if workspace not in ("AI Copilot", "Decision & Impact"):
    if workspace != "Alerts and Monitoring":
        pages.command_center(active, scope, workspace)
    if workspace in ("Command Center", "Alerts and Monitoring"):
        pages.monitoring(active, scope, store, expanded=workspace == "Alerts and Monitoring")
elif workspace == "AI Copilot":
    pages.copilot_workspace(active, scope, store)
else:
    pages.decision_center(store, active.data_build_id)
disclosure()
