"""Checks rendered audio against the scripts by transcribing it with Whisper and comparing the words.

It catches what cannot be seen in the text: a passage the voice dropped or garbled, and terms it mispronounces
badly enough that a speech recogniser hears something else. It is a screen, not proof: Whisper mishears rare
technical terms on its own account, so read the report and listen to anything that looks wrong.

Runs outside the project environment because it needs mlx-whisper (Apple silicon), which the build does not:

    python3 -m venv /tmp/whisper && /tmp/whisper/bin/pip install mlx-whisper
    /tmp/whisper/bin/python tools/verify_audio.py            # every rendered episode
    /tmp/whisper/bin/python tools/verify_audio.py 7 12       # chosen episodes

Transcripts are cached in build/transcripts/<stem>.<audio size>.txt, so only new audio is transcribed.
"""

from __future__ import annotations

import collections
import difflib
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "build" / "audio"
CACHE = ROOT / "build" / "transcripts"
MODEL = "mlx-community/whisper-small.en-mlx"

# A run of this many script words with no counterpart in the audio (or the reverse) is reported as a gap.
GAP_WORDS = 4

_NUMBER_WORDS = set(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion "
    "trillion first second third fourth fifth sixth seventh eighth ninth tenth half".split()
)


def normalise(text: str) -> list[str]:
    """
    Words reduced to a form in which the script and a transcript of it should agree: lower case, no punctuation,
    British and American spellings folded together, and every number replaced by '#', because Whisper writes
    "3 billion" where the script says "three billion".
    """
    text = text.lower().replace("’", "'")
    text = re.sub(r"[-–—/]", " ", text)
    words = []
    for raw in re.findall(r"[a-z0-9']+", text):
        word = raw.strip("'")
        if word.endswith("'s"):
            word = word[:-2]
        if not word:
            continue
        if word in _NUMBER_WORDS or any(ch.isdigit() for ch in word):
            if not words or words[-1] != "#":
                words.append("#")
            continue
        if word == "and" and words and words[-1] == "#":
            continue  # "two hundred and six"
        for old, new in (("ise", "ize"), ("isa", "iza"), ("isi", "izi"), ("our", "or"), ("ae", "e"), ("oe", "e"),
                         ("tre", "ter"), ("ll", "l"), ("ys", "yz"), ("ogue", "og"), ("mme", "m")):
            word = word.replace(old, new)
        words.append(word)
    return words


def script_words(path: Path) -> list[str]:
    """The spoken words of a script: paragraphs only, since headings are not read aloud."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return normalise(" ".join(lines))


def transcribe(audio: Path) -> str:
    """Whisper's transcript of an .m4a file, cached by the file's size."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{audio.stem}.{audio.stat().st_size}.txt"
    if cached.is_file():
        return cached.read_text(encoding="utf-8")
    import mlx_whisper
    import numpy as np

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", str(audio), str(wav)], check=True)
        with wave.open(str(wav)) as handle:
            samples = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(np.float32) / 32768
    text = mlx_whisper.transcribe(
        samples, path_or_hf_repo=MODEL, language="en", condition_on_previous_text=False
    )["text"]
    for stale in CACHE.glob(f"{audio.stem}.*.txt"):
        stale.unlink()
    cached.write_text(text, encoding="utf-8")
    return text


def compare(expected: list[str], heard: list[str]) -> tuple[float, list[str], list[tuple[str, str]]]:
    """Returns (share of script words heard in order, descriptions of gaps, short substitutions)."""
    matcher = difflib.SequenceMatcher(a=expected, b=heard, autojunk=False)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    gaps: list[str] = []
    swaps: list[tuple[str, str]] = []
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            continue
        missing, extra = expected[a0:a1], heard[b0:b1]
        if len(missing) >= GAP_WORDS or len(extra) >= GAP_WORDS:
            context = " ".join(expected[max(0, a0 - 4) : a0])
            gaps.append(f"after '{context}': script [{' '.join(missing)}] / audio [{' '.join(extra)}]")
        else:
            swaps.append((" ".join(missing), " ".join(extra)))
    return matched / max(1, len(expected)), gaps, swaps


def main(argv: list[str]) -> int:
    wanted = {int(n) for n in argv}
    all_swaps: collections.Counter[tuple[str, str]] = collections.Counter()
    worst = 1.0
    for script in sorted((ROOT / "episodes").glob("*.md")):
        number = int(script.stem[:2])
        audio = AUDIO / f"{script.stem}.m4a"
        if (wanted and number not in wanted) or not audio.is_file():
            continue
        # The renderer speaks "Episode N. Title." first; the transcript's opening words are skipped by alignment.
        share, gaps, swaps = compare(script_words(script), normalise(transcribe(audio)))
        worst = min(worst, share)
        print(f"{script.stem}: {share:.1%} of script words heard, {len(gaps)} gaps", flush=True)
        for gap in gaps:
            print(f"    {gap}")
        all_swaps.update(swaps)
    print("\nMost frequent differences (script -> heard), which point at pronunciation or at Whisper's spelling:")
    for (expected, heard), count in all_swaps.most_common(60):
        print(f"  {count:3d}  {expected or '(nothing)'} -> {heard or '(nothing)'}")
    return 0 if worst >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
