"""The command line, run in-process against a temporary project folder."""

from __future__ import annotations

import json

import pytest

from conftest import fake_audio, fake_current_audio
from genetics_audio import cli
from genetics_audio.script import MAX_WORDS, MIN_WORDS


def clean_script(words: int = MIN_WORDS) -> str:
    """A script that passes every lint rule: three headings and a word count inside the bounds."""
    third = words // 3
    sizes = [third, third, words - 2 * third]
    return "\n\n".join(f"## Section {i}\n\n" + " ".join(["word"] * n) + "." for i, n in enumerate(sizes)) + "\n"


@pytest.fixture
def clean_root(course_root, course):
    for episode in course.episodes:
        episode.path.write_text(clean_script(), encoding="utf-8")
    return course_root


@pytest.fixture
def published(monkeypatch):
    """Replaces the git push with a recorder, so publish decisions can be checked without git."""
    calls = []

    def fake_publish(site_dir, repo_dir):
        calls.append((site_dir, repo_dir))
        return "https://github.com/example/course.git"

    monkeypatch.setattr(cli, "publish", fake_publish)
    return calls


# check


def test_check_passes_clean_scripts(clean_root, capsys):
    status = cli.main(["check"], root=clean_root)

    out = capsys.readouterr().out
    assert status == 0
    assert f"01-dna: {MIN_WORDS} words\n" in out
    assert "problems" not in out


def test_check_reports_a_missing_script(clean_root, course, capsys):
    course.episodes[1].path.unlink()

    status = cli.main(["check"], root=clean_root)

    assert status == 1
    assert "02-genes: MISSING" in capsys.readouterr().out


def test_check_reports_an_over_length_script(clean_root, course, capsys):
    course.episodes[2].path.write_text(clean_script(MAX_WORDS + 50), encoding="utf-8")

    status = cli.main(["check"], root=clean_root)

    out = capsys.readouterr().out
    assert status == 1
    assert f"03-alleles: {MAX_WORDS + 50} words, 1 problems" in out
    assert f"    {MAX_WORDS + 50} words; expected {MIN_WORDS} to {MAX_WORDS}" in out
    assert f"01-dna: {MIN_WORDS} words\n" in out  # the other scripts are still reported


def test_unknown_command_exits_with_usage_error(clean_root):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["frobnicate"], root=clean_root)

    assert exit_info.value.code == 2


# render (no case here reaches Kokoro: KOKORO_ROOT points at an empty folder in every test)


def test_render_refuses_an_episode_number_not_in_the_course(course_root, capsys):
    status = cli.main(["render", "1", "9"], root=course_root)

    assert status == 1
    assert "no script for episode(s): 9" in capsys.readouterr().out
    assert not (course_root / "build" / "audio").exists()


def test_render_refuses_an_episode_whose_script_is_not_written(course_root, course, capsys):
    course.episodes[1].path.unlink()

    status = cli.main(["render", "2"], root=course_root)

    assert status == 1
    assert "no script for episode(s): 2" in capsys.readouterr().out


def test_render_skips_episodes_whose_audio_is_current(course_root, course, capsys):
    for episode in course.episodes:
        fake_current_audio(course_root / "build" / "audio", course, episode)

    status = cli.main(["render"], root=course_root)

    assert status == 0
    assert "0 of 3 episodes to render" in capsys.readouterr().out


# build


def test_build_reports_episodes_without_audio(course_root, course, capsys):
    fake_current_audio(course_root / "build" / "audio", course, course.episodes[0])
    (course_root / "web").mkdir()
    (course_root / "web" / "index.html").write_text("<html>", encoding="utf-8")

    status = cli.main(["build"], root=course_root)

    out = capsys.readouterr().out
    assert status == 0
    assert "with 1 of 3 episodes" in out
    assert "no audio yet: 02-genes" in out and "no audio yet: 03-alleles" in out
    assert (course_root / "build" / "site" / "index.html").is_file()


def test_build_reports_audio_older_than_its_script(course_root, course, capsys):
    (course_root / "web").mkdir()
    fake_audio(course_root / "build" / "audio", course.episodes[0], "old-key")

    status = cli.main(["build"], root=course_root)

    assert status == 0
    assert "audio is older than the script (run render): 01-dna" in capsys.readouterr().out


def test_build_tolerates_a_script_with_headings_only(course_root, course, capsys):
    (course_root / "web").mkdir()
    audio = course_root / "build" / "audio"
    fake_current_audio(audio, course, course.episodes[0])
    course.episodes[2].path.write_text("## Still to write\n\n## Another heading\n", encoding="utf-8")
    fake_audio(audio, course.episodes[2], "some-old-key")

    status = cli.main(["build"], root=course_root)

    out = capsys.readouterr().out
    assert status == 0
    assert "cannot use 03-alleles" in out
    index = json.loads((course_root / "build" / "site" / "episodes.json").read_text(encoding="utf-8"))
    assert 1 in [e["number"] for e in index["episodes"]]


# publish


@pytest.fixture
def web(course_root):
    (course_root / "web").mkdir()
    (course_root / "web" / "index.html").write_text("<html>", encoding="utf-8")


def test_publish_refuses_a_build_with_no_audio(course_root, web, published, capsys):
    status = cli.main(["publish", "--allow-partial"], root=course_root)

    assert status == 1
    assert "not published: the build has no episodes with current audio" in capsys.readouterr().out
    assert published == []


def test_publish_refuses_a_build_whose_only_audio_is_stale(course_root, course, web, published):
    fake_audio(course_root / "build" / "audio", course.episodes[0], "old-key")

    assert cli.main(["publish", "--allow-partial"], root=course_root) == 1
    assert published == []


def test_publish_refuses_a_partial_build(course_root, course, web, published, capsys):
    for episode in course.episodes[:2]:
        fake_current_audio(course_root / "build" / "audio", course, episode)

    status = cli.main(["publish"], root=course_root)

    assert status == 1
    assert "--allow-partial" in capsys.readouterr().out
    assert published == []


def test_publish_refuses_a_build_with_stale_audio(course_root, course, web, published):
    audio = course_root / "build" / "audio"
    for episode in course.episodes[:2]:
        fake_current_audio(audio, course, episode)
    fake_audio(audio, course.episodes[2], "old-key")

    assert cli.main(["publish"], root=course_root) == 1
    assert published == []


def test_publish_with_allow_partial_publishes_a_partial_build(course_root, course, web, published, capsys):
    for episode in course.episodes[:2]:
        fake_current_audio(course_root / "build" / "audio", course, episode)

    status = cli.main(["publish", "--allow-partial"], root=course_root)

    assert status == 0
    assert published == [(course_root / "build" / "site", course_root)]


def test_publish_publishes_a_complete_build(course_root, course, web, published, capsys):
    for episode in course.episodes:
        fake_current_audio(course_root / "build" / "audio", course, episode)

    status = cli.main(["publish"], root=course_root)

    out = capsys.readouterr().out
    assert status == 0
    assert published == [(course_root / "build" / "site", course_root)]
    assert "published to https://github.com/example/course.git" in out
    assert "site: https://example.org/course/" in out


def test_render_without_kokoro_fails_with_a_message_not_a_traceback(clean_root, capsys):
    status = cli.main(["render"], root=clean_root)

    assert status == 1
    assert "cannot render" in capsys.readouterr().out
