"""Command line: check scripts, inspect pronunciation, render audio, build the site, publish it."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .course import Course, Episode, load_course, missing_scripts
from .lexicon import Lexicon, load_lexicon
from .publish import publish
from .render import EpisodePlan, is_current, phonemes, plan_episode, render
from .script import lint, parse_script, word_count
from .site import build_site

# Tokens whose pronunciation is worth checking: anything with a digit, an inner capital, or all capitals.
_UNUSUAL = re.compile(r"\b(?=\w*(?:\d|[a-z][A-Z]|[A-Z]{2}))[\w-]+\b")


def default_root() -> Path:
    """The project folder: the current directory if it holds course.toml, otherwise the source checkout."""
    cwd = Path.cwd()
    return cwd if (cwd / "course.toml").is_file() else Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    """Entry point. Returns the process exit status. `root` is the project folder (tests pass a temporary one)."""
    parser = argparse.ArgumentParser(prog="genetics_audio", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="report script problems: missing files, length, unreadable characters")
    commands.add_parser("terms", help="print how the voice will pronounce unusual terms in the scripts")
    render_parser = commands.add_parser("render", help="synthesise audio for episodes whose text has changed")
    render_parser.add_argument("episodes", nargs="*", type=int, help="episode numbers (default: all)")
    render_parser.add_argument("--workers", type=int, default=3, help="parallel Kokoro processes")
    render_parser.add_argument("--force", action="store_true", help="render even if the audio is current")
    commands.add_parser("build", help="assemble the site in build/site")
    publish_parser = commands.add_parser("publish", help="build the site and push it to the gh-pages branch")
    publish_parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="publish even if some episodes are missing or their audio is older than the script",
    )
    args = parser.parse_args(argv)

    root = root if root is not None else default_root()
    course = load_course(root)
    handler = {"check": check, "terms": terms, "render": run_render, "build": run_build, "publish": run_publish}
    return handler[args.command](course, root, args)


def check(course: Course, root: Path, args: argparse.Namespace) -> int:
    """Lints every script. Exit status 1 if any script is missing or has problems."""
    bad = 0
    for episode in course.episodes:
        if not episode.path.is_file():
            print(f"{episode.stem}: MISSING")
            bad += 1
            continue
        blocks = parse_script(episode.path.read_text(encoding="utf-8"))
        problems = lint(blocks)
        print(f"{episode.stem}: {word_count(blocks)} words" + ("" if not problems else f", {len(problems)} problems"))
        for problem in problems:
            print(f"    {problem}")
        bad += bool(problems)
    return 1 if bad else 0


def terms(course: Course, root: Path, args: argparse.Namespace) -> int:
    """
    Lists each unusual term found in the scripts with the phonemes Kokoro will speak for it, after the lexicon has
    been applied. Read the list, and add a lexicon entry for anything that is wrong.
    """
    lexicon = load_lexicon(root / "lexicon.toml")
    found: dict[str, int] = {}
    for episode in _written(course):
        text = episode.path.read_text(encoding="utf-8")
        for token in _UNUSUAL.findall(text):
            if not re.fullmatch(r"\d{4}", token):
                found[token] = found.get(token, 0) + 1
    spoken = {term: lexicon.apply(term) for term in found}
    heard = phonemes(sorted(set(spoken.values())))
    for term in sorted(found, key=str.lower):
        via = "" if spoken[term] == term else f"  (lexicon: {spoken[term]})"
        print(f"{term:24s} x{found[term]:<4d} {heard.get(spoken[term], '?')}{via}")
    return 0


def run_render(course: Course, root: Path, args: argparse.Namespace) -> int:
    """Renders the selected episodes that are out of date. Exit status 1 if any failed or could not be planned."""
    audio_dir = root / "build" / "audio"
    written = _written(course)
    unknown = sorted(set(args.episodes) - {e.number for e in written})
    if unknown:
        print(f"no script for episode(s): {', '.join(map(str, unknown))}")
        return 1
    selected = [e for e in written if not args.episodes or e.number in args.episodes]
    plans, unplannable = _plans(course, selected, load_lexicon(root / "lexicon.toml"))
    todo = [plan for plan in plans if args.force or not is_current(audio_dir, plan)]
    print(f"{len(todo)} of {len(plans)} episodes to render")
    try:
        failed = render(course, todo, audio_dir, workers=args.workers)
    except FileNotFoundError as error:  # Kokoro is not installed where expected
        print(f"cannot render: {error}")
        return 1
    for stem in failed:
        print(f"failed: {stem}")
    return 1 if failed or unplannable else 0


def run_build(course: Course, root: Path, args: argparse.Namespace) -> int:
    """Builds the site. Always exits 0: a partial site is a valid preview."""
    build(course, root)
    return 0


def build(course: Course, root: Path) -> tuple[int, int]:
    """
    Builds the site and reports episodes left out, and episodes whose audio was rendered from text that has since
    changed. Returns (episodes included with current audio, episodes with a problem).
    """
    audio_dir = root / "build" / "audio"
    site_dir = root / "build" / "site"
    result = build_site(course, audio_dir, root / "web", site_dir)
    print(f"built {site_dir} with {len(result.included)} of {len(course.episodes)} episodes")
    for episode in result.missing_audio:
        print(f"  no audio yet: {episode.stem}")
    plans, unplannable = _plans(course, result.included, load_lexicon(root / "lexicon.toml"))
    stale = [plan.episode for plan in plans if not is_current(audio_dir, plan)]
    for episode in stale:
        print(f"  audio is older than the script (run render): {episode.stem}")
    problems = len(result.missing_audio) + len(stale) + len(unplannable)
    return len(result.included) - len(stale) - len(unplannable), problems


def run_publish(course: Course, root: Path, args: argparse.Namespace) -> int:
    """
    Builds, then pushes the site to gh-pages. Publishing replaces the live site and feed, and podcast apps drop
    episodes that disappear from a feed, so an incomplete or out-of-date build is refused unless --allow-partial
    is given, and an empty one is always refused.
    """
    good, problems = build(course, root)
    if good == 0:
        print("not published: the build has no episodes with current audio")
        return 1
    if problems and not args.allow_partial:
        print("not published: some episodes are missing or out of date (see above); use --allow-partial to override")
        return 1
    url = publish(root / "build" / "site", root)
    print(f"published to {url} (branch gh-pages); site: {course.base_url}")
    return 0


def _written(course: Course) -> list[Episode]:
    """Episodes that have a script file."""
    absent = {e.number for e in missing_scripts(course)}
    return [e for e in course.episodes if e.number not in absent]


def _plans(course: Course, episodes: list[Episode], lexicon: Lexicon) -> tuple[list[EpisodePlan], list[Episode]]:
    """Plans each episode. A script that cannot be planned (for example, headings only) is reported and skipped,
    so one unfinished file does not stop the others."""
    plans: list[EpisodePlan] = []
    unplannable: list[Episode] = []
    for episode in episodes:
        try:
            plans.append(plan_episode(course, episode, lexicon))
        except (ValueError, OSError) as error:
            print(f"  cannot use {episode.stem}: {error}")
            unplannable.append(episode)
    return plans, unplannable


if __name__ == "__main__":
    sys.exit(main())
