"""Turn 10-K/10-Q HTML into text and pull out Risk Factors and MD&A."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser

RISK_FACTORS = "risk_factors"
MDNA = "mdna"

_BLOCK_TAGS = frozenset(
    "p div br tr li h1 h2 h3 h4 h5 h6 table ul ol section article hr body center blockquote".split()
)
_CELL_TAGS = frozenset({"td", "th"})
_SKIP_TAGS = frozenset({"script", "style", "head", "ix:header"})

# An item id: "1A", "1 A.", "1(A)", and "1A" run straight into its title ("Item 1ARisk Factors").
_ID = (
    r"\d{1,2}(?!\d)(?:\s?\(?[a-c]\)?(?=[\s.:;,)\-\u2013\u2014]|$|risk|management|quantitative|unresolved|controls))?"
)
_ITEM_RE = re.compile(
    rf"^(?:part\s+(?P<part>iv|i{{1,3}})\b[\s.,:;\-\u2013\u2014]*)?items?\s*"
    rf"(?P<ids>{_ID}(?:\s*(?:,|&|and)\s*(?:items?\s+)?{_ID})*)(?P<rest>.*)$",
    re.I,
)
_PART_RE = re.compile(r"^part\s+(?P<part>iv|i{1,3})\b(?P<rest>.*)$", re.I)
_END_RE = re.compile(r"^signatures?$", re.I)
_SEPARATORS = " \t.:-\u2013\u2014"
_MAX_HEADING_CHARS = 200

# A line that mentions an item in passing: 'Item 7, "Management\'s Discussion...," describes...'
_CROSS_REFERENCE_RE = re.compile(
    r"^(?:[,;)\"'\u2018\u2019\u201c\u201d]|(?:of|in|to|and|or|above|below|for|under|as|which|that|is|are|was|were|"
    r"has|have|we|entitled|titled|captioned)\b)"
    r"|\b(?:of|in|to|from)\s+(?:this|our|the|that|its)\s+(?:[\w-]+\s+){0,4}(?:report|form|filing|document|10-[kq])\b"
    r"|\bform\s+10-[kq]\b|\b(?:herein|see|refer|describe[sd]?|contain(?:s|ed)?|included|discusse[sd])\b",
    re.I,
)

_TITLES = {
    RISK_FACTORS: re.compile(r"^risk\s+factors\b", re.I),
    MDNA: re.compile(r"^(?:management\W{0,2}s?\W{0,2}\s*discussion\b|md\s?&\s?a\b)", re.I),
}
# The same headings standing alone, for filings that do not number their items.
_BARE_TITLES = {
    RISK_FACTORS: re.compile(r"^risk factors$", re.I),
    MDNA: re.compile(
        r"^management\W{0,2}s?\W{0,2} discussion (?:and|&) analysis"
        r"(?: of (?:the )?(?:financial conditions?|results of operations?)"
        r"(?: (?:and|&) (?:the )?(?:results of operations?|financial conditions?))?)?(?: \(md&a\))?$",
        re.I,
    ),
}
_OTHER_BARE_TITLE_RE = re.compile(
    r"^(?:unresolved staff comments|cybersecurity|properties|legal proceedings|mine safety disclosures"
    r"|(?:quantitative and qualitative )?disclosures? about market risks?|controls and procedures"
    r"|(?:condensed )?(?:consolidated )?financial statements(?: and supplementary data)?"
    r"|(?:condensed )?consolidated (?:statements? of .{3,60}|balance sheets?)"
    r"|report of independent registered public accounting firm|notes to .{0,40}financial statements"
    r"|unregistered sales of equity securities.{0,40}|other information|exhibits)$",
    re.I,
)
_TRAILER_RE = re.compile(r"\s*(?:\(?continued\)?|\(unaudited\)|\d{1,3})\s*$", re.I)
_PAGE_NUMBER_RE = re.compile(r"^(?:page\s+)?[-\u2013\u2014 ]*(?:f-)?\d{1,3}[-\u2013\u2014 ]*$", re.I)
_EDGE_NUMBER_RE = re.compile(r"^\d{1,3}\s+|\s+\d{1,3}$")
_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_OMITTED_RE = re.compile(
    r"\bnot\s+(?:applicable|required)\b|\bsmaller\s+reporting\s+compan|\bno\s+(?:\w+\s+){0,2}changes?\b"
    r"|\bnot\s+(?:\w+\s+){0,2}(?:changed|changes)\b|^none\.?$",
    re.I | re.M,
)
_BY_REFERENCE_RE = re.compile(r"\bincorporated\s+(?:\w+\s+){0,3}by\s+reference\b", re.I)
_RUNNING_LINE_REPEATS = 4  # a short line on this many pages is a page header or footer
_MIN_PROSE_WORDS = 5
_SHORT_SECTION_WORDS = 150

# section -> (item id, part) by form family
_TARGETS: dict[str, dict[str, tuple[str, str]]] = {
    RISK_FACTORS: {"10-K": ("1A", "I"), "10-Q": ("1A", "II")},
    MDNA: {"10-K": ("7", "II"), "10-Q": ("2", "I")},
}


@dataclass(frozen=True)
class Section:
    text: str
    doubts: tuple[str, ...]  # why the extraction may be wrong; empty when it looks sound

    @property
    def confidence(self) -> str:
        return "low" if self.doubts else "high"


@dataclass(frozen=True)
class _Boundary:
    line: int
    body_start: int
    part: str  # for a PART line; "END" for the signatures
    ids: frozenset[str]  # for a numbered item
    section: str | None  # the target section this heading opens, if any
    titled: bool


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
    """The text of each section found; see `find_sections`."""
    return {name: section.text for name, section in find_sections(text, form).items()}


def find_sections(text: str, form: str) -> dict[str, Section]:
    """Return the sections found in filing text (from `html_to_text`), with any doubts about them.

    Table-of-contents entries and the real heading both match; the candidate with the longest
    prose body wins. The heading title must match too, so a 10-Q's Part II Item 2 (Unregistered
    Sales) is never mistaken for Part I Item 2 (MD&A). Page headers that repeat "PART I" or
    "Item 1A" do not end a section, and neither do sentences that mention another item.
    """
    family = _form_family(form)
    lines = text.split("\n")
    boundaries = _boundaries(lines, family)
    running = _running_lines(lines)

    found: dict[str, Section] = {}
    for name, targets in _TARGETS.items():
        _, part = targets[family]
        numbered = _best_body(lines, boundaries, running, name, part, numbered=True)
        bare = _best_body(lines, boundaries, running, name, part, numbered=False)
        use_bare = len(bare) > 3 * len(numbered)
        body = bare if use_bare else numbered
        if body:
            found[name] = Section(body, _doubts(name, family, body, use_bare))
    return found


def _boundaries(lines: list[str], family: str) -> list[_Boundary]:
    out: list[_Boundary] = []
    for i, line in enumerate(lines):
        if len(line) > _MAX_HEADING_CHARS:
            continue
        match = _ITEM_RE.match(line)
        if match:
            title = match["rest"].strip(_SEPARATORS)
            if _CROSS_REFERENCE_RE.search(match["rest"].strip()) or _CROSS_REFERENCE_RE.search(title):
                continue
            ids = frozenset(re.sub(r"[\s()]", "", x).upper() for x in re.findall(_ID, match["ids"], re.I))
            body_start = i + 1
            heading = title
            if not title and body_start < len(lines) and len(lines[body_start]) <= _MAX_HEADING_CHARS:
                heading = lines[body_start]  # the title may sit on the line after "Item 1A."
            section = next(
                (n for n, t in _TARGETS.items() if t[family][0] in ids and _TITLES[n].match(heading)), None
            )
            if section and not title:
                if _CROSS_REFERENCE_RE.search(heading):
                    section = None
                else:
                    body_start += 1
            out.append(_Boundary(i, body_start, "", ids, section, bool(title)))
            continue
        match = _PART_RE.match(line)
        if match and len(line) <= 60 and not _CROSS_REFERENCE_RE.search(match["rest"].strip()):
            out.append(_Boundary(i, i + 1, match["part"].upper(), frozenset(), None, False))
        elif _END_RE.match(line):
            out.append(_Boundary(i, i + 1, "END", frozenset(), None, False))
        else:
            bare = _TRAILER_RE.sub("", line).strip(_SEPARATORS)
            section = next((n for n, rx in _BARE_TITLES.items() if rx.match(bare)), None)
            if section or _OTHER_BARE_TITLE_RE.match(bare):
                out.append(_Boundary(i, i + 1, "", frozenset(), section, True))
    return out


def _ends(start: _Boundary, later: _Boundary, part: str) -> bool:
    """Whether `later` is a new section rather than a repeat of the current page header."""
    if later.part:
        return later.part != part
    if later.section == start.section:
        return False
    if later.ids:
        return later.titled or not later.ids & start.ids
    # An unnumbered heading inside a numbered section is a subheading.
    return not start.ids


def _best_body(
    lines: list[str], boundaries: list[_Boundary], running: set[str], name: str, part: str, *, numbered: bool
) -> str:
    best = ""
    for pos, start in enumerate(boundaries):
        if start.section != name or bool(start.ids) != numbered:
            continue
        end = len(lines)
        repeats: set[int] = set()
        for later in boundaries[pos + 1 :]:
            if later.line < start.body_start:
                continue
            if _ends(start, later, part):
                end = later.line
                break
            if later.part or later.section == name or later.ids:
                repeats.update(range(later.line, later.body_start))
        body = _clean_body(lines, start.body_start, end, repeats, running)
        if len(body) > len(best) and _has_prose(body):
            best = body
    return best


def _running_key(line: str) -> str:
    return _EDGE_NUMBER_RE.sub("", line).strip().lower()


def _running_lines(lines: list[str]) -> set[str]:
    counts = Counter(_running_key(line) for line in lines if len(line.split()) <= 12)
    return {key for key, n in counts.items() if n >= _RUNNING_LINE_REPEATS and key}


def _clean_body(lines: list[str], start: int, end: int, repeats: set[int], running: set[str]) -> str:
    """Drop page furniture, and rejoin a sentence that a page break split in two."""
    out: list[str] = []
    dropped = False
    for i in range(start, end):
        line = lines[i]
        short = len(line.split()) <= 12
        if i in repeats or _PAGE_NUMBER_RE.match(line) or (short and _running_key(line) in running):
            dropped = True
            continue
        if dropped and out and line[:1].islower() and out[-1][-1:] not in ".:;!?":
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
        dropped = False
    return "\n".join(out)


def _has_prose(body: str) -> bool:
    """A real section has a sentence in it; a table-of-contents entry has a page number."""
    if any(len(_WORD_RE.findall(line)) >= _MIN_PROSE_WORDS for line in body.split("\n")):
        return True
    return bool(_OMITTED_RE.search(body))


def _doubts(name: str, family: str, body: str, bare: bool) -> tuple[str, ...]:
    doubts: list[str] = []
    if bare:
        doubts.append("its heading has no item number")
    short = len(body.split()) < _SHORT_SECTION_WORDS
    if short and _BY_REFERENCE_RE.search(body):
        doubts.append("the filing points to another document for the text")
    elif short and not _OMITTED_RE.search(body):
        # 10-Q risk factors are often a brief update, so only the others must be long.
        if name == MDNA or family == "10-K":
            doubts.append("it is unusually short")
    if name == RISK_FACTORS and not re.search(r"[.!?:;)\"\u201d]$", body):
        doubts.append("it stops mid-sentence")
    return tuple(doubts)
