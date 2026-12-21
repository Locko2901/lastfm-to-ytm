"""One place builds the YouTube Music addresses, for the Python code and (as Jinja globals) for the templates."""

from __future__ import annotations

import pytest

from src.cache.search import SearchCache, SearchOverrides
from src.ytm import ytm_playlist_url, ytm_watch_url
from web.services.export import track_url


def test_a_track_and_a_playlist_address():
    assert ytm_watch_url("vidAAAAAAAA") == "https://music.youtube.com/watch?v=vidAAAAAAAA"
    assert ytm_playlist_url("PL123") == "https://music.youtube.com/playlist?list=PL123"


def test_an_export_links_a_track_only_when_it_has_a_video():
    assert track_url("vidAAAAAAAA") == ytm_watch_url("vidAAAAAAAA")
    assert track_url("") == ""


@pytest.mark.parametrize("panel", ["overrides", "cache"])
def test_the_panels_link_their_tracks_with_the_same_helper(client, web_paths, panel):
    SearchOverrides(str(web_paths["OVERRIDES_FILE"])).set("Ada", "One", "vidAAAAAAAA", reason="r")
    SearchCache(str(web_paths["SEARCH_CACHE_FILE"])).set("Ada", "One", "vidAAAAAAAA")
    html = client.get(f"/api/panel/{panel}").get_data(as_text=True)
    assert f'href="{ytm_watch_url("vidAAAAAAAA")}"' in html
