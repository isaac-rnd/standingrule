# Formats

Everything is plain text in your repository.

## A page

```markdown
# RET-2101: Late returns from the islands

Status: approved | Function: Returns | Owner: Customer service | In effect from: 2026-02-01 | Until: - | Review by: 2027-02-01 | Replaces: RET-1200

Customers on the islands have 16 days to send something back, everybody else 14.

Example: delivered on 1 March, sent back on 17 March: accepted on an island, refused elsewhere.
```

Only the first line is required. The fields may stand in one line, one per line, in front matter or in a table.

| Field | Meaning |
|---|---|
| `Status` | in effect: `approved`, `accepted`, `active`, `final`, `valid`, `published`. Over: `superseded`, `deprecated`, `retired`, `withdrawn`, `obsolete`, `expired`, `archived`, `replaced`. Not yet: `draft`, `proposed`. A page without a status binds once somebody confirms it |
| `Function` | which part of the business: Returns, Pricing, Payroll |
| `Owner` | who decides. Better a function than a person |
| `In effect from`, `Until` | days as `2026-11-30`; the last day still counts |
| `Replaces`, `Replaced by` | numbers of other rules |
| `Still governs` | which old cases a replaced rule keeps: `orders placed before 2026-02-01` |
| `Review by` | remind us on this day |
| `In doubt since` | the owner is not sure any more |

Fields of your own are allowed. They are shown below the rule and belong to its text, so changing them needs a confirmation. A status or date that can't be read is reported, never guessed. Decision records with a `## Status` section work too.

**A page's own word that it is approved** counts only for pages that you write here. `import` and the connectors leave it out and say so: otherwise whoever may edit the wiki could put a rule into effect in your code.

## A link

`rule: RET-2101` or `rule: RET-2101@2` in a comment, several with commas. A number with a dash and a digit always counts, so a typing error is noticed. Other names, such as `refund-policy`, count if there is such a page.

`rules.map`, for files without comments, one link per line:

```
config/limits.json#refund.review_above_cents  RET-2140@1
```

## `rules.lock`

One line per confirmed rule. Written by `standingrule confirm`, never by hand:

```
RET-2101@2 686aaafcb4054f5b 2026-12-27 via=mail:2026-12-20 Kim Berg | In effect from: 2026-02-01 | Replaces: RET-1200
```

Number and version (from 2 on), a digest of title and text, the day, where the answer is, who, and in clear words the dates and replacements that person agreed to. If only the wording changed, the digest is followed by `=` and the digest of the text that first had this version.

## `rules.json`

```json
{ "pages": "records", "agents": ["claude", "copilot"] }
```

`people` is only needed for [approvals](check.md#confirmations-backed-by-an-approval).

## For programs

`lint`, `explain` and `report` take `--format json`. The output starts with `"format": 1`. New fields may appear; if a field disappears or changes its meaning, the number goes up.

## What stays readable

Before version 1.0 these stay readable by every later version: the comment `rule: ID@N`, the header of a page, `rules.map`, `rules.json`, `rules.lock`, and JSON with format 1. A frozen example of version 0.9.0 is in the tests and every later version has to read it.

These may change in any version, with a line in the [change log](../CHANGELOG.md): the wording of messages, new warnings, the texts for agents, the layout of `report` and `review`. A new *error* that could turn a green check red comes first as a warning, for one version.
