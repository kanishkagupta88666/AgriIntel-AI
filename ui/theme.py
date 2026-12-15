"""Shared visual identity. Only local, explicitly supplied logo files may be shown."""
import os
from pathlib import Path

from ui.tokens import COLORS, styles

RED, CHARCOAL, GREY, LIGHT = (COLORS[k] for k in ("red", "charcoal", "muted", "rail"))
PALETTE = [CHARCOAL, RED, COLORS["blue"], COLORS["good"], COLORS["warning"], GREY]
DISCLOSURE = ("Independent prototype. Not affiliated with or endorsed by AGCO. All enterprise data is synthetic; "
              "public context is labelled separately.")


def apply_theme():
    import streamlit as st

    st.html("<style>" + styles() + Path(__file__).with_name("product.css").read_text() + "</style>")


def navigation(items):
    import streamlit as st

    logo = os.getenv("AGRIINTEL_AUTHORIZED_LOGO")
    placement = os.getenv("AGRIINTEL_LOGO_PLACEMENT", "header")
    with st.container(horizontal=True, vertical_alignment="center", key="mast"):
        if logo and placement in ("header", "sidebar"):
            path = Path(logo)
            if path.is_file() and path.suffix.lower() in (".png", ".jpg", ".jpeg"):
                (st.sidebar if placement == "sidebar" else st).image(path.read_bytes(), width=80)
            else:
                st.sidebar.warning("Authorized logo unavailable")
        st.html('<h1>AgriIntel <strong>AI</strong></h1>')
        return st.radio("Workspace", items, horizontal=True, key="workspace", label_visibility="collapsed")
