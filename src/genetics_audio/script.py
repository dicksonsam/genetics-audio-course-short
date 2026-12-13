"""Parses an episode script and turns it into what is spoken, what is shown, and a list of format problems."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

# Pauses in seconds. Headings are not spoken, so a longer pause is the only audible sign of a new section.
PAUSE_AFTER_INTRO = 0.9
PAUSE_BETWEEN_PARAGRAPHS = 0.55
PAUSE_AT_SECTION = 1.2
PAUSE_AT_END = 1.0

MIN_WORDS = 1000
MAX_WORDS = 1150


@dataclass(frozen=True)
class Block:
    """One block of a script: a section heading (shown, not spoken) or a paragraph (shown and spoken)."""

    kind: str  # "heading" or "paragraph"
    text: str


@dataclass(frozen=True)
class Segment:
    """A stretch of text to synthesise in one go, followed by a silence."""

    text: str
    pause_after: float


def parse_script(markdown: str) -> list[Block]:
    """
    Splits a script into headings and paragraphs. Blank lines separate blocks; a paragraph wrapped over several
    lines is joined into one line so the voice does not pause at the line breaks.
    """
    blocks: list[Block] = []
    for chunk in re.split(r"\n\s*\n", markdown.strip()):
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        paragraph: list[str] = []
        for line in lines:
            if line.startswith("#"):
                if paragraph:
                    blocks.append(Block("paragraph", " ".join(paragraph)))
                    paragraph = []
                blocks.append(Block("heading", line.lstrip("#").strip()))
            else:
                paragraph.append(line)
        if paragraph:
            blocks.append(Block("paragraph", " ".join(paragraph)))
    return blocks


def word_count(blocks: list[Block]) -> int:
    """Number of spoken words (paragraphs only)."""
    return sum(len(b.text.split()) for b in blocks if b.kind == "paragraph")


def spoken_segments(number: int, title: str, blocks: list[Block]) -> list[Segment]:
    """
    The audio plan for an episode: a spoken "Episode N. Title." line, then each paragraph. The pause after a
    paragraph is longer when a heading follows it, and the last paragraph gets a closing pause so the next episode
    does not start abruptly when a player runs on.
    """
    segments = [Segment(f"Episode {number}. {_as_sentence(title)}", PAUSE_AFTER_INTRO)]
    paragraphs_seen = 0
    for index, block in enumerate(blocks):
        if block.kind != "paragraph":
            continue
        paragraphs_seen += 1
        following = blocks[index + 1 :]
        if not any(b.kind == "paragraph" for b in following):
            pause = PAUSE_AT_END
        elif following[0].kind == "heading":
            pause = PAUSE_AT_SECTION
        else:
            pause = PAUSE_BETWEEN_PARAGRAPHS
        segments.append(Segment(block.text, pause))
    if paragraphs_seen == 0:
        raise ValueError(f"episode {number} has no paragraphs to speak")
    return segments


def _as_sentence(title: str) -> str:
    """A title ends with a full stop when spoken, so the voice drops its pitch before the first paragraph."""
    return title if title[-1] in ".?!" else title + "."


def transcript_html(blocks: list[Block]) -> str:
    """The transcript as an HTML fragment: headings as <h3>, paragraphs as <p>, all text escaped."""
    parts = []
    for block in blocks:
        tag = "h3" if block.kind == "heading" else "p"
        parts.append(f"<{tag}>{html.escape(block.text)}</{tag}>")
    return "\n".join(parts) + "\n"


# Characters a listener cannot hear or the voice reads badly. Each maps to the advice shown in the lint report.
_FORBIDDEN = {
    "(": "parentheses: put the aside in its own sentence",
    ")": "parentheses: put the aside in its own sentence",
    "[": "square brackets",
    "]": "square brackets",
    "*": "emphasis or list marker",
    "_": "emphasis marker",
    "%": "write 'percent'",
    "→": "arrow: write the relation in words",
    "′": "prime symbol: write 'five-prime'",
    "µ": "write the unit in words",
    "&": "write 'and'",
    "=": "write the relation in words",
    "/": "slash: write 'or' or 'per'",
    "`": "code formatting",
}
_ABBREVIATIONS = re.compile(r"\b(e\.g\.|i\.e\.|etc\.|vs\.?)(?=\s|$|[,;:])")
# One or two digits only, so a paragraph that opens with a year ("1953. Two papers...") is not taken for a list.
_LIST_ITEM = re.compile(r"^(-|\d{1,2}\.)\s")


def lint(blocks: list[Block]) -> list[str]:
    """
    Problems that would hurt the audio: wrong length, no headings or recap, characters the voice cannot read,
    abbreviations and list items. Returns human-readable messages; an empty list means the script is clean.
    """
    problems: list[str] = []
    words = word_count(blocks)
    if not MIN_WORDS <= words <= MAX_WORDS:
        problems.append(f"{words} words; expected {MIN_WORDS} to {MAX_WORDS}")
    headings = [b for b in blocks if b.kind == "heading"]
    if len(headings) < 3:
        problems.append(f"{len(headings)} headings; expected at least 3")
    for block in blocks:
        if block.kind != "paragraph":
            continue
        excerpt = block.text[:60]
        for char, advice in _FORBIDDEN.items():
            if char in block.text:
                problems.append(f"'{char}' ({advice}) in: {excerpt}...")
        match = _ABBREVIATIONS.search(block.text)
        if match:
            problems.append(f"abbreviation '{match.group(1)}' in: {excerpt}...")
        if _LIST_ITEM.match(block.text):
            problems.append(f"list item: {excerpt}...")
    return problems
