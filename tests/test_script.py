"""Script parsing, the spoken plan, the transcript and the lint rules."""

from __future__ import annotations

import pytest

from genetics_audio.script import (
    MAX_WORDS,
    MIN_WORDS,
    PAUSE_AFTER_INTRO,
    PAUSE_AT_END,
    PAUSE_AT_SECTION,
    PAUSE_BETWEEN_PARAGRAPHS,
    Block,
    lint,
    parse_script,
    spoken_segments,
    transcript_html,
)


def _words(n: int) -> str:
    return " ".join(["word"] * n)


def _clean_blocks(words: int = MIN_WORDS, headings: int = 3) -> list[Block]:
    """A script that passes lint apart from whatever the test changes."""
    blocks = [Block("heading", f"Section {i}") for i in range(headings)]
    return blocks + [Block("paragraph", _words(words))]


# parse_script


def test_parse_script_separates_headings_and_paragraphs():
    blocks = parse_script("# Title\n\nFirst paragraph.\n\n## Section\n\nSecond paragraph.\n")

    assert blocks == [
        Block("heading", "Title"),
        Block("paragraph", "First paragraph."),
        Block("heading", "Section"),
        Block("paragraph", "Second paragraph."),
    ]


def test_parse_script_joins_wrapped_lines_into_one_paragraph():
    blocks = parse_script("A paragraph wrapped\n  over three\nlines.\n")

    assert blocks == [Block("paragraph", "A paragraph wrapped over three lines.")]


def test_parse_script_splits_a_heading_directly_above_a_paragraph():
    blocks = parse_script("Before.\n## Heading\nAfter.")

    assert blocks == [Block("paragraph", "Before."), Block("heading", "Heading"), Block("paragraph", "After.")]


def test_parse_script_treats_whitespace_only_lines_as_blank():
    blocks = parse_script("\n\nOne.\n   \t\nTwo.\n\n\n")

    assert blocks == [Block("paragraph", "One."), Block("paragraph", "Two.")]


def test_parse_script_of_empty_text_is_empty():
    assert parse_script("") == []
    assert parse_script("\n  \n") == []


# spoken_segments


def test_spoken_segments_start_with_episode_number_and_title():
    segments = spoken_segments(7, "Mutations", [Block("paragraph", "Text.")])

    assert segments[0].text == "Episode 7. Mutations."
    assert segments[0].pause_after == PAUSE_AFTER_INTRO


@pytest.mark.parametrize("title", ["Why sex?", "Done!", "The end."])
def test_spoken_title_ending_in_punctuation_gets_no_extra_full_stop(title):
    segments = spoken_segments(1, title, [Block("paragraph", "Text.")])

    assert segments[0].text == f"Episode 1. {title}"


def test_headings_are_not_spoken():
    blocks = parse_script("## Secret heading\n\nSpoken text.\n")

    texts = [s.text for s in spoken_segments(1, "T", blocks)]

    assert not any("Secret heading" in t for t in texts)
    assert texts[1:] == ["Spoken text."]


def test_pauses_are_longer_before_a_heading_and_at_the_end():
    blocks = parse_script("## A\n\nOne.\n\nTwo.\n\n## B\n\nThree.\n\nFour.\n")

    segments = spoken_segments(1, "T", blocks)

    assert [(s.text, s.pause_after) for s in segments[1:]] == [
        ("One.", PAUSE_BETWEEN_PARAGRAPHS),
        ("Two.", PAUSE_AT_SECTION),
        ("Three.", PAUSE_BETWEEN_PARAGRAPHS),
        ("Four.", PAUSE_AT_END),
    ]
    assert PAUSE_BETWEEN_PARAGRAPHS < PAUSE_AT_SECTION


def test_last_paragraph_gets_closing_pause_even_if_a_heading_follows_it():
    blocks = parse_script("One.\n\nTwo.\n\n## Trailing heading\n")

    segments = spoken_segments(1, "T", blocks)

    assert segments[-1].text == "Two."
    assert segments[-1].pause_after == PAUSE_AT_END


def test_script_with_no_paragraphs_cannot_be_spoken():
    with pytest.raises(ValueError, match="no paragraphs"):
        spoken_segments(4, "T", parse_script("## Only\n\n## Headings\n"))


# transcript_html


def test_transcript_html_marks_headings_and_paragraphs_and_escapes_text():
    html = transcript_html([Block("heading", "A & B"), Block("paragraph", '<script>"x"</script>')])

    assert html == "<h3>A &amp; B</h3>\n<p>&lt;script&gt;&quot;x&quot;&lt;/script&gt;</p>\n"


# lint


def test_clean_script_has_no_problems():
    assert lint(_clean_blocks()) == []


@pytest.mark.parametrize("words", [MIN_WORDS, MAX_WORDS])
def test_word_count_bounds_are_inclusive(words):
    assert lint(_clean_blocks(words=words)) == []


@pytest.mark.parametrize("words", [MIN_WORDS - 1, MAX_WORDS + 1])
def test_word_count_outside_bounds_is_reported(words):
    problems = lint(_clean_blocks(words=words))

    assert problems == [f"{words} words; expected {MIN_WORDS} to {MAX_WORDS}"]


def test_headings_do_not_count_as_words():
    blocks = _clean_blocks(words=MIN_WORDS - 1) + [Block("heading", "extra words here")]

    assert any("words; expected" in p for p in lint(blocks))


def test_fewer_than_three_headings_is_reported():
    assert lint(_clean_blocks(headings=2)) == ["2 headings; expected at least 3"]


@pytest.mark.parametrize("char", list("()[]*_%→′µ&=/`"))
def test_forbidden_characters_in_paragraphs_are_reported(char):
    blocks = _clean_blocks()
    blocks[-1] = Block("paragraph", blocks[-1].text + f" x{char}y")

    problems = lint(blocks)

    assert len(problems) == 1
    assert problems[0].startswith(f"'{char}' (")


def test_forbidden_characters_in_headings_are_allowed():
    blocks = _clean_blocks()
    blocks[0] = Block("heading", "Cause & effect (part 1)")

    assert lint(blocks) == []


@pytest.mark.parametrize("text", ["for e.g. this", "that is, i.e., this", "and so on etc.", "red vs blue", "red vs. blue"])
def test_abbreviations_are_reported(text):
    blocks = _clean_blocks(words=MIN_WORDS - len(text.split())) + [Block("paragraph", text)]

    problems = lint(blocks)

    assert len(problems) == 1 and problems[0].startswith("abbreviation")


@pytest.mark.parametrize("text", ["versus", "the vsx gene", "egg", "ie"])
def test_words_resembling_abbreviations_are_not_reported(text):
    blocks = _clean_blocks(words=MIN_WORDS - len(text.split())) + [Block("paragraph", text)]

    assert lint(blocks) == []


@pytest.mark.parametrize("text", ["- first item", "1. first item", "12. twelfth item"])
def test_list_items_are_reported(text):
    blocks = _clean_blocks(words=MIN_WORDS - len(text.split())) + [Block("paragraph", text)]

    problems = lint(blocks)

    assert len(problems) == 1 and problems[0].startswith("list item")


def test_hyphen_inside_a_paragraph_is_not_a_list_item():
    text = "a well-known gene - and another"
    blocks = _clean_blocks(words=MIN_WORDS - len(text.split())) + [Block("paragraph", text)]

    assert lint(blocks) == []


def test_paragraph_opening_with_a_year_is_not_a_list_item():
    text = "1953. Two papers appeared that year"
    blocks = _clean_blocks(words=MIN_WORDS - len(text.split())) + [Block("paragraph", text)]

    assert lint(blocks) == []
