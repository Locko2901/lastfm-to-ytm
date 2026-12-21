"""The stat cards: each header card names the /api/stats key it shows, and shows that key's value."""

from __future__ import annotations

import re

from src.cache.tags import TagCache

HEADER_CARD = re.compile(r'<div class="stat-card[^"]*"[^>]*\bdata-stat="(\w+)"[^>]*>\s*<div class="stat-value[^"]*"[^>]*>(.*?)</div>', re.DOTALL)


def test_each_header_card_shows_the_stats_value_it_is_updated_with(client, web_paths):
    tags = TagCache(str(web_paths["TAG_CACHE_FILE"]))
    tags.set("Artist", "Tagged", [{"name": "rock", "count": 100}])
    tags.set("Artist", "Untagged", [])  # Track Tags counts only the first

    cards = dict(HEADER_CARD.findall(client.get("/").get_data(as_text=True)))
    stats = client.get("/api/stats").get_json()

    assert set(cards) == {"resolved", "overrides", "blacklist", "not_found", "cached", "tagged", "last_sync"}
    assert {key: value.strip() for key, value in cards.items() if key != "last_sync"} == {key: str(stats[key]) for key in cards if key != "last_sync"}
    assert cards["tagged"].strip() == "1"


def test_the_scrobbler_cards_show_the_loading_text_until_their_numbers_come(rendered):
    values = re.findall(r'<div class="stat-value[^"]*"\s+id="scrobbler\w+"\s*>(.*?)</div>', rendered("panel-scrobbler"))
    assert values == ["…"] * 7
