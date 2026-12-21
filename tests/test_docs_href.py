"""One helper builds every docs link: the templates call it, and tips.js fills in the address it gives for a pattern."""

from __future__ import annotations

from web.services.dashboard import DOCS_URL, docs_href


def test_a_page_a_page_with_an_anchor_and_the_start_page():
    assert docs_href("migration") == f"{DOCS_URL}migration/"
    assert docs_href("migration#the-image-name") == f"{DOCS_URL}migration/#the-image-name"
    assert docs_href() == DOCS_URL


def test_the_notices_link_to_the_migration_guide_with_the_helper(client, monkeypatch):
    from web.routes import api

    monkeypatch.setattr(api, "get_scrobble_source", lambda: "lastfm")
    html = client.get("/api/panel/notices").get_data(as_text=True)
    assert f'href="{docs_href("migration")}"' in html


def test_the_dashboard_gives_tips_js_the_helper_s_address_for_a_pattern(client):
    html = client.get("/").get_data(as_text=True)
    assert f'data-docs-href="{docs_href("{page}#{anchor}")}"' in html
    assert f'href="{DOCS_URL}"' in html
