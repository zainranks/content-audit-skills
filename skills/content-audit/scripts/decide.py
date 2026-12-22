"""The decision rules. Pure functions: page signals + human judgments in, one level out."""

DEFAULTS = {
    "top_max": 3.4,              # average position that still rounds to 3
    "page1_max": 10.4,
    "page2_max": 20.4,
    "protect_max_pos": 5.0,
    "protect_min_impressions": 10,
    "gap_min_impressions": 10,
    "ctr_min_impressions": 100,  # below this a CTR is noise
    "ctr_low_ratio": 0.5,        # under half of the site's own CTR at that position
    "high_risk_clicks": 10,
    "medium_risk_impressions": 100,
    "settle_days": 28,           # wait after a big edit or a new publish
}
LEVELS = ("leave", "ctr_fix", "enhancement", "aggressive", "merge", "needs_check")
JUDGMENTS = {
    "intent": ("match", "partial", "wrong"),
    "quality": ("sound", "weak"),
}
OPTIONAL_JUDGMENTS = {"roles": ("separate",)}


def is_protected(kw, limits):
    return kw["clicks"] >= 1 or (kw["position"] <= limits["protect_max_pos"]
                                 and kw["impressions"] >= limits["protect_min_impressions"])


def risk(clicks, impressions, limits):
    if clicks >= limits["high_risk_clicks"]:
        return "high"
    if clicks >= 1 or impressions >= limits["medium_risk_impressions"]:
        return "medium"
    return "low"


def result(level, reason, scope=""):
    return {"level": level, "scope": scope, "reason": reason}


def has_work(page, judgment):
    """Something in the content itself can be added or fixed."""
    return bool(page["gaps"] or page["main_missing_in"]) or judgment["quality"] == "weak"


def not_ready(page, judgment, limits):
    """A reason to stop before deciding, or None."""
    if not page["queries"]:
        return "no Search Console data: check indexing and the publish date first"
    days = judgment.get("days_since_change")
    if days is not None and days < limits["settle_days"]:
        return f"published or changed {days} days ago: the data is not settled yet"
    missing = [k for k in JUDGMENTS if k not in judgment]
    if page["main"] is None:
        missing.append("main_keyword")
    if missing:
        return "judgment missing: " + ", ".join(missing)
    if page["main_owner"] and judgment.get("roles") != "separate":
        return f"main keyword is stronger on {page['main_owner']}: set merge_into, roles or another main_keyword"
    return None


def decide(page, judgment, limits):
    """First matching rule wins; the order is the logic (see references/decision-logic.md)."""
    if judgment.get("merge_into"):
        return result("merge", f"same intent as {judgment['merge_into']}: merge there and 301")
    stop = not_ready(page, judgment, limits)
    if stop:
        return result("needs_check", stop)
    if judgment["intent"] == "wrong":
        kept = f", keep its {len(page['protected'])} protected keyword(s)" if page["protected"] else ""
        return result("aggressive", f"the page answers the wrong intent: rewrite it{kept}", "full_rewrite")
    position = page["main"]["position"]
    if position is None or position > limits["page2_max"]:
        return decide_deep(page, judgment)
    if judgment["intent"] == "partial":
        return result("enhancement", "part of the page is off-intent: fix those sections, keep the rest", "strong")
    if position > limits["page1_max"]:
        return result("enhancement", f"main keyword at {position} (page 2): widen the coverage", "expand")
    return decide_page_one(page, judgment, limits)


def decide_page_one(page, judgment, limits):
    position = page["main"]["position"]
    top = position <= limits["top_max"]
    if has_work(page, judgment):
        care = "touch nothing that ranks" if top else "add only what is missing"
        ctr = "; the CTR is low too, so review Title and Meta" if page["ctr_low"] else ""
        return result("enhancement", f"main keyword at {position}: {care}{ctr}", "light")
    if page["ctr_low"]:
        return result("ctr_fix", f"content is complete at {position} but CTR is under half of the site's own rate")
    if top:
        return result("leave", "top 3 and nothing missing")
    return result("leave", "page 1 and nothing missing on the page: links and authority are the next lever")


def decide_deep(page, judgment):
    """Main keyword after position 20, or not ranking at all."""
    if judgment["quality"] == "sound":
        return result("enhancement", "deep position but the content is sound: strengthen, don't rewrite", "strong")
    if page["protected"]:
        return result("enhancement", "deep main keyword, but other keywords here are protected", "strong")
    if page["clicks"] is None:
        return result("needs_check", "page totals missing: a rewrite needs proof that the page has no clicks")
    if page["clicks"] > 0:
        return result("enhancement", "the page gets clicks from queries GSC hides: strengthen, don't rewrite", "strong")
    return result("aggressive", "no ranking, no clicks, nothing protected, and weak content", "full_rewrite")
