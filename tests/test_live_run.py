"""Problems found by an independent run on a live site."""
import json

import pytest

import apply_edits
import extract_page
from check_changes import InputError, run
from gsc import load_queries, load_totals
from test_audit import JUDGED, URL, run_audit, write_queries
from test_optimization import ORIGINAL, changes, decision, fails
from textnorm import presence


def test_toc_anchor_rows_do_not_multiply_impressions(tmp_path):
    path = write_queries(tmp_path / "q.tsv", [("red", URL, 1, 44, 0, 11.3), ("red", URL + "#a", 1, 38, 0, 8.9),
                                              ("red", URL + "#b", 0, 21, 0, 8.9), ("blue", URL + "#a", 0, 9, 0, 3),
                                              ("blue", URL + "#b", 2, 7, 0, 5)])
    (rows,) = load_queries(path).values()
    assert [(k["keyword"], k["clicks"], k["impressions"], k["position"]) for k in rows] == [
        ("red", 2, 44, 11.3), ("blue", 2, 9, 3.0)]


def test_json_from_a_connector_is_accepted(tmp_path):
    path = tmp_path / "t.json"
    path.write_text(json.dumps({"status": "done", "data": [{"page": URL, "clicks": 3, "impressions": 50, "position": 4}]}))
    assert list(load_totals(str(path)).values()) == [{"clicks": 3, "impressions": 50, "position": 4.0}]


def test_joined_arabic_question_word():
    assert presence("ماهو التحصيل", "ما هو التحصيل") == "variant"
    assert presence("ماهي الخطة", "ما هي الخطة التشغيلية") == "variant"


def test_banned_wording_on_live_page_is_flagged(tmp_path):
    (tmp_path / "r.json").write_text(json.dumps({"banned": [{"pattern": "for running", "use": "x"}]}))
    row = run_audit(tmp_path, [("red shoes", URL, 0, 200, 0, 2)], {**JUDGED, "main_keyword": "red shoes"},
                    extra=["--rules", str(tmp_path / "r.json")])
    assert any("banned wording on the live page: for running" in f for f in row["flags"])


PAGE = """<html><head><title>T</title><meta property="article:modified_time" content="2026-05-01T10:00:00+00:00"></head>
<body><main><p>menu date</p><div class="elementor-widget elementor-widget-theme-post-content"><p>Text</p></div></main></body></html>"""


def test_elementor_container_and_modified_date():
    out = extract_page.extract(PAGE, URL, [])
    assert out["content"] == "Text" and out["modified"].startswith("2026-05-01")


def test_broad_container_warns(tmp_path, capsys):
    (tmp_path / "p.html").write_text("<main><p>a</p></main>")
    extract_page.main([str(tmp_path / "p.html"), "--url", URL, "--out", str(tmp_path / "o.json")])
    assert "broad container" in capsys.readouterr().out


LONG = {**ORIGINAL, "html": ORIGINAL["html"] + "".join(f"<p>{'filler text ' * 10}{i}</p>" for i in "abcdefghij")}


def big_delete(blocks, scope, reasons):
    html = LONG["html"]
    for i in "abcdefghij"[:blocks]:
        block = f"<p>{'filler text ' * 10}{i}</p>"
        html = html.replace(block, f"<del>{block}</del>")
    log = [{"type": "delete", "why": "off-topic"}] * reasons
    return " ".join(run(LONG, {**decision(), "scope": scope}, changes(html=html, changes=log), {})["fails"])


def test_deletions_are_limited_by_scope():
    assert "of the original text" in big_delete(4, "light", 4)
    assert big_delete(4, "strong", 4) == ""
    assert "of the original text" in big_delete(7, "strong", 7)


def test_every_deletion_needs_its_own_reason():
    assert "4 deletion(s) but 1" in big_delete(4, "strong", 1)


def test_uncovered_keywords_are_one_warning():
    kws = [{"keyword": "green hat"}, {"keyword": "gold ring"}]
    warns = run(ORIGINAL, {**decision(), "strengthen": kws, "gaps": kws}, changes(), {})["warnings"]
    (line,) = [w for w in warns if "green hat" in w]
    assert "gold ring" in line and line.count("green hat") == 1


def test_apply_edits_passes_the_check(tmp_path):
    block = '<p>Red shoes cost 100 riyals. See <a href="/a">sizes</a>.</p>'
    edits = [{"op": "replace", "anchor": block, "new": block.replace("cost", "and blue boots cost"), "why": "gap"}]
    for name, value in (("o", ORIGINAL), ("e", edits), ("c", changes(html=""))):
        (tmp_path / f"{name}.json").write_text(json.dumps(value))
    assert apply_edits.main(["--original", str(tmp_path / "o.json"), "--edits", str(tmp_path / "e.json"),
                             "--changes", str(tmp_path / "c.json")]) == 0
    result = json.loads((tmp_path / "c.json").read_text())
    assert fails(result) == "" and result["changes"][0]["type"] == "edit"


@pytest.mark.parametrize("edits,message", [
    ([{"op": "delete", "anchor": "nope", "why": "x"}], "found 0 times"),
    ([{"op": "delete", "anchor": "Red shoes prices"}], "'why' is empty"),
    ([{"op": "after", "anchor": "</p>", "new": "x", "why": "y"}], "whole tags"),
    ([{"op": "delete", "anchor": "Red shoes prices", "why": "x"},
      {"op": "replace", "anchor": "shoes prices", "new": "a", "why": "x"}], "overlap")])
def test_apply_edits_errors(edits, message):
    with pytest.raises(InputError, match=message):
        apply_edits.apply(ORIGINAL["html"], edits)
