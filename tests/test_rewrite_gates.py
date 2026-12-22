"""Holes found by an independent full-rewrite run: each of these used to pass."""
import json

import pytest

import render_docs
from test_optimization import NEW, ORIGINAL, changes, fails

ANSWER = {"red shoes prices": "The price of red shoes is 100 riyals."}
FILLER = " ".join(f"word{chr(97 + i % 26)}{chr(97 + i // 26)}" for i in range(120))


def rewrite(html, **extra):
    return changes("rewrite", html, **{"protected_answers": ANSWER, **extra})


@pytest.mark.parametrize("text,number", [("Wait 5 minutes.", "5"), ("انتظر ٧ أيام.", "7")])
def test_single_digit_needs_source(text, number):
    assert f"facts: {number}" in fails(rewrite(f"{NEW}<p>{text}</p>"), "aggressive")


def test_numbering_and_names_are_not_facts():
    html = NEW + "<h3>1. Clean</h3><ol><li>2- Dry</li></ol><p>We serve B2B buyers.</p>"
    assert fails(rewrite(html), "aggressive") == ""


def test_rewrite_density_blocks():
    html = f"{NEW}<p>{FILLER}</p>" + "".join(f"<p>{w} blue boots</p>" for w in "abcdefghij")
    assert "stuffing: «blue boots»" in fails(rewrite(html), "aggressive")


def test_repeated_sentence_blocks_in_short_text():
    assert "repeated 3 times" in fails(rewrite(NEW + "<p>Buy good shoes now.</p>" * 3), "aggressive")


def test_heading_or_bare_keyword_is_not_an_answer():
    html = NEW + "<h2>All about red shoes prices today</h2><p>Red shoes prices.</p>"
    for quote in ("All about red shoes prices today", "Red shoes prices."):
        assert "protected_answers" in fails(rewrite(html, protected_answers={"red shoes prices": quote}), "aggressive")


def render(tmp_path, change, report=None):
    original = {**ORIGINAL, "html": '<p style="color:blue">Old text</p><script>alert(1)</script>'}
    argv = ["--out", str(tmp_path / "out"), "--lang", "en"]
    for name, value in (("original", original), ("changes", change), ("report", report)):
        if value is not None:
            (tmp_path / f"{name}.json").write_text(json.dumps(value))
            argv += [f"--{name}", str(tmp_path / f"{name}.json")]
    return render_docs.main(argv)


def test_rewrite_review_shows_new_and_old(tmp_path):
    report = {"pass": True, "fails": [], "warnings": ["meta is short"]}
    assert render(tmp_path, rewrite(NEW), report) == 0
    review = (tmp_path / "out/review.html").read_text()
    assert '<p style="background-color:#c8f0c8">The price' in review
    assert '<p style="color:#b00020;text-decoration:line-through">Old text' in review and "alert" not in review
    assert "Old text" not in (tmp_path / "out/publish.html").read_text()
    notes = (tmp_path / "out/notes.md").read_text()
    assert ANSWER["red shoes prices"] in notes and "meta is short" in notes


def test_render_refuses_failed_check(tmp_path):
    assert render(tmp_path, rewrite(NEW), {"pass": False, "fails": ["x"], "warnings": []}) == 2
    assert not (tmp_path / "out").exists()
