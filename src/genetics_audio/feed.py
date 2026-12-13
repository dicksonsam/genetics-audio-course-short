"""Builds the podcast RSS feed so the course can be followed by URL in a podcast app."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import format_datetime

from .course import Course, Episode

ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM = "http://www.w3.org/2005/Atom"


@dataclass(frozen=True)
class FeedItem:
    """A rendered episode: its metadata plus the size and length of its audio file."""

    episode: Episode
    audio_path: str  # relative to the site root, e.g. "audio/07-mutations.m4a"
    size_bytes: int
    seconds: float


def build_feed(course: Course, items: list[FeedItem]) -> str:
    """
    RSS 2.0 with the iTunes tags podcast apps expect. The feed is marked `serial` so apps play oldest first, and
    `block` so it is not listed in podcast directories: it is meant to be added by URL.
    """
    ET.register_namespace("itunes", ITUNES)
    ET.register_namespace("atom", ATOM)
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")

    _text(channel, "title", course.title)
    _text(channel, "link", course.base_url)
    _text(channel, "description", course.description)
    _text(channel, "language", course.language)
    ET.SubElement(
        channel,
        f"{{{ATOM}}}link",
        {"href": course.base_url + "feed.xml", "rel": "self", "type": "application/rss+xml"},
    )
    _text(channel, f"{{{ITUNES}}}author", course.author)
    _text(channel, f"{{{ITUNES}}}subtitle", course.subtitle)
    _text(channel, f"{{{ITUNES}}}summary", course.description)
    _text(channel, f"{{{ITUNES}}}type", "serial")
    _text(channel, f"{{{ITUNES}}}explicit", "false")
    _text(channel, f"{{{ITUNES}}}block", "Yes")
    ET.SubElement(channel, f"{{{ITUNES}}}image", {"href": course.base_url + "cover.png"})
    category = ET.SubElement(channel, f"{{{ITUNES}}}category", {"text": "Science"})
    ET.SubElement(category, f"{{{ITUNES}}}category", {"text": "Life Sciences"})

    for item in sorted(items, key=lambda i: i.episode.number):
        episode = item.episode
        entry = ET.SubElement(channel, "item")
        _text(entry, "title", f"{episode.number}. {episode.title}")
        part = course.part(episode.part)
        _text(entry, "description", f"Part {part.number}: {part.title}. {episode.description}")
        url = course.base_url + item.audio_path
        ET.SubElement(entry, "enclosure", {"url": url, "length": str(item.size_bytes), "type": "audio/x-m4a"})
        # The guid is built from the slug, not the audio file or the number, so apps keep the listener's position
        # when audio is re-rendered or an episode is inserted before this one.
        guid = ET.SubElement(entry, "guid", {"isPermaLink": "false"})
        guid.text = f"{course.base_url}episode/{episode.slug}"
        _text(entry, "pubDate", format_datetime(course.published_at(episode)))
        _text(entry, f"{{{ITUNES}}}duration", str(round(item.seconds)))
        _text(entry, f"{{{ITUNES}}}episode", str(episode.number))
        _text(entry, f"{{{ITUNES}}}episodeType", "full")
        _text(entry, f"{{{ITUNES}}}explicit", "false")

    ET.indent(rss)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"


def _text(parent: ET.Element, tag: str, text: str) -> None:
    """Adds a child element holding text."""
    ET.SubElement(parent, tag).text = text
