"""
Synthesises episodes with Kokoro. Runs under the Kokoro installation's own interpreter, not the project's, so it
imports nothing from this package and uses only what that environment provides.

Usage:
    python kokoro_worker.py render <jobs.json>   # one WAV per job
    python kokoro_worker.py g2p <terms.txt>      # print the phonemes Kokoro would speak for each line

A job is {"id": "...", "out": "/abs/file.wav", "voice": "af_heart", "speed": 1.0, "seed": 1,
"segments": [{"text": "...", "pause_after": 0.5}, ...]}. Progress goes to stdout as one JSON object per line:
{"ready": n}, then {"done": id, "out": path, "seconds": s} or {"error": message, "id": id} per job.
"""

import json
import sys
import warnings
import wave

warnings.filterwarnings("ignore")

import numpy as np  # noqa: E402
import torch  # noqa: E402
from kokoro import KPipeline  # noqa: E402

SAMPLE_RATE = 24000
PEAK = 0.89  # about -1 dBFS, so every episode plays at a similar level without clipping
REPO = "hexgrad/Kokoro-82M"


def render(jobs_path: str) -> None:
    """Renders every job in the file, loading the model once."""
    with open(jobs_path, encoding="utf-8") as handle:
        jobs = json.load(handle)
    pipeline = KPipeline(lang_code="a", repo_id=REPO)
    emit({"ready": len(jobs)})
    for job in jobs:
        try:
            audio = synthesise(pipeline, job)
            write_wav(job["out"], audio)
            emit({"done": job["id"], "out": job["out"], "seconds": round(len(audio) / SAMPLE_RATE, 3)})
        except Exception as error:  # report and continue: one bad episode must not lose the rest of the batch
            emit({"error": str(error), "id": job["id"]})


def synthesise(pipeline: KPipeline, job: dict) -> np.ndarray:
    """Speaks each segment and joins them with the requested silences."""
    pieces = []
    for index, segment in enumerate(job["segments"]):
        # Kokoro's decoder draws random noise; seeding makes a render repeatable.
        torch.manual_seed(int(job["seed"]) + index)
        spoken = [
            result.audio.detach().cpu().numpy()
            for result in pipeline(segment["text"], voice=job["voice"], speed=float(job["speed"]))
            if result.audio is not None
        ]
        if not spoken:
            raise RuntimeError(f"no audio for segment {index}: {segment['text'][:60]!r}")
        pieces.extend(spoken)
        pieces.append(np.zeros(int(float(segment["pause_after"]) * SAMPLE_RATE), dtype=np.float32))
    audio = np.concatenate(pieces)
    peak = float(np.abs(audio).max())
    return audio * (PEAK / peak) if peak > 0 else audio


def write_wav(path: str, audio: np.ndarray) -> None:
    """Writes 24 kHz mono 16-bit PCM."""
    samples = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(samples.tobytes())


def g2p(terms_path: str) -> None:
    """Prints 'text<TAB>phonemes' per input line, without loading the speech model."""
    pipeline = KPipeline(lang_code="a", repo_id=REPO, model=False)
    with open(terms_path, encoding="utf-8") as handle:
        for line in handle.read().splitlines():
            if line.strip():
                _, tokens = pipeline.g2p(line)
                print(line + "\t" + " ".join(token.phonemes or "?" for token in tokens), flush=True)


def emit(message: dict) -> None:
    """One JSON progress line on stdout."""
    print(json.dumps(message), flush=True)


if __name__ == "__main__":
    {"render": render, "g2p": g2p}[sys.argv[1]](sys.argv[2])
