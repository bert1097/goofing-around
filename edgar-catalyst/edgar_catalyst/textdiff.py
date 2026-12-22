"""Paragraph-level diff between two versions of a filing section, scored by novelty.

Novelty measures how much of a paragraph is genuinely new relative to the prior filing:
half from how dissimilar it is to its closest prior paragraph, half from the share of its
content words that appear nowhere in the prior section. There is no sentiment or keyword
lexicon, so alarming-sounding boilerplate that was already there scores zero.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:['\u2019\-.,][a-z0-9]+)*%?")
_NUMERIC_RE = re.compile(r"^\d+(?:[.,]\d+)*%?$")
_STOPWORDS = frozenset(
    """a an and any are as at be been being but by can could did do does for from had has have
    if in into is it its may might more most must no nor not of on or other our ours such than
    that the their them these they this those to was we were which will with would also all
    including include includes there us under over between about during upon each both per
    should shall when where while who whose what how up out so only own same further
    january february march april june july august september october november december
    three six nine twelve months ended quarter year period""".split()
)

MODIFIED_THRESHOLD = 0.6  # token-sequence similarity needed to pair an old and new paragraph
_CANDIDATE_JACCARD = 0.25
MIN_PARAGRAPH_TOKENS = 4


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _content(tokens: list[str]) -> set[str]:
    return {t for t in tokens if t not in _STOPWORDS and not _NUMERIC_RE.match(t) and len(t) > 1}


def split_paragraphs(text: str) -> list[str]:
    """Lines with enough words to be prose; drops page numbers and stray headings."""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if len(tokenize(line)) >= MIN_PARAGRAPH_TOKENS:
            out.append(line)
    return out


@dataclass(frozen=True)
class ParagraphChange:
    kind: str  # "added" | "removed" | "modified"
    novelty: float  # 0..1
    text: str  # new text (old text for "removed")
    previous_text: str | None  # old text for "modified"
    similarity: float  # to the closest paragraph on the other side
    novel_terms: tuple[str, ...]  # content words absent from the other version
    numeric_changes: tuple[tuple[str, str], ...]  # (old, new) figures in a modified paragraph
    segments: tuple[tuple[str, str], ...]  # word diff for "modified": (equal|insert|delete, text)


@dataclass(frozen=True)
class SectionDiff:
    section: str
    old_paragraphs: int
    new_paragraphs: int
    unchanged: int
    added: tuple[ParagraphChange, ...]
    removed: tuple[ParagraphChange, ...]
    modified: tuple[ParagraphChange, ...]
    retained_ratio: float  # share of new-version words sitting in unchanged paragraphs
    novelty_score: float  # word-weighted mean novelty across the new version
    new_terms: tuple[str, ...]  # content words new to the section, most frequent first


def _ratio(a: list[str], b: list[str]) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def word_segments(old: str, new: str) -> tuple[tuple[str, str], ...]:
    a, b = old.split(), new.split()
    segments: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            segments.append(("equal", " ".join(a[i1:i2])))
            continue
        if i2 > i1:
            segments.append(("delete", " ".join(a[i1:i2])))
        if j2 > j1:
            segments.append(("insert", " ".join(b[j1:j2])))
    return tuple(segments)


def _numeric_changes(old: list[str], new: list[str]) -> tuple[tuple[str, str], ...]:
    pairs: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        before = [t for t in old[i1:i2] if _NUMERIC_RE.match(t)]
        after = [t for t in new[j1:j2] if _NUMERIC_RE.match(t)]
        if before and len(before) == len(after):
            pairs.extend((x, y) for x, y in zip(before, after) if x != y)
    return tuple(pairs)


def _blend(similarity: float, novel: int, total: int) -> float:
    term_share = novel / total if total else 0.0
    return round(0.5 * (1.0 - similarity) + 0.5 * term_share, 4)


def diff_sections(section: str, old_text: str, new_text: str) -> SectionDiff:
    old_paras, new_paras = split_paragraphs(old_text), split_paragraphs(new_text)
    old_tok = [tokenize(p) for p in old_paras]
    new_tok = [tokenize(p) for p in new_paras]
    old_vocab = set().union(*(_content(t) for t in old_tok)) if old_tok else set()
    new_vocab = set().union(*(_content(t) for t in new_tok)) if new_tok else set()

    # 1. Exact matches (order-insensitive, so moved paragraphs count as unchanged).
    pool: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for i, toks in enumerate(old_tok):
        pool[tuple(toks)].append(i)
    old_left = set(range(len(old_paras)))
    new_left: list[int] = []
    unchanged_tokens = 0
    for j, toks in enumerate(new_tok):
        matches = pool.get(tuple(toks))
        if matches:
            old_left.discard(matches.pop(0))
            unchanged_tokens += len(toks)
        else:
            new_left.append(j)

    # 2. Fuzzy one-to-one pairing of what is left, best similarity first.
    best_for_new: dict[int, float] = defaultdict(float)
    best_for_old: dict[int, float] = defaultdict(float)
    candidates: list[tuple[float, int, int]] = []
    old_sets = {i: _content(old_tok[i]) for i in old_left}
    for j in new_left:
        new_set = _content(new_tok[j])
        for i in sorted(old_left):
            union = len(new_set | old_sets[i])
            if not union or len(new_set & old_sets[i]) / union < _CANDIDATE_JACCARD:
                continue
            sim = _ratio(old_tok[i], new_tok[j])
            best_for_new[j] = max(best_for_new[j], sim)
            best_for_old[i] = max(best_for_old[i], sim)
            if sim >= MODIFIED_THRESHOLD:
                candidates.append((sim, j, i))
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
    pairs: dict[int, tuple[int, float]] = {}
    used_old: set[int] = set()
    for sim, j, i in candidates:
        if j not in pairs and i not in used_old:
            pairs[j] = (i, sim)
            used_old.add(i)

    added: list[ParagraphChange] = []
    modified: list[ParagraphChange] = []
    weighted = 0.0
    for j in new_left:
        content = _content(new_tok[j])
        if j in pairs:
            i, sim = pairs[j]
            inserted = content - _content(old_tok[i])
            novel = sorted(inserted - old_vocab)
            change = ParagraphChange(
                kind="modified",
                novelty=_blend(sim, len(novel), len(content)),
                text=new_paras[j],
                previous_text=old_paras[i],
                similarity=round(sim, 4),
                novel_terms=tuple(novel),
                numeric_changes=_numeric_changes(old_tok[i], new_tok[j]),
                segments=word_segments(old_paras[i], new_paras[j]),
            )
            modified.append(change)
        else:
            novel = sorted(content - old_vocab)
            sim = best_for_new[j]
            change = ParagraphChange(
                kind="added",
                novelty=_blend(sim, len(novel), len(content)),
                text=new_paras[j],
                previous_text=None,
                similarity=round(sim, 4),
                novel_terms=tuple(novel),
                numeric_changes=(),
                segments=(),
            )
            added.append(change)
        weighted += change.novelty * len(new_tok[j])

    removed: list[ParagraphChange] = []
    for i in sorted(old_left - used_old):
        content = _content(old_tok[i])
        gone = sorted(content - new_vocab)
        removed.append(
            ParagraphChange(
                kind="removed",
                novelty=_blend(best_for_old[i], len(gone), len(content)),
                text=old_paras[i],
                previous_text=None,
                similarity=round(best_for_old[i], 4),
                novel_terms=tuple(gone),
                numeric_changes=(),
                segments=(),
            )
        )

    def ranked(changes: list[ParagraphChange]) -> tuple[ParagraphChange, ...]:
        return tuple(sorted(changes, key=lambda c: (-c.novelty, c.text)))

    total_new_tokens = sum(len(t) for t in new_tok)
    term_counts = Counter(t for toks in new_tok for t in toks if t in new_vocab - old_vocab)
    new_terms = tuple(t for t, _ in sorted(term_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:15])
    return SectionDiff(
        section=section,
        old_paragraphs=len(old_paras),
        new_paragraphs=len(new_paras),
        unchanged=len(new_paras) - len(new_left),
        added=ranked(added),
        removed=ranked(removed),
        modified=ranked(modified),
        retained_ratio=round(unchanged_tokens / total_new_tokens, 4) if total_new_tokens else 1.0,
        novelty_score=round(weighted / total_new_tokens, 4) if total_new_tokens else 0.0,
        new_terms=new_terms,
    )
