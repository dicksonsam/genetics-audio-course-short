"""Assembles the publishable site: the web player, audio files, transcripts, episode index and podcast feed."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .course import Course, Episode
from .feed import FeedItem, build_feed
from .render import read_manifest
from .script import parse_script, transcript_html


@dataclass(frozen=True)
class BuildResult:
    """Which episodes went into the site and which were left out because they have no audio yet."""

    included: list[Episode]
    missing_audio: list[Episode]


def build_site(course: Course, audio_dir: Path, web_dir: Path, out_dir: Path) -> BuildResult:
    """
    Writes the site to `out_dir`, replacing whatever was there. Only episodes with rendered audio are included, so
    a partly rendered course can still be published.
    """
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(web_dir, out_dir)
    (out_dir / "audio").mkdir()
    (out_dir / "transcripts").mkdir()
    # GitHub Pages runs Jekyll unless told not to; Jekyll would skip nothing we need, but it slows publishing.
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    items: list[FeedItem] = []
    entries: list[dict] = []
    missing: list[Episode] = []
    for episode in course.episodes:
        manifest = read_manifest(audio_dir, episode)
        if manifest is None or not episode.path.is_file():
            missing.append(episode)
            continue
        audio_path = f"audio/{episode.stem}.m4a"
        transcript_path = f"transcripts/{episode.stem}.html"
        shutil.copyfile(audio_dir / f"{episode.stem}.m4a", out_dir / audio_path)
        blocks = parse_script(episode.path.read_text(encoding="utf-8"))
        (out_dir / transcript_path).write_text(transcript_html(blocks), encoding="utf-8")
        items.append(FeedItem(episode, audio_path, manifest["bytes"], manifest["seconds"]))
        entries.append(
            {
                "number": episode.number,
                "part": episode.part,
                "title": episode.title,
                "description": episode.description,
                # The render key changes when the audio does, so the query string stops a phone playing a stale
                # cached file after an episode is re-rendered.
                "audio": f"{audio_path}?v={manifest['key'][:8]}",
                "seconds": manifest["seconds"],
                "transcript": transcript_path,
            }
        )

    index = {
        "title": course.title,
        "subtitle": course.subtitle,
        "description": course.description,
        "feed": course.base_url + "feed.xml",
        "parts": [{"number": p.number, "title": p.title} for p in course.parts],
        "episodes": entries,
    }
    (out_dir / "episodes.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "feed.xml").write_text(build_feed(course, items), encoding="utf-8")
    return BuildResult(included=[i.episode for i in items], missing_audio=missing)
