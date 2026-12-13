"""course.toml loading and validation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import DEFAULT_EPISODES, write_course_toml
from genetics_audio.course import CourseError, load_course, missing_scripts


def _episodes(*changes: dict) -> list[dict]:
    """The default episodes with per-episode overrides (an empty dict leaves an episode unchanged)."""
    return [{**base, **change} for base, change in zip(DEFAULT_EPISODES, changes)]


def test_load_course_reads_metadata_parts_and_episodes(course_root):
    course = load_course(course_root)

    assert course.title == "Test Course"
    assert course.base_url == "https://example.org/course/"
    assert course.voice.name == "af_heart" and course.voice.speed == 1.0 and course.voice.seed == 7
    assert [p.number for p in course.parts] == [1, 2]
    assert [e.stem for e in course.episodes] == ["01-dna", "02-genes", "03-alleles"]
    assert course.episodes[1].path == course_root / "episodes" / "02-genes.md"
    assert course.part(2).title == "Inheritance"


def test_stem_pads_episode_number_to_two_digits(tmp_path):
    episodes = [
        {"number": n, "part": 1, "slug": f"ep-{n}", "title": f"T{n}", "description": "d"} for n in range(1, 11)
    ]
    write_course_toml(tmp_path, episodes=episodes)

    course = load_course(tmp_path)

    assert course.episodes[0].stem == "01-ep-1"
    assert course.episodes[9].stem == "10-ep-10"


def test_base_url_without_trailing_slash_is_rejected(tmp_path):
    write_course_toml(tmp_path, base_url="https://example.org/course")

    with pytest.raises(CourseError, match="base_url"):
        load_course(tmp_path)


def test_episode_in_undefined_part_is_rejected(tmp_path):
    write_course_toml(tmp_path, episodes=_episodes({}, {}, {"part": 9}))

    with pytest.raises(CourseError, match="part 9"):
        load_course(tmp_path)


def test_duplicate_part_numbers_are_rejected(tmp_path):
    write_course_toml(tmp_path, parts=[(1, "A"), (1, "B"), (2, "C")])

    with pytest.raises(CourseError, match="part numbers"):
        load_course(tmp_path)


@pytest.mark.parametrize(
    "numbers",
    [(1, 2, 4), (2, 3, 4), (1, 3, 2), (1, 1, 2)],
    ids=["gap", "not-starting-at-1", "out-of-order", "duplicate"],
)
def test_episode_numbers_must_run_from_one_without_gaps(tmp_path, numbers):
    write_course_toml(tmp_path, episodes=_episodes(*({"number": n} for n in numbers)))

    with pytest.raises(CourseError, match="numbers must run"):
        load_course(tmp_path)


def test_duplicate_slugs_are_rejected(tmp_path):
    write_course_toml(tmp_path, episodes=_episodes({}, {}, {"slug": "dna"}))

    with pytest.raises(CourseError, match="slugs must be unique"):
        load_course(tmp_path)


@pytest.mark.parametrize("slug", ["DNA", "two words", "a_b", "-dna", "dna-", "a--b", "é", "a/b", ""])
def test_slugs_with_characters_unsafe_in_urls_are_rejected(tmp_path, slug):
    write_course_toml(tmp_path, episodes=_episodes({"slug": slug}))

    with pytest.raises(CourseError, match="slug"):
        load_course(tmp_path)


def test_published_at_spaces_episodes_one_minute_apart_in_utc(course):
    times = [course.published_at(e) for e in course.episodes]

    assert times[0] == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert times[1] - times[0] == timedelta(minutes=1)
    assert times[2] - times[1] == timedelta(minutes=1)
    assert all(t.utcoffset() == timedelta(0) for t in times)


def test_first_published_with_an_offset_is_converted_to_utc(tmp_path):
    write_course_toml(tmp_path, first_published="2026-01-01T10:00:00+02:00")

    course = load_course(tmp_path)

    assert course.first_published == datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)
    assert course.first_published.utcoffset() == timedelta(0)


def test_missing_scripts_lists_episodes_without_a_file(course_root):
    (course_root / "episodes" / "02-genes.md").unlink()

    course = load_course(course_root)

    assert [e.stem for e in missing_scripts(course)] == ["02-genes"]


def test_missing_table_is_reported_as_a_course_error(tmp_path):
    (tmp_path / "course.toml").write_text('[course]\ntitle = "Only a title"\n', encoding="utf-8")

    with pytest.raises(CourseError, match="missing"):
        load_course(tmp_path)


def test_unquoted_toml_date_is_accepted(course_root):
    path = course_root / "course.toml"
    path.write_text(
        path.read_text(encoding="utf-8").replace('first_published = "2026-01-01"', "first_published = 2026-01-01"),
        encoding="utf-8",
    )

    course = load_course(course_root)

    assert course.first_published.isoformat() == "2026-01-01T00:00:00+00:00"
