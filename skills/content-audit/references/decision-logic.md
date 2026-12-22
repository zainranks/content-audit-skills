# Decision logic

- [Keyword groups](#keyword-groups)
- [Order of the rules](#order-of-the-rules)
- [Cases that look alike](#cases-that-look-alike)
- [Where an addition goes](#where-an-addition-goes)
- [Cannibalization](#cannibalization)
- [Thresholds](#thresholds)

## Keyword groups

| Group | Rule | What it means |
|---|---|---|
| `protected` | at least 1 click, or position 5 or better with 10+ impressions | May not be removed or weakened, at any level |
| `strengthen` | not protected, up to position 20, 10+ impressions | Within reach: give it a proper place |
| `gaps` | 10+ impressions, not on the page as a phrase | Not covered: decide if it belongs here |
| `link_out` | another page earns more from it | Link to that page, do not target it here |

Presence on the page is graded: `exact`, `variant` (spelling, singular/plural, with ال), `reordered`, `scattered`,
`missing`. The first three need no addition. Search typos (ساعه، رجالى) are written correctly on the page; Google
treats them as the same word.

## Order of the rules

The first rule that matches wins.

1. Same intent as a stronger page → `merge`
2. No data, changed less than 28 days ago, a judgment is missing, or the main keyword is stronger on another page and
   nobody decided the roles → `needs_check`
3. Wrong intent → `aggressive`, **even when the page gets clicks**; protected keywords stay
4. Main keyword after position 20 or not ranking:
   - sound content → `enhancement / strong`
   - weak content, but something is protected or the page has clicks → `enhancement / strong`
   - weak content, no clicks, nothing protected → `aggressive`
5. Part of the page is off-intent, main keyword in the top 20 → `enhancement / strong`. Deeper than that, rule 4 already
   decided: `partial` does not save weak content that earns nothing
6. Position 11–20 → `enhancement / expand`
7. Position 1–10 with something missing (a gap, or the main keyword absent from Title, H1 or body) → `enhancement / light`
8. Position 1–10, complete, low CTR → `ctr_fix`
9. Position 1–10, complete → `leave`

What the scopes allow:
- **light**: keywords, a paragraph, FAQ questions, links. Title or H1 only when the main keyword is missing from them.
- **expand**: light, plus new H2 sections, examples, a table.
- **strong**: expand, plus a new H1 and Title, and deleting off-topic sections. Sound text stays.

`aggressive` always means a complete rewrite. If you want to keep most of the text, the level is `enhancement / strong`.

## Cases that look alike

**Deep position, good content.** A guide ranks after 20, but its steps are right and current. The H1 uses another wording,
one expected section is missing, and part of the page is sales copy. That is `strong`, not a rewrite: rewriting would
throw away correct work.

**Expired topic.** The page is about a date, version or deadline that has passed. If people still search for it, the intent
is `partial` and the page is updated in place: past tense, today's status, the current case near the top. If a newer
page already covers the current case, it is `merge`. It is `wrong` only when the searches moved to something the page
does not cover at all.

**Impressions but no clicks.** Check the position first. No clicks at 14 is a ranking problem. No clicks at 3 is a CTR
problem, or a results page where Google answers the question itself. Look at the live results before promising clicks.

**Few visible query clicks, many page clicks.** The hidden-clicks flag. The page earns from rare queries, so treat it as
valuable even if the main keyword shows nothing.

**Position 1–5 on a handful of impressions.** Below 10 impressions this is noise and not protected, unless it has a click.

**Page 1, complete, and still stuck.** More text will not move it. Recommend internal links and authority.

## Where an addition goes

| What the data shows | Add |
|---|---|
| The idea is on the page, the wording is not | The phrase, by editing an existing sentence or heading |
| One point is missing inside an existing section | A paragraph |
| A sub-case of an existing H2 | An H3 |
| A group of queries with its own intent, not covered | An H2 |
| A direct question with a short answer | An FAQ question |
| Off-intent text, a claim without proof, outdated facts | Deletion or correction, with the reason |

Editing beats adding. Each idea is added once. A keyword that cannot sit in a natural sentence is left out and noted.
If a query belongs to another intent or country, list it under "no change needed" so nobody asks again.

On commercial pages also check that these are answered, even when the data does not show them: price, who it is for,
and what proves the product (original, compatible, certified) in the wording the client is allowed to use.

## Cannibalization

The owner of a keyword is the page with the most clicks, then impressions, then the better position, among pages with at
least half the impressions of the most visible one. That is a starting point, not a verdict:

- Same intent on both pages → `merge` the weaker into the owner. List the weaker page's protected keywords and make sure
  the owner covers them before the redirect.
- Different intent (guide and product page) → keep both, separate their roles, link with a clear anchor.
- A product or category page should normally own the buying query, even if a blog post gets more impressions today.

## Thresholds

They are starting points from real audits, not laws. Change them for a site with `--limits limits.json`, for example
`{"protect_min_impressions": 30}` on a very large site, and say so in the delivery. Names are in `decide.DEFAULTS`.

The expected CTR is the median of the site's own non-brand keywords at the same rounded position, from 5 or more
keywords with 100+ impressions each. Public CTR curves are not used: they come from other markets and results pages.
