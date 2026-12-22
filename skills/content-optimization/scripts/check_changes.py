"""Mechanical gate for one optimized page. Exit 0 = pass, 1 = blocking failures, 2 = bad input.

Usage: check_changes.py --original page.json --decision audit.json --changes changes.json [--rules client-rules.json]
[--out report.json]
"""
import argparse
import html
import json
import re
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

from safehtml import new_active_content
from textnorm import AR_DIGITS, RANK, count, letters, norm_url, presence

MODES = ("ctr_fix", "enhancement", "rewrite")
MODE_FOR_LEVEL = {"ctr_fix": "ctr_fix", "enhancement": "enhancement", "aggressive": "rewrite"}
DEFAULT_RULES = {"title_max": 60, "meta_min": 120, "meta_max": 160, "title_suffix": "", "banned": []}
MAX_EXTRA_USES = 2          # an existing keyword may gain at most this many uses in an enhancement
DENSITY_MAX = 2.5           # main keyword uses per 100 words: warning
DENSITY_FAIL = 4.0          # any multi-word keyword in a rewrite: blocks
REPEAT_FAIL = 3             # the same sentence this many times in a rewrite
MIN_REPEAT_WORDS = 3
MIN_DENSITY_WORDS = 100     # density means nothing on a very short text
MIN_QUOTE_WORDS = 4
PREVIEW = 120
DELETE_MAX = {"light": 0.10, "expand": 0.25, "strong": 0.50}    # share of the original words
MIN_DELETED_WORDS = 50      # below this a share says nothing
PURE_DEL = re.compile(r"<del>(?:(?!</del>).)*</del>(?!\s*<ins>)", re.S)     # not followed by a replacement
INS = re.compile(r"<ins>(.*?)</ins>", re.S)
DEL = re.compile(r"<del>(.*?)</del>", re.S)
NUMBER = re.compile(r"(?<![A-Za-z0-9])\d(?:[\d,.]*\d)?")     # not the 2 in B2B
HEADING = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.S | re.I)
LIST_NUMBER = re.compile(r"(<(?:h[1-6]|li|p)\b[^>]*>\s*)[\d٠-٩]{1,2}\s?[.):\-]\s", re.I)
FIELDS = ("title", "h1", "headings", "body")


class InputError(ValueError):
    """A file is missing something the check needs."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"{path}: {error}")


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def text_of(fragment):
    clean = re.sub(r"<(script|style|noscript|svg)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    return squash(html.unescape(re.sub(r"<[^>]+>", " ", clean)))


def original_of(marked):
    return squash(DEL.sub(r"\1", INS.sub("", marked)))


def final_of(marked):
    return INS.sub(r"\1", DEL.sub("", marked))


def links_of(fragment):
    found = re.findall(r"<a\b[^>]*?\bhref=(?:\"([^\"]*)\"|'([^']*)')", fragment, re.I)
    return {norm_url(html.unescape(a or b)) if "://" in (a or b) else urllib.parse.unquote(a or b) for a, b in found}


def view(title, h1, fragment):
    headings = re.findall(r"<h[2-4]\b[^>]*>(.*?)</h[2-4]>", fragment, re.S | re.I)
    return {"title": title, "h1": h1, "headings": " | ".join(text_of(h) for h in headings), "body": text_of(fragment)}


def prose_of(fragment):
    """Text without headings: a heading names a question, it does not answer it."""
    return text_of(HEADING.sub(" | ", fragment))


def per_100_words(keyword, body):
    words = len(body.split())
    return 100 * count(letters(keyword), letters(body)) / words if words >= MIN_DENSITY_WORDS else 0


def numbers_in(text):
    return {n.replace(",", "") for n in NUMBER.findall(text.translate(AR_DIGITS))}


def faq_only(marked):
    return not DEL.search(marked) and all(re.search("[?؟]", added) for added in INS.findall(marked))


def pick_decision(decision, original):
    """Accept one page's decision or the whole audit.json list."""
    if not isinstance(decision, list):
        return decision
    for row in decision:
        if norm_url(row["url"]) == norm_url(original["url"]):
            return row
    raise InputError(f"{original['url']} is not in the audit file")


def check_marks(ctx):
    changes, original = ctx["changes"], ctx["original"]
    if changes["mode"] == "rewrite":
        return ["a rewrite is delivered as clean html, without <ins>/<del>"] if ctx["marked"] else []
    if original_of(changes["html"]) != squash(original["html"]):
        return ["removing <ins> and unwrapping <del> does not give the original html back"]
    if changes["mode"] == "ctr_fix" and not faq_only(changes["html"]):
        return ["ctr_fix may change Title and Meta and add FAQ questions, nothing else in the text"]
    if changes["mode"] == "ctr_fix" and changes["h1"]["new"] != original["h1"]:
        return ["ctr_fix may not change the H1"]
    return []


def check_protected(ctx):
    """In every place where a protected keyword stood, it must stand at least as well."""
    fails = []
    for kw in ctx["decision"]["protected"]:
        for field in FIELDS:
            before, after = (presence(kw["keyword"], ctx[v][field]) for v in ("old", "new"))
            # only real phrases count; scattered words in a long body are coincidence
            if RANK[before] >= RANK["reordered"] and RANK[after] < RANK[before]:
                fails.append(f"protected «{kw['keyword']}» got worse in {field}: {before} -> {after}")
    return fails


def check_answers(ctx):
    """A rewrite must show where each protected keyword is still answered."""
    if ctx["changes"]["mode"] != "rewrite":
        return []
    answers, fails, prose = ctx["changes"].get("protected_answers", {}), [], prose_of(ctx["final"])
    for kw in ctx["decision"]["protected"]:
        quote = answers.get(kw["keyword"], "")
        if len(quote.split()) < max(MIN_QUOTE_WORDS, len(kw["keyword"].split()) + 1):
            fails.append(f"protected_answers: no answer quote for «{kw['keyword']}» (a full sentence, not the keyword)")
        elif squash(quote) not in prose:
            fails.append(f"protected_answers: the quote for «{kw['keyword']}» is not in the new text outside headings")
    return fails


def check_links(ctx):
    allowed = {norm_url(l["url"]) if "://" in l["url"] else urllib.parse.unquote(l["url"])
               for l in ctx["changes"].get("removed_links", []) if l.get("why")}
    lost = links_of(ctx["original"]["html"]) - links_of(ctx["final"]) - allowed
    return [f"link removed without a reason in removed_links: {u}" for u in sorted(lost)]


def check_active(ctx):
    """Nobody reviews code in a content change, so new code never passes."""
    found = new_active_content(ctx["original"]["html"], ctx["final"])
    return [f"new active content (script, embed, event handler or unsafe link): {item[:PREVIEW]}" for item in found]


def new_hosts(ctx):
    known = {urllib.parse.urlsplit(ctx["original"]["url"]).netloc.lower()}
    before, after = ({urllib.parse.urlsplit(u).netloc.lower() for u in links_of(x)} for x in (ctx["original"]["html"], ctx["final"]))
    return sorted(after - before - known - {""})


def check_deletions(ctx):
    """Replacing everything through <del> + <ins> would be a rewrite that nobody approved."""
    if ctx["changes"]["mode"] != "enhancement":
        return []
    fails, marked = [], ctx["changes"]["html"]
    log = [c["type"] for c in ctx["changes"].get("changes", []) if c.get("type") in ("delete", "edit") and c.get("why")]
    pure, removed = len(PURE_DEL.findall(marked)), len(DEL.findall(marked))
    if pure > log.count("delete"):
        fails.append(f"{pure} deletion(s) but {log.count('delete')} change entries of type 'delete' with a reason")
    elif removed > len(log):
        fails.append(f"{removed} removed or replaced passages but {len(log)} edit/delete entries with a reason")
    words = sum(len(text_of(d).split()) for d in DEL.findall(marked))
    share, limit = words / max(1, len(ctx["old"]["body"].split())), DELETE_MAX[ctx["decision"].get("scope") or "strong"]
    if words >= MIN_DELETED_WORDS and share > limit:
        fails.append(f"{share:.0%} of the original text is removed or replaced; this scope allows {limit:.0%}. "
                     "Keep more of it, or get the audit decision changed")
    return fails


def rewrite_stuffing(ctx, keywords):
    """There is no old text to compare with, so use density and repeated sentences."""
    fails = []
    for kw in sorted(k for k in keywords if len(k.split()) > 1):
        density = per_100_words(kw, ctx["new"]["body"])
        if density > DENSITY_FAIL:
            fails.append(f"stuffing: «{kw}» is used {density:.1f} times per 100 words (max {DENSITY_FAIL})")
    blocks = re.sub(r"</(?:p|li|h[1-6]|td|th|div)>", " | ", ctx["final"], flags=re.I)
    sentences = Counter(letters(s) for s in re.split(r"[.!?؟|]+", text_of(blocks)))
    return fails + [f"stuffing: a sentence is repeated {n} times: {s}" for s, n in sentences.items()
                    if n >= REPEAT_FAIL and len(s.split()) >= MIN_REPEAT_WORDS]


def check_stuffing(ctx):
    keywords = {k["keyword"] for f in ("protected", "strengthen", "gaps") for k in ctx["decision"].get(f, [])}
    if ctx["main"]:
        keywords = keywords | {ctx["main"]}
    if ctx["changes"]["mode"] == "rewrite":
        return rewrite_stuffing(ctx, keywords)
    fails, old, new = [], letters(ctx["old"]["body"]), letters(ctx["new"]["body"])
    for kw in sorted(keywords):
        before, after = count(letters(kw), old), count(letters(kw), new)
        if after - before > MAX_EXTRA_USES:
            fails.append(f"stuffing: «{kw}» went from {before} to {after} uses")
    return fails


def check_rules(ctx):
    """Banned wording counts only in text we wrote; old text is reported as a warning."""
    fails, warns = [], []
    for rule in ctx["rules"]["banned"]:
        try:
            pattern = re.compile(rule["pattern"], re.I)
        except (re.error, KeyError) as error:
            raise InputError(f"client rules: bad banned entry {rule}: {error}")
        hint = f" (use: {rule['use']})" if rule.get("use") else ""
        if pattern.search(ctx["added"]):
            fails.append(f"banned wording in new text: {pattern.search(ctx['added']).group(0)}{hint}")
        elif pattern.search(ctx["new"]["body"]):
            warns.append(f"banned wording still in the old text: {pattern.search(ctx['new']['body']).group(0)}{hint}")
    return fails, warns


def check_numbers(ctx):
    """New figures need a source: prices, fees, dates and counts are where errors hurt most."""
    original = ctx["original"]
    known = numbers_in(" ".join([original["title"], original["meta"], original["h1"], ctx["old"]["body"]]))
    sourced = numbers_in(" ".join(f"{f.get('claim', '')}" for f in ctx["changes"].get("facts", []) if f.get("source")))
    extra = numbers_in(ctx["added_facts"]) - known - sourced
    return [f"new number(s) without an entry in facts: {', '.join(sorted(extra))}"] if extra else []


def warnings_for(ctx):
    warns, rules = [], ctx["rules"]
    title, meta = ctx["changes"]["title"]["new"], ctx["changes"]["meta"]["new"]
    if len(title) > rules["title_max"]:
        warns.append(f"title is {len(title)} characters (max {rules['title_max']})")
    if rules["title_suffix"] and not title.endswith(rules["title_suffix"]):
        warns.append(f"title does not end with '{rules['title_suffix']}'")
    if not rules["meta_min"] <= len(meta) <= rules["meta_max"]:
        warns.append(f"meta is {len(meta)} characters (want {rules['meta_min']}-{rules['meta_max']})")
    wanted = dict.fromkeys(k["keyword"] for f in ("strengthen", "gaps") for k in ctx["decision"].get(f, []))
    everything = " ".join(ctx["new"].values())
    absent = [k for k in wanted if presence(k, everything) in ("scattered", "missing")]
    if absent:
        warns.append(f"{len(absent)} keyword(s) not on the page as a phrase, fine if the answer is there: {' ؛ '.join(absent)}")
    density = per_100_words(ctx["main"], ctx["new"]["body"]) if ctx["main"] else 0
    if density > DENSITY_MAX:
        warns.append(f"main keyword density {density:.1f} per 100 words")
    if new_hosts(ctx):
        warns.append(f"new links to other sites, check each one: {', '.join(new_hosts(ctx))}")
    return list(dict.fromkeys(warns))


def validate(original, decision, changes):
    if changes.get("mode") not in MODES:
        raise InputError(f"changes.mode must be one of {', '.join(MODES)}")
    expected = MODE_FOR_LEVEL.get(decision.get("level"))
    if expected is None:
        raise InputError(f"decision level '{decision.get('level')}' has nothing to write")
    if changes["mode"] != expected:
        raise InputError(f"the decision is '{decision['level']}', so mode must be '{expected}', not '{changes['mode']}'")
    for field in ("title", "meta", "h1"):
        if not changes.get(field, {}).get("new"):
            raise InputError(f"changes.{field}.new is empty: repeat the current value when nothing changes")
    absent = [f"original.{f}" for f in ("title", "meta", "h1", "html") if f not in original]
    absent += [f"{n}.{f}" for n, d, f in (("changes", changes, "html"), ("decision", decision, "protected")) if f not in d]
    if absent:
        raise InputError("missing: " + ", ".join(absent))


def build_context(original, decision, changes, rules):
    validate(original, decision, changes)
    final = final_of(changes["html"])
    rewrite = changes["mode"] == "rewrite"
    pieces = [final] if rewrite else INS.findall(changes["html"])
    body, facts = (" ".join(text_of(x) for x in group)
                   for group in (pieces, [LIST_NUMBER.sub(r"\1", x) for x in pieces]))
    tags = [changes[f]["new"] for f in ("title", "meta", "h1") if changes[f]["new"] != original[f]]
    return {"original": original, "decision": decision, "changes": changes, "rules": {**DEFAULT_RULES, **rules},
            "final": final, "added": " | ".join([*tags, body]),
            "added_facts": " | ".join([*tags, facts]), "main": (decision.get("main") or {}).get("keyword"),
            "marked": bool(re.search(r"<(ins|del)>", changes["html"])),
            "old": view(original["title"], original["h1"], original["html"]),
            "new": view(changes["title"]["new"], changes["h1"]["new"], final)}


def run(original, decision, changes, rules):
    ctx = build_context(original, decision, changes, rules)
    checks = (check_marks, check_protected, check_answers, check_links, check_active, check_deletions,
              check_stuffing, check_numbers)
    rule_fails, rule_warns = check_rules(ctx)
    fails = [f for check in checks for f in check(ctx)] + rule_fails
    return {"pass": not fails, "fails": fails, "warnings": warnings_for(ctx) + rule_warns}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "decision", "changes"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--rules")
    parser.add_argument("--out", help="also save the report here, for render_docs.py --report")
    args = parser.parse_args(argv)
    try:
        original = read_json(args.original)
        report = run(original, pick_decision(read_json(args.decision), original), read_json(args.changes),
                     read_json(args.rules) if args.rules else {})
    except InputError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    output = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
