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


def chart_theme(fig):
    """Use the same layout for browser and exported Plotly figures."""
    fig.update_layout(
        template="plotly_white", colorway=PALETTE, height=390,
        title=dict(font=dict(size=15, color=CHARCOAL), x=.035, xanchor="left", y=.96),
        font=dict(family="Roboto, Arial, sans-serif", size=12, color=COLORS["text"]),
        hoverlabel=dict(bgcolor=CHARCOAL, font=dict(color="white", size=13), bordercolor=CHARCOAL),
        margin=dict(t=85, b=110, l=56, r=24),
        legend=dict(orientation="h", y=1.03, yanchor="bottom", font_size=11))
    fig.update_xaxes(automargin=True, showgrid=False, linecolor=LIGHT)
    fig.update_yaxes(automargin=True, gridcolor=LIGHT, zerolinecolor=GREY)
    return fig
