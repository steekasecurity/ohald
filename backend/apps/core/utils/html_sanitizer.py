"""Allowlist HTML sanitizer stripping executable tags, event handlers, and unsafe URLs."""

import html
from html.parser import HTMLParser
from typing import List
from urllib.parse import urlparse

_ALLOWED_TAGS = {
    "div",
    "span",
    "p",
    "br",
    "strong",
    "b",
    "em",
    "i",
    "a",
    "img",
    "table",
    "tbody",
    "tr",
    "td",
}
_VOID_TAGS = {"br", "img"}
_SKIP_CONTENT_TAGS = {"script", "style"}
_ALLOWED_ATTRS = {
    "a": {"href", "style", "target"},
    "img": {"src", "alt", "width", "height", "style"},
    "div": {"style"},
    "span": {"style"},
    "p": {"style"},
    "strong": {"style"},
    "b": {"style"},
    "em": {"style"},
    "i": {"style"},
    "table": {"style", "cellpadding", "cellspacing", "border"},
    "tbody": {"style"},
    "tr": {"style"},
    "td": {"style"},
}


def is_safe_signature_url(raw_val: str) -> bool:
    """Return True if `raw_val` uses `https://`, `mailto:`, or a template placeholder."""
    unescaped = html.unescape(raw_val or "").strip()
    if unescaped.startswith("{{") or unescaped.startswith("mailto:{{"):
        return True
    return urlparse(unescaped).scheme.lower() in {"https", "mailto"}


class AllowlistHTMLSanitizer(HTMLParser):
    """Strict allowlist HTML parser neutralizing XSS vectors in email signatures."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: List[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0 or t not in _ALLOWED_TAGS:
            return
        allowed = _ALLOWED_ATTRS.get(t, set())
        clean_attrs: List[str] = []
        for k, v in attrs:
            attr_name = (k or "").lower()
            if attr_name not in allowed or v is None:
                continue
            val = v.strip()
            if attr_name in ("href", "src") and not is_safe_signature_url(val):
                val = "#"
            if attr_name == "style" and any(
                bad in html.unescape(val).lower() for bad in ("javascript:", "expression(", "url(")
            ):
                continue
            clean_attrs.append(f'{attr_name}="{html.escape(val, quote=True)}"')
        attr_str = (" " + " ".join(clean_attrs)) if clean_attrs else ""
        self.parts.append(f"<{t}{attr_str}/>" if t in _VOID_TAGS else f"<{t}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in _SKIP_CONTENT_TAGS:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth == 0 and t in _ALLOWED_TAGS and t not in _VOID_TAGS:
            self.parts.append(f"</{t}>")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self.parts.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._skip_depth == 0:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._skip_depth == 0:
            self.parts.append(f"&#{name};")


def sanitize_allowlisted_html(raw_html: str) -> str:
    """Sanitize untrusted HTML string through `AllowlistHTMLSanitizer`."""
    parser = AllowlistHTMLSanitizer()
    parser.feed(raw_html or "")
    parser.close()
    return "".join(parser.parts).strip()
