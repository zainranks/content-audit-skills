import json

import pytest

import audit_pages
import extract_page
from decide import DEFAULTS, decide, is_protected
from gsc import InputError, load_queries
from textnorm import maybe_typo, norm_url, presence

URL = "https://example.com/%D8%B5%D9%81%D8%AD%D8%A9/"
OTHER = "https://example.com/other/"
JUDGED = {"intent": "match", "quality": "sound"}


def page(position=8.0, **changes):
    base = {"queries": 5, "clicks": 0, "main": {"position": position}, "main_missing_in": [],
            "main_owner": None, "protected": [], "gaps": [], "ctr_low": None}
    return {**base, **changes}


def level(p, **judgment):
    out = decide(p, {**JUDGED, **judgment}, DEFAULTS)
    return out["level"], out["scope"]


@pytest.mark.parametrize("p,judgment,expected", [
    (page(2.0), {}, ("leave", "")),
    (page(2.0, ctr_low=True), {}, ("ctr_fix", "")),
    (page(2.0, gaps=[1]), {}, ("enhancement", "light")),
    (page(3.4), {}, ("leave", "")),
    (page(8.0, gaps=[1]), {}, ("enhancement", "light")),
    (page(8.0, main_missing_in=["title"]), {}, ("enhancement", "light")),
    (page(2.0, main_owner=OTHER), {}, ("needs_check", "")),
    (page(2.0, main_owner=OTHER), {"roles": "separate"}, ("leave", "")),
    (page(8.0), {}, ("leave", "")),
    (page(14.0), {}, ("enhancement", "expand")),
    (page(14.0), {"intent": "partial"}, ("enhancement", "strong")),
    (page(27.0), {}, ("enhancement", "strong")),
    (page(27.0), {"quality": "weak"}, ("aggressive", "full_rewrite")),
    (page(None), {"quality": "weak"}, ("aggressive", "full_rewrite")),
    (page(27.0, protected=[1]), {"quality": "weak"}, ("enhancement", "strong")),
    (page(27.0, clicks=3), {"quality": "weak"}, ("enhancement", "strong")),
    (page(27.0, clicks=None), {"quality": "weak"}, ("needs_check", "")),
    (page(4.0, clicks=50, protected=[1, 2]), {"intent": "wrong"}, ("aggressive", "full_rewrite")),
    (page(4.0), {"merge_into": OTHER}, ("merge", "")),
    (page(27.0, queries=0), {"quality": "weak"}, ("needs_check", "")),
    (page(27.0), {"quality": "weak", "days_since_change": 5}, ("needs_check", "")),
])
def test_decisions(p, judgment, expected):
    assert level(p, **judgment) == expected


def test_missing_judgment_never_guesses():
    out = decide(page(), {}, DEFAULTS)
    assert out["level"] == "needs_check" and "intent" in out["reason"]


@pytest.mark.parametrize("clicks,position,impressions,expected", [
    (1, 40, 1, True), (0, 5.0, 10, True), (0, 5.1, 500, False), (0, 2, 9, False)])
def test_protected(clicks, position, impressions, expected):
    assert is_protected({"clicks": clicks, "position": position, "impressions": impressions}, DEFAULTS) is expected


@pytest.mark.parametrize("keyword,text,expected", [
    ("ساعات فوسيل", "تسوق ساعات فوسيل الآن", "exact"),
    ("ساعه فوسيل", "ساعة فوسيل", "variant"),
    ("ساعات اصلية", "الساعات الأصلية", "variant"),
    ("fossil watch", "Fossil watches for men", "variant"),
    ("fossil watches egypt", "Fossil watches in Egypt", "reordered"),
    ("red car", "a red door " + "x " * 20 + "car", "scattered"),
    ("سعر", "أسعارنا", "missing"),
])
def test_presence(keyword, text, expected):
    assert presence(keyword, text) == expected


@pytest.mark.parametrize("keyword,expected", [("fossel watches", True), ("fossil boots", False), ("fossil watches", False)])
def test_maybe_typo(keyword, expected):
    assert maybe_typo(keyword, "fossil watches for men") is expected


def test_url_key_joins_encoded_and_fragment():
    assert norm_url(URL + "#part") == norm_url("https://EXAMPLE.com/صفحة/")


def write_queries(path, rows):
    lines = ["# meta {}", "query\tpage\tclicks\timpressions\tctr\tposition"]
    path.write_text("\n".join(lines + ["\t".join(map(str, r)) for r in rows]), encoding="utf-8")
    return str(path)


def test_spelling_variants_merge_with_weighted_position(tmp_path):
    path = write_queries(tmp_path / "q.tsv", [("ساعة", URL, 1, 100, 0, 4), ("ساعه", URL, 0, 300, 0, 8)])
    (kw,), = load_queries(path).values()
    assert (kw["keyword"], kw["clicks"], kw["impressions"], kw["position"]) == ("ساعه", 1, 400, 7.0)
    assert kw["forms"] == ["ساعه", "ساعة"]


def test_bad_export_has_clear_error(tmp_path):
    bad = tmp_path / "q.csv"
    bad.write_text("query,clicks\na,1\n")
    with pytest.raises(InputError, match="no 'page' column"):
        load_queries(str(bad))


def run_audit(tmp_path, rows, judgments, totals=None, extra=()):
    pages = tmp_path / "pages"
    pages.mkdir(exist_ok=True)
    (pages / "a.json").write_text(json.dumps({"url": URL, "title": "red shoes", "h1": "red shoes",
                                              "content": "red shoes for running"}))
    (tmp_path / "j.json").write_text(json.dumps({URL: judgments}))
    argv = ["--queries", write_queries(tmp_path / "q.tsv", rows), "--pages", str(pages),
            "--judgments", str(tmp_path / "j.json"), "--out", str(tmp_path / "out"), *extra]
    if totals is not None:
        (tmp_path / "t.csv").write_text(f"page,clicks,impressions,ctr,position\n{URL},{totals},900,0,9\n")
        argv += ["--totals", str(tmp_path / "t.csv")]
    assert audit_pages.main(argv) == 0
    assert (tmp_path / "out" / "audit.csv").exists()
    return json.loads((tmp_path / "out" / "audit.json").read_text())[0]


def test_end_to_end_groups(tmp_path):
    rows = [("red shoes", URL, 0, 200, 0, 8), ("blue boots", URL, 0, 50, 0, 15), ("shoe repair", URL, 0, 40, 0, 30),
            ("shoe repair", OTHER, 5, 90, 0, 3), ("buy shoes", URL, 1, 5, 0, 12), ("شوز", URL, 0, 60, 0, 9)]
    row = run_audit(tmp_path, rows, {**JUDGED, "main_keyword": "red shoes", "ignore_keywords": ["شوز"]}, totals=4)
    names = {g: [k["keyword"] for k in row[g]] for g in ("protected", "strengthen", "gaps", "link_out")}
    assert names == {"protected": ["buy shoes"], "strengthen": ["red shoes", "blue boots"], "gaps": ["blue boots"],
                     "link_out": ["shoe repair"]}
    assert (row["level"], row["scope"], row["clicks"]) == ("enhancement", "light", 4)
    assert any("3 click(s)" in f for f in row["flags"])


def test_rewrite_needs_totals(tmp_path):
    rows, judgment = [("red shoes", URL, 0, 200, 0, 40)], {"intent": "match", "quality": "weak", "main_keyword": "red shoes"}
    assert run_audit(tmp_path, rows, judgment)["level"] == "needs_check"
    assert run_audit(tmp_path, rows, judgment, totals=0)["level"] == "aggressive"
    assert run_audit(tmp_path, rows, judgment, totals=2)["level"] == "enhancement"


def test_owner_ignores_a_lucky_click():
    row = lambda clicks, impressions: [{"keyword": "k", "key": "k", "clicks": clicks, "impressions": impressions, "position": 5}]
    never = lambda keyword: False
    assert audit_pages.find_owners({"a": row(1, 10), "b": row(0, 500)}, never) == {"k": "b"}
    assert audit_pages.find_owners({"a": row(3, 300), "b": row(0, 500)}, never) == {"k": "a"}


def test_low_ctr_uses_site_curve_only_with_enough_samples():
    kws = [{"keyword": f"k{i}", "position": 3.0, "impressions": 1000, "clicks": 50} for i in range(5)]
    low = {"keyword": "x", "position": 3.0, "impressions": 1000, "clicks": 10}
    curve = audit_pages.ctr_curve({"u": kws}, lambda k: False, DEFAULTS)
    assert audit_pages.ctr_is_low(low, curve, DEFAULTS) is True
    assert audit_pages.ctr_is_low(kws[0], curve, DEFAULTS) is False
    assert audit_pages.ctr_is_low(low, audit_pages.ctr_curve({"u": kws[:4]}, lambda k: False, DEFAULTS), DEFAULTS) is None


def test_bad_judgment_is_rejected(tmp_path, capsys):
    (tmp_path / "j.json").write_text(json.dumps({URL: {"intent": "maybe"}}))
    with pytest.raises(InputError, match="intent must be one of"):
        audit_pages.load_judgments(tmp_path / "j.json")


HTML = """<html><head><title>T &amp; x</title><meta content="Desc" name="description"></head><body><nav>menu</nav>
<h1>Head</h1><div class="a entry-content"><p>One</p><div><h2>Two</h2></div><script>var x='<h2>no</h2>'</script>
<a href='/x'>link</a></div><footer>foot</footer></body></html>"""


def test_extract_nested_container():
    out = extract_page.extract(HTML, URL, ["div.entry-content"])
    assert (out["title"], out["meta"], out["h1"], out["h2"], out["links"]) == ("T & x", "Desc", "Head", ["Two"], ["/x"])
    assert out["content"] == "One Two link"


def test_extract_missing_container():
    with pytest.raises(ValueError, match="container not found"):
        extract_page.extract(HTML, URL, ["div.nope"])
