# Architecture

## Flow

```
course.toml + episodes/*.md + lexicon.toml
        │  script.py: parse, lint, plan spoken segments
        │  lexicon.py: replace terms the voice gets wrong
        ▼
render.py ──► kokoro_worker.py (Kokoro's interpreter) ──► WAV ──► afconvert ──► build/audio/<stem>.m4a + .json
        ▼
site.py + feed.py ──► build/site/ (player, audio, transcripts, episodes.json, feed.xml)
        ▼
publish.py ──► gh-pages branch ──► GitHub Pages
```

## Decisions

**A separate copy of the full course.** This project began as a copy of `genetics-audio-course` and shares no code
with it at run time, so either can change without breaking the other. Both sites are served from the same origin
(`dicksonsam.github.io`), which means they share `localStorage`; the player's storage key is therefore different
(`genetics-by-ear-short:v1`), or listening to one course would overwrite progress in the other. The colours, cover
and home-screen name also differ so the two are easy to tell apart.

**Scripts are the source; audio is a build product.** `main` holds text and code. Audio is rendered locally into
`build/` (ignored by git) and published to `gh-pages` as a single commit that is replaced on every publish. Keeping
audio history would add over a hundred megabytes per render for something that can be regenerated.

**One text, two uses.** An episode file is both what is spoken and the transcript. Headings are shown but not spoken;
they become longer pauses. Pronunciation fixes live in `lexicon.toml` and are applied only on the way to the voice, so
the transcript keeps standard spellings.

**Render only what changed.** Each episode's manifest stores a hash of exactly what was sent to the voice (segments
after the lexicon, voice settings, bitrate). `render` skips episodes whose hash matches. The decoder is seeded, so a
render is repeatable.

**Kokoro stays separate.** Synthesis runs in the Kokoro installation's own virtual environment through
`kokoro_worker.py`, which imports nothing from this package. The project's environment needs no machine-learning
dependencies, and the worker runs with network access disabled in Hugging Face's libraries, as Kokoro's launcher does.

**The player is static.** `web/` is plain HTML, CSS and three ES modules with no build step and no third-party
requests. `progress.js` holds the stored state and the decisions made from it. `player.js` holds the playback rules
(resume, save, finish, advance) and talks to the audio element through a small interface. Neither touches the DOM, so
both are tested in Node with a fake media element. `app.js` draws the page and forwards events. Progress is stored in
the browser's `localStorage`, so it is per browser and per device.

**Resume positions are confirmed, not assumed.** Safari on iOS can ignore a seek made before the audio is seekable.
The player keeps the resume position pending until the audio element reports being there, retries on each relevant
event, and saves no progress in the meantime, so a failed seek cannot overwrite the stored position with zero.

**Podcast feed.** `feed.xml` lets a podcast app handle downloads, lock-screen controls and position. The feed is
marked `serial` (play oldest first) and `block` (keep out of directories), and episode dates are one minute apart in
the past so apps order them correctly and none is hidden as future-dated. The page is marked `noindex`. The site is
public but meant to be reached by its URL.
