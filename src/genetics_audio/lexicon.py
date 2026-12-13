"""
Pronunciation fixes applied to text just before it is synthesised.

Scripts keep the standard written form of a term ("TET", "Xist") because they double as transcripts. The lexicon
replaces a term the voice gets wrong with either a respelling or an explicit phoneme string, in one place, so every
episode says it the same way.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Lexicon:
    """Whole-term replacements: `say` maps a term to a respelling, `phonemes` to a Kokoro phoneme string."""

    say: dict[str, str]
    phonemes: dict[str, str]

    def apply(self, text: str) -> str:
        """
        Replaces each listed term where it stands as a whole word. Matching is case-sensitive ("TET" the enzyme,
        not "tet"), and a term does not match inside a longer name: "TET" leaves "TET2" alone unless "TET2" is
        listed itself, but it does match in "TET-mediated". Longer terms are tried first so "c-Myc" wins over
        "Myc". A term listed in lower case also matches capitalised, as at the start of a sentence.

        The capital letter A standing alone inside a sentence is then marked as the letter name ("the A allele",
        "A, T, G and C"), because the voice would otherwise read it as the article.
        """
        say = dict(self.say)
        ipa = dict(self.phonemes)
        for table in (ipa, say):  # phonemes first, so a term listed in both uses its phonemes when capitalised too
            for term, value in list(table.items()):
                capitalised = term[:1].upper() + term[1:]
                if term[:1].islower() and capitalised not in say and capitalised not in ipa:
                    table[capitalised] = value[:1].upper() + value[1:] if table is say else value
        if say or ipa:
            alternatives = "|".join(re.escape(term) for term in sorted({*say, *ipa}, key=len, reverse=True))
            pattern = re.compile(rf"(?<!\w)({alternatives})(['’]s)?(?!\w)")

            def replace(match: re.Match[str]) -> str:
                term, possessive = match.group(1), match.group(2) or ""
                if term in ipa:
                    # Kokoro reads [text](/phonemes/) as "pronounce text with exactly these phonemes". A
                    # possessive goes inside, or the voice would say the "s" as a separate word.
                    sounds = ipa[term] + (_possessive_sound(ipa[term]) if possessive else "")
                    return f"[{term}{possessive}](/{sounds}/)"
                return say[term] + possessive

            text = pattern.sub(replace, text)
        return _LETTER_A.sub(_letter_a, text)


# A lone capital A, not part of a hyphenated word ("poly-A" is already read correctly) and not already inside
# a [text](/phonemes/) replacement.
_LETTER_A = re.compile(r"(?<![\w\[-])A(['’]s)?(?![\w\]-])")
_SENTENCE_START = re.compile(r"(?:^|[.!?]\s+)$")


def _possessive_sound(ipa: str) -> str:
    """The sound a possessive adds: "iz" after a hissing sound, "s" after a voiceless one, otherwise "z"."""
    last = ipa[-1]
    if last in "szʃʒʧʤ":
        return "ᵻz"
    return "s" if last in "ptkfθ" else "z"


def _letter_a(match: re.Match[str]) -> str:
    """The letter-name form of a mid-sentence "A"; a sentence-initial "A" is left alone as the article."""
    if _SENTENCE_START.search(match.string[: match.start()]):
        return match.group(0)
    return "[A's](/ˈAz/)" if match.group(1) else "[A](/ˈA/)"


def load_lexicon(path: Path) -> Lexicon:
    """Reads lexicon.toml. A missing file means no replacements."""
    if not path.is_file():
        return Lexicon(say={}, phonemes={})
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    return Lexicon(say=dict(data.get("say", {})), phonemes=dict(data.get("phonemes", {})))
