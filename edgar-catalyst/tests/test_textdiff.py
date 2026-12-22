from __future__ import annotations

import pytest

from edgar_catalyst import sections
from edgar_catalyst.textdiff import diff_sections, split_paragraphs, tokenize, word_segments

from .conftest import filing_html

Q2 = ("0001999001-25-000030", "nwrb-20250630.htm")
Q3 = ("0001999001-25-000040", "nwrb-20250930.htm")


def load(which: tuple[str, str]) -> dict[str, str]:
    return sections.extract_sections(sections.html_to_text(filing_html(*which)), "10-Q")


# -- section extraction ---------------------------------------------------------


def test_html_to_text_drops_hidden_xbrl_scripts_and_entities() -> None:
    html = (
        "<html><head><title>t</title><style>p{}</style></head><body><ix:header>secret</ix:header>"
        "<script>var x=1</script><p>Tom&#8217;s&#160;net   revenue\nrose</p><table><tr><td>a</td><td>b</td></tr></table>"
        "</body></html>"
    )
    assert sections.html_to_text(html) == "Tom\u2019s net revenue rose\na b"


def test_extracts_real_sections_not_the_table_of_contents() -> None:
    found = load(Q3)
    risk, mdna = found[sections.RISK_FACTORS], found[sections.MDNA]
    assert risk.startswith("We depend on a limited number of customers")
    assert risk.endswith("liability and reputational harm.")
    assert len(risk.split("\n")) == 5
    assert mdna.startswith("We design and manufacture autonomous mobile robots")
    assert len(mdna.split("\n")) == 7


def test_sections_stop_at_the_next_item() -> None:
    found = load(Q3)
    assert "Unregistered Sales" not in found[sections.RISK_FACTORS]
    assert "None during the period" not in found[sections.RISK_FACTORS]
    assert "market risk" not in found[sections.MDNA]
    assert "hidden metadata" not in "".join(found.values())


def test_part_ii_item_2_is_not_mistaken_for_mdna() -> None:
    text = "\n".join(
        [
            "PART II",
            "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds",
            "A very long paragraph about share repurchases. " * 20,
            "Item 6. Exhibits",
        ]
    )
    assert sections.MDNA not in sections.extract_sections(text, "10-Q")


def test_long_paragraph_starting_with_item_is_not_a_heading() -> None:
    mdna = load(Q3)[sections.MDNA]
    assert "Item 1A. Risk Factors in our Annual Report on Form 10-K" in mdna


def test_10k_uses_item_7_and_title_on_following_line() -> None:
    text = "\n".join(
        [
            "Item 1A.",
            "Risk Factors",
            "Our business faces many risks and uncertainties.",
            "Item 1B. Unresolved Staff Comments",
            "None.",
            "Item 7. Management's Discussion and Analysis of Financial Condition",
            "Revenue grew during the fiscal year.",
            "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
            "Interest rate risk.",
        ]
    )
    found = sections.extract_sections(text, "10-K")
    assert found[sections.RISK_FACTORS] == "Our business faces many risks and uncertainties."
    assert found[sections.MDNA] == "Revenue grew during the fiscal year."


def test_unsupported_form_is_rejected() -> None:
    with pytest.raises(ValueError):
        sections.extract_sections("text", "8-K")


PROSE = "We face many risks that could harm our business and our results of operations. " * 12


def filing_10k(*body: str, contents: tuple[str, ...] = ()) -> str:
    tail = ("Item 1B. Unresolved Staff Comments", "None.")
    return "\n".join([*contents, *body, *tail])


def risk(text: str, form: str = "10-K") -> sections.Section:
    return sections.find_sections(text, form)[sections.RISK_FACTORS]


def test_repeated_page_headers_do_not_cut_a_section_short() -> None:
    pages = [line for n in range(1, 7) for line in ("PART I", "Item 1A. Risk Factors", f"{PROSE}Page {n} text.", str(n))]
    found = risk(filing_10k(*pages))
    assert found.text.count("Page") == 6 and "PART I" not in found.text
    assert found.confidence == "high"


def test_sentence_split_by_a_page_break_is_rejoined() -> None:
    found = risk(filing_10k("Item 1A. Risk Factors", PROSE + "Our suppliers", "12", "may stop shipping parts."))
    assert "Our suppliers may stop shipping parts." in found.text


def test_line_that_cites_another_item_does_not_end_the_section() -> None:
    cite = "Item 7, \u201cManagement\u2019s Discussion and Analysis,\u201d describes these trends."
    found = sections.find_sections(filing_10k("Item 1A. Risk Factors", PROSE, cite, "Last risk. " + PROSE), "10-K")
    assert "Last risk." in found[sections.RISK_FACTORS].text
    assert sections.MDNA not in found


@pytest.mark.parametrize(
    "heading",
    [
        "PART I. ITEM 2. MANAGEMENT\u2019S DISCUSSION AND ANALYSIS",
        "Items 2 and 3. Management's Discussion and Analysis; Market Risk",
        "Item 2: MD&A",
        "Management's Discussion and Analysis of Financial Condition and Results of Operations",
    ],
)
def test_mdna_heading_variants(heading: str) -> None:
    text = "\n".join([heading, PROSE, "Item 4. Controls and Procedures", "Effective."])
    assert sections.find_sections(text, "10-Q")[sections.MDNA].text == PROSE


@pytest.mark.parametrize("heading", ["Item 1 A. Risk Factors", "Item 1ARisk Factors", "Item 1(A) - Risk Factors", "RISK FACTORS"])
def test_risk_factor_heading_variants(heading: str) -> None:
    found = risk(filing_10k(heading, PROSE.strip()))
    assert found.text == PROSE.strip()
    assert found.confidence == ("low" if heading == "RISK FACTORS" else "high")


def test_contents_entry_alone_is_not_a_section() -> None:
    text = "\n".join(["Item 1A. Risk Factors", "12", "Item 1B. Unresolved Staff Comments", "30"])
    assert sections.find_sections(text, "10-K") == {}


def test_short_or_referenced_sections_are_low_confidence() -> None:
    assert risk(filing_10k("Item 1A. Risk Factors", "Our business faces many risks.")).confidence == "low"
    elsewhere = "The information in our Annual Report is incorporated herein by reference."
    assert "another document" in risk(filing_10k("Item 1A. Risk Factors", elsewhere)).doubts[0]


# -- diff accuracy ----------------------------------------------------------------


def test_risk_factor_diff_finds_added_removed_and_reworded() -> None:
    diff = diff_sections("risk_factors", load(Q2)[sections.RISK_FACTORS], load(Q3)[sections.RISK_FACTORS])
    assert (diff.old_paragraphs, diff.new_paragraphs, diff.unchanged) == (5, 5, 3)
    (added,) = diff.added
    (removed,) = diff.removed
    (modified,) = diff.modified
    assert added.text.startswith("In October 2025, the U.S. Department of Commerce")
    assert {"export", "tariffs", "lidar", "licenses"} <= set(added.novel_terms)
    assert removed.text.startswith("We are currently defending a patent infringement lawsuit")
    assert {"lawsuit", "halden", "patent"} <= set(removed.novel_terms)
    assert modified.previous_text is not None and "38%" in modified.previous_text
    assert modified.numeric_changes == (("38%", "46%"),)
    assert ("delete", "38%") in modified.segments and ("insert", "46%") in modified.segments
    assert "export" in diff.new_terms and len(diff.new_terms) <= 15


def test_novelty_ranks_new_substance_above_a_reworded_figure() -> None:
    diff = diff_sections("risk_factors", load(Q2)[sections.RISK_FACTORS], load(Q3)[sections.RISK_FACTORS])
    assert diff.added[0].novelty > 0.8
    assert diff.modified[0].novelty < 0.2
    assert 0 < diff.novelty_score < diff.added[0].novelty
    assert 0 < diff.retained_ratio < 1


def test_mdna_diff_tracks_changed_figures() -> None:
    diff = diff_sections("mdna", load(Q2)[sections.MDNA], load(Q3)[sections.MDNA])
    assert len(diff.added) == 1 and "consolidate our Dayton assembly operations" in diff.added[0].text
    assert diff.removed == ()
    figures = {pair for change in diff.modified for pair in change.numeric_changes}
    assert {("143.0", "162.0"), ("30%", "35%"), ("44.1%", "45.0%"), ("75.0", "80.0")} <= figures
    assert [c.novelty for c in diff.modified] == sorted((c.novelty for c in diff.modified), reverse=True)


def test_identical_text_scores_zero() -> None:
    text = load(Q3)[sections.RISK_FACTORS]
    diff = diff_sections("risk_factors", text, text)
    assert (diff.added, diff.removed, diff.modified) == ((), (), ())
    assert diff.novelty_score == 0.0 and diff.retained_ratio == 1.0 and diff.new_terms == ()


def test_reordered_paragraphs_and_formatting_noise_are_unchanged() -> None:
    old = "Alpha risk about supply of battery cells.\nBeta risk about intense market competition."
    new = "Beta risk about  intense market competition.\nALPHA risk about supply of battery cells."
    diff = diff_sections("risk_factors", old, new)
    assert diff.unchanged == 2 and diff.novelty_score == 0.0


def test_scary_but_pre_existing_language_has_no_novelty() -> None:
    """Novelty, not hype: alarming words that were already there contribute nothing."""
    scary = "We may face catastrophic litigation, bankruptcy, fraud and material adverse effects."
    calm = "We opened a second distribution warehouse near the Rotterdam harbour during spring."
    diff = diff_sections("risk_factors", scary, f"{scary}\n{calm}")
    assert [c.text for c in diff.added] == [calm]
    assert diff.added[0].novelty == pytest.approx(1.0)
    assert diff.unchanged == 1


def test_duplicate_paragraphs_are_matched_one_for_one() -> None:
    para = "This identical paragraph appears more than once here."
    diff = diff_sections("risk_factors", para, f"{para}\n{para}")
    assert diff.unchanged == 1 and len(diff.added) == 1
    assert diff.added[0].novel_terms == ()


def test_empty_sides() -> None:
    para = "A brand new paragraph with several meaningful words."
    assert len(diff_sections("mdna", "", para).added) == 1
    assert len(diff_sections("mdna", para, "").removed) == 1
    assert diff_sections("mdna", "", "").novelty_score == 0.0


def test_diff_is_deterministic() -> None:
    old, new = load(Q2)[sections.MDNA], load(Q3)[sections.MDNA]
    assert diff_sections("mdna", old, new) == diff_sections("mdna", old, new)


def test_tokenizer_and_paragraph_filter() -> None:
    assert tokenize("Rule 10b5-1: revenue rose 12.5% to $1,250.3 million (U.S.)") == [
        "rule", "10b5-1", "revenue", "rose", "12.5%", "to", "1,250.3", "million", "u.s",
    ]  # fmt: skip
    assert split_paragraphs("23\nTable of Contents\nThis line has enough words to keep.") == [
        "This line has enough words to keep."
    ]


def test_word_segments_round_trip() -> None:
    segments = word_segments("the quick brown fox", "the slow brown fox jumps")
    assert segments == (
        ("equal", "the"), ("delete", "quick"), ("insert", "slow"), ("equal", "brown fox"), ("insert", "jumps"),
    )  # fmt: skip
