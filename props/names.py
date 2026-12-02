"""Name matching between ESPN (stats) and sportsbooks (odds)."""
import re
import unicodedata

_SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")

# Add manual fixes here when a book spells a player differently: book name -> ESPN name
ALIASES = {
    "nicolas claxton": "nic claxton",
    "herb jones": "herbert jones",
    "cam thomas": "cameron thomas",
    "kenyon martin": "kj martin",
}


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    s = s.lower().replace(".", "").replace("'", "").replace("-", " ")
    s = _SUFFIX.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)
