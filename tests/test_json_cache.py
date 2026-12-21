import json

from src.cache import JSONCache


def _cache(tmp_path, name=".cache.json"):
    c = JSONCache(str(tmp_path / name))
    c._load()
    return c


def test_load_missing_file_starts_empty(tmp_path):
    c = _cache(tmp_path)
    assert c.size() == 0


def test_save_and_reload_roundtrip(tmp_path):
    path = tmp_path / ".cache.json"
    c = JSONCache(str(path))
    c._load()
    c._cache["a"] = {"x": 1}
    c._save()

    fresh = JSONCache(str(path))
    fresh._load()
    assert fresh._cache == {"a": {"x": 1}}


def test_save_is_atomic_no_tmp_left_behind(tmp_path):
    path = tmp_path / ".cache.json"
    c = JSONCache(str(path))
    c._load()
    c._cache["k"] = 1
    c._save()
    assert path.exists()
    assert not path.with_suffix(".tmp").exists()


def test_corrupted_file_resets_to_empty(tmp_path):
    path = tmp_path / ".cache.json"
    path.write_text("{ this is not valid json", encoding="utf-8")
    c = JSONCache(str(path))
    c._load()
    assert c._cache == {}


def test_clear_empties_and_persists(tmp_path):
    path = tmp_path / ".cache.json"
    c = JSONCache(str(path))
    c._load()
    c._cache.update({"a": 1, "b": 2})
    c._save()
    c.clear()
    assert c.size() == 0

    fresh = JSONCache(str(path))
    fresh._load()
    assert fresh._cache == {}


def test_save_records_write_metric(tmp_path):
    c = _cache(tmp_path)
    before = c.get_metrics().writes
    c._cache["k"] = 1
    c._save()
    assert c.get_metrics().writes == before + 1


def test_get_stats_exposes_metrics_snapshot(tmp_path):
    c = _cache(tmp_path)
    c.get_metrics().record_hit()
    c.get_metrics().record_miss()
    stats = c.get_stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["total_reads"] == 2
    assert stats["hit_rate_percent"] == 50.0


def test_save_writes_indented_json(tmp_path):
    path = tmp_path / ".cache.json"
    c = JSONCache(str(path))
    c._load()
    c._cache["k"] = {"nested": True}
    c._save()
    assert len(path.read_text(encoding="utf-8").splitlines()) > 1
    assert json.loads(path.read_text(encoding="utf-8")) == {"k": {"nested": True}}


def test_shared_entry_methods(tmp_path):
    from src.cache import track_id_key

    path = tmp_path / ".cache.json"
    c = JSONCache(str(path))
    c._cache = {track_id_key("A", "Song"): {"n": 1}, "b|other": {"n": 2}, "c|third": {"n": 3}}

    assert c.items() == [("a|song", {"n": 1}), ("b|other", {"n": 2}), ("c|third", {"n": 3})]
    assert c.delete_by_track("A", "SONG") is True
    assert c.delete_by_track("A", "Song") is False
    assert c.delete_keys(["b|other", "missing", "b|other"]) == 1
    assert json.loads(path.read_text()) == {"c|third": {"n": 3}}


def test_caches_create_their_folder(tmp_path):
    from src.cache.playlist import PlaylistCache
    from src.cache.search import SearchCache, SearchOverrides
    from src.cache.tags import TagCache, TagOverrides

    for kind in (SearchCache, SearchOverrides, TagCache, TagOverrides, PlaylistCache):
        folder = tmp_path / kind.__name__ / "nested"
        kind(str(folder / "file.json"))
        assert folder.is_dir()


def test_overrides_sections_put_and_pop(tmp_path):
    from src.cache import JSONOverrides

    class TwoSections(JSONOverrides):
        _SECTIONS = ("_overrides", "_blacklist")

    path = tmp_path / "overrides.json"
    ov = TwoSections(str(path))
    assert ov._cache == {"_overrides": {}, "_blacklist": {}}

    ov._put("_blacklist", "a|song", {"reason": "x"})
    assert json.loads(path.read_text()) == {"_overrides": {}, "_blacklist": {"a|song": {"reason": "x"}}}
    assert ov._section("_blacklist") == {"a|song": {"reason": "x"}}
    assert ov._section("_missing") == {}
    assert ov._pop("_blacklist", "a|song") is True
    assert ov._pop("_blacklist", "a|song") is False
    assert ov._pop("_missing", "a|song") is False
    assert json.loads(path.read_text()) == {"_overrides": {}, "_blacklist": {}}
    assert ov.get_stats()["writes"] == 2
