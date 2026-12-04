import re
import unicodedata

try:
    from unidecode import unidecode as _unidecode
except ImportError:
    from text_unidecode import unidecode as _unidecode

RE_FEAT_CLAUSE = re.compile(r"\b(?:feat(?:\.|uring)?|ft\.?|with)\b.*$", flags=re.IGNORECASE)
RE_ARTIST_SPLIT = re.compile(
    r"\s+(?:x|\+)\s+|\s*(?:,|&|×|\/|;|\band\b|\bwith\b|\bvs\b\.?|\bfeat(?:\.|uring)?\b|\bft\.?\b)\s*",
    flags=re.IGNORECASE,
)
# The en and em dash in RE_DASH match dashes in titles from YouTube Music and the listen
# sources: data, not our text. tests/test_no_dashes.py allows them on this one line.
RE_DASH = re.compile(r"\s*[-–—]\s*")
RE_TOPIC_SUFFIX = re.compile(RE_DASH.pattern + r"topic\b", flags=re.IGNORECASE)

BRACKET_PAIRS = [
    ("(", ")"),
    ("[", "]"),
    ("{", "}"),
    ("（", "）"),
    ("【", "】"),
    ("「", "」"),
    ("『", "』"),
    ("〈", "〉"),
    ("《", "》"),
    ("＜", "＞"),
    ("‹", "›"),
    ("⟨", "⟩"),
]
RE_BRACKETED = [re.compile(re.escape(left) + r"[^" + re.escape(right) + r"]*" + re.escape(right)) for (left, right) in BRACKET_PAIRS]

UPLOADER_NOISE = {
    "official",
    "vevo",
    "topic",
    "music",
    "records",
    "recordings",
    "recording",
    "channel",
    "tv",
    "label",
    "auto-generated",
    "auto",
    "generated",
    "wmg",
    "umg",
    "smg",
    "sony",
    "universal",
    "warner",
    "publishing",
    "inc",
    "ltd",
    "co",
    "entertainment",
}


def collapse_ws(s: str) -> str:
    """Collapse whitespace to single spaces."""
    return " ".join(s.split())


def nfkc_casefold(s: str) -> str:
    """Normalize to NFKC and casefold."""
    return unicodedata.normalize("NFKC", s).casefold()


def ascii_fold(s: str) -> str:
    """Normalize to ASCII via unidecode."""
    return str(_unidecode(unicodedata.normalize("NFKC", s).casefold()))


def alnum_space(s: str) -> str:
    """Keep only alphanumeric chars, replace others with space."""
    return "".join(ch if ch.isalnum() else " " for ch in s)


def normalize_base(s: str) -> str:
    """Base normalization: NFKC casefolding + ampersand replacement."""
    return collapse_ws(nfkc_casefold(s).replace("&", " and "))


def tokens(s: str) -> set[str]:
    """Extract normalized token set from string."""
    if not s:
        return set()
    base = normalize_base(s)
    t1 = set(filter(None, alnum_space(base).split()))
    folded = ascii_fold(base)
    if folded and folded != base:
        t2 = set(filter(None, alnum_space(folded).split()))
        t1 |= t2
    return t1


def strip_feat_clauses(s: str) -> str:
    """Remove featuring clauses from string."""
    return RE_FEAT_CLAUSE.sub("", s)


def remove_bracketed(s: str) -> str:
    """Remove bracketed content from string."""
    prev = None
    while s and prev != s:
        prev = s
        for pat in RE_BRACKETED:
            s = pat.sub(" ", s)
    return s


def match_key(s: str) -> str:
    """Generate a match key for string comparison."""
    return collapse_ws(alnum_space(ascii_fold(s or "")))


def dash_splits(text: str) -> list[tuple[str, str]]:
    """Every way to split ``text`` in two at one of its dashes, the likeliest artist and title first.

    A dash with a space on either side separates an artist from a title; a
    dash inside a word ("a-ha", "Jay-Z", "Re-Make") only does when the text has
    no other. So "a-ha - Take On Me" splits after "a-ha" first, and after "a"
    last. Both parts are stripped.
    """
    found = [(m.group(0) == m.group(0).strip(), text[: m.start()].strip(), text[m.end() :].strip()) for m in RE_DASH.finditer(text)]
    return [(left, right) for _inside_a_word, left, right in sorted(found, key=lambda split: split[0])]


def split_at_dash(text: str) -> tuple[str, str] | None:
    """``text`` split into artist and title at the dash that separates them (see ``dash_splits``), or None without a dash."""
    splits = dash_splits(text)
    return splits[0] if splits else None


def clean_uploader_name(author: str) -> str:
    """Clean uploader name by removing common noise words."""
    s = normalize_base(author or "")
    s = RE_TOPIC_SUFFIX.sub(" ", s)
    toks = [t for t in tokens(s) if t not in UPLOADER_NOISE]
    return " ".join(toks)
