"""Write review.html (content with green/red changes only), publish.html (clean) and notes.md.

Usage: render_docs.py --original page.json --changes changes.json --out folder [--lang ar|en] [--report report.json]
review.html is made for Google Docs import: inline styles only.
"""
import argparse
import html
import re
import sys
from pathlib import Path

from check_changes import DEL, INS, InputError, final_of, read_json
from safehtml import sanitize

ADD_BG = "#c8f0c8"
DEL_STYLE = "color:#b00020;text-decoration:line-through"
BLOCK_OPEN = re.compile(r"<(p|h[1-6]|li|td|th|blockquote)(\s[^>]*)?>", re.I)
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src https:"     # the review file never needs code
OUTSIDE_BMP = re.compile(r"[\U00010000-\U0010FFFF]\s?")   # Google Docs import garbles emoji


def style_blocks(inner, style):
    """A span cannot wrap block elements, so blocks get the style themselves."""
    if BLOCK_OPEN.search(inner):
        return BLOCK_OPEN.sub(
            lambda m: f'<{m.group(1)}{m.group(2) or ""} style="{style}">', inner)
    return f'<span style="{style}">{inner}</span>'


def marked(fragment):
    fragment = INS.sub(lambda m: style_blocks(m.group(1), f"background-color:{ADD_BG}"), fragment)
    return DEL.sub(lambda m: style_blocks(m.group(1), DEL_STYLE), fragment)


def review_body(original, changes):
    """A rewrite has no marks: show the whole new text as added, then the whole old text as deleted.

    The markup is untrusted, so only plain formatting reaches the file. publish.html stays untouched for the CMS.
    """
    new = sanitize(no_emoji(changes["html"]))
    if changes["mode"] != "rewrite":
        return marked(new)
    old = sanitize(no_emoji(original["html"]))
    return (style_blocks(new, f"background-color:{ADD_BG}")
            + f'<hr><div style="{DEL_STYLE}">{style_blocks(old, DEL_STYLE)}</div>')


def tags_table(original, changes):
    rows = "".join(f"<tr><td>{name}</td><td>{heading(original[key], changes[key]['new'])}</td></tr>"
                   for name, key in (("Title", "title"), ("Meta", "meta")))
    return f'<table border="1" style="border-collapse:collapse">{rows}</table>'


def no_emoji(text):
    """Always before sanitizing: removing characters later could join the halves of an unsafe address."""
    return OUTSIDE_BMP.sub("", text)


def heading(old, new):
    old, new = no_emoji(old), no_emoji(new)
    if old == new:
        return html.escape(new)
    return (f'<span style="{DEL_STYLE}">{html.escape(old)}</span> '
            f'<span style="background-color:{ADD_BG}">{html.escape(new)}</span>')


def document(title, body, lang):
    direction = "rtl" if lang == "ar" else "ltr"
    return (f'<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            f'<title>{html.escape(no_emoji(title))}</title></head>'
            f'<body dir="{direction}" style="font-family:Arial">{body}</body></html>')


def cell(text):
    return str(text or "—").replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows])


def notes(original, changes, report):
    parts = [f"# {original['url']}", "", "## Title / Meta / H1", ""]
    parts.append(table(["", "Current", "New", "Why"], [
        [f, original[f], changes[f]["new"], changes[f].get("why")] for f in ("title", "meta", "h1")]))
    sections = (("Changes", "changes", ("type", "where", "change", "why")),
                ("Facts and sources", "facts", ("claim", "source")),
                ("Links to add on other pages", "cross_page_links", ("from_url", "anchor", "to_url", "why")),
                ("Removed links", "removed_links", ("url", "why")))
    for name, key, fields in sections:
        if changes.get(key):
            parts += ["", f"## {name}", "", table(fields, [[row.get(f) for f in fields] for row in changes[key]])]
    if changes.get("protected_answers"):
        parts += ["", "## Where each protected keyword is answered", "",
                  table(("Keyword", "Answer"), changes["protected_answers"].items())]
    if report.get("warnings"):
        parts += ["", "## Warnings from the check", "", *[f"- {w}" for w in report["warnings"]]]
    if changes.get("open_questions"):
        parts += ["", "## To confirm before publishing", "", *[f"- {q}" for q in changes["open_questions"]]]
    return "\n".join(parts) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "changes", "out"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--report", help="output of check_changes.py --out; a failed check is not rendered")
    parser.add_argument("--lang", choices=("ar", "en"), default="ar")
    args = parser.parse_args(argv)
    try:
        original, changes = read_json(args.original), read_json(args.changes)
        report = read_json(args.report) if args.report else {"pass": True}
        if not report["pass"]:
            raise InputError("the check failed: fix the content and run check_changes.py again")
        h1, out = changes["h1"]["new"], Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        review = (f"{tags_table(original, changes)}<h1>{heading(original['h1'], h1)}</h1>"
                  f"{review_body(original, changes)}")
        (out / "review.html").write_text(document(h1, review, args.lang), encoding="utf-8")
        (out / "publish.html").write_text(final_of(changes["html"]).strip() + "\n", encoding="utf-8")
        (out / "notes.md").write_text(notes(original, changes, report), encoding="utf-8")
    except (InputError, KeyError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(f"{out}: review.html, publish.html, notes.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
