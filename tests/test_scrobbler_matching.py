import pytest

from src.scrobbler.matching import (
    ARTIST_DIFFERS,
    MATCH,
    TITLE_DIFFERS,
    VERSION_DIFFERS,
    artist_keys,
    artist_title_readings,
    clean_video_title,
    compare,
    split_artist_title,
    split_title,
    track_key,
)

pytestmark = pytest.mark.usefixtures("no_network")

EN_DASH = chr(0x2013)


def verdict(a_artist, a_title, b_artist, b_title):
    return compare(track_key(a_artist, a_title), track_key(b_artist, b_title))


@pytest.mark.parametrize(
    ("ytm_title", "source_title"),
    [
        ("Bohemian Rhapsody", "Bohemian Rhapsody - Remastered 2011"),
        ("Bohemian Rhapsody (Remastered 2011)", "Bohemian Rhapsody"),
        ("Bohemian Rhapsody - 2011 Remaster", "Bohemian Rhapsody [Remastered]"),
        ("Bohemian Rhapsody", "Bohemian Rhapsody - Single Version"),
        ("Bohemian Rhapsody", "Bohemian Rhapsody - Radio Edit"),
    ],
)
def test_remasters_and_edits_are_the_same_track(ytm_title, source_title):
    assert verdict("Queen", ytm_title, "Queen", source_title) == MATCH


@pytest.mark.parametrize(
    ("ytm_artists", "ytm_title", "source_artist", "source_title"),
    [
        (["Daft Punk", "Pharrell Williams"], "Get Lucky", "Daft Punk", "Get Lucky (feat. Pharrell Williams)"),
        (["Daft Punk"], "Get Lucky (feat. Pharrell Williams)", "Daft Punk feat. Pharrell Williams", "Get Lucky"),
        (["Daft Punk", "Pharrell Williams", "Nile Rodgers"], "Get Lucky", "Daft Punk & Pharrell Williams", "Get Lucky"),
        (["Daft Punk"], "Get Lucky ft. Pharrell Williams", "Daft Punk", "Get Lucky"),
        (["Pharrell Williams"], "Get Lucky", "Daft Punk feat. Pharrell Williams", "Get Lucky"),
    ],
)
def test_featured_artists_do_not_break_a_match(ytm_artists, ytm_title, source_artist, source_title):
    assert compare(track_key(ytm_artists, ytm_title), track_key(source_artist, source_title)) == MATCH


def test_live_version_is_a_near_miss_not_a_match():
    assert verdict("Oasis", "Wonderwall (Live)", "Oasis", "Wonderwall") == VERSION_DIFFERS
    assert verdict("Oasis", "Wonderwall - Live at Knebworth", "Oasis", "Wonderwall") == VERSION_DIFFERS


def test_two_live_versions_match_each_other():
    assert verdict("Oasis", "Wonderwall - Live at Knebworth", "Oasis", "Wonderwall (Live)") == MATCH


def test_song_with_live_in_its_name_is_not_a_version():
    assert verdict("Oasis", "Live Forever", "Oasis", "Live Forever - Remastered") == MATCH
    assert verdict("Oasis", "Live Forever (Live)", "Oasis", "Live Forever") == VERSION_DIFFERS


@pytest.mark.parametrize("version", ["Remix", "Acoustic", "Instrumental", "Sped Up", "Demo"])
def test_other_versions_differ_from_the_original(version):
    assert verdict("Artist", f"Song ({version})", "Artist", "Song") == VERSION_DIFFERS


def test_same_title_by_another_artist_is_a_near_miss():
    assert verdict("Johnny Cash", "Hurt", "Nine Inch Nails", "Hurt") == ARTIST_DIFFERS


def test_another_song_by_the_same_artist_differs():
    assert verdict("Queen", "Bohemian Rhapsody", "Queen", "Somebody to Love") == TITLE_DIFFERS


def test_case_accents_and_punctuation_are_ignored():
    assert verdict("Beyoncé", "Déjà Vu", "BEYONCE", "deja vu") == MATCH
    assert verdict("Guns N' Roses", "Sweet Child O' Mine", "Guns N Roses", "Sweet Child O Mine") == MATCH
    assert verdict("Artist", "Don't Stop", "Artist", "Dont Stop") == MATCH


def test_leading_the_is_ignored_in_artists():
    assert verdict("The Beatles", "Let It Be", "Beatles", "Let It Be") == MATCH


def test_music_video_title_with_artist_prefix_matches_the_song():
    ytm = track_key(["Rick Astley"], "Rick Astley - Never Gonna Give You Up (Official Music Video)")
    assert compare(ytm, track_key("Rick Astley", "Never Gonna Give You Up")) == MATCH


def test_topic_channel_artist_matches():
    assert verdict(["Some Band - Topic"], "Song", "Some Band", "Song") == MATCH


def test_artist_split_does_not_cut_words_containing_x():
    keys = artist_keys("Alex Turner")
    assert "alexturner" in keys
    assert "ale" not in keys
    assert artist_keys("Calvin Harris x Dua Lipa") >= {"calvinharris", "dualipa"}


def test_artist_split_takes_plus_and_vs_between_names():
    assert artist_keys("Armin van Buuren vs. Vini Vici") >= {"arminvanbuuren", "vinivici"}
    assert artist_keys("Florence + the Machine") >= {"florencethemachine", "florence", "machine"}
    assert verdict(["Florence + the Machine"], "Dog Days Are Over", "Florence + the Machine", "Dog Days Are Over") == MATCH
    assert artist_keys("C+C Music Factory") == {"ccmusicfactory"}


def test_split_title_separates_core_and_qualifiers():
    core, qualifiers = split_title("Song - Live at Wembley")
    assert core == "song"
    assert "live" in qualifiers
    core, _ = split_title("Part One - The Beginning")
    assert core == "part one - the beginning"


def test_clean_video_title_keeps_meaningful_brackets():
    assert clean_video_title("Artist - Song (Official Video) [4K]", "Artist") == "Song"
    assert clean_video_title("Song (Live)", "Artist") == "Song (Live)"
    assert clean_video_title("Other - Song", "Artist") == "Other - Song"


@pytest.mark.parametrize(
    ("channel", "upload_title", "artist", "title"),
    [
        ("top40music", "Alides Hidding - Hollywood Seven", "Alides Hidding", "Hollywood Seven"),
        ("RevenantEntertainment", "kataruma - don't worry, i'll always be here for you", "kataruma", "don't worry, i'll always be here for you"),
        ("Lockoo", "Shinse - Mayonaka DanceHall!!! (Feat. Hannah Rite)", "Shinse", "Mayonaka DanceHall!!!"),
        ("amigito", "Igorrr & Ruby My Dear - Alain", "Igorrr", "Alain"),
        ("Some Channel", "Artist - Song (Official Video)", "Artist", "Song"),
        ("Some Channel", f"Artist {EN_DASH} Song [Lyrics]", "Artist", "Song"),
    ],
)
def test_an_upload_named_after_its_channel_is_the_song_its_title_names(channel, upload_title, artist, title):
    assert verdict(channel, upload_title, artist, title) == MATCH
    assert verdict(artist, title, channel, upload_title) == MATCH


def test_two_uploads_of_one_song_by_different_channels_match():
    assert verdict("Channel A", "Artist - Song", "Channel B", "Artist - Song (Official Audio)") == MATCH


def test_an_upload_keeps_its_version():
    assert verdict("enjinniee", "aespa - Hold On Tight (sped up)", "aespa", "Hold On Tight (Sped Up)") == MATCH
    assert verdict("enjinniee", "aespa - Hold On Tight (sped up)", "aespa", "Hold On Tight") == VERSION_DIFFERS
    assert verdict("Channel", "Queen - Bohemian Rhapsody (Remix)", "Queen", "Bohemian Rhapsody") == VERSION_DIFFERS
    assert verdict("Channel", "Queen - Bohemian Rhapsody - Live at Wembley", "Queen", "Bohemian Rhapsody") == VERSION_DIFFERS
    cover = "Camellia - Splatter Party (Feat. Hatsune Miku) [Xena Galia Cover || XH / KYURO3]"
    assert verdict("XH", cover, "Camellia", "Splatter Party (Feat. Hatsune Miku)") == VERSION_DIFFERS


@pytest.mark.parametrize(
    ("channel", "upload_title", "artist", "title", "expected"),
    [
        ("Channel", "Nine Inch Nails - Hurt", "Johnny Cash", "Hurt", ARTIST_DIFFERS),
        ("Channel", "Hurt", "Johnny Cash", "Hurt", ARTIST_DIFFERS),
        ("Zen - Kun", "Nightcore - Rockefeller Street", "Getter Jaani", "Rockefeller Street", ARTIST_DIFFERS),
        ("Channel", "Queen Bohemian Rhapsody", "Queen", "Bohemian Rhapsody", TITLE_DIFFERS),
        ("Channel", "Queens - Bohemian Rhapsody", "Queen", "Bohemian Rhapsody", ARTIST_DIFFERS),
        ("Channel", "Queen - Bohemian Rhapsody Pt. 2", "Queen", "Bohemian Rhapsody", TITLE_DIFFERS),
        ("Common Sense", "Where Did You Sleep Last Night - Arshenic", "Arshenic", "Where Did You Sleep Last Night", TITLE_DIFFERS),
        ("Murmast", "BIGBANG UNTIL WHENEVER Lyrics", "BIGBANG", "UNTIL WHENEVER", TITLE_DIFFERS),
    ],
)
def test_the_artist_is_only_ignored_when_the_title_names_artist_and_title_in_full(channel, upload_title, artist, title, expected):
    assert verdict(channel, upload_title, artist, title) == expected
    assert verdict(artist, title, channel, upload_title) == expected


def test_a_title_with_a_dash_still_needs_a_shared_artist():
    assert verdict("Ado", "踊 - Odo", "Ado", "踊") == TITLE_DIFFERS
    assert verdict("BXZX and BRZ", "Song - Hardstyle", "Someone", "Hardstyle") == ARTIST_DIFFERS
    assert track_key("Artist", "Song").credited == ()
    assert track_key("Channel", "Artist - Song").credited == (track_key("Artist", "Song"),)


@pytest.mark.parametrize(
    ("video_title", "expected"),
    [
        ("a-ha - Take On Me", ("a-ha", "Take On Me")),
        ("Jay-Z - 99 Problems (Official Video)", ("Jay-Z", "99 Problems")),
        (f"Artist {EN_DASH} Song", ("Artist", "Song")),
        ("Artist - Re-Make", ("Artist", "Re-Make")),
        ("Artist-Title", ("Artist", "Title")),
        ("Artist - Song - Live at Wembley", ("Artist", "Song - Live at Wembley")),
        ("Jay-Z -99 Problems", ("Jay-Z", "99 Problems")),
        ("No dash at all", None),
        ("Artist - (Official Video)", None),
    ],
)
def test_an_upload_title_splits_at_the_dash_with_a_space_beside_it(video_title, expected):
    assert split_artist_title(video_title) == expected


def test_every_dash_is_a_reading_the_separator_first():
    assert artist_title_readings("a-ha - Take On Me") == [("a-ha", "Take On Me"), ("a", "ha - Take On Me")]
    assert artist_title_readings("Jay-Z - 99 Problems (Official Video)") == [("Jay-Z", "99 Problems"), ("Jay", "Z - 99 Problems")]


def test_a_music_video_loses_a_hyphenated_artist_prefix():
    assert clean_video_title("Jay-Z - 99 Problems (Official Video)", "JAY-Z") == "99 Problems"
    assert clean_video_title("a-ha - Take On Me (Official Video) [4K]", "a-ha") == "Take On Me"
    assert clean_video_title("Artist - Re-Make", "Artist") == "Re-Make"


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (("Jay", "Z - 99 Problems"), ("Jay-Z", "99 Problems")),
        (("a", "ha - Take On Me"), ("a-ha", "Take On Me")),
    ],
)
def test_plays_named_before_and_after_the_fix_both_match_a_desktop_scrobblers_listen(before, now):
    desktop = ("top40music", f"{now[0]} - {now[1]}")
    assert verdict(*before, *desktop) == MATCH
    assert verdict(*now, *desktop) == MATCH
    assert verdict(*before, *before) == MATCH
    assert verdict(now[0], now[1], now[0], now[1]) == MATCH
