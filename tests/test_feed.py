"""The podcast feed, read back with an XML parser."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import timedelta
from email.utils import parsedate_to_datetime

from genetics_audio.feed import ITUNES, FeedItem, build_feed

NS = {"itunes": ITUNES, "atom": "http://www.w3.org/2005/Atom"}


def items_for(course, numbers=(1, 2, 3)):
    return [
        FeedItem(course.episodes[n - 1], f"audio/{course.episodes[n - 1].stem}.m4a", 1000 * n, 100.4 * n)
        for n in numbers
    ]


def channel(xml: str) -> ET.Element:
    return ET.fromstring(xml.encode("utf-8")).find("channel")


def test_feed_is_rss_2_with_an_xml_declaration(course):
    xml = build_feed(course, items_for(course))

    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    root = ET.fromstring(xml.encode("utf-8"))
    assert root.tag == "rss" and root.get("version") == "2.0"


def test_channel_is_serial_blocked_and_points_to_itself(course):
    ch = channel(build_feed(course, items_for(course)))

    assert ch.findtext("title") == "Test Course"
    assert ch.findtext("link") == "https://example.org/course/"
    assert ch.findtext("itunes:type", namespaces=NS) == "serial"
    assert ch.findtext("itunes:block", namespaces=NS) == "Yes"
    assert ch.find("atom:link", NS).get("href") == "https://example.org/course/feed.xml"
    assert ch.find("atom:link", NS).get("rel") == "self"
    assert ch.find("itunes:image", NS).get("href") == "https://example.org/course/cover.png"


def test_one_item_per_rendered_episode_in_course_order(course):
    # Passed out of order and without episode 2.
    ch = channel(build_feed(course, list(reversed(items_for(course, (1, 3))))))

    items = ch.findall("item")
    assert [i.findtext("itunes:episode", namespaces=NS) for i in items] == ["1", "3"]
    assert [i.findtext("title") for i in items] == ["1. What DNA is", "3. Alleles"]


def test_enclosure_has_absolute_url_length_and_type(course):
    item = channel(build_feed(course, items_for(course, (2,)))).find("item")

    enclosure = item.find("enclosure")
    assert enclosure.get("url") == "https://example.org/course/audio/02-genes.m4a"
    assert enclosure.get("length") == "2000"
    assert enclosure.get("type") == "audio/x-m4a"


def test_guid_comes_from_slug_and_survives_a_rerender(course):
    episode = course.episodes[0]
    first = channel(build_feed(course, [FeedItem(episode, "audio/01-dna.m4a", 10, 60)])).find("item")
    again = channel(build_feed(course, [FeedItem(episode, "audio/01-dna-v2.m4a", 99, 75)])).find("item")

    assert first.find("guid").text == "https://example.org/course/episode/dna"
    assert first.find("guid").get("isPermaLink") == "false"
    assert again.find("guid").text == first.find("guid").text


def test_duration_is_whole_seconds(course):
    episode = course.episodes[0]
    item = channel(build_feed(course, [FeedItem(episode, "audio/01-dna.m4a", 10, 754.6)])).find("item")

    assert item.findtext("itunes:duration", namespaces=NS) == "755"


def test_pub_dates_are_rfc_2822_one_minute_apart_in_course_order(course):
    items = channel(build_feed(course, items_for(course))).findall("item")

    dates = [parsedate_to_datetime(i.findtext("pubDate")) for i in items]
    assert dates[0] == course.published_at(course.episodes[0])
    assert all(d.utcoffset() == timedelta(0) for d in dates)
    assert dates[1] - dates[0] == timedelta(minutes=1) and dates[2] - dates[1] == timedelta(minutes=1)


def test_item_description_names_the_part(course):
    item = channel(build_feed(course, items_for(course, (3,)))).find("item")

    assert item.findtext("description") == "Part 2: Inheritance. Versions of a gene."


def test_ampersands_and_angle_brackets_are_escaped(course):
    xml = build_feed(course, items_for(course, (2,)))

    assert "Genes &amp; &lt;proteins" in xml
    assert "Genes & <proteins" not in xml
    ch = channel(xml)  # parsing at all shows the escaping is valid
    assert ch.findtext("description") == "Genes & <proteins> for testing"
    item = ch.find("item")
    assert item.findtext("title") == "2. Genes & proteins"
    assert item.findtext("description") == "Part 1: Basics. From <gene> to protein."


def test_feed_without_rendered_episodes_is_valid_and_empty(course):
    ch = channel(build_feed(course, []))

    assert ch.findall("item") == []
    assert ch.findtext("title") == "Test Course"
