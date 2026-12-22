---
name: content-optimization
description: Applies a content audit decision to an existing page - new Title and Meta, added keywords, paragraphs, H2s and FAQ, or a complete rewrite - without losing keywords that already rank, then checks the result and delivers a green/red review document plus clean HTML. Use whenever someone asks to optimize, enhance, update, refresh or rewrite an existing article, category, service or landing page, add keywords to a page, or execute an audit, even if they only paste a URL and say "improve this". Arabic cues - اوبتمايزيشن، حسّن المقال، حدّث الصفحة، ضيف الكلمات دي، اعمل ريرايت، نفذ الأوديت، زود H2 أو FAQ. Not for writing brand-new pages or for deciding which pages need work (that is content-audit).
---

# Content Optimization

Carry out one approved decision per page. The reader should not notice the optimization, and no keyword that ranks today
should be worse off tomorrow.

`<skill>` is this folder. Scripts need Python 3.9+ and nothing else.

## Before writing
You need three things per page:

1. **The decision**: the page's entry in `audit.json` from the content-audit skill. If there is none, run that skill for
   this page first. Without it you do not know which keywords are protected.
2. **The original**: the page JSON from content-audit's `extract_page.py`. Extract it again if it is more than a few days
   old, and keep the file: it is the backup.
3. **Client rules** (`client-rules.json`), if there are any:

```json
{"title_max": 60, "title_suffix": "| Brand",
 "banned": [{"pattern": "approved by the tax authority|معتمد من هيئة", "use": "متوافق مع متطلبات الهيئة"}]}
```

Follow the level. If the page turns out to need a different one, say why and get the audit corrected; do not turn an
enhancement into a rewrite along the way. `leave` and `needs_check` pages are not written. For `merge`, optimize the
page that stays, and cover the protected keywords of the page that goes.

| Level in the audit | `mode` | You may |
|---|---|---|
| `ctr_fix` | `ctr_fix` | Change Title and Meta, add FAQ questions |
| `enhancement` | `enhancement` | Add, fix, replace outdated or off-topic passages with a reason; the rest stays |
| `aggressive` | `rewrite` | Rewrite H1, sections and all content |

Read [references/writing-rules.md](references/writing-rules.md) before writing. For `rewrite`, read
[references/rewrite.md](references/rewrite.md) too.

## Write
Work in a folder per page and write `changes.json`:

```json
{
  "mode": "enhancement",
  "title": {"new": "", "why": ""},
  "meta": {"new": "", "why": ""},
  "h1": {"new": "", "why": ""},
  "html": "the complete body html",
  "changes": [{"type": "add|edit|delete", "where": "", "change": "", "why": "query or audit item behind it"}],
  "facts": [{"claim": "sentence with the number", "source": "URL, client file, or 'worked example'"}],
  "removed_links": [{"url": "", "why": ""}],
  "cross_page_links": [{"from_url": "", "anchor": "", "to_url": "", "why": ""}],
  "protected_answers": {"keyword": "exact quote from the new text (rewrite only)"},
  "open_questions": []
}
```

- Repeat the current Title, Meta or H1 in `new` when it does not change.
- In `ctr_fix` and `enhancement`, `html` is the original with `<ins>…</ins>` and `<del>…</del>` around the changes and
  nothing else touched, so the script can prove the rest is intact. Do not retype the page: write `edits.json` and let
  `apply_edits.py` fill `html` and `changes`:
  ```bash
  python3 <skill>/scripts/apply_edits.py --original page.json --edits edits.json --changes changes.json
  ```
  Each edit is `{"op": "replace|after|before|delete", "anchor": "exact html, found once", "new": "", "where": "", "why": ""}`.
- `publish.html` keeps whatever the container held. Tell the user when that includes plugin blocks (popups, share buttons,
  table of contents).
- In `rewrite`, `html` is the new content, clean.
- Put reasons and questions in their fields, never in the page text.
- New html is plain formatting: headings, paragraphs, lists, tables, links, images. No inline colours or spacing (the theme
  does that), shortcodes, embeds or forms; if the page needs one, ask for it in `open_questions`.

## Check
```bash
python3 <skill>/scripts/check_changes.py --original page.json --decision audit.json --changes changes.json \
  --rules client-rules.json --out report.json
```
It blocks on: original text altered outside the marks, a protected keyword weaker in the Title, H1, headings or body, lost
links, deletions without a reason, more removed text than the scope allows (light 10%, expand 25%, strong 50%),
stuffing, banned wording in new text, new scripts, embeds or unsafe links, and new numbers without a source. It cannot see
unsupported claims that have no number, so list those in `facts` yourself, above all health, safety, legal and care
advice. Fix the
content, not the evidence: adding a made-up source to `facts` to pass defeats the check. Read the warnings and act on
them or explain them.

Then get an independent review, because the script cannot judge language or truth and writers miss their own padding.
Give a fresh subagent only the files and [references/review.md](references/review.md), not your opinion. Apply its fixes
and run the check again; if they changed more than wording, send the page back to the reviewer. If you cannot start a subagent, do the review yourself as a separate pass and tell the user it
was not independent.

## Deliver
```bash
python3 <skill>/scripts/render_docs.py --original page.json --changes changes.json --report report.json \
  --out delivery/ --lang ar
```
- `review.html`: Title, Meta and the page with green additions and red deletions only. A rewrite shows the whole new text
  in green, then the old text in red. Upload it as a Google Doc if the user works there.
- `publish.html`: clean HTML for the CMS.
- `notes.md`: reasons, sources, where each protected keyword is answered, warnings, links for other pages, and points to confirm before publishing.

Tell the user what changed in two or three lines, which checks and reviews passed, and what they must confirm. Publishing
is their decision. For many pages, deliver a small batch first, get feedback, then scale.

## After publishing
Record the publish date and the baseline (clicks, impressions, position of the main and protected keywords). Compare the
same number of days before and after, 4–6 weeks later. If a protected keyword dropped clearly and stays down, restore the
part that answered it from the backup. Until then, do not claim the change worked.
