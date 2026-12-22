"""Search queries and page markup come from outside, so they are untrusted."""
import csv
import json

import pytest

import render_docs
from check_changes import run
from safehtml import sanitize
from test_audit import JUDGED, URL, run_audit
from test_optimization import NEW, ORIGINAL, changes, decision, fails

FORMULA = '=HYPERLINK("https://evil.example","x")'
ATTACKS = ["<script>alert(1)</script>", '<img src="x" onerror="alert(1)">', '<a href="java&#10;script:alert(1)">x</a>',
           '<iframe src="https://evil.example"></iframe>', "<svg onload=alert(1)>", '<a href="data:text/html,x">x</a>',
           "<script>alert(1)"]


def test_csv_cells_cannot_start_a_formula(tmp_path):
    rows = [("red shoes", URL, 0, 200, 0, 8), (FORMULA, URL, 0, 50, 0, 15), ("+1 boots", URL, 0, 40, 0, 16)]
    run_audit(tmp_path, rows, {**JUDGED, "main_keyword": FORMULA})
    with open(tmp_path / "out/audit.csv", encoding="utf-8-sig", newline="") as handle:
        (row,) = csv.DictReader(handle)
    assert row["main_keyword"] == "'" + FORMULA
    lines = [line for value in row.values() for line in value.split("\n")]
    assert not [line for line in lines if line.lstrip().startswith(("=", "+", "-", "@"))]


@pytest.mark.parametrize("attack", ATTACKS)
def test_new_active_content_blocks(attack):
    assert "active content" in fails(changes(html=f"{ORIGINAL['html']}<ins>{attack}</ins>"))
    answers = {"red shoes prices": "The price of red shoes is 100 riyals."}
    assert "active content" in fails(changes("rewrite", NEW + attack, protected_answers=answers), "aggressive")


def test_existing_active_content_is_not_our_change():
    original = {**ORIGINAL, "html": ORIGINAL["html"] + "<script>track()</script>"}
    assert run(original, decision(), changes(html=original["html"]), {})["pass"]
    swapped = changes("rewrite", NEW + "<script>evil()</script>",
                      protected_answers={"red shoes prices": "The price of red shoes is 100 riyals."})
    assert "active content" in " ".join(run(original, decision("aggressive"), swapped, {})["fails"])


def test_new_external_host_is_a_warning():
    html = ORIGINAL["html"] + '<ins><p><a href="https://new.example/a">Boots</a></p></ins>'
    assert any("new.example" in w for w in run(ORIGINAL, decision(), changes(html=html), {})["warnings"])


@pytest.mark.parametrize("attack", ATTACKS)
@pytest.mark.parametrize("mode", ["enhancement", "rewrite"])
def test_review_file_is_inert(tmp_path, mode, attack):
    page = {**ORIGINAL, "html": ORIGINAL["html"] + attack}
    for name, value in (("o", page), ("c", changes(mode, page["html"]))):
        (tmp_path / f"{name}.json").write_text(json.dumps(value))
    assert render_docs.main(["--original", str(tmp_path / "o.json"), "--changes", str(tmp_path / "c.json"),
                             "--out", str(tmp_path / "out")]) == 0
    review = (tmp_path / "out/review.html").read_text().lower()
    assert "default-src 'none'" in review
    assert not [bad for bad in ("alert(1)", "<script", "<iframe", "<svg", "onerror", "data:text") if bad in review]


def test_sanitizer_keeps_formatting():
    kept = '<h2>A &amp; B</h2><p><ins>x</ins> <a href="/a?b=1&amp;c=2">y</a><br><strong>z</strong></p>'
    assert sanitize(kept) == kept
    assert sanitize('<p class="c" style="x">t</p><video>v</video>') == "<p>t</p>v"
