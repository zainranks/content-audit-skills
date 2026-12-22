"""Ways around the first version of the security checks."""
import csv

import pytest

from audit_pages import safe_cell, write_csv
from check_changes import run
from render_docs import document, review_body
from safehtml import new_unsafe_markup, safe_url
from test_optimization import NEW, ORIGINAL, changes, decision, fails


@pytest.mark.parametrize("attack", [
    '<noscript><p title="</noscript><img src=x onerror=alert(1)>">x</p></noscript>',
    "<textarea><p>x</p></textarea>", "<xmp>x</xmp>", "<plaintext>", "<video src=x></video>",
    "<!--><img src=x onerror=alert(1)>-->", "<!-- a --!><img src=x onerror=alert(1)> -->",
    "<![CDATA[<img src=x onerror=alert(1)>]]>", "<!doctype x>", "<?x y>",
    '<p title="a>b">x</p>', '<p title="a"onclick="b">x</p>', "<p/onclick=alert(1)>x</p>", "<img src=x onerror=alert(1) ",
    '<p\xa0onclick="x">y</p>', '<p style="background:url(//evil.example)">x</p>', "</title>",
    '<!-- wp:latest-posts {"n":5} /-->', "<!-- wp:html -->", "<!-- wp:shortcode -->", "<!-- a note -->",
    '<!-- wp:paragraph {"metadata":{"bindings":1}} -->', "<!-- wp:paragraph /-->", "<!-- wp:paragraph {bad} -->",
    "<p>[contact-form-7 id=1]</p>", '<p title="[gallery]">x</p>',
    '<p style="position:fixed">x</p>', '<p style="color:red;OPACITY:0">x</p>', '<p style="pos/**/ition:fixed">x</p>',
    '<p>[gallery, ids="1"]</p>', "<p>[gallery:x]</p>", '<p>[3d-flip-book id="1"]</p>',
    '<a href="/x" style="padding:999px">x</a>', '<p style="color:transparent">x</p>', '<p style="width:9999px">x</p>',
    '<p style="text-align:center;x">y</p>'])
def test_only_plain_markup_is_accepted(attack):
    assert "active content" in fails(changes(html=f"{ORIGINAL['html']}<ins>{attack}</ins>"))


def test_plain_formatting_and_editor_comments_pass():
    good = ('<!-- wp:heading {"level":3} --><h3 style="text-align:center">See [1] [ملاحظة]</h3><!-- /wp:heading -->'
            '<!-- wp:paragraph --><p class="lead" style="font-weight: bold; direction:rtl;">A &lt; B &amp; <a href=\'/x\' target="_blank" rel="nofollow">'
            'y</a><br/><img src="https://example.com/a.png" alt="z" width=10></p><!-- /wp:paragraph -->')
    assert new_unsafe_markup("", good) == []


def test_code_added_inside_an_existing_script_is_caught():
    assert new_unsafe_markup("<script>a()</script>", "<script>a();b()</script>")


@pytest.mark.parametrize("url,expected", [
    ("https://a.b/c", True), ("/a:b", True), ("?q=a:b", True), ("#x", True), ("mailto:a@b.c", True), ("page", True),
    ("javascript:x", False), ("java\u2028script:x", False), ("\U0001F600javascript:x", False), ("vbscript:x", False),
    (" JaVa\tScript:x", False)])
def test_safe_url(url, expected):
    assert safe_url(url) is expected


@pytest.mark.parametrize("link", [
    "<a href=https://new.example/a>b</a>", '<a href="//new.example">b</a>', '<a href="\\\\new.example">b</a>',
    '<a href="https:new.example">b</a>', '<a href="///new.example">b</a>', '<a href="/\\/new.example">b</a>', '<a href="ht&#10;tps://new.example">b</a>',
    '<img src="https://new.example/a.png" alt="">'])
def test_every_form_of_new_host_is_reported(link):
    report = run(ORIGINAL, decision(), changes(html=f"{ORIGINAL['html']}<ins><p>{link}</p></ins>"), {})
    assert any("new.example" in w for w in report["warnings"])


def test_removing_emoji_cannot_build_a_link_after_the_check():
    attack = '<p><a href="java\U0001F600script:alert(1)">x</a></p>'
    for mode in ("enhancement", "rewrite"):
        page = document("t", review_body({**ORIGINAL, "html": attack}, changes(mode, attack)), "en")
        assert "javascript:" not in page


def test_rewrite_may_keep_a_widget_from_the_original():
    widget = '<iframe src="https://maps.example/x"></iframe>'
    answers = {"red shoes prices": "The price of red shoes is 100 riyals."}
    change = changes("rewrite", NEW + widget, protected_answers=answers)
    assert run({**ORIGINAL, "html": ORIGINAL["html"] + widget}, decision("aggressive"), change, {})["pass"]


@pytest.mark.parametrize("value", ["x;=1+1", "x\t=1+1", "x,=1+1", "＝1+1", "＠x", "x\r=1", "\u00a0=1", 'x;"=1+1', "x;'=1", '"=1"', "x,\t=1+1", "x;\n=1", "x\r\n=1"])
def test_formula_after_a_separator(value):
    cells = safe_cell(value).replace("\t", ";").replace(",", ";").replace("\r", ";").replace("\n", ";").split(";")
    assert cells[-1].startswith("'")


def test_csv_quotes_every_cell(tmp_path):
    row = {f: "" for f in ("url", "level", "scope", "reason", "risk", "clicks", "impressions")}
    write_csv(tmp_path / "a.csv", [{**row, "main": None, "protected": [], "strengthen": [], "gaps": [], "link_out": [],
                                    "flags": ["a;b"]}])
    text = (tmp_path / "a.csv").read_text(encoding="utf-8-sig")
    assert '"a;b"' in text and len(next(csv.reader([text.splitlines()[1]]))) == len(text.splitlines()[0].split(","))
