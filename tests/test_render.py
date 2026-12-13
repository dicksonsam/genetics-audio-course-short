"""Render keys, manifests, and the render loop driven by a fake synthesis worker."""

from __future__ import annotations

import dataclasses
import json
import shutil
import sys
import textwrap
import threading
from pathlib import Path

import pytest

from conftest import fake_audio
from genetics_audio.course import Voice
from genetics_audio.lexicon import Lexicon
from genetics_audio.render import is_current, plan_episode, read_manifest, render

# A stand-in for kokoro_worker.py. It is started as `python fake_worker.py <options-json> render <jobs.json>` and
# speaks the same stdout protocol: {"ready": n}, then {"done": id, "out": path, "seconds": s} or
# {"error": message, "id": id} per job. Options let a test make it misbehave.
FAKE_WORKER = textwrap.dedent(
    """
    import json, sys, wave

    options = json.loads(sys.argv[1])
    if sys.argv[2:4] != ["render", sys.argv[3]] or len(sys.argv) != 4:
        print("bad arguments: " + repr(sys.argv), file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[3], encoding="utf-8") as handle:
        jobs = json.load(handle)
    if options.get("record"):
        with open(options["record"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps(jobs) + "\\n")
    for line in options.get("noise", []):
        print(line, flush=True)
    print(json.dumps({"ready": len(jobs)}), flush=True)
    for done, job in enumerate(jobs):
        if done == options.get("crash_after"):
            for i in range(30):
                print(f"stderr-line-{i:02d}", file=sys.stderr)
            sys.exit(3)
        if job["id"] in options.get("fail", []):
            print(json.dumps({"error": "voice exploded", "id": job["id"]}), flush=True)
            continue
        with wave.open(job["out"], "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(24000)
            out.writeframes(b"\\0\\0" * 240)
        print(json.dumps({"done": job["id"], "out": job["out"], "seconds": 60.0 + done}), flush=True)
    """
)


@pytest.fixture
def worker(tmp_path):
    """Returns a function building the worker command for given misbehaviour options."""
    script = tmp_path / "fake_worker.py"
    script.write_text(FAKE_WORKER, encoding="utf-8")

    def command(**options) -> list[str]:
        return [sys.executable, str(script), json.dumps(options)]

    return command


def copy_encode(wav: Path, target: Path) -> None:
    shutil.copyfile(wav, target)


class Reports:
    """Collects report() messages; render calls it from several threads."""

    def __init__(self):
        self.lines: list[str] = []
        self._lock = threading.Lock()

    def __call__(self, message: str) -> None:
        with self._lock:
            self.lines.append(message)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@pytest.fixture
def plans(course, no_lexicon):
    return [plan_episode(course, e, no_lexicon) for e in course.episodes]


@pytest.fixture
def audio_dir(tmp_path):
    return tmp_path / "audio"


# Plan keys


def test_plan_key_is_stable_for_the_same_input(course, no_lexicon):
    episode = course.episodes[0]

    assert plan_episode(course, episode, no_lexicon).key == plan_episode(course, episode, no_lexicon).key


def test_plan_segments_are_the_spoken_text_after_the_lexicon(course):
    lexicon = Lexicon(say={"DNA": "dee en ay"}, phonemes={})

    plan = plan_episode(course, course.episodes[0], lexicon)

    # The lexicon applies to every spoken segment, including the spoken title.
    assert [s.text for s in plan.segments] == [
        "Episode 1. What dee en ay is.",
        "dee en ay is a long molecule. It is wrapped over two lines.",
        "It has four bases.",
        "It copies itself before a cell divides.",
    ]


def test_plan_key_changes_when_spoken_text_changes(course, no_lexicon):
    episode = course.episodes[0]
    before = plan_episode(course, episode, no_lexicon).key

    episode.path.write_text(episode.path.read_text(encoding="utf-8").replace("four bases", "4 bases"), encoding="utf-8")

    assert plan_episode(course, episode, no_lexicon).key != before


def test_plan_key_changes_when_title_changes(course, no_lexicon):
    episode = course.episodes[0]
    renamed = dataclasses.replace(episode, title="Another title")

    assert plan_episode(course, renamed, no_lexicon).key != plan_episode(course, episode, no_lexicon).key


def test_plan_key_ignores_heading_wording_and_description(course, no_lexicon):
    episode = course.episodes[0]
    before = plan_episode(course, episode, no_lexicon).key

    episode.path.write_text(
        episode.path.read_text(encoding="utf-8").replace("## Copying", "## Making copies"), encoding="utf-8"
    )
    redescribed = dataclasses.replace(episode, description="Something else entirely.")

    assert plan_episode(course, redescribed, no_lexicon).key == before


def test_plan_key_changes_when_a_heading_changes_the_pauses(course, no_lexicon):
    episode = course.episodes[0]
    before = plan_episode(course, episode, no_lexicon).key

    # Removing the heading between paragraphs 2 and 3 shortens the pause there.
    episode.path.write_text(
        episode.path.read_text(encoding="utf-8").replace("## Copying\n\n", ""), encoding="utf-8"
    )

    assert plan_episode(course, episode, no_lexicon).key != before


def test_plan_key_changes_when_lexicon_changes_the_spoken_text(course, no_lexicon):
    episode = course.episodes[0]

    changed = plan_episode(course, episode, Lexicon(say={"DNA": "dee en ay"}, phonemes={})).key

    assert changed != plan_episode(course, episode, no_lexicon).key


def test_plan_key_ignores_lexicon_entries_that_do_not_occur_in_the_episode(course, no_lexicon):
    episode = course.episodes[0]

    unrelated = Lexicon(say={"Xist": "zist"}, phonemes={"GWAS": "ʤˈiwɑs"})

    assert plan_episode(course, episode, unrelated).key == plan_episode(course, episode, no_lexicon).key


@pytest.mark.parametrize(
    "voice", [Voice("am_adam", 1.0, 7), Voice("af_heart", 1.1, 7), Voice("af_heart", 1.0, 8)], ids=["name", "speed", "seed"]
)
def test_plan_key_changes_when_voice_settings_change(course, no_lexicon, voice):
    episode = course.episodes[0]
    revoiced = dataclasses.replace(course, voice=voice)

    assert plan_episode(revoiced, episode, no_lexicon).key != plan_episode(course, episode, no_lexicon).key


# read_manifest / is_current


def test_rendered_episode_with_matching_key_is_current(plans, audio_dir):
    fake_audio(audio_dir, plans[0].episode, plans[0].key, seconds=12.5, size=10)

    assert read_manifest(audio_dir, plans[0].episode) == {"key": plans[0].key, "seconds": 12.5, "bytes": 10}
    assert is_current(audio_dir, plans[0])


def test_manifest_with_another_key_is_not_current(plans, audio_dir):
    fake_audio(audio_dir, plans[0].episode, "0" * 64)

    assert read_manifest(audio_dir, plans[0].episode) is not None
    assert not is_current(audio_dir, plans[0])


def test_manifest_without_its_audio_counts_as_not_rendered(plans, audio_dir):
    fake_audio(audio_dir, plans[0].episode, plans[0].key)
    (audio_dir / f"{plans[0].episode.stem}.m4a").unlink()

    assert read_manifest(audio_dir, plans[0].episode) is None
    assert not is_current(audio_dir, plans[0])


def test_audio_without_manifest_counts_as_not_rendered(plans, audio_dir):
    fake_audio(audio_dir, plans[0].episode, plans[0].key)
    (audio_dir / f"{plans[0].episode.stem}.json").unlink()

    assert read_manifest(audio_dir, plans[0].episode) is None
    assert not is_current(audio_dir, plans[0])


def test_missing_audio_directory_counts_as_not_rendered(plans, tmp_path):
    assert read_manifest(tmp_path / "nowhere", plans[0].episode) is None


@pytest.mark.parametrize(
    "content",
    ['{"key": "abc", "seconds": 1', "", "[1, 2, 3]", '"text"', '{"key": "abc", "seconds": 1}'],
    ids=["truncated", "empty", "list", "string", "missing-bytes"],
)
def test_unusable_manifest_counts_as_not_rendered(plans, audio_dir, content):
    fake_audio(audio_dir, plans[0].episode, plans[0].key)
    (audio_dir / f"{plans[0].episode.stem}.json").write_text(content, encoding="utf-8")

    assert read_manifest(audio_dir, plans[0].episode) is None
    assert not is_current(audio_dir, plans[0])


# render() with the fake worker


def test_render_with_no_plans_does_nothing(course, audio_dir):
    # No worker command is given, so this also shows Kokoro is not needed when nothing is out of date.
    assert render(course, [], audio_dir, report=Reports()) == []
    assert audio_dir.is_dir()


@pytest.mark.parametrize("workers", [1, 2, 5])
def test_render_finishes_every_episode(course, plans, audio_dir, worker, workers):
    reports = Reports()

    failed = render(course, plans, audio_dir, workers=workers, report=reports, worker_command=worker(), encode=copy_encode)

    assert failed == []
    for plan in plans:
        assert (audio_dir / f"{plan.episode.stem}.m4a").is_file()
        assert is_current(audio_dir, plan)
        manifest = read_manifest(audio_dir, plan.episode)
        assert manifest["bytes"] == (audio_dir / f"{plan.episode.stem}.m4a").stat().st_size
        assert manifest["seconds"] >= 60.0
        assert f"rendered {plan.episode.stem}" in reports.text


def test_render_sends_voice_settings_and_segments_to_the_worker(course, plans, audio_dir, worker, tmp_path):
    record = tmp_path / "jobs.log"

    render(course, plans, audio_dir, workers=2, report=Reports(), worker_command=worker(record=str(record)), encode=copy_encode)

    jobs = [job for line in record.read_text(encoding="utf-8").splitlines() for job in json.loads(line)]
    assert sorted(job["id"] for job in jobs) == ["01-dna", "02-genes", "03-alleles"]
    for job in jobs:
        plan = next(p for p in plans if p.episode.stem == job["id"])
        assert (job["voice"], job["speed"], job["seed"]) == ("af_heart", 1.0, 7)
        assert job["segments"] == [{"text": s.text, "pause_after": s.pause_after} for s in plan.segments]
        assert Path(job["out"]).is_absolute()


def test_job_error_fails_only_that_episode(course, plans, audio_dir, worker):
    reports = Reports()

    failed = render(
        course, plans, audio_dir, workers=1, report=reports, worker_command=worker(fail=["02-genes"]), encode=copy_encode
    )

    assert failed == ["02-genes"]
    assert "FAILED 02-genes: voice exploded" in reports.text
    assert read_manifest(audio_dir, plans[1].episode) is None
    assert is_current(audio_dir, plans[0]) and is_current(audio_dir, plans[2])


def test_worker_crash_fails_unfinished_episodes_and_reports_stderr_tail(course, plans, audio_dir, worker):
    reports = Reports()

    failed = render(
        course, plans, audio_dir, workers=1, report=reports, worker_command=worker(crash_after=1), encode=copy_encode
    )

    finished = [p for p in plans if is_current(audio_dir, p)]
    assert len(finished) == 1
    assert sorted(failed) == sorted(p.episode.stem for p in plans if p not in finished)
    assert len(failed) == 2
    assert "exited with status 3" in reports.text
    assert "stderr-line-29" in reports.text  # the end of the log is shown
    assert "stderr-line-00" not in reports.text  # but only its tail


def test_worker_crash_before_any_output_fails_its_whole_batch(course, plans, audio_dir, worker):
    reports = Reports()

    failed = render(
        course, plans, audio_dir, workers=1, report=reports, worker_command=worker(crash_after=0), encode=copy_encode
    )

    assert failed == ["01-dna", "02-genes", "03-alleles"]
    assert not any(audio_dir.glob("*.json"))


def test_encode_failure_fails_only_that_episode_and_removes_its_old_manifest(course, plans, audio_dir, worker):
    # 02 was rendered before; its re-render now fails to encode.
    fake_audio(audio_dir, plans[1].episode, "old-key")
    reports = Reports()

    def encode(wav: Path, target: Path) -> None:
        if target.stem == "02-genes":
            raise RuntimeError("encoder broke")
        copy_encode(wav, target)

    failed = render(course, plans, audio_dir, workers=1, report=reports, worker_command=worker(), encode=encode)

    assert failed == ["02-genes"]
    assert "FAILED 02-genes: encoder broke" in reports.text
    assert not (audio_dir / "02-genes.json").exists()
    assert read_manifest(audio_dir, plans[1].episode) is None
    assert is_current(audio_dir, plans[0]) and is_current(audio_dir, plans[2])


def test_non_protocol_lines_on_stdout_are_ignored(course, plans, audio_dir, worker):
    noise = [
        "Warning: some library message",
        "[1, 2, 3]",
        '"a string"',
        "null",
        "42",
        '{"unrelated": true}',
        '{"done": "99-not-an-episode", "out": "/nowhere.wav", "seconds": 1}',
        "{not json",
    ]

    failed = render(course, plans, audio_dir, workers=1, report=Reports(), worker_command=worker(noise=noise), encode=copy_encode)

    assert failed == []
    assert all(is_current(audio_dir, p) for p in plans)


def test_rerender_replaces_old_audio_and_manifest(course, plans, audio_dir, worker):
    fake_audio(audio_dir, plans[0].episode, "old-key", size=99999)

    render(course, plans[:1], audio_dir, workers=1, report=Reports(), worker_command=worker(), encode=copy_encode)

    manifest = read_manifest(audio_dir, plans[0].episode)
    assert manifest["key"] == plans[0].key
    assert manifest["bytes"] == (audio_dir / "01-dna.m4a").stat().st_size != 99999
    assert not list(audio_dir.glob("*.partial"))
