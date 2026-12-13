# Genetics by Ear: Short Course

A 26-episode audio course in genetics, about three hours long, ordered for understanding rather than by history. It
starts with DNA and ends with epigenetics, the Yamanaka factors and partial reprogramming.

It is the half-length version of [Genetics by Ear](https://github.com/dicksonsam/genetics-audio-course): the same
26 topics with the same numbers and the same concepts, in less depth, and written to be livelier, with each episode
built around real cases and experiments. The full course's fact-checked scripts were the source. The code started as
a copy of the full course's; the two projects are independent.

- Listen: https://dicksonsam.github.io/genetics-audio-course-short/
- Podcast feed (add by URL in a podcast app): https://dicksonsam.github.io/genetics-audio-course-short/feed.xml

The episode scripts are Markdown files in `episodes/`. A local [Kokoro](https://github.com/hexgrad/kokoro)
installation reads them aloud, and a small build step produces a phone-friendly web player and a podcast feed,
published with GitHub Pages.

## Setup

Requires macOS (the build encodes audio with `afconvert`), Python 3.11 or later, Node 20 or later for the player
tests, and Kokoro installed at `~/Applications/Kokoro` (or set `KOKORO_ROOT`). Kokoro runs offline in its own
virtual environment; this project only calls its interpreter.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

## Usage

```sh
python -m genetics_audio check     # script problems: missing files, length, characters the voice cannot read
python -m genetics_audio terms     # how the voice will pronounce unusual terms (phonemes)
python -m genetics_audio render    # synthesise episodes whose text changed (about a minute each)
python -m genetics_audio render 7 12 --force
python -m genetics_audio build     # assemble the site in build/site
python -m genetics_audio publish   # build, then replace the gh-pages branch with the site
```

`publish` replaces the live site and feed. It refuses to run if any episode is missing or its audio is older than
its script, because podcast apps drop episodes that disappear from a feed; `--allow-partial` overrides that.

To preview the player locally: `python -m http.server -d build/site 8000` and open http://localhost:8000.

### Changing an episode

Edit the file in `episodes/`, following `docs/writing-guide.md`. Run `check`, then `render` and `publish`. Only the
changed episode is rendered again.

### Fixing a pronunciation

Run `terms`, find the term, and add an entry to `lexicon.toml`: a respelling under `[say]`, or a phoneme string
under `[phonemes]`. Run `terms` again to confirm, then `render`.

### Checking the audio

`tools/verify_audio.py` transcribes the rendered audio with Whisper and compares it with the scripts. It reports
passages the voice dropped or garbled and words a recogniser hears differently, which is the practical way to check
three hours of audio without listening to all of it. It needs mlx-whisper in a separate environment; the file's
docstring has the commands. Expect about 99 percent of script words to be heard; most differences are spelling
variants and Whisper's own mishearing of rare terms.

### Changing the voice

Edit `[voice]` in `course.toml`. Kokoro's voices are listed in its own README. Every episode is rendered again.

## Testing

```sh
pytest                      # the build tool
node --test                 # the player's playback and progress rules
```

## Layout

- `course.toml`: episode order, titles, descriptions, voice
- `episodes/`: the scripts, which are also the transcripts
- `lexicon.toml`: pronunciation fixes
- `src/genetics_audio/`: the build tool
- `web/`: the player (static files, no dependencies)
- `docs/syllabus.md`, `docs/writing-guide.md`: what each episode covers and how scripts are written
- `docs/architecture.md`: how the pieces fit together
