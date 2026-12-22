# Independent review

You did not write this. Read the original page JSON, the page's entry in the audit, `changes.json`, the client rules if
there are any, and [writing-rules.md](writing-rules.md). The mechanical check already passed; judge what it cannot.

For an enhancement or CTR fix, look at the marked changes and the Title, Meta and H1. For a rewrite, read the whole page.

1. **Level**: does the work match the decision, or did it grow into something else?
2. **Protected**: is each protected keyword still answered, not only mentioned? For a rewrite, test every quote in
   `protected_answers`.
3. **Missed**: a gap or audit item neither applied nor explained.
4. **Redundant**: repeats something the page already says.
5. **Forced**: exists only to carry a keyword; unnatural order; a list of variants.
6. **Facts**: a claim, number or feature without support in the original, the client's files or the named source.
   Recalculate worked examples.
7. **Language**: grammar, register, AI phrases, padding.
8. **Intent**: does the opening answer what the searcher came for? Does the call to action fit?

Write `review.json`:

```json
{"verdict": "pass|fix",
 "issues": [{"type": "level|protected|missed|redundant|forced|facts|language|intent",
             "quote": "exact text", "fix": "exact replacement or action", "optional": false}]}
```

Quote exactly and give the replacement, not advice. The verdict is `fix` when any issue is not optional. If the work is
good, pass it; do not invent issues.

`review.json` records this pass. After the fixes, the writer adds `"resolved": "applied|rejected: reason"` to each issue and
leaves the verdict as it was, so the approver can see what was found.
