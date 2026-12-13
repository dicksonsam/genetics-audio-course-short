# Writing guide for episode scripts

Each episode is a Markdown file in `episodes/`, named `<two-digit number>-<slug>.md` using the number and slug from
`course.toml`. A text-to-speech voice reads it aloud, and the same text is shown as the transcript.

This is the short version of the full course in `../genetics-audio-course`. Episode N here covers the same concepts
as episode N there, in half the words. The full course's scripts are fact-checked and are the main source: condense
from them, and fact-check anything new you add.

## The listener

An adult who remembers school biology roughly. They are listening on a phone, often while walking, and cannot see a
diagram or re-read a sentence. They want to understand genetics properly, up to current work on epigenetic
reprogramming. They found the full course accurate but dry: it read like a well-organised textbook. This version
must be more interesting to listen to without being simplified. Keep the technical terms and the real mechanisms.

## Length

1,000 to 1,150 words per episode, about seven minutes at the voice's speed. Aim for about 1,080: a
1,200-word pilot ran 8 minutes. `python -m genetics_audio check` reports the count.

## Coverage

`docs/syllabus.md` lists the concepts each episode must cover. Every concept in the episode's outline is named and
explained, if only in a sentence or two. What is cut is depth: secondary examples, extra mechanism steps, most
numbers, side issues and names the listener will not meet again. When something must go, keep the idea and drop
the detail. Uncertainty flags in Parts 5 and 6 are not detail: keep "shown in mice, not people" and "disputed".

## What makes it interesting

Interest comes from content, not from adjectives. Use these:

- Open with something concrete in the first few sentences: a person, a case, an experiment, an observation or a
  puzzle that the episode then explains. Not a definition and not a summary of what is coming.
- Use real stories where they carry a concept: who saw something odd, what they expected, what they found, what it
  showed. Keep each story to a paragraph and tie it to the idea. Stories may come from any period; the course
  order stays the order of understanding.
- Pose a real question and let it sit for a sentence before answering it. Let the listener try to work it out.
- Prefer one vivid, specific example to three general ones. Specific beats abstract: "a girl who walks and babbles
  at one, then loses her words by two" rather than "a developmental disorder".
- Show the stakes: what the idea explains about the listener's own body, a disease, a medicine, a familiar
  observation.
- Point out what is surprising, where the surprise is real: the counterintuitive result, the wrong assumption
  everyone held, the thing that should not work but does.
- Vary sentence length. Use "it" and "this" where the reference is clear; do not repeat the subject noun in every
  sentence. Avoid the textbook pattern of "X is Y. X does Z. X is found in W."
- Connect episodes: call back to earlier stories and examples, and end with a question the next episode answers.

## What it must not be

- Mannered. No decorative metaphor or flourish, no hype words ("fascinating", "incredible", "remarkable",
  "journey", "unlock", "the secret of", "mind-blowing"), no cliffhanger theatrics. Say things directly.
- Dumbed down. Do not replace a mechanism with a vague gesture. Do not use an analogy that is wrong in a way that
  matters; when you use an analogy, say where it stops working.
- Chatty. No greetings, sign-offs, "welcome back", "in this episode we will", "thanks for listening", jokes, or a
  narrator persona with opinions. Address the listener as "you" where natural.

## File format

- Body text only. Do not write the episode title or number: the renderer speaks "Episode N. Title." before the text.
- Two to four `## ` section headings. Headings appear in the transcript but are NOT spoken, so the text must read
  correctly without them.
- The last section is `## Recap`: two to four sentences restating the main points, then one sentence, usually a
  question, pointing to the next episode. The final episode ends with a short course summary instead.
- Plain paragraphs separated by blank lines. No lists, tables, bold, italics, links, footnotes, block quotes or code.

## Writing for the ear

- Mostly short and medium sentences. No nested clauses that make the listener hold a thought.
- Define every new term in the sentence where it first appears, then keep using the same term.
- Use a term from an earlier episode freely, with a few words of reminder the first time it reappears. Do not use a
  term from a later episode without defining it.
- Few numbers, rounded, and only when they help.
- Describe structures in words in a fixed order, since there is no picture.

## Text the voice can read

- No symbols: write "percent", "five-prime end", "to" instead of an arrow or dash range.
- No parentheses or square brackets. No abbreviations such as "e.g.", "i.e.", "etc.", "vs".
- Write numbers as words, except four-digit years ("2006") and names that contain digits ("Oct4", "H3K27me3").
- Write gene, protein and technique names in their standard form ("mRNA", "CRISPR", "DNMT1"). Pronunciation is fixed
  centrally in `lexicon.toml`, so do not respell names phonetically.
- Prefer the spoken-out name where one exists: "messenger RNA" on first use and "mRNA" afterwards, "microRNA" rather
  than "miRNA".
- Avoid sentences where a homograph could be read the wrong way. The voice has said "read" as "red" and has stressed
  the verbs "separate" and "project" like the nouns. Rephrase ("can read" works; "Methods read" did not).
- British spelling.

## Accuracy

- State only what is well established, and say plainly when something is uncertain, disputed or preliminary.
  Separate "shown in mice" from "shown in people", and "one study" from "replicated".
- Stories must be true in their details: names, years, places and what was found. Do not embellish. If a popular
  version of a story is doubtful, leave out the doubtful part.
- Do not invent figures. If you are not sure of a number, give the order of magnitude or leave it out.
- Knowledge is current to 2026. For fast-moving topics say "as of 2026".
