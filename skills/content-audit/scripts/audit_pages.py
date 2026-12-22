"""Content audit: Search Console data + page content + judgments -> one decision per page.

Run once without --judgments to get the signals, judge each page, then run again with them.
"""
import argparse
import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

from decide import DEFAULTS, JUDGMENTS, OPTIONAL_JUDGMENTS, decide, is_protected, risk
from gsc import InputError, brand_matcher, load_queries, load_totals
from textnorm import letters, maybe_typo, norm_url, presence

MIN_CURVE_SAMPLES = 5     # keywords needed before a position gets its own expected CTR
MAIN_CANDIDATES = 5
OWNER_MIN_SHARE = 0.5     # an owner needs at least half the impressions of the most visible page
MAX_CURVE_POSITION = 20
# also after a separator: some locales split cells on ; or tab. The last four are full-width forms.
FORMULA_START = re.compile(r"(^|[;,\t\r\n])((?:[^\S\t\r\n]|[\"'])*[=+\-@＝＋－＠])")
DATE_LENGTH = 10          # the date part of an ISO timestamp
CSV_FIELDS = ("url", "level", "scope", "reason", "risk", "main_keyword", "main_position", "main_impressions",
              "main_clicks", "clicks", "impressions", "protected", "strengthen", "gaps", "link_out", "flags")


def read_json(path, what):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"{what} {path}: {error}")


def load_pages(folder):
    """{url: page} from the JSON files written by extract_page.py."""
    pages = {}
    for path in sorted(Path(folder).rglob("*.json")):
        page = read_json(path, "page file")
        if isinstance(page, dict) and "url" in page and "content" in page:
            pages[norm_url(page["url"])] = page
    if not pages:
        raise InputError(f"{folder}: no page JSON with 'url' and 'content' found")
    return pages


def load_judgments(path):
    raw = read_json(path, "judgments")
    for url, item in raw.items():
        for field, allowed in {**JUDGMENTS, **OPTIONAL_JUDGMENTS}.items():
            if field in item and item[field] not in allowed:
                raise InputError(f"judgments {url}: {field} must be one of {', '.join(allowed)}")
    return {norm_url(url): item for url, item in raw.items()}


def ctr_curve(pages, is_brand, limits):
    """Median CTR per rounded position from this site's own non-brand keywords."""
    samples = collections.defaultdict(list)
    for keywords in pages.values():
        for kw in keywords:
            slot = round(kw["position"])
            enough = kw["impressions"] >= limits["ctr_min_impressions"] and slot <= MAX_CURVE_POSITION
            if enough and not is_brand(kw["keyword"]):
                samples[slot].append(kw["clicks"] / kw["impressions"])
    return {p: statistics.median(v) for p, v in samples.items() if len(v) >= MIN_CURVE_SAMPLES}


def ctr_is_low(kw, curve, limits):
    """None = not enough data to say."""
    if kw is None or kw["position"] is None or kw["impressions"] < limits["ctr_min_impressions"]:
        return None
    expected = curve.get(round(kw["position"]))
    if not expected:
        return None
    return kw["clicks"] / kw["impressions"] < expected * limits["ctr_low_ratio"]


def find_owners(pages, is_brand):
    """{keyword key: owner url} for keywords on more than one page.

    Most clicks wins, but only among pages with real visibility, so one lucky click does not beat 500 impressions.
    """
    seen = collections.defaultdict(list)
    for url, keywords in pages.items():
        for kw in keywords:
            if not is_brand(kw["keyword"]):
                seen[kw["key"]].append((kw["clicks"], kw["impressions"], -kw["position"], url))
    owners = {}
    for key, rows in seen.items():
        if len(rows) > 1:
            floor = max(r[1] for r in rows) * OWNER_MIN_SHARE
            owners[key] = max(r for r in rows if r[1] >= floor)[3]
    return owners


def main_keyword(keywords, chosen):
    if not chosen:
        return None
    for kw in keywords:
        if kw["key"] == letters(chosen):
            return {**kw, "keyword": chosen}
    return {"keyword": chosen, "key": letters(chosen), "forms": [chosen], "clicks": 0, "impressions": 0,
            "position": None}


def all_text(page):
    return " \n ".join([page.get("title", ""), page.get("h1", ""), page["content"]])


def split_keywords(url, keywords, text, ignored, context):
    """Sort each keyword into protected / strengthen / gaps / link_out."""
    limits, owners = context["limits"], context["owners"]
    out = {"protected": [], "strengthen": [], "gaps": [], "link_out": []}
    for kw in keywords:
        status = presence(kw["keyword"], text) if text is not None else "unknown"
        item = {**kw, "presence": status}
        if is_protected(kw, limits):
            out["protected"].append(item)
            continue
        if kw["key"] in ignored or kw["impressions"] < limits["gap_min_impressions"]:
            continue
        owner = owners.get(kw["key"], url)
        if owner != url:
            out["link_out"].append({**item, "owner": owner})
            continue
        if kw["position"] <= limits["page2_max"]:
            out["strengthen"].append(item)
        if status in ("scattered", "missing"):
            out["gaps"].append({**item, "maybe_typo": maybe_typo(kw["keyword"], text)})
    return out


def missing_places(main, content):
    """Main places (title, h1, body) where the main keyword is not present as a phrase."""
    if not main or not content:
        return []
    places = (("title", content.get("title", "")), ("h1", content.get("h1", "")), ("body", content["content"]))
    return [name for name, text in places if presence(main["keyword"], text) in ("scattered", "missing")]


def owner_elsewhere(url, main, owners):
    owner = owners.get(main["key"], url) if main else url
    return owner if owner != url else None


def load_banned(path):
    """[(pattern, wording to use)] from the client rules that content-optimization also reads."""
    try:
        return [(re.compile(r["pattern"], re.I), r.get("use", "")) for r in read_json(path, "rules").get("banned", [])]
    except (re.error, KeyError) as error:
        raise InputError(f"rules {path}: bad banned entry: {error}")


def banned_flags(text, banned):
    hits = ((pattern.search(text or ""), use) for pattern, use in banned)
    return [f"banned wording on the live page: {hit.group(0)}" + (f" (use: {use})" if use else "") for hit, use in hits if hit]


def flags_for(page, keywords, context):
    flags, main = [], page["main"]
    hidden = (page["clicks"] or 0) - sum(k["clicks"] for k in keywords)
    if main and main["impressions"] == 0:
        flags.append("main keyword has no impressions on this page")
    if page["main_owner"]:
        flags.append(f"main keyword is stronger on {page['main_owner']}")
    if page["main_missing_in"]:
        flags.append("main keyword missing in: " + ", ".join(page["main_missing_in"]))
    if hidden > 0:
        flags.append(f"{hidden} click(s) come from queries GSC does not show")
    if page["modified"]:
        flags.append(f"page last modified {page['modified'][:DATE_LENGTH]}")
    if context["totals"] is None:
        flags.append("no page totals export: hidden clicks are unknown")
    return flags


def page_totals(url, keywords, totals):
    """(clicks, impressions). clicks is None when zero cannot be proven without a page-only export."""
    seen_clicks, seen_impressions = (sum(k[f] for k in keywords) for f in ("clicks", "impressions"))
    if totals is None:
        return seen_clicks or None, seen_impressions
    total = totals.get(url, {"clicks": 0, "impressions": 0})
    return max(total["clicks"], seen_clicks), max(total["impressions"], seen_impressions)


def audit_page(url, context):
    limits, judgment = context["limits"], context["judgments"].get(url, {})
    keywords, content = context["queries"].get(url, []), context["contents"].get(url)
    text = all_text(content) if content else None
    ignored = {letters(k) for k in judgment.get("ignore_keywords", [])}
    main = main_keyword(keywords, judgment.get("main_keyword"))
    clicks, impressions = page_totals(url, keywords, context["totals"])
    page = {"url": url, "queries": len(keywords), "clicks": clicks, "impressions": impressions, "main": main,
            "modified": (content or {}).get("modified", ""),
            "main_missing_in": missing_places(main, content), "main_owner": owner_elsewhere(url, main, context["owners"]),
            "ctr_low": ctr_is_low(main, context["curve"], limits),
            "main_candidates": [k for k in keywords if not context["is_brand"](k["keyword"])][:MAIN_CANDIDATES],
            **split_keywords(url, keywords, text, ignored, context)}
    page = {**page, "risk": risk(clicks or 0, impressions, limits), "flags": flags_for(page, keywords, context) + banned_flags(text, context["banned"]),
            "judgment": judgment}
    if content is None:
        return {**page, "level": "needs_check", "scope": "", "reason": "page content missing: run extract_page.py"}
    return {**page, **decide(page, judgment, limits)}


def short(items):
    return "\n".join(f"{k['keyword']} ({k['position']} | {k['impressions']} | {k['clicks']}) {k['presence']}"
                     + (" typo?" if k.get("maybe_typo") else "") for k in items)


def safe_cell(value):
    """Queries are typed by strangers: a cell that starts like a formula would run in Excel or Sheets."""
    if not isinstance(value, str):
        return value
    return FORMULA_START.sub(r"\1'\2", value)


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in rows:
            main = row["main"] or {}
            cells = {
                **{f: row[f] for f in ("url", "level", "scope", "reason", "risk", "clicks", "impressions")},
                **{f"main_{f}": main.get(f, "") for f in ("keyword", "position", "impressions", "clicks")},
                **{f: short(row[f]) for f in ("protected", "strengthen", "gaps")},
                "link_out": "\n".join(f"{k['keyword']} -> {k['owner']}" for k in row["link_out"]),
                "flags": "\n".join(row["flags"])}
            writer.writerow({name: safe_cell(value) for name, value in cells.items()})


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", required=True, help="GSC export with query + page columns (whole site)")
    parser.add_argument("--totals", help="GSC export by page only, same dates")
    parser.add_argument("--pages", required=True, help="folder of JSON files from extract_page.py")
    parser.add_argument("--judgments", help="JSON: {url: {main_keyword, intent, quality, ...}}")
    parser.add_argument("--brand", help="regex of the client's own brand name(s)")
    parser.add_argument("--rules", help="client-rules.json: flags banned wording that is already live")
    parser.add_argument("--limits", help="JSON file overriding thresholds in decide.DEFAULTS")
    parser.add_argument("--out", required=True, help="output folder")
    return parser.parse_args(argv)


def build_context(args):
    overrides = read_json(args.limits, "limits") if args.limits else {}
    unknown = set(overrides) - set(DEFAULTS)
    if unknown:
        raise InputError(f"limits: unknown names {sorted(unknown)}")
    limits, is_brand = {**DEFAULTS, **overrides}, brand_matcher(args.brand)
    queries = load_queries(args.queries)
    return {"limits": limits, "is_brand": is_brand, "queries": queries, "contents": load_pages(args.pages),
            "totals": load_totals(args.totals) if args.totals else None,
            "banned": load_banned(args.rules) if args.rules else [],
            "judgments": load_judgments(args.judgments) if args.judgments else {},
            "curve": ctr_curve(queries, is_brand, limits), "owners": find_owners(queries, is_brand)}


def main(argv=None):
    args = parse_args(argv)
    try:
        context = build_context(args)
        urls = list(dict.fromkeys([*context["contents"], *context["judgments"]]))
        rows = sorted((audit_page(url, context) for url in urls), key=lambda r: -r["impressions"])
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "audit.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        write_csv(out / "audit.csv", rows)
    except (InputError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"pages": len(rows), "levels": collections.Counter(r["level"] for r in rows),
                      "ctr_positions_known": sorted(context["curve"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
