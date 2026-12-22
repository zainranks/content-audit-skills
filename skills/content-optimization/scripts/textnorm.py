"""Text matching shared by the audit and optimization scripts (Arabic + English).

The same file ships in both skills; tests/test_shared.py fails if the copies differ.
"""
import difflib
import functools
import re
import urllib.parse

AR_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
AR_WORD = re.compile(r"[\u0600-\u06FF]")
AR_JOINED = re.compile(r"\bماه([وي])\b")     # ماهو = ما هو
AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
CACHE_TEXTS = 256         # long page texts are matched against hundreds of keywords
TYPO_RATIO = 0.75         # similarity that suggests a misspelling of a word on the page
MIN_TYPO_WORD = 4
MIN_STEM = 3              # never strip a word below this length
REORDER_SLACK = 2         # extra words allowed when keyword words appear in another order

# Best to worst. A protected keyword may never move down this list.
STATUSES = ("exact", "variant", "reordered", "scattered", "missing")
RANK = {status: len(STATUSES) - i for i, status in enumerate(STATUSES)}


@functools.lru_cache(maxsize=CACHE_TEXTS)
def base(text):
    """Lower-case, drop diacritics and punctuation, keep the spelling."""
    text = DIACRITICS.sub("", (text or "").lower()).translate(AR_DIGITS)
    text = re.sub(r"[’']s\b", "s", text)
    text = re.sub(r"[^\w\s]|_", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@functools.lru_cache(maxsize=CACHE_TEXTS)
def letters(text):
    """base() plus unified Arabic letters, so ساعه = ساعة, اسعار = أسعار and ماهو = ما هو."""
    return AR_JOINED.sub(r"ما ه\1", base(text).translate(AR_LETTERS))


@functools.lru_cache(maxsize=None)
def stem(word):
    """Very light stem: article/prefix in Arabic, plural s in English."""
    word = letters(word)
    if AR_WORD.search(word):
        for prefix in AR_PREFIXES:
            if word.startswith(prefix) and len(word) - len(prefix) >= MIN_STEM:
                return word[len(prefix):]
        return word
    if word.endswith("es") and word[:-2].endswith(("ch", "sh", "x", "ss")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > MIN_STEM:
        return word[:-1]
    return word


@functools.lru_cache(maxsize=CACHE_TEXTS)
def stems(text):
    return tuple(stem(w) for w in letters(text).split())


def count(phrase, text):
    """Whole-phrase count; both arguments must already be normalised the same way."""
    if not phrase:
        return 0
    return len(re.findall(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


def presence(keyword, text):
    """How the keyword appears in the text: one of STATUSES."""
    if not base(keyword):
        return "missing"
    if count(base(keyword), base(text)):
        return "exact"
    if count(letters(keyword), letters(text)):
        return "variant"
    target, words = stems(keyword), stems(text)
    size = len(target)
    if any(words[i:i + size] == target for i in range(len(words) - size + 1)):
        return "variant"
    wanted, window = set(target), size + REORDER_SLACK
    if any(wanted <= set(words[i:i + window]) for i in range(len(words))):
        return "reordered"
    return "scattered" if wanted <= set(words) else "missing"


def maybe_typo(keyword, text):
    """True when every word is on the page or looks like a misspelling of a word that is."""
    words = set(stems(text))
    unknown = [w for w in stems(keyword) if w not in words]
    return bool(unknown) and all(
        len(w) >= MIN_TYPO_WORD and difflib.get_close_matches(w, words, n=1, cutoff=TYPO_RATIO) for w in unknown)


def norm_url(url):
    """One key per page: decoded path, no fragment. GSC reports /page/#section as separate rows."""
    parts = urllib.parse.urlsplit((url or "").strip())
    path = urllib.parse.unquote(parts.path) or "/"
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}{query}"
