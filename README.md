# Content Audit Skills

Two Claude skills that work together on pages that already exist, in Arabic or English.

| Skill | What it does | Output |
|---|---|---|
| `content-audit` | Reads Search Console data and the live pages, and gives each page one decision | `audit.csv`, `audit.json` |
| `content-optimization` | Carries out that decision without losing keywords that already rank | `review.html` (green/red), `publish.html`, `notes.md` |

## القرارات

| القرار | معناه |
|---|---|
| `leave` | منلمسهاش |
| `ctr_fix` | Title و Meta، وممكن FAQ |
| `enhancement` | المحتوى زي ما هو، ونضيف أو نصلح الناقص (`light` / `expand` / `strong`) |
| `aggressive` | Rewrite كامل: الـ H1 والسكشنات والمحتوى كله، والكلمات المحمية تفضل |
| `merge` | دمج مع صفحة بنفس النية + 301 |
| `needs_check` | الداتا مش كفاية للقرار |

الكلمة المحمية: جابت كليك، أو في مركز 5 أو أحسن بـ 10 ظهور على الأقل.

## Install

```bash
git clone https://github.com/zainranks/content-audit-skills.git ~/content-audit-skills
ln -s ~/content-audit-skills/skills/content-audit ~/.claude/skills/content-audit
ln -s ~/content-audit-skills/skills/content-optimization ~/.claude/skills/content-optimization
```

To update: `git -C ~/content-audit-skills pull`. For claude.ai, upload the two `.zip` files from the latest release.
Requires Python 3.9+, no packages.

## Use

- «اعمل كونتنت أوديت لمقالات الموقع ده»
- «نفذ الأوديت على الصفحات اللي قرارها enhancement»

Client data and client rules stay in the client's project folder, never in this repo.

## Tests

```bash
python3 -m pytest
```
