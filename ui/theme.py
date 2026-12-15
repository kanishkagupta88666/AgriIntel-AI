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


# Stable route names are also used by investigation callbacks.
ROUTES = {
    "Command Center": ("home", "Commercial Command Center"),
    "Dealer Performance": ("storefront", "Dealer Performance"),
    "Sales Intelligence": ("monitoring", "Sales Intelligence"),
    "Inventory Intelligence": ("inventory_2", "Inventory Intelligence"),
    "Growth Opportunities": ("trending_up", "Growth Opportunities"),
    "Market Intelligence": ("public", "Market and Competitive Intelligence"),
    "AI Copilot": ("forum", "AI Copilot"),
    "Decision & Impact": ("fact_check", "Decision and Impact Center"),
    "Data Health": ("database", "Data Health"),
    "Alerts and Monitoring": ("notifications", "Alerts and Monitoring"),
}


def navigate(route):
    import streamlit as st

    st.session_state.workspace = route


def authorized_logo():
    import streamlit as st

    logo = os.getenv("AGRIINTEL_AUTHORIZED_LOGO")
    if logo:
        path = Path(logo)
        if path.is_file() and path.suffix.lower() in (".png", ".jpg", ".jpeg"):
            st.image(path.read_bytes(), width=80)
        else:
            st.caption("Logo unavailable")


def navigation():
    import streamlit as st

    route = st.session_state.setdefault("workspace", "Command Center")
    compact = st.session_state.get("compact", False)
    placement = os.getenv("AGRIINTEL_LOGO_PLACEMENT", "header")
    with st.container(horizontal=True, vertical_alignment="center", key="mast"):
        if st.button("Toggle navigation", icon=":material/menu:", key="toggle", help="Toggle navigation"):
            st.session_state.compact = not compact
            st.rerun()
        if placement == "header":
            authorized_logo()
        st.html('<h1>AgriIntel <strong>AI</strong></h1>')
        st.button("Alerts", key="alerts", icon=":material/notifications:", on_click=navigate,
                  args=("Alerts and Monitoring",))
        st.button("Data health", key="status", icon=":material/database:", on_click=navigate,
                  args=("Data Health",))
    with st.container(key="compact" if compact else "navigation"):
        if placement == "sidebar":
            authorized_logo()
        for name, (icon, title) in ROUTES.items():
            st.button(title, key="nav_" + name, icon=f":material/{icon}:", help=title, width="stretch",
                      type="primary" if name == route else "secondary",
                      on_click=navigate, args=(name,))
    with st.container(key="crumb", horizontal=True, vertical_alignment="center"):
        st.button("Overview", type="tertiary", on_click=navigate, args=("Command Center",))
        st.subheader("›  " + ROUTES[route][1])
    return route


def chart_theme(fig):
    """Use the same layout for browser and exported Plotly figures."""
    fig.update_layout(
        template="plotly_white", colorway=PALETTE, height=360,
        title=dict(font=dict(size=15, color=CHARCOAL), x=.035, xanchor="left", y=.96),
        font=dict(family="Roboto, Arial, sans-serif", size=12, color=COLORS["text"]),
        hoverlabel=dict(bgcolor=CHARCOAL, font=dict(color="white", size=13), bordercolor=CHARCOAL),
        margin=dict(t=80, b=92, l=56, r=24),
        legend=dict(orientation="h", y=1.03, yanchor="bottom", font_size=11))
    fig.update_xaxes(automargin=True, showgrid=False, linecolor=LIGHT)
    fig.update_yaxes(automargin=True, gridcolor=LIGHT, zerolinecolor=GREY)
    return fig
