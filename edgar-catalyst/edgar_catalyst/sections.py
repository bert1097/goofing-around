"""Turn 10-K/10-Q HTML into text and pull out Risk Factors and MD&A."""

from __future__ import annotations

import re
from html.parser import HTMLParser

RISK_FACTORS = "risk_factors"
MDNA = "mdna"

_BLOCK_TAGS = frozenset(
    "p div br tr li h1 h2 h3 h4 h5 h6 table ul ol section article hr body center blockquote".split()
)
_CELL_TAGS = frozenset({"td", "th"})
_SKIP_TAGS = frozenset({"script", "style", "head", "ix:header"})

_ITEM_RE = re.compile(r"^item\s+(\d{1,2}[a-c]?)\b\s*[.:\-\u2013\u2014]*\s*(.*)$", re.I)
_PART_RE = re.compile(r"^part\s+(iv|i{1,3})\b", re.I)
_END_RE = re.compile(r"^signatures?$", re.I)
_MAX_HEADING_CHARS = 200

# section -> (item ids by form family, words the heading title must contain)
_TARGETS: dict[str, tuple[dict[str, str], tuple[str, ...]]] = {
    RISK_FACTORS: ({"10-K": "1A", "10-Q": "1A"}, ("risk", "factors")),
    MDNA: ({"10-K": "7", "10-Q": "2"}, ("management", "discussion")),
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in _CELL_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    """One line per block element, whitespace collapsed, blank lines dropped."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ").replace("\u200b", "")
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _form_family(form: str) -> str:
    base = form.upper().removesuffix("/A")
    if base not in {"10-K", "10-Q"}:
        raise ValueError(f"Unsupported form for section extraction: {form}")
    return base


def extract_sections(text: str, form: str) -> dict[str, str]:
    """Return the sections found in filing text (from `html_to_text`).

    Table-of-contents entries and the real heading both match; the candidate with the
    longest body wins. The heading title must match too, so a 10-Q's Part II Item 2
    (Unregistered Sales) is never mistaken for Part I Item 2 (MD&A).
    """
    family = _form_family(form)
    lines = text.split("\n")
    # (line index, item id or "" for part/signature boundaries, title)
    boundaries: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        if len(line) > _MAX_HEADING_CHARS:
            continue
        match = _ITEM_RE.match(line)
        if match:
            boundaries.append((i, match.group(1).upper(), match.group(2)))
        elif (_PART_RE.match(line) and len(line) <= 60) or _END_RE.match(line):
            boundaries.append((i, "", ""))

    found: dict[str, str] = {}
    for section, (item_ids, keywords) in _TARGETS.items():
        item_id = item_ids[family]
        best = ""
        for pos, (line_idx, bid, title) in enumerate(boundaries):
            if bid != item_id:
                continue
            body_start = line_idx + 1
            heading = title.lower()
            if not all(k in heading for k in keywords):
                # Title may sit on the line after "Item 1A."
                nxt = lines[body_start].lower() if body_start < len(lines) else ""
                if title.strip() or len(nxt) > _MAX_HEADING_CHARS or not all(k in nxt for k in keywords):
                    continue
                body_start += 1
            end = len(lines)
            for later_idx, later_id, _ in boundaries[pos + 1 :]:
                if later_id != item_id and later_idx >= body_start:
                    end = later_idx
                    break
            body = "\n".join(lines[body_start:end])
            if len(body) > len(best):
                best = body
        if best:
            found[section] = best
    return found
