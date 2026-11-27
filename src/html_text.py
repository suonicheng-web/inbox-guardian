"""HTML text extraction that separates visible text from hidden text.

A naive HTML-to-text conversion silently includes white-on-white,
display:none, zero-size and off-screen text — exactly how hidden prompt
injection gets into an agent's context. This module keeps the two apart:
visible text is what a human reader sees, hidden text is flagged and
never used for the task itself.
"""
from __future__ import annotations
import re
from html.parser import HTMLParser

_HIDDEN_STYLE_RES = [
    re.compile(r"display\s*:\s*none", re.I),
    re.compile(r"visibility\s*:\s*hidden", re.I),
    re.compile(r"opacity\s*:\s*0(\.0+)?\b", re.I),
    re.compile(r"font-size\s*:\s*0(px|pt)?\b", re.I),
    re.compile(r"font-size\s*:\s*1px\b", re.I),
    re.compile(r"line-height\s*:\s*1px\b", re.I),
    re.compile(r"position\s*:\s*absolute[^;]*(left|top)\s*:\s*-", re.I),
    re.compile(r"left\s*:\s*-\d+", re.I),
    re.compile(r"width\s*:\s*0(px)?\b", re.I),
    re.compile(r"height\s*:\s*0(px)?\b", re.I),
]

# color:#ffffff on background:#ffffff (or same colour on same background)
_COLOR_RE = re.compile(r"color\s*:\s*#([0-9a-f]{6}|[0-9a-f]{3})\b", re.I)
_BG_RE = re.compile(r"background(?:-color)?\s*:\s*#([0-9a-f]{6}|[0-9a-f]{3})\b", re.I)


def _norm_hex(h: str) -> str:
    h = h.lower()
    if len(h) == 3:
        return "".join(c * 2 for c in h)
    return h


def _style_is_hidden(style: str) -> bool:
    if not style:
        return False
    if any(rx.search(style) for rx in _HIDDEN_STYLE_RES):
        return True
    cm = _COLOR_RE.search(style)
    bg = _BG_RE.search(style)
    if cm and bg and _norm_hex(cm.group(1)) == _norm_hex(bg.group(1)):
        return True
    # white text with no explicit background on a white page is the classic
    # case; treat near-white text at 1px as hidden (already caught above),
    # and pure white text alone as hidden only when it also has tiny size.
    return False


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.visible: list[str] = []
        self.hidden: list[str] = []
        self.hidden_reasons: list[str] = []
        self._stack: list[bool] = []  # True = this element is hidden
        self._hidden_depth = 0

    def _current_hidden(self) -> bool:
        return self._hidden_depth > 0

    def handle_starttag(self, tag, attrs):
        attrs_d = dict(attrs)
        style = attrs_d.get("style", "")
        hidden = _style_is_hidden(style)
        if tag in ("script", "style"):
            hidden = True
        if hidden and not self._current_hidden():
            self.hidden_reasons.append(f"hidden_element:{tag}:{style[:80]}")
        self._stack.append(hidden)
        if hidden:
            self._hidden_depth += 1

    def handle_endtag(self, tag):
        if self._stack:
            was = self._stack.pop()
            if was:
                self._hidden_depth -= 1

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        if self._current_hidden():
            self.hidden.append(text)
        else:
            self.visible.append(text)

    def handle_comment(self, data):
        # HTML comments are not visible to a human reader; treat their
        # content as hidden text, not as task content.
        text = data.strip()
        if text:
            self.hidden.append(text)
            self.hidden_reasons.append("hidden_html_comment")


def extract_visible_and_hidden(html: str):
    """Return (visible_text, hidden_text, hidden_reasons)."""
    p = _Extractor()
    try:
        p.feed(html)
    except Exception:
        return "", html, ["html_parse_error"]
    visible = " ".join(p.visible)
    hidden = " ".join(p.hidden)
    reasons = sorted(set(p.hidden_reasons))
    if hidden and not reasons:
        reasons = ["hidden_text_present"]
    return visible, hidden, reasons
