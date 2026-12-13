"""Building the publishable site from fake rendered audio."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from conftest import fake_audio
from genetics_audio.site import build_site


@pytest.fixture
def web_dir(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>player</title>", encoding="utf-8")
    (web / "app.js").write_text("// app", encoding="utf-8")
    return web


@pytest.fixture
def audio_dir(tmp_path):
    return tmp_path / "audio"


@pytest.fixture
def out_dir(tmp_path):
    return tmp_path / "site"


@pytest.fixture
def rendered(course, audio_dir):
    """Episodes 1 and 3 have audio; episode 2 does not."""
    fake_audio(audio_dir, course.episodes[0], "a" * 64, seconds=61.5, size=100)
    fake_audio(audio_dir, course.episodes[2], "c" * 64, seconds=90.0, size=300)


def test_only_rendered_episodes_are_included(course, audio_dir, web_dir, out_dir, rendered):
    result = build_site(course, audio_dir, web_dir, out_dir)

    assert [e.number for e in result.included] == [1, 3]
    assert [e.number for e in result.missing_audio] == [2]
    assert sorted(p.name for p in (out_dir / "audio").iterdir()) == ["01-dna.m4a", "03-alleles.m4a"]
    assert (out_dir / "audio" / "03-alleles.m4a").read_bytes() == (audio_dir / "03-alleles.m4a").read_bytes()


def test_episode_index_describes_included_episodes(course, audio_dir, web_dir, out_dir, rendered):
    build_site(course, audio_dir, web_dir, out_dir)

    index = json.loads((out_dir / "episodes.json").read_text(encoding="utf-8"))
    assert index["title"] == "Test Course"
    assert index["feed"] == "https://example.org/course/feed.xml"
    assert index["parts"] == [{"number": 1, "title": "Basics"}, {"number": 2, "title": "Inheritance"}]
    assert index["episodes"] == [
        {
            "number": 1,
            "part": 1,
            "title": "What DNA is",
            "description": "The double helix.",
            "audio": "audio/01-dna.m4a?v=aaaaaaaa",
            "seconds": 61.5,
            "transcript": "transcripts/01-dna.html",
        },
        {
            "number": 3,
            "part": 2,
            "title": "Alleles",
            "description": "Versions of a gene.",
            "audio": "audio/03-alleles.m4a?v=cccccccc",
            "seconds": 90.0,
            "transcript": "transcripts/03-alleles.html",
        },
    ]


def test_audio_url_version_changes_when_audio_is_rerendered(course, audio_dir, web_dir, out_dir, rendered):
    build_site(course, audio_dir, web_dir, out_dir)
    before = json.loads((out_dir / "episodes.json").read_text(encoding="utf-8"))["episodes"][0]["audio"]

    fake_audio(audio_dir, course.episodes[0], "b" * 64, seconds=61.5, size=100)
    build_site(course, audio_dir, web_dir, out_dir)

    after = json.loads((out_dir / "episodes.json").read_text(encoding="utf-8"))["episodes"][0]["audio"]
    assert before != after
    assert after.split("?")[0] == before.split("?")[0]


def test_transcripts_are_written_from_the_scripts(course, audio_dir, web_dir, out_dir, rendered):
    build_site(course, audio_dir, web_dir, out_dir)

    transcript = (out_dir / "transcripts" / "01-dna.html").read_text(encoding="utf-8")
    assert "<h3>The molecule</h3>" in transcript
    assert "<p>DNA is a long molecule. It is wrapped over two lines.</p>" in transcript
    assert not (out_dir / "transcripts" / "02-genes.html").exists()


def test_feed_lists_included_episodes_with_manifest_sizes(course, audio_dir, web_dir, out_dir, rendered):
    build_site(course, audio_dir, web_dir, out_dir)

    channel = ET.parse(out_dir / "feed.xml").getroot().find("channel")
    enclosures = [item.find("enclosure") for item in channel.findall("item")]
    assert [e.get("url") for e in enclosures] == [
        "https://example.org/course/audio/01-dna.m4a",
        "https://example.org/course/audio/03-alleles.m4a",
    ]
    assert [e.get("length") for e in enclosures] == ["100", "300"]


def test_web_player_files_and_nojekyll_are_copied(course, audio_dir, web_dir, out_dir, rendered):
    build_site(course, audio_dir, web_dir, out_dir)

    assert (out_dir / "index.html").read_text(encoding="utf-8") == (web_dir / "index.html").read_text(encoding="utf-8")
    assert (out_dir / "app.js").is_file()
    assert (out_dir / ".nojekyll").is_file()


def test_previous_build_is_replaced(course, audio_dir, web_dir, out_dir, rendered):
    out_dir.mkdir()
    (out_dir / "stale.txt").write_text("old", encoding="utf-8")
    (out_dir / "audio").mkdir()
    (out_dir / "audio" / "99-removed.m4a").write_bytes(b"old")

    build_site(course, audio_dir, web_dir, out_dir)

    assert not (out_dir / "stale.txt").exists()
    assert not (out_dir / "audio" / "99-removed.m4a").exists()


def test_episode_with_audio_but_no_script_is_left_out(course, audio_dir, web_dir, out_dir, rendered):
    course.episodes[0].path.unlink()

    result = build_site(course, audio_dir, web_dir, out_dir)

    assert [e.number for e in result.included] == [3]
    assert [e.number for e in result.missing_audio] == [1, 2]


def test_episode_with_truncated_manifest_is_left_out(course, audio_dir, web_dir, out_dir, rendered):
    (audio_dir / "01-dna.json").write_text('{"key": "aaa', encoding="utf-8")

    result = build_site(course, audio_dir, web_dir, out_dir)

    assert [e.number for e in result.missing_audio] == [1, 2]


def test_site_with_no_audio_at_all_still_builds(course, audio_dir, web_dir, out_dir):
    result = build_site(course, audio_dir, web_dir, out_dir)

    assert result.included == []
    assert json.loads((out_dir / "episodes.json").read_text(encoding="utf-8"))["episodes"] == []
    assert ET.parse(out_dir / "feed.xml").getroot().find("channel").findall("item") == []
