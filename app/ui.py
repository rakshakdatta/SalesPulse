"""Small HTML building blocks and the dashboard style sheet."""
from base64 import b64encode
from html import escape

import streamlit as st

CSS = """
<style>
.stApp {background: radial-gradient(1100px 500px at 85% -10%, rgba(79,143,247,.16), transparent 60%),
                    radial-gradient(800px 420px at 10% -5%, rgba(139,92,246,.13), transparent 60%), #0a0f1e;}
header[data-testid="stHeader"] {background: transparent;}
.block-container {padding: 2.4rem 2.2rem 3rem; max-width: 1320px;}
[data-testid="stSidebarNav"] a {border-radius: 10px; padding: .45rem .6rem; margin-bottom: 4px;}
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: linear-gradient(90deg, rgba(79,143,247,.28), rgba(139,92,246,.14));
  box-shadow: inset 3px 0 0 #4f8ff7;}
.hero {display:flex; justify-content:space-between; align-items:flex-end; gap:16px; flex-wrap:wrap; margin-bottom:6px;}
.hero .eyebrow {color:#7ea8ff; font-size:.74rem; font-weight:700; letter-spacing:.16em; text-transform:uppercase;}
.hero .title {font-size:2.35rem; font-weight:800; letter-spacing:-.03em; line-height:1.15;
  background:linear-gradient(92deg,#fff 30%,#9dbdff 75%,#c4a8ff); -webkit-background-clip:text; color:transparent;}
.hero .sub {color:#93a0bd; font-size:.95rem; margin-top:2px;}
.chip {border:1px solid #24304d; background:rgba(18,26,47,.8); border-radius:999px; padding:6px 14px;
  color:#b9c4de; font-size:.8rem; white-space:nowrap;}
.grid {display:grid; grid-template-columns:repeat(auto-fit,minmax(215px,1fr)); gap:14px; margin:8px 0 4px;}
.card {position:relative; overflow:hidden; border:1px solid #24304d; border-radius:16px; padding:16px 18px 14px;
  background:linear-gradient(160deg, rgba(26,37,66,.95), rgba(15,22,41,.95));}
.card::before {content:""; position:absolute; inset:0 0 auto 0; height:3px; background:var(--accent,#4f8ff7);}
.card .label {color:#93a0bd; font-size:.8rem; font-weight:600;}
.card .value {font-size:1.9rem; font-weight:800; letter-spacing:-.02em; margin:2px 0 4px; color:#f4f7ff;}
.card .note {font-size:.8rem; color:#93a0bd;}
.up {color:#3ddc97; font-weight:700;} .down {color:#ff7a7a; font-weight:700;}
.card .spark {display:block; width:100%; height:38px; margin-top:8px;}
[class*="st-key-panel_split"], [class*="st-key-panel_abroad"], [class*="st-key-panel_products"] {min-height:390px;}
.insight {border:1px solid #2b3a66; border-radius:16px; padding:16px 20px; margin:6px 0;
  background:linear-gradient(95deg, rgba(79,143,247,.16), rgba(139,92,246,.10)); color:#dbe5ff;}
.insight b {color:#fff;}
[class*="st-key-panel"] {border:1px solid #24304d; border-radius:16px; padding:16px 18px;
  background:linear-gradient(180deg, rgba(20,29,53,.92), rgba(14,21,39,.92));}
.ptitle {font-weight:700; font-size:1.02rem; color:#f1f5ff;}
.psub {color:#8793b0; font-size:.8rem; margin-bottom:4px;}
.rank {display:grid; grid-template-columns:26px 1fr auto; gap:10px; align-items:center; margin:11px 0;}
.rank .n {width:24px; height:24px; border-radius:7px; background:#1c2746; color:#9db6f5; font-size:.74rem;
  font-weight:700; display:flex; align-items:center; justify-content:center;}
.rank .name {font-size:.84rem; color:#dde5f8; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.rank .bar {height:6px; border-radius:99px; background:#1a2440; margin-top:5px;}
.rank .bar i {display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,#3b76e8,#8b6cf6);}
.rank .v {font-size:.84rem; font-weight:700; color:#f1f5ff; font-variant-numeric:tabular-nums;}
.days {display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:10px;}
.day {border:1px solid #24304d; border-radius:14px; padding:12px 8px; text-align:center; background:#121a2f;}
.day .d {color:#8793b0; font-size:.74rem; font-weight:700; text-transform:uppercase;}
.day .v {font-size:1.12rem; font-weight:800; margin-top:4px; color:#f4f7ff;}
.day.off {opacity:.5;}
.side {border:1px solid #1f2a47; border-radius:14px; padding:12px 14px; background:#0e1528; font-size:.8rem; color:#93a0bd;}
.side b {color:#e8edf7; display:block; margin-bottom:3px;}
.dot {display:inline-block; width:8px; height:8px; border-radius:99px; background:#3ddc97; margin-right:6px;
  box-shadow:0 0 10px #3ddc97;}
[class*="st-key-example"] button {min-height:74px; border-radius:14px; border:1px solid #2a3760;
  background:linear-gradient(160deg,#16213f,#0f172c);}
[class*="st-key-example"] button:hover {border-color:#4f8ff7; transform:translateY(-2px);}
@media (max-width: 900px) {.days {grid-template-columns:repeat(4,minmax(0,1fr));}}
</style>
"""


def style() -> None:
    st.html(CSS)


def hero(eyebrow: str, title: str, subtitle: str, chip: str = "") -> None:
    tag = f'<span class="chip">{escape(chip)}</span>' if chip else ""
    st.html(f'<div class="hero"><div><div class="eyebrow">{escape(eyebrow)}</div><div class="title">{escape(title)}</div>'
            f'<div class="sub">{escape(subtitle)}</div></div>{tag}</div>')


def sparkline(values: list[float], colour: str) -> str:
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1
    points = [(i * 200 / (len(values) - 1), 34 - 30 * (v - low) / span) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 38" preserveAspectRatio="none">'
           f'<polygon points="0,38 {line} 200,38" fill="{colour}" opacity=".14"/><polyline points="{line}" '
           f'fill="none" stroke="{colour}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')
    # An image, because st.html removes inline SVG.
    return f'<img class="spark" alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def card(label: str, value: str, note: str = "", accent: str = "#4f8ff7", spark: list[float] | None = None) -> str:
    """`note` is trusted HTML built by the app; label and value are escaped."""
    chart = sparkline(spark, accent) if spark else ""
    return (f'<div class="card" style="--accent:{accent}"><div class="label">{escape(label)}</div>'
            f'<div class="value">{escape(value)}</div><div class="note">{note}</div>{chart}</div>')


def cards(items: list[str]) -> None:
    st.html(f'<div class="grid">{"".join(items)}</div>')


def change(now: float, before: float | None) -> str:
    if not before:
        return "no earlier period to compare"
    ratio = now / before - 1
    kind, arrow = ("up", "▲") if ratio >= 0 else ("down", "▼")
    return f'<span class="{kind}">{arrow} {abs(ratio):.1%}</span> vs previous period'


def panel(key: str, title: str, subtitle: str = ""):
    box = st.container(key=f"panel_{key}")
    box.html(f'<div class="ptitle">{escape(title)}</div><div class="psub">{escape(subtitle)}</div>')
    return box


def ranking(rows: list[tuple[str, float, str]]) -> None:
    """Rows of (name, value, formatted value), largest first."""
    if not rows:
        st.caption("Nothing to show for this period.")
        return
    top = max(value for _, value, _ in rows) or 1
    st.html("".join(
        f'<div class="rank"><div class="n">{i}</div><div style="min-width:0"><div class="name" title="{escape(name)}">'
        f'{escape(name)}</div><div class="bar"><i style="width:{max(value, 0) / top:.0%}"></i></div></div>'
        f'<div class="v">{escape(text)}</div></div>'
        for i, (name, value, text) in enumerate(rows, 1)))
