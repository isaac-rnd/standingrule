# The check

`standingrule lint` reads comments, pages and confirmations and reports what doesn't fit. No model, no network, the same answer for the same files on the same day. `standingrule review` writes the table for reviewers.

It never says that code is correct. It prints every time what it did not cover.

## In a pull request

The workflow runs `standingrule lint --base` with the side the change goes into. Then:

* It judges **what this change touches**. Findings about other rules are counted in one line, "Not shown: 20 findings about rules that this change does not touch", and don't stop anybody. A rule that ended on Sunday is not the fault of Monday's pull request.
* It judges the **merged result**, not the branch alone. An older branch may link new code to a rule that has ended meanwhile.
* It runs **the copy of the tool on the main branch**, so a pull request can't bring a tool that finds nothing. The workflow file itself needs [protection by your code host](security.md#what-to-protect).
* The table is on the page of the check, under *Summary*. Outside GitHub it is in the file `rules-review.md`.

**Once a week** the same workflow runs without a pull request and looks at everything. It fails if a rule has ended and code still follows it. GitHub tells the person who last changed the schedule; choose who that is. In public repositories GitHub switches schedules off after 60 days without activity.

On your own computer: `standingrule lint` for everything, `standingrule lint --base origin/main` for what the pull request will say.

## Findings

Errors fail the build, warnings and notices don't. `--strict` makes warnings fail as well.

### Errors: the build stops

| Finding | Level | Meaning |
|---|---|---|
| `ended-rule` | error | the rule is over and the code still links to it. Change the code, or write on the page which old cases it still governs |
| `unknown-rule` | error | the comment names a rule that has no page. Often a typing error |
| `page-missing` | error | somebody confirmed the rule and its page is gone |
| `unconfirmed-change` | error, pull request only | page and linked code change together and nobody has confirmed the new page |
| `confirmation-lost` | error, pull request only | the main branch holds a confirmation that this branch doesn't know. Merge the main branch first |
| `version-clash` | error, pull request only | this branch and the main branch use one version number for two texts, or the number goes back. The owner confirms once more. As a warning: code was marked with a number that meant another text in this branch |
| `not-approved` | error, only with `--approvals` | the person named in `rules.lock` has not approved this text in the pull request |
| `broken-lock` | error | `rules.lock` holds marks of a merge conflict, or two different confirmations of one rule |
| `broken-map` | error | a file or key named in `rules.map` is gone |
| `page-broken` | error | a page holds marks of a merge conflict, or characters that people can't see |
| `hidden-text` | error on confirmed pages, else warning | the page holds a comment or something else that a wiki doesn't show and agents read |
| `agent-files` | error, or warning | error: a file for agents says something that no page and no confirmation explains, or is a symbolic link. Warning: such files are missing or out of date; run `standingrule sync` |

### Warnings and notices: worth a look

| Finding | Level | Meaning |
|---|---|---|
| `code-only` | notice, pull request only | the code changed and the rule didn't, with the confirmed sentence next to the changed line. Does the code still do that? |
| `older-version` | warning | the rule has changed and nobody has compared this code with the new text |
| `unknown-version` | warning | the comment names a version that doesn't exist |
| `unconfirmed` | warning | code follows a page that nobody has confirmed |
| `page-changed` | warning | the page is not what was confirmed. The confirmed rule holds |
| `in-doubt` | warning | the owner is not sure any more. The confirmed rule holds |
| `unconfirmed-end` | warning | a new page says that it replaces a confirmed rule, and nobody has confirmed the new page |
| `not-in-effect` | warning | a draft, or not valid yet |
| `link-lost` | warning | a confirmed rule in effect was linked before and has no code any more, or only a test. A rule that never had a link is only listed under "Not covered" |
| `agent-instructions` | warning | the paragraph that the tool writes into `AGENTS.md` or the skill was changed, or is from another version |
| `unusual-name` | warning | a linked file has a name that could be read as a sentence, so agents don't get the name |
| `unread-link` | warning | a comment looks like a link but names no page |
| `review-due` | warning | the date in `Review by` has passed |
| `page-header`, `page-skipped` | warning | a date or status that can't be read, or a file that was left out, as the message says |
| `old-copy` | notice, weekly run only | the copy of the tool in this repository is more than half a year old |

Without a page folder the check fails instead of reporting success.

## The table for reviewers

`standingrule review` sees changes inside linked code, in constants and helpers of the same file that this code uses, in linked settings, pages, confirmations and links. It doesn't follow calls into other files. Changed files without any link are listed too, because a rule may still apply there. So are changed instructions for agents and changed build files, which it can't judge.

**"Also linked, not changed here" is a list to look through, not a forecast.** In a [replay of four real projects](results.md#would-links-have-shown-the-forgotten-place) nine of ten files named this way were not the forgotten one. There everything was linked. So link the few places that decide a rule.

Python functions are named exactly. In other languages the name of the place is a guess from the line below the comment; the line number is always right.

## Confirmations backed by an approval

Optional: `standingrule init --approvals`. The workflow then reads who approved the pull request, and the check fails if the person named in a new line of `rules.lock` has not approved exactly this text:

```json
{ "pages": "records", "agents": ["claude"], "people": { "Kim Berg": "kimberg", "Ida Holm": ["idaholm", "iholm-work"] } }
```

The tool itself makes no request: a step of the workflow calls GitHub with the token of that run, read rights only, and hands over a file. The list of people is read from the main branch. GitHub doesn't let authors approve their own pull request, so an owner who opens it needs somebody else to open it. **On GitHub only the refusal was tried;** an approval that turns the check green needs a second account.

## Speed

20,000 files with 10,000 pages and 1,000 links, on four cores: 2 to 3 seconds per command, 5 for the check of a pull request.
