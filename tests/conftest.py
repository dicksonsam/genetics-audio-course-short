"""Shared fixtures: a small three-episode course in a temporary folder, and helpers that fake rendered audio."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genetics_audio.course import Course, Episode, load_course
from genetics_audio.lexicon import Lexicon
from genetics_audio.render import plan_episode

BASE_URL = "https://example.org/course/"

DEFAULT_PARTS = [(1, "Basics"), (2, "Inheritance")]

DEFAULT_EPISODES = [
    {"number": 1, "part": 1, "slug": "dna", "title": "What DNA is", "description": "The double helix."},
    {"number": 2, "part": 1, "slug": "genes", "title": "Genes & proteins", "description": "From <gene> to protein."},
    {"number": 3, "part": 2, "slug": "alleles", "title": "Alleles", "description": "Versions of a gene."},
]

SCRIPTS = {
    "01-dna.md": (
        "## The molecule\n\n"
        "DNA is a long molecule.\nIt is wrapped over two lines.\n\n"
        "It has four bases.\n\n"
        "## Copying\n\n"
        "It copies itself before a cell divides.\n"
    ),
    "02-genes.md": (
        "## Reading\n\n"
        "A gene is read by an enzyme.\n\n"
        "## Making\n\n"
        "The message becomes a protein.\n"
    ),
    "03-alleles.md": ("## Versions\n\nAn allele is one version of a gene.\n"),
}


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid TOML basic string


def write_course_toml(
    root: Path,
    *,
    base_url: str = BASE_URL,
    first_published: str = "2026-01-01",
    parts: list[tuple[int, str]] | None = None,
    episodes: list[dict] | None = None,
    voice: tuple[str, float, int] = ("af_heart", 1.0, 7),
) -> Path:
    """Writes a course.toml under `root`; every argument can be overridden to produce an invalid definition."""
    parts = DEFAULT_PARTS if parts is None else parts
    episodes = DEFAULT_EPISODES if episodes is None else episodes
    lines = [
        "[course]",
        'title = "Test Course"',
        'subtitle = "A short course"',
        'description = "Genes & <proteins> for testing"',
        'author = "Tester"',
        'language = "en-gb"',
        f"base_url = {_toml_string(base_url)}",
        f"first_published = {_toml_string(first_published)}",
        "",
        "[voice]",
        f"name = {_toml_string(voice[0])}",
        f"speed = {voice[1]}",
        f"seed = {voice[2]}",
    ]
    for number, title in parts:
        lines += ["", "[[part]]", f"number = {number}", f"title = {_toml_string(title)}"]
    for entry in episodes:
        lines += ["", "[[episode]]"]
        lines += [f"{key} = {_toml_string(value) if isinstance(value, str) else value}" for key, value in entry.items()]
    path = root / "course.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def course_root(tmp_path: Path) -> Path:
    """A project folder with course.toml and all three episode scripts."""
    root = tmp_path / "project"
    (root / "episodes").mkdir(parents=True)
    write_course_toml(root)
    for name, text in SCRIPTS.items():
        (root / "episodes" / name).write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def course(course_root: Path) -> Course:
    return load_course(course_root)


@pytest.fixture
def no_lexicon() -> Lexicon:
    return Lexicon(say={}, phonemes={})


@pytest.fixture(autouse=True)
def no_real_kokoro(tmp_path_factory, monkeypatch):
    """Points KOKORO_ROOT at an empty folder so no test can start the real Kokoro installation."""
    monkeypatch.setenv("KOKORO_ROOT", str(tmp_path_factory.mktemp("no-kokoro")))


def fake_audio(audio_dir: Path, episode: Episode, key: str, seconds: float = 61.5, size: int = 1234) -> None:
    """Writes an .m4a of `size` bytes and a manifest, as a completed render would."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    (audio_dir / f"{episode.stem}.m4a").write_bytes(b"\0" * size)
    manifest = {"key": key, "seconds": seconds, "bytes": size}
    (audio_dir / f"{episode.stem}.json").write_text(json.dumps(manifest), encoding="utf-8")


def fake_current_audio(audio_dir: Path, course: Course, episode: Episode, lexicon: Lexicon | None = None) -> str:
    """Fake audio whose manifest key matches the episode's current plan. Returns the key."""
    key = plan_episode(course, episode, lexicon or Lexicon(say={}, phonemes={})).key
    fake_audio(audio_dir, episode, key)
    return key
