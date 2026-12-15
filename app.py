"""AgriIntel AI: three workspaces over one published snapshot. Empty states until real data exists."""
import sqlite3

import streamlit as st

from services.ops_store import OpsStore, default_path
from ui import data, pages
from ui.components import as_of_banner, copilot_panel, disclosure, empty_state, scope_filters
from ui.theme import apply_theme
from ui.snapshot import load_active

st.set_page_config(page_title="AgriIntel AI", layout="wide")
apply_theme()
st.title("AgriIntel AI")
disclosure()

try:
    active = load_active()
except (OSError, ValueError, AttributeError):
    st.error("The snapshot pointer cannot be read. Restore a verified publication and retry.")
    st.button("Retry publication")
    st.stop()
as_of_banner(active.data_build_id if active else None, active.as_of_date if active else None)
WORKSPACES = ["Command Center", "AI Copilot", "Decision & Impact"]
workspace = st.radio("Workspace", WORKSPACES, horizontal=True, key="workspace", label_visibility="collapsed")

st.caption(["Commercial Command Center", "AI Copilot", "Decision and Impact Center"][WORKSPACES.index(workspace)])
if active is None:
    if workspace == WORKSPACES[0]:
        empty_state("No snapshot published. Run the data build to publish one; the dashboard shows only published metrics.")
    elif workspace == WORKSPACES[1]:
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
if workspace == WORKSPACES[0]:
    pages.command_center(active, scope)
    pages.monitoring(active, scope, store)
elif workspace == WORKSPACES[1]:
    pages.copilot_workspace(active, scope, store)
else:
    pages.decision_center(store, active.data_build_id)
