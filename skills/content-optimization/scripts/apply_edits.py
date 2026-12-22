"""Turn a list of edits into marked html (<ins>/<del>) without retyping the page.

Usage: apply_edits.py --original page.json --edits edits.json --changes changes.json
Fills `html` and `changes` in changes.json and keeps everything else in it.

edits.json: [{"op": "replace|after|before|delete", "anchor": "exact html, found once", "new": "html",
              "where": "section", "why": "query or audit item behind it"}]
"""
import argparse
import json
import re
import sys
from pathlib import Path

from check_changes import InputError, read_json

TYPES = {"replace": "edit", "after": "add", "before": "add", "delete": "delete"}
PREVIEW = 160
TAGS = r"(p|div|ul|ol|li|table|tr|td|th|h[1-6]|a|span|strong)"


def balanced(fragment):
    """True when the fragment does not cut a tag or a block in half."""
    if fragment.count("<") != fragment.count(">"):
        return False
    opened, closed = (re.findall(pattern, fragment, re.I) for pattern in (rf"<{TAGS}\b", rf"</{TAGS}>"))
    return sorted(t.lower() for t in opened) == sorted(t.lower() for t in closed)


def locate(source, edit, index):
    """(start, end, marked html) for one edit, or a clear error."""
    op, anchor, new = edit.get("op"), edit.get("anchor", ""), edit.get("new", "")
    if op not in TYPES:
        raise InputError(f"edit {index}: op must be one of {', '.join(TYPES)}")
    if not edit.get("why"):
        raise InputError(f"edit {index}: 'why' is empty")
    if (op == "delete") == bool(new):
        raise InputError(f"edit {index}: 'new' is required, except for delete")
    found = source.count(anchor) if anchor else 0
    if found != 1:
        raise InputError(f"edit {index}: the anchor is found {found} times, it must be found once: {anchor[:PREVIEW]}")
    if not balanced(anchor) or not balanced(new):
        raise InputError(f"edit {index}: anchor and new must hold whole tags: {anchor[:PREVIEW]}")
    start = source.index(anchor)
    end = start + len(anchor)
    return {"replace": (start, end, f"<del>{anchor}</del><ins>{new}</ins>"),
            "delete": (start, end, f"<del>{anchor}</del>"),
            "after": (end, end, f"<ins>{new}</ins>"),
            "before": (start, start, f"<ins>{new}</ins>")}[op]


def apply(source, edits):
    spans = sorted((locate(source, e, i) for i, e in enumerate(edits, 1)), key=lambda s: (s[0], s[1]))
    out, cursor = [], 0
    for start, end, text in spans:
        if start < cursor:
            raise InputError(f"two edits overlap near: {source[start:start + PREVIEW]}")
        out += [source[cursor:start], text]
        cursor = end
    return "".join([*out, source[cursor:]])


def plain(fragment):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()[:PREVIEW]


def log_entry(edit):
    return {"type": TYPES[edit["op"]], "where": edit.get("where", ""),
            "change": plain(edit.get("new") or edit["anchor"]), "why": edit["why"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("original", "edits", "changes"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args(argv)
    try:
        edits, changes = read_json(args.edits), read_json(args.changes)
        updated = {**changes, "html": apply(read_json(args.original)["html"], edits),
                   "changes": [log_entry(e) for e in edits]}
        Path(args.changes).write_text(json.dumps(updated, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except (InputError, KeyError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(f"{args.changes}: {len(edits)} edit(s) applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
