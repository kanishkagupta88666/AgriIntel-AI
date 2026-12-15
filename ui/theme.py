"""Visual identity and mandatory labels. AGCO-inspired colours; no logos, nothing implies endorsement."""
RED = "#C8102E"
CHARCOAL = "#2B2B2B"
GREY = "#52616B"
LIGHT = "#E6E7E8"
PALETTE = [CHARCOAL, RED, GREY, "#5B7C99", "#B08D57", "#6B8E6B"]
DISCLOSURE = ("Independent prototype. Not affiliated with or endorsed by AGCO. All enterprise data is synthetic; "
              "public context is labelled separately.")


def apply_theme():
    import streamlit as st

    st.html("""<style>
    :root {--ink:#202d31; --muted:#4b6068; --line:#dbe2e5}
    .stMainBlockContainer {max-width:1440px;padding:4rem 3vw 5rem}
    .stMain h1 {letter-spacing:-.05em;font-size:2.1rem;color:var(--ink);padding:0}
    .stMain h3 {font-size:1.22rem;letter-spacing:-.025em;color:var(--ink);padding:.6rem 0 .2rem}
    [data-testid=stCaptionContainer] p {color:var(--muted);line-height:1.45}
    [data-testid=stSidebar] {background:#f3f6f6;border-right:1px solid var(--line)}
    [data-testid=stMetric] {border:1px solid var(--line);background:white;border-radius:12px;
      padding:14px;box-shadow:0 3px 8px #1f384409;font-variant-numeric:tabular-nums}
    [data-testid=stMetricValue] {font-weight:650;font-size:clamp(1.25rem,2vw,2rem);letter-spacing:-.04em}
    [data-testid=stMetricLabel] p {color:var(--muted);font-weight:550}
    .st-key-workspace [role=radiogroup] {gap:.4rem;border-bottom:1px solid var(--line);padding-bottom:.6rem}
    .st-key-workspace label {padding:.5rem .85rem;border-radius:8px;margin:0;background:#f3f6f6}
    .st-key-workspace label:has(input:checked) {background:#fff0f1;box-shadow:inset 0 -2px #bd1030}
    .st-key-workspace label:has(input:focus-visible), button:focus-visible {outline:3px solid #175d8b}
    .st-key-workspace label p {font-weight:600}
    [data-testid=stPlotlyChart] {border:1px solid var(--line);border-radius:14px;overflow:hidden}
    @media(max-width:760px){
      .stMainBlockContainer {padding:4rem 1rem 2rem}
      .st-key-workspace label {padding:.4rem}
      .st-key-kpis [data-testid=stColumn] {min-width:45%;flex:1 1 45%}
      [data-testid=stMetric] {padding:10px}
    }
    </style>""")
