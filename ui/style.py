"""The stylesheet and the static HTML pieces of the Ledger look (design.md).

CSS reaches the screens' widgets through the `st-key-<key>` class a keyed container or widget
gets. HTML here holds fixed words, numbers and times only, and is escaped; stored names are
drawn with `st.text` or a table.
"""

from base64 import b64encode
from html import escape

import streamlit as st


def _icon(paths: str, colour: str, size: int) -> str:
    """A decorative line icon. As an image, because st.html removes inline SVG."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"'
        f' stroke="{colour}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f"{paths}</svg>"
    )
    data = b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="">'


# A bowl with a leaf.
_MARK = _icon(
    '<path d="M3 12h18a9 9 0 0 1-18 0z"/>'
    '<path d="M12 12c0-4.5 2.8-7.5 7.5-7.5C19.5 9 16.8 12 12 12z" fill="#111111"/>',
    "#111111",
    30,
)

BRAND = (
    f'<div class="brand" role="img" aria-label="sur plus">{_MARK}'
    "<span>sur<sup>+</sup></span></div>"
)

_CSS = """
[data-testid="stMainBlockContainer"] { max-width: 1180px; margin: 0 auto; }
[data-testid="stHeaderActionElements"] { display: none; }  /* no copy-link icon on titles */
[data-testid="stText"] {
  font-family: inherit; white-space: pre-wrap; overflow-wrap: anywhere;
}
.brand { display: flex; align-items: center; gap: 10px; font-size: 24px; font-weight: 700;
  letter-spacing: -0.01em; color: #111111; white-space: nowrap; }
.brand sup { font-size: 0.62em; margin-left: 1px; }
.st-key-topbar { background: #FFFFFF; border: 1px solid #E4E4E4; border-radius: 14px;
  padding: 10px 16px; }
[data-testid="stMetric"] { background: #FFFFFF; border-color: #E4E4E4 !important; }
.st-key-topbar [data-testid="stCaptionContainer"] { width: fit-content; border: 1px solid #CFCFCF;
  border-radius: 6px; padding: 2px 8px; margin: 0; white-space: nowrap; }
.st-key-topbar [data-testid="stCaptionContainer"] p { margin: 0; }
/* Touch targets of 44 px (design.md, accessibility). */
button[data-testid^="stBaseButton"], a[data-testid^="stBaseLinkButton"],
.st-key-role button, [role="tab"],
[data-testid="stNumberInputContainer"], [data-testid="stSelectbox"] [role="group"],
[data-testid="stTimeInputTimeDisplay"] { min-height: 44px; }
[data-testid="stRadioOption"], [data-testid="stCheckbox"] label { min-height: 44px;
  padding-block: 11px; }
[data-testid="stNumberInputStepDown"], [data-testid="stNumberInputStepUp"] { min-width: 36px; }
[class*="st-key-card_"], .st-key-summary, .st-key-step_1, .st-key-step_2, .st-key-step_3 {
  background: #FFFFFF; border-color: #E4E4E4 !important; border-radius: 14px; }
[class*="st-key-urgent_"] { background: #FFFFFF; border: 2px solid #111111 !important;
  border-radius: 14px; }
.strip { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px;
  background: #111111; color: #FFFFFF; font-weight: 700; padding: 10px 14px;
  border-radius: 8px; }
.strip span { display: inline-flex; align-items: center; gap: 8px; }
.st-key-tier, .st-key-tier .stRadio { width: 100% !important; }
.st-key-tier [role="radiogroup"] { gap: 12px; align-items: stretch; width: 100%; }
.st-key-tier [role="radiogroup"] > div { position: relative; flex: 1 1 200px; margin: 0;
  padding: 14px 16px; border: 1px solid #8A8F94; border-radius: 12px; background: #FFFFFF; }
/* The label is stretched over its card, so a tap anywhere on the card chooses it. z-index:
   Streamlit draws the caption with opacity, which would otherwise lie on top. */
.st-key-tier [data-testid="stRadioOption"] { min-height: 0; padding-block: 0;
  background: transparent !important; }
.st-key-tier [role="radiogroup"] > div:has(input:focus-visible) {
  box-shadow: 0 0 0 3px rgba(17, 17, 17, 0.5); }  /* the keyboard ring goes round the card */
.st-key-tier [data-testid="stRadioOption"]::after { content: ""; position: absolute; inset: 0;
  z-index: 1; }
.st-key-tier [role="radiogroup"] > div:has(input:checked) {
  border: 2px solid #111111; padding: 13px 15px; }
.steps { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 !important;
  padding: 0 !important; list-style: none; font-size: 14px; }
.steps li { margin: 0; padding: 6px 12px; border: 1px solid #D6D6D6; border-radius: 999px;
  color: #55585C; }
.steps li[aria-current="step"] { background: #111111; border-color: #111111; color: #FFFFFF;
  font-weight: 700; }
.deliver { display: flex; flex-direction: column; gap: 2px; font-variant-numeric: tabular-nums; }
.deliver small { color: #55585C; font-size: 14px; }
.deliver strong { font-size: 40px; line-height: 1.1; color: #111111; }
.deliver.phone-only, .st-key-phone_list { display: none; }
@media (max-width: 640px) { .deliver.phone-only, .st-key-phone_list { display: flex; } }
.brand img, .strip img { display: block; }
.share { display: flex; gap: 3px; height: 28px; border-radius: 8px; overflow: hidden;
  background: #EFEFEF; }
.share span { display: block; height: 100%; }
.legend { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.legend th, .legend td { border: 0; border-bottom: 1px solid #EEEEEE; padding: 10px 0; }
.legend th { text-align: left; font-weight: 400; }
.legend td { text-align: right; font-weight: 700; }
.legend tr:last-child th, .legend tr:last-child td { border-bottom: 0; }
.swatch { display: inline-block; width: 12px; height: 12px; border-radius: 3px;
  margin-right: 10px; }
/* Motion: a press answers at once, and a new step arrives instead of snapping in. */
button, .st-key-tier [role="radiogroup"] > div {
  transition: transform 120ms cubic-bezier(0.23, 1, 0.32, 1); }
button:active { transform: scale(0.98); }
.st-key-tier [role="radiogroup"] > div:active { transform: scale(0.99); }
@keyframes step-in { from { opacity: 0; transform: translateY(6px); } }
.st-key-step_1, .st-key-step_2, .st-key-step_3 {
  animation: step-in 180ms cubic-bezier(0.23, 1, 0.32, 1); }
@media (prefers-reduced-motion: reduce) {
  button, .st-key-tier [role="radiogroup"] > div { transition: none; }
  button:active, .st-key-tier [role="radiogroup"] > div:active { transform: none; }
  @keyframes step-in { from { opacity: 0; } }
}
* { -webkit-tap-highlight-color: transparent; }
/* On a phone: no pull-to-refresh (a reload loses a half-filled form), no zoom into a field,
   no double-tap wait, no long-press selection on a choice. */
html { -webkit-text-size-adjust: 100%; }
html, body, [data-testid="stMain"] { overscroll-behavior-y: none; }
button, [role="radiogroup"] label, [data-testid="stCheckbox"] label {
  touch-action: manipulation; -webkit-user-select: none; user-select: none; }
@media (pointer: coarse) { input, textarea { font-size: 16px !important; } }
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding-left: 1rem; padding-right: 1rem; }
  .st-key-topbar { padding: 10px 12px; }
  .st-key-role button { padding-inline: 5px; font-size: 13px; }  /* four roles in one row */
  .st-key-counts > div { flex: 1 1 40% !important; }  /* two counts to a row */
}
"""


def inject() -> None:
    """Add the stylesheet. Call once on every run."""
    st.html(f"<style>{_CSS}</style>")


def steps(current: int, names: tuple[str, ...]) -> str:
    """The numbered steps of a form, with the current one marked."""
    items = []
    for number, name in enumerate(names, 1):
        mark = ' aria-current="step"' if number == current else ""
        items.append(f"<li{mark}>{number}. {escape(name)}</li>")
    return f'<ol class="steps" aria-label="Steps">{"".join(items)}</ol>'


_WARNING_ICON = _icon(
    '<path d="M12 3l10 18H2z"/><path d="M12 10v4"/><path d="M12 17.5v.5"/>', "#FFFFFF", 18
)
_SHADES = ("#111111", "#7A7A7A", "#C4C4C4")


def strip(left: str, by: str) -> str:
    """The black strip on an offer that is close to its deadline."""
    return (
        f'<div class="strip"><span>{_WARNING_ICON}{escape(left)}</span>'
        f"<span>{escape(by)}</span></div>"
    )


def share_bar(parts: list[tuple[str, float]]) -> str:
    """One bar split by amount, in three greys. The words beside it name each part."""
    total = sum(kg for _, kg in parts)
    spans = "".join(
        f'<span style="width:{100 * kg / total:.1f}%;background:{shade}"></span>'
        for (_, kg), shade in zip(parts, _SHADES)
        if kg > 0
    )
    named = ", ".join(f"{name} {kg:g} kg" for name, kg in parts)
    return f'<div class="share" role="img" aria-label="{escape(named)}">{spans}</div>'


def share_legend(rows: list[tuple[str, str]]) -> str:
    """Each part of the share bar with its shade and amount, in the bar's order."""
    body = "".join(
        f'<tr><th scope="row"><span class="swatch" style="background:{shade}"></span>'
        f"{escape(name)}</th><td>{escape(amount)}</td></tr>"
        for (name, amount), shade in zip(rows, _SHADES)
    )
    return f'<table class="legend"><tbody>{body}</tbody></table>'


def deliver_by(moment: str, phone_only: bool = False) -> str:
    """The deadline, large. `phone_only` repeats it where the summary column falls below."""
    kind = "deliver phone-only" if phone_only else "deliver"
    return f'<div class="{kind}"><small>Deliver by</small><strong>{escape(moment)}</strong></div>'


def show_only_step(step: int) -> None:
    """Hide the posting steps not in use. All three are drawn, so no field loses its value."""
    hidden = ",".join(f".st-key-step_{number}" for number in (1, 2, 3) if number != step)
    st.html(f"<style>{hidden}{{display:none !important}}</style>")
