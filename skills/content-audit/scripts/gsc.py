"""Read Search Console exports (CSV, TSV, or JSON from a connector) and aggregate them per page and keyword."""
import collections
import csv
import json
import re

from textnorm import letters, norm_url

ALIASES = {
    "query": ("query", "queries", "top queries", "keyword"),
    "page": ("page", "pages", "top pages", "url", "landing page"),
    "clicks": ("clicks",),
    "impressions": ("impressions",),
    "position": ("position", "average position", "avg position"),
}
METRICS = ("clicks", "impressions", "position")


class InputError(ValueError):
    """The file cannot be used as given; the message says what to fix."""


def number(value, field, line):
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except ValueError:
        raise InputError(f"line {line}: '{value}' is not a number in column {field}")


def columns(header, needed, path):
    names = [h.strip().lower().lstrip("\ufeff") for h in header]
    found = {}
    for field in needed:
        hits = [names.index(a) for a in ALIASES[field] if a in names]
        if not hits:
            raise InputError(f"{path}: no '{field}' column. Found: {', '.join(names)}")
        found[field] = hits[0]
    return found


def json_table(path):
    """(header, rows) from a list of objects, or from the first such list inside an object ({"data": [...]})."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as error:
        raise InputError(f"{path}: {error}")
    lists = [data] if isinstance(data, list) else [v for v in data.values() if isinstance(v, list)]
    items = next((v for v in lists if v and isinstance(v[0], dict)), None)
    if items is None:
        raise InputError(f"{path}: no list of rows found")
    header = list(items[0])
    return header, [[item.get(name, "") for name in header] for item in items]


def text_table(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        lines = handle.readlines()
    # some connectors write a "# meta {...}" line above the header
    while lines and (not lines[0].strip() or lines[0].startswith("# ")):
        lines = lines[1:]
    if not lines:
        raise InputError(f"{path}: the file is empty")
    reader = csv.reader(lines, delimiter="\t" if "\t" in lines[0] else ",")
    return next(reader), reader


def read_rows(path, needed):
    header, rows = (json_table if str(path).endswith(".json") else text_table)(path)
    cols = columns(header, needed, path)
    out = []
    for i, row in enumerate(rows, start=2):
        if not row:
            continue
        if len(row) <= max(cols.values()):
            raise InputError(f"{path} line {i}: expected more columns, got {len(row)}")
        item = {f: row[c] for f, c in cols.items()}
        out.append({**item, **{f: number(item[f], f, i) for f in METRICS}})
    return out


def merge(items):
    """Sum clicks/impressions and weight the position by impressions."""
    impressions = sum(i["impressions"] for i in items)
    weights = [i["impressions"] if impressions else 1 for i in items]
    position = sum(i["position"] * w for i, w in zip(items, weights)) / sum(weights)
    return {"clicks": int(sum(i["clicks"] for i in items)), "impressions": int(impressions),
            "position": round(position, 1)}


def collapse_anchors(rows):
    """One row per address without its #anchor.

    Search Console reports links to a page's sections (a table of contents) as extra rows for the same search. Adding
    their impressions would count one search many times, so only their clicks are added.
    """
    addresses = collections.defaultdict(list)
    for row in rows:
        addresses[row["page"].strip()].append(row)
    merged = {page: merge(items) for page, items in addresses.items()}
    plain = [m for page, m in merged.items() if "#" not in page]
    seen = merge(plain) if plain else max(merged.values(), key=lambda m: m["impressions"])
    return {**seen, "clicks": sum(m["clicks"] for m in merged.values())}


def load_queries(path):
    """{url: [keyword rows]}; spelling variants (ة/ه, أ/ا) become one keyword with `forms`."""
    groups = collections.defaultdict(list)
    for row in read_rows(path, ("query", "page", *METRICS)):
        groups[(norm_url(row["page"]), letters(row["query"]))].append(row)
    pages = collections.defaultdict(list)
    for (url, key), raw in groups.items():
        spellings = collections.defaultdict(list)
        for row in raw:
            spellings[row["query"]].append(row)
        items = [{"query": query, **collapse_anchors(rows)} for query, rows in spellings.items()]
        ranked = sorted(items, key=lambda r: (-r["impressions"], -r["clicks"]))
        forms = list(dict.fromkeys(r["query"].strip() for r in ranked))
        pages[url].append({"keyword": forms[0], "key": key, "forms": forms, **merge(items)})
    return {u: sorted(k, key=lambda r: (-r["impressions"], -r["clicks"])) for u, k in pages.items()}


def load_totals(path):
    """{url: totals} from a page-only export. Needed because GSC hides rare queries."""
    groups = collections.defaultdict(list)
    for row in read_rows(path, ("page", *METRICS)):
        groups[norm_url(row["page"])].append(row)
    return {url: collapse_anchors(items) for url, items in groups.items()}


def brand_matcher(pattern):
    if not pattern:
        return lambda keyword: False
    try:
        compiled = re.compile(pattern, re.I)
    except re.error as error:
        raise InputError(f"--brand is not a valid pattern: {error}")
    return lambda keyword: bool(compiled.search(keyword))
