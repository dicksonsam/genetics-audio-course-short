"""Loads the course definition (course.toml) and locates each episode's script file."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


class CourseError(ValueError):
    """The course definition is inconsistent or an episode file is missing."""


@dataclass(frozen=True)
class Voice:
    """Text-to-speech settings shared by every episode."""

    name: str
    speed: float
    seed: int


@dataclass(frozen=True)
class Part:
    """A numbered group of consecutive episodes."""

    number: int
    title: str


@dataclass(frozen=True)
class Episode:
    """One episode's metadata. The narration text is read separately from `path`."""

    number: int
    part: int
    slug: str
    title: str
    description: str
    path: Path

    @property
    def stem(self) -> str:
        """File stem shared by the script, the audio file and the transcript, e.g. '07-mutations'."""
        return f"{self.number:02d}-{self.slug}"


@dataclass(frozen=True)
class Course:
    """The whole course: metadata, voice, parts and episodes in listening order."""

    title: str
    subtitle: str
    description: str
    author: str
    language: str
    base_url: str
    first_published: datetime
    voice: Voice
    parts: tuple[Part, ...]
    episodes: tuple[Episode, ...]

    def part(self, number: int) -> Part:
        """The part with the given number."""
        return next(p for p in self.parts if p.number == number)

    def published_at(self, episode: Episode) -> datetime:
        """
        A publication time for the feed. Episodes are spaced one minute apart from `first_published`, so podcast
        apps sort them in course order and none carries a future date (some apps hide future-dated episodes).
        """
        return self.first_published + timedelta(minutes=episode.number - 1)


def load_course(root: Path) -> Course:
    """
    Reads course.toml under `root` and checks it: episode numbers run 1..N without gaps, slugs are unique, and
    every episode refers to a part that exists. Episode files are not required to exist yet (see `missing_scripts`).
    """
    with open(root / "course.toml", "rb") as handle:
        data = tomllib.load(handle)
    try:
        return _course_from(data, root)
    except KeyError as missing:
        raise CourseError(f"course.toml is missing {missing}") from missing


def _course_from(data: dict, root: Path) -> Course:
    """Builds and validates the course from parsed TOML. A missing key surfaces as KeyError."""
    meta = data["course"]
    base_url = meta["base_url"]
    if not base_url.endswith("/"):
        raise CourseError("course.base_url must end with '/'")

    parts = tuple(Part(number=p["number"], title=p["title"]) for p in data["part"])
    part_numbers = {p.number for p in parts}
    if len(part_numbers) != len(parts):
        raise CourseError("part numbers must be unique")

    episodes = []
    for entry in data["episode"]:
        if entry["part"] not in part_numbers:
            raise CourseError(f"episode {entry['number']} refers to part {entry['part']}, which is not defined")
        # Slugs become file names and URLs, so they are restricted to characters that need no escaping in either.
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", entry["slug"]):
            raise CourseError(f"episode {entry['number']} slug {entry['slug']!r} must be lower-case words joined by '-'")
        stem = f"{entry['number']:02d}-{entry['slug']}"
        episodes.append(
            Episode(
                number=entry["number"],
                part=entry["part"],
                slug=entry["slug"],
                title=entry["title"],
                description=entry["description"],
                path=root / "episodes" / f"{stem}.md",
            )
        )

    numbers = [e.number for e in episodes]
    if numbers != list(range(1, len(episodes) + 1)):
        raise CourseError(f"episode numbers must run 1..{len(episodes)} in order, got {numbers}")
    slugs = [e.slug for e in episodes]
    if len(set(slugs)) != len(slugs):
        raise CourseError("episode slugs must be unique")

    voice = data["voice"]
    # str() accepts both a quoted date and a bare TOML date, which the parser returns as a date object.
    first = datetime.fromisoformat(str(meta["first_published"]))
    # A date without an offset is taken as UTC; one with an offset is converted.
    first = first.replace(tzinfo=timezone.utc) if first.tzinfo is None else first.astimezone(timezone.utc)
    return Course(
        title=meta["title"],
        subtitle=meta["subtitle"],
        description=meta["description"],
        author=meta["author"],
        language=meta["language"],
        base_url=base_url,
        first_published=first,
        voice=Voice(name=voice["name"], speed=float(voice["speed"]), seed=int(voice["seed"])),
        parts=parts,
        episodes=tuple(episodes),
    )


def missing_scripts(course: Course) -> list[Episode]:
    """Episodes whose script file has not been written yet."""
    return [e for e in course.episodes if not e.path.is_file()]
