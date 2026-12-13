"""Pronunciation fixes: which text is replaced, with what, and which is left alone."""

from __future__ import annotations

import pytest

from genetics_audio.lexicon import Lexicon, load_lexicon

LETTER_A = "[A](/ˈA/)"


def lex(say: dict | None = None, phonemes: dict | None = None) -> Lexicon:
    return Lexicon(say=say or {}, phonemes=phonemes or {})


# Matching rules


def test_say_entry_replaces_whole_word():
    assert lex(say={"SNP": "snip"}).apply("One SNP differs.") == "One snip differs."


def test_matching_is_case_sensitive():
    assert lex(say={"TET": "Tet"}).apply("tet and Tet stay.") == "tet and Tet stay."


def test_term_does_not_match_inside_a_longer_word():
    lexicon = lex(say={"TET": "Tet"})

    assert lexicon.apply("TET2 and TETs and xTET") == "TET2 and TETs and xTET"


def test_term_matches_before_a_hyphen():
    assert lex(say={"TET": "Tet"}).apply("TET-mediated change") == "Tet-mediated change"


def test_term_matches_next_to_punctuation():
    assert lex(say={"TET": "Tet"}).apply("(TET), TET. TET!") == "(Tet), Tet. Tet!"


def test_longer_term_wins_over_a_shorter_one_it_contains():
    lexicon = lex(say={"Myc": "mick", "c-Myc": "see mick"})

    assert lexicon.apply("c-Myc binds; Myc too.") == "see mick binds; mick too."


def test_longest_term_wins_regardless_of_table():
    lexicon = lex(say={"methylcytosine": "methyl cytosine"}, phonemes={"5-methylcytosine": "fˈIv"})

    assert lexicon.apply("5-methylcytosine") == "[5-methylcytosine](/fˈIv/)"


def test_lower_case_say_entry_also_matches_capitalised():
    lexicon = lex(say={"deacetylase": "dee-acetylase"})

    assert lexicon.apply("Deacetylase is a deacetylase.") == "Dee-acetylase is a dee-acetylase."


def test_lower_case_phoneme_entry_also_matches_capitalised():
    lexicon = lex(phonemes={"trisomy": "tɹˈIsOmi"})

    assert lexicon.apply("Trisomy and trisomy") == "[Trisomy](/tɹˈIsOmi/) and [trisomy](/tɹˈIsOmi/)"


def test_explicit_capitalised_entry_is_not_overridden_by_lower_case_entry():
    lexicon = lex(say={"nanog": "nan-og", "Nanog": "NAN-og"})

    assert lexicon.apply("Nanog nanog") == "NAN-og nan-og"


def test_upper_case_entry_does_not_match_lower_case_text():
    assert lex(say={"SNP": "snip"}).apply("snp") == "snp"


def test_phoneme_entry_uses_kokoro_bracket_form():
    assert lex(phonemes={"Xist": "ɪɡzˈɪst"}).apply("The Xist gene.") == "The [Xist](/ɪɡzˈɪst/) gene."


def test_regex_characters_in_terms_are_literal():
    lexicon = lex(say={"C.elegans": "see elegans"})

    assert lexicon.apply("CXelegans C.elegans") == "CXelegans see elegans"


def test_empty_lexicon_leaves_text_unchanged():
    assert lex().apply("Plain text, nothing to do.") == "Plain text, nothing to do."


# Possessives


@pytest.mark.parametrize(
    "ipa, sound",
    [
        ("ʤˈiwɑs", "ᵻz"),  # ends in s: hissing
        ("ɪɡzˈɪʃ", "ᵻz"),  # ends in ʃ: hissing
        ("bæʤ", "ᵻz"),  # ends in ʤ: hissing
        ("ɪɡzˈɪst", "s"),  # ends in t: voiceless
        ("bˈæk", "s"),
        ("ɹˈIf", "s"),
        ("nˈænɑɡ", "z"),  # ends in ɡ: voiced
        ("ˈælu", "z"),  # ends in a vowel
    ],
)
def test_possessive_of_phoneme_entry_goes_inside_the_brackets(ipa, sound):
    assert lex(phonemes={"Term": ipa}).apply("The Term's role.") == f"The [Term's](/{ipa}{sound}/) role."


def test_possessive_with_curly_apostrophe_is_handled():
    assert lex(phonemes={"Xist": "ɪɡzˈɪst"}).apply("Xist’s role") == "[Xist’s](/ɪɡzˈɪsts/) role"


def test_possessive_after_say_entry_keeps_the_apostrophe_s():
    assert lex(say={"TET": "Tet"}).apply("TET's role") == "Tet's role"


def test_possessive_of_capitalised_lower_case_phoneme_entry():
    lexicon = lex(phonemes={"trisomy": "tɹˈIsOmi"})

    assert lexicon.apply("Trisomy's effect") == "[Trisomy's](/tɹˈIsOmiz/) effect"


# The letter A


def test_mid_sentence_capital_a_becomes_the_letter_name():
    assert lex().apply("the A allele") == f"the {LETTER_A} allele"


def test_listed_bases_are_read_as_letters():
    assert lex().apply("the bases A, T, G and C") == f"the bases {LETTER_A}, T, G and C"


@pytest.mark.parametrize("text", ["A gene is read.", "It ends. A gene starts.", "Why? A gene.", "Stop!  A gene."])
def test_sentence_initial_a_is_left_as_the_article(text):
    assert lex().apply(text) == text


@pytest.mark.parametrize("text", ["the poly-A tail", "an A-to-G change", "ATG", "the AB group"])
def test_a_inside_a_word_or_hyphenated_term_is_untouched(text):
    assert lex().apply(text) == text


def test_already_bracketed_a_is_untouched():
    text = f"the {LETTER_A} allele"

    assert lex().apply(text) == text


def test_a_inside_phoneme_replacements_is_not_marked_again():
    lexicon = lex(phonemes={"ABO": "ˌAbˌiˈO", "Reiji": "ɹˈAʤi"})

    assert lexicon.apply("the ABO system, Reiji said") == "the [ABO](/ˌAbˌiˈO/) system, [Reiji](/ɹˈAʤi/) said"


# load_lexicon


def test_missing_lexicon_file_means_no_replacements(tmp_path):
    lexicon = load_lexicon(tmp_path / "absent.toml")

    assert lexicon == Lexicon(say={}, phonemes={})
    assert lexicon.apply("TET") == "TET"


def test_load_lexicon_reads_both_tables(tmp_path):
    path = tmp_path / "lexicon.toml"
    path.write_text('[say]\n"TET" = "Tet"\n\n[phonemes]\n"Xist" = "ɪɡzˈɪst"\n', encoding="utf-8")

    lexicon = load_lexicon(path)

    assert lexicon.apply("TET Xist") == "Tet [Xist](/ɪɡzˈɪst/)"


def test_lexicon_file_with_only_one_table_loads(tmp_path):
    path = tmp_path / "lexicon.toml"
    path.write_text('[phonemes]\n"Xist" = "ɪɡzˈɪst"\n', encoding="utf-8")

    assert load_lexicon(path).say == {}


def test_possessive_letter_a_keeps_the_possessive_inside_the_phonemes():
    assert Lexicon(say={}, phonemes={}).apply("Count the A's in it.") == "Count the [A's](/ˈAz/) in it."


def test_term_in_both_tables_uses_phonemes_when_capitalised_too():
    lexicon = Lexicon(say={"ligase": "lie-gase"}, phonemes={"ligase": "lˈIɡAz"})

    assert lexicon.apply("Ligase and ligase.") == "[Ligase](/lˈIɡAz/) and [ligase](/lˈIɡAz/)."
