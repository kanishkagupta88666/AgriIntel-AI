"""AgriIntel AI: three workspaces over one snapshot. Shows empty states until real data exists."""
from importlib.util import find_spec

import streamlit as st

from services.ops_store import OpsStore, default_path
from ui.components import as_of_banner, copilot_panel, disclosure, empty_state, review_panel
from ui.snapshot import load_active

st.set_page_config(page_title="AgriIntel AI", layout="wide")
st.title("AgriIntel AI")
disclosure()

active = load_active()
as_of_banner(active.data_build_id if active else None, active.as_of_date if active else None)

command, copilot, decisions = st.tabs(["Command Center", "AI Copilot", "Decision & Impact"])
with command:
    if active is None:
        empty_state("No snapshot published. Run the data build to publish one; the dashboard shows only published metrics.")
    elif find_spec("services.metrics") is None:
        empty_state(f"Snapshot {active.data_build_id} is published, but the metric service is not available yet.")
    else:
        empty_state("The metric service is installed but not yet connected to this dashboard.")
with copilot:
    copilot_panel(None)
with decisions:
    review_panel(None, OpsStore(default_path()) if active else None, "regional_manager")
