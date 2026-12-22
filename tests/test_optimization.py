import json

import pytest

import check_changes
import render_docs
from check_changes import InputError, run

ORIGINAL = {"url": "https://example.com/p/", "title": "Red shoes guide", "meta": "m", "h1": "Red shoes",
            "html": '<h2>Red shoes prices</h2><p>Red shoes cost 100 riyals. See <a href="/a">sizes</a>.</p>'}


def decision(level="enhancement"):
    return {"url": ORIGINAL["url"], "level": level, "main": {"keyword": "red shoes"},
            "protected": [{"keyword": "red shoes prices"}], "strengthen": [], "gaps": [{"keyword": "blue boots"}]}


def changes(mode="enhancement", html=ORIGINAL["html"], **extra):
    return {"mode": mode, "title": {"new": ORIGINAL["title"]}, "meta": {"new": ORIGINAL["meta"]},
            "h1": {"new": ORIGINAL["h1"]}, "html": html, **extra}


def fails(change, level="enhancement", rules=None):
    return " ".join(run(ORIGINAL, decision(level), change, rules or {})["fails"])


def test_clean_addition_passes():
    html = ORIGINAL["html"] + "<ins><p>We also stock blue boots.</p></ins>"
    report = run(ORIGINAL, decision(), changes(html=html), {})
    assert report["pass"] and not any("blue boots" in w for w in report["warnings"])


def test_unmarked_edit_is_caught():
    assert "original html" in fails(changes(html=ORIGINAL["html"].replace("cost", "are")))


def test_protected_heading_loss_is_caught():
    html = ORIGINAL["html"].replace("Red shoes prices", "<del>Red shoes prices</del><ins>Costs</ins>")
    assert "got worse in headings" in fails(changes(html=html, changes=[{"type": "delete", "why": "x"}]))


def test_deletion_and_link_need_reasons():
    html = ORIGINAL["html"].replace(' See <a href="/a">sizes</a>.', '<del> See <a href="/a">sizes</a>.</del>')
    text = fails(changes(html=html))
    assert "1 deletion(s) but 0" in text and "link removed" in text
    ok = changes(html=html, changes=[{"type": "delete", "why": "x"}], removed_links=[{"url": "/a", "why": "dead"}])
    assert fails(ok) == ""


def test_stuffing():
    assert "stuffing" in fails(changes(html=ORIGINAL["html"] + "<ins><p>red shoes red shoes red shoes</p></ins>"))


def test_new_number_needs_source():
    html = ORIGINAL["html"] + "<ins><p>Delivery takes 48 hours.</p></ins>"
    assert "48" in fails(changes(html=html))
    assert fails(changes(html=html, facts=[{"claim": "48 hours", "source": "client file"}])) == ""
    assert "48" in fails(changes(html=html, facts=[{"claim": "48 hours", "source": ""}]))


def test_banned_only_blocks_new_text():
    rules = {"banned": [{"pattern": "cost", "use": "price"}]}
    report = run(ORIGINAL, decision(), changes(), rules)
    assert report["pass"] and any("old text" in w for w in report["warnings"])
    assert "banned" in fails(changes(html=ORIGINAL["html"] + "<ins><p>Low cost</p></ins>"), rules=rules)


def test_ctr_fix_limits():
    assert fails({**changes("ctr_fix"), "title": {"new": "Red shoes guide and prices"}}, "ctr_fix") == ""
    faq = ORIGINAL["html"] + "<ins><h3>Are they waterproof?</h3><p>Ask us.</p></ins>"
    assert fails(changes("ctr_fix", faq), "ctr_fix") == ""
    assert "nothing else" in fails(changes("ctr_fix", ORIGINAL["html"] + "<ins><p>More.</p></ins>"), "ctr_fix")
    assert "H1" in fails({**changes("ctr_fix"), "h1": {"new": "Shoes"}}, "ctr_fix")


NEW = '<h2>Red shoes prices today</h2><p>The price of red shoes is 100 riyals. <a href="/a">Sizes</a></p>'


def test_rewrite_needs_answer_quotes():
    assert "no answer quote" in fails(changes("rewrite", NEW), "aggressive")
    wrong = {"red shoes prices": "this sentence is not there"}
    assert "not in the new text" in fails(changes("rewrite", NEW, protected_answers=wrong), "aggressive")
    right = {"red shoes prices": "The price of red shoes is 100 riyals."}
    assert fails(changes("rewrite", NEW, protected_answers=right), "aggressive") == ""


@pytest.mark.parametrize("mode,level", [("rewrite", "enhancement"), ("enhancement", "aggressive"), ("enhancement", "leave")])
def test_mode_must_follow_decision(mode, level):
    with pytest.raises(InputError):
        run(ORIGINAL, decision(level), changes(mode), {})


def test_cli_picks_page_from_audit_list(tmp_path):
    data = {"original": ORIGINAL, "decision": [{**decision(), "url": "https://example.com/z/"}, decision()],
            "changes": changes()}
    argv = []
    for name, value in data.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(value))
        argv += [f"--{name}", str(tmp_path / f"{name}.json")]
    assert check_changes.main(argv) == 0


def test_render(tmp_path):
    change = {**changes(html=ORIGINAL["html"] + "<ins><p>New 🎉 line</p></ins>", open_questions=["Confirm stock"]),
              "h1": {"new": "Red shoes 2"}}
    for name, value in (("o", ORIGINAL), ("c", change)):
        (tmp_path / f"{name}.json").write_text(json.dumps(value))
    out = tmp_path / "out"
    assert render_docs.main(["--original", str(tmp_path / "o.json"), "--changes", str(tmp_path / "c.json"),
                             "--out", str(out), "--lang", "en"]) == 0
    review, publish = (out / "review.html").read_text(), (out / "publish.html").read_text()
    assert "🎉" not in review and 'background-color:#c8f0c8">New' in review and "Confirm stock" not in review
    assert "<ins>" not in publish and "New 🎉 line" in publish
    assert "Confirm stock" in (out / "notes.md").read_text()
