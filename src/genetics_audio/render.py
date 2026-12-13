"""
Turns episode scripts into audio files.

Each episode becomes `<stem>.m4a` plus `<stem>.json` (a manifest recording what was rendered) in the audio
directory. An episode is rendered again only when its spoken text, the lexicon or the voice settings change, because
a full render takes tens of minutes.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .course import Course, Episode
from .lexicon import Lexicon
from .script import Segment, parse_script, spoken_segments

WORKER = Path(__file__).with_name("kokoro_worker.py")
BITRATE = 48000  # AAC bits per second; speech at 24 kHz mono is transparent enough at this rate


@dataclass(frozen=True)
class EpisodePlan:
    """What will be synthesised for one episode, and the key that identifies that exact input."""

    episode: Episode
    segments: tuple[Segment, ...]
    key: str


def kokoro_root() -> Path:
    """Where Kokoro is installed: $KOKORO_ROOT, or ~/Applications/Kokoro."""
    return Path(os.environ.get("KOKORO_ROOT", Path.home() / "Applications" / "Kokoro"))


def plan_episode(course: Course, episode: Episode, lexicon: Lexicon) -> EpisodePlan:
    """Reads the script, applies the lexicon and computes the render key."""
    blocks = parse_script(episode.path.read_text(encoding="utf-8"))
    segments = tuple(
        Segment(lexicon.apply(segment.text), segment.pause_after)
        for segment in spoken_segments(episode.number, episode.title, blocks)
    )
    payload = json.dumps(
        {
            "voice": asdict(course.voice),
            "bitrate": BITRATE,
            # The worker decides loudness and how segments are joined, so a change to it changes the audio.
            "worker": hashlib.sha256(WORKER.read_bytes()).hexdigest(),
            "segments": [asdict(s) for s in segments],
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return EpisodePlan(episode, segments, hashlib.sha256(payload.encode("utf-8")).hexdigest())


def read_manifest(audio_dir: Path, episode: Episode) -> dict | None:
    """The manifest of an episode's current audio, or None if it has not been rendered (or the audio is gone)."""
    manifest = audio_dir / f"{episode.stem}.json"
    audio = audio_dir / f"{episode.stem}.m4a"
    if not manifest.is_file() or not audio.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None  # a truncated manifest means the render did not complete
    return data if isinstance(data, dict) and {"key", "seconds", "bytes"} <= data.keys() else None


def is_current(audio_dir: Path, plan: EpisodePlan) -> bool:
    """True when the audio on disk was rendered from exactly this plan."""
    manifest = read_manifest(audio_dir, plan.episode)
    return manifest is not None and manifest.get("key") == plan.key


def kokoro_worker_command() -> list[str]:
    """The command that starts the synthesis worker under Kokoro's own interpreter."""
    python = kokoro_root() / ".venv" / "bin" / "python"
    if not python.is_file():
        raise FileNotFoundError(f"Kokoro interpreter not found at {python}; set KOKORO_ROOT")
    return [str(python), str(WORKER)]


def render(
    course: Course,
    plans: list[EpisodePlan],
    audio_dir: Path,
    workers: int = 3,
    report: Callable[[str], None] = print,
    worker_command: list[str] | None = None,
    encode: Callable[[Path, Path], None] | None = None,
) -> list[str]:
    """
    Renders the given plans with `workers` Kokoro processes and encodes each result to AAC. Returns the stems of
    episodes that failed. Each episode is finished (encoded, manifest written) as soon as its WAV is ready, so an
    interrupted run keeps what it completed, and one episode failing does not stop the others.

    `worker_command` and `encode` default to Kokoro and afconvert; tests substitute their own.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)
    if not plans:
        return []
    command = worker_command if worker_command is not None else kokoro_worker_command()
    encode = encode if encode is not None else encode_aac

    by_stem = {plan.episode.stem: plan for plan in plans}
    workers = max(1, min(workers, len(plans)))
    # Longest first, dealt round-robin, so the processes finish at about the same time.
    ordered = sorted(plans, key=lambda p: -sum(len(s.text) for s in p.segments))
    batches = [ordered[i::workers] for i in range(workers)]

    with tempfile.TemporaryDirectory(prefix="genetics-audio-") as tmp:

        def run(batch: list[EpisodePlan], index: int) -> list[str]:
            """Runs one worker process over a batch and returns the stems it did not finish."""
            jobs = [
                {
                    "id": plan.episode.stem,
                    "out": str(Path(tmp) / f"{plan.episode.stem}.wav"),
                    "voice": course.voice.name,
                    "speed": course.voice.speed,
                    "seed": course.voice.seed,
                    "segments": [asdict(s) for s in plan.segments],
                }
                for plan in batch
            ]
            jobs_path = Path(tmp) / f"jobs-{index}.json"
            jobs_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
            log_path = Path(tmp) / f"worker-{index}.log"
            finished: set[str] = set()
            # stderr goes to a file, not a pipe: nobody reads it while the worker runs, and a full pipe would
            # block the worker.
            with open(log_path, "w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [*command, "render", str(jobs_path)],
                    stdout=subprocess.PIPE,
                    stderr=log,
                    text=True,
                    env=_kokoro_env(),
                )
                try:
                    assert process.stdout is not None
                    for line in process.stdout:
                        try:
                            message = json.loads(line)
                        except json.JSONDecodeError:
                            continue  # the Kokoro library prints the odd warning on stdout
                        if not isinstance(message, dict):
                            continue
                        if message.get("done") in by_stem:
                            stem = message["done"]
                            try:
                                _finish(Path(message["out"]), audio_dir, by_stem[stem], message["seconds"], encode)
                            except Exception as error:  # e.g. the encoder failed; the other episodes still matter
                                report(f"FAILED {stem}: {error}")
                                continue
                            finished.add(stem)
                            report(f"rendered {stem} ({message['seconds'] / 60:.1f} min)")
                        elif "error" in message:
                            report(f"FAILED {message.get('id')}: {message['error']}")
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            if process.returncode != 0:
                tail = "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-20:])
                report(f"worker {index} exited with status {process.returncode}:\n{tail}")
            # A worker that crashed outright reports nothing, so anything it did not finish counts as failed.
            return [plan.episode.stem for plan in batch if plan.episode.stem not in finished]

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run, batch, i) for i, batch in enumerate(batches)]
            failed = [stem for future in futures for stem in future.result()]
    return sorted(failed)


def _finish(
    wav: Path, audio_dir: Path, plan: EpisodePlan, seconds: float, encode: Callable[[Path, Path], None]
) -> None:
    """
    Encodes a finished WAV and records the manifest. The old manifest is removed first and the new one written
    last, so a manifest on disk always describes the audio next to it, even if the process is killed part-way.
    """
    target = audio_dir / f"{plan.episode.stem}.m4a"
    manifest_path = audio_dir / f"{plan.episode.stem}.json"
    manifest_path.unlink(missing_ok=True)
    encode(wav, target)
    wav.unlink()
    manifest = {"key": plan.key, "seconds": seconds, "bytes": target.stat().st_size}
    partial = manifest_path.with_suffix(".json.partial")
    partial.write_text(json.dumps(manifest), encoding="utf-8")
    os.replace(partial, manifest_path)


def encode_aac(wav: Path, target: Path) -> None:
    """Encodes a WAV to mono AAC in an .m4a container with macOS's afconvert, which puts the index at the front of
    the file so players can start before the download completes."""
    partial = target.with_suffix(".partial.m4a")
    try:
        subprocess.run(
            ["afconvert", "-f", "m4af", "-d", "aac", "-b", str(BITRATE), "-c", "1", str(wav), str(partial)],
            check=True,
            capture_output=True,
        )
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def phonemes(lines: list[str]) -> dict[str, str]:
    """The phonemes Kokoro would speak for each line, for checking pronunciation without listening."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as handle:
        handle.write("\n".join(lines))
    try:
        output = subprocess.run(
            [*kokoro_worker_command(), "g2p", handle.name],
            check=True,
            capture_output=True,
            text=True,
            env=_kokoro_env(),
        ).stdout
    finally:
        os.unlink(handle.name)
    result = {}
    for line in output.splitlines():
        if "\t" in line:
            text, spoken = line.split("\t", 1)
            result[text] = spoken
    return result


def _kokoro_env() -> dict[str, str]:
    """The environment Kokoro's own launcher sets: local model cache, no network, no telemetry."""
    env = dict(os.environ)
    env.update(
        HF_HOME=str(kokoro_root() / "cache"),
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        DO_NOT_TRACK="1",
        OMP_NUM_THREADS=env.get("OMP_NUM_THREADS", "3"),
    )
    env.pop("PYTHONPATH", None)  # the worker must see only Kokoro's environment
    return env
