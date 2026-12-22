---
name: content-audit
description: Audits existing pages (blog posts, category, service or landing pages) with Search Console data and the live content, and gives each page one decision - leave, CTR fix, enhancement, aggressive full rewrite, or merge - with protected keywords, gaps, cannibalization and exact edits. Use whenever someone asks to audit content, decide which pages to update, rewrite, merge or leave alone, find missing keywords on existing pages, or asks why a page is stuck on page 2 or gets impressions without clicks, even if they never say "audit". Arabic cues - كونتنت اوديت، تدقيق المحتوى، راجع مقالات الموقع، أنهي صفحات نعدلها، نعمل ريرايت ولا نحسن بس، كلمات ناقصة في الصفحة، كانيبالايزيشن. It decides and plans; writing the edits is the content-optimization skill. Not for technical SEO audits or for planning new pages.
---

# Content Audit

Decide what each existing page needs, and why, with the smallest change that solves its problem. The more a page
already earns, the less you touch it: a rewrite that loses a ranking keyword costs more than a missed improvement.

The output is a plan someone can approve before any writing starts. Do not write page content in this skill.

`<skill>` is this folder. Scripts need Python 3.9+ and nothing else.

## Levels

| Level | Meaning |
|---|---|
| `leave` | Ranks well and nothing is missing. Do not touch. |
| `ctr_fix` | Content is complete but the CTR is weak. Title and Meta, optionally a few FAQ questions. |
| `enhancement` | Keep the existing content and add or fix specific things. Scope: `light`, `expand` or `strong`. |
| `aggressive` | Rewrite the whole page: H1, sections, all content. Protected keywords stay. |
| `merge` | Another page serves the same intent. Merge into it and redirect with a 301. |
| `needs_check` | The evidence is not good enough to decide. Say what is missing. |

The rules live in `scripts/decide.py`. Read [references/decision-logic.md](references/decision-logic.md) before
judging pages; it explains each rule and the cases that look alike.

## Workflow

### 1. Collect the data
Fetch it with the tools you have before asking the user for files.

- **Queries export**: query + page, the last 90 days, for the **whole site**, filtered to the target country when the
  client sells in one country. A 28-day or single-section export misses gaps, and hides cannibalization. If the tool
  allows only a shorter window, use it, treat small numbers as weak evidence, and state the window in the delivery.
  Country filters differ per tool ("sau", "Saudi Arabia"): zero rows usually means the wrong value.
- **Totals export**: page only, same dates and filters. Search Console hides rare queries, so a page can get clicks
  that no query row shows. CSV, TSV and the JSON of a connector all work as they are; do not clean or sum them yourself,
  the script already handles rows with `#anchors`. Without this file no page can be proven to have zero clicks.
- **Pages**: `python3 <skill>/scripts/extract_page.py <url> --out pages/<name>.json --container "div.entry-content"`.
  Open one result and compare it with the live page before running the rest. A wrong container pulls in menus and
  product grids, and then "missing" keywords look present. Repeat `--container` for text split over two blocks.
- **Client rules**, if there are any: allowed claims, banned wording, brand names, page types. Pass `client-rules.json`
  (format in the content-optimization skill) with `--rules` to flag banned wording that is already live. A live claim that
  can cause legal trouble is reported first, whatever the page's level.

Check that the export was not cut at a row limit, and note its dates.

### 2. Get the signals
```bash
python3 <skill>/scripts/audit_pages.py --queries queries.tsv --totals totals.tsv --pages pages/ \
  --brand "brand|براند" --out audit/
```
`--brand` is the client's own name (not the brands a shop sells), so navigational searches do not distort the CTR
baseline or the main keyword. Every page shows `needs_check` at this point; that is expected.

### 3. Judge each page
The script cannot read intent or quality. Read the page and its queries, then write `judgments.json`:

```json
{
  "https://example.com/page/": {
    "main_keyword": "برنامج محاسبة للمحلات",
    "intent": "match",
    "quality": "sound",
    "why": "one line of evidence for intent and quality",
    "ignore_keywords": ["queries for another country or another meaning"],
    "merge_into": "only when another URL serves the same intent",
    "roles": "separate",
    "days_since_change": 120
  }
}
```

- **main_keyword**: has real impressions, matches the page type and the page's intent, and is specific. The query with
  the most impressions is often too broad. Start from `main_candidates`. Do not give one keyword to two pages.
- **intent** (`match` / `partial` / `wrong`): compare with what Google ranks for the main keyword today. Check the live
  results when `wrong` or `merge` is on the table, because both lead to big changes. Use a SERP tool set to the client's
  country and language (DataForSEO, Ahrefs, Semrush) or the browser. If you only have a search tool for another country,
  use it, and say so in the delivery. `wrong` = the Title and H1, or most of the body, serve another intent, even if one
  section fits. `partial` = Title, H1 and most of the body fit, and some sections do not.
- **quality** (`sound` / `weak`): sound means correct, current, and answers the query, even if short or missing topics.
  Weak means generic, wrong, outdated, or mostly off-topic. A poor ranking is not evidence of weak content.
- **ignore_keywords**: go through `gaps` and list other countries, other meanings, and misspellings (`maybe_typo` marks
  likely ones). What stays in `gaps` drives the decision, so an unreviewed list turns finished pages into work.
- **roles**: when the main keyword is stronger on another page, the script stops. Either set `merge_into`, choose another
  main keyword, or set `"roles": "separate"` if the two pages serve different intents. Leave it out otherwise.
- **days_since_change**: days since the last real edit. The flags show the CMS date, which also moves on tiny edits, so
  confirm it. Leave the field out if you don't know; never guess it.

Run step 2 again with `--judgments judgments.json`.

### 4. Review the decisions
Read every `aggressive` and `merge` page yourself, and every flag. If a rule gives a result that looks wrong for a
page, correct the judgment behind it or report the disagreement. Do not edit the level by hand.

Then turn `gaps` into edits using the placement table in
[references/decision-logic.md](references/decision-logic.md#where-an-addition-goes): group keywords by intent first,
since ten spellings of one question need one answer, not ten sentences.

### 5. Deliver
Write the plan as a file (`plan.md`, or a Sheet if the user works there). `audit.csv` holds the signals only, not the edits.
One row per page, highest impact first, in the user's language:

1. URL, page type, main keyword with position, impressions and clicks
2. Level, scope and the reason in one sentence with its numbers
3. Protected keywords
4. Exact edits: where, what, and which queries justify it
5. Links to the page that owns a keyword (`link_out`)
6. What needs no change, and what needs a person to confirm

Start the summary with the count per level and the pages to do first. `audit/audit.csv` opens in Excel and Sheets;
`audit/audit.json` is the input for the content-optimization skill. State the data dates, the thresholds if you
changed them, and that no result is proven until it is measured after publishing.

For a large site, deliver about 10 pages first and get them reviewed before continuing.

## Honesty rules
- Every number comes from the export. No estimated volumes or positions.
- Low or missing data means the page is not ranking or the export is incomplete. It never means the page is fine.
- `ctr_low` is empty when the site has too few keywords at that position. Say "not enough data", not "CTR is fine".
- Mark facts that need an official source (fees, dates, prices, legal terms) for confirmation.
