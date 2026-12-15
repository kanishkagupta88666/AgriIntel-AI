"""AgriIntel AI: three workspaces over one published snapshot. Empty states until real data exists."""
import streamlit as st

from services.ops_store import OpsStore, default_path
from ui import data, health, pages
from ui.components import as_of_banner, copilot_panel, disclosure, empty_state, scope_filters
from ui.snapshot import load_active

st.set_page_config(page_title="AgriIntel AI", layout="wide")
st.title("AgriIntel AI")
disclosure()

active = load_active()
as_of_banner(active.data_build_id if active else None, active.as_of_date if active else None)
WORKSPACES = ["Command Center", "AI Copilot", "Decision & Impact"]
workspace = st.radio("Workspace", WORKSPACES, horizontal=True, key="workspace", label_visibility="collapsed")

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
except Exception as e:  # noqa: BLE001
    st.error(f"The published snapshot could not be opened: {e}")
    st.stop()
scope = scope_filters(active.as_of_date, opts["territory"], opts["dealer"], opts["family"])
store = OpsStore(default_path())
if workspace == WORKSPACES[0]:
    pages.command_center(active, scope)
elif workspace == WORKSPACES[1]:
    pages.copilot_workspace(active, scope, store)
else:
    pages.decision_center(store)
