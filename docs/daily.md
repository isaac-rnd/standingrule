# Every day

Once it is set up there is little to do: work as usual, and the rule comes to you. This page says what happens when, and what to do when a rule changes.

| Situation | What happens |
|---|---|
| Somebody opens linked code with an agent | the confirmed rule is loaded, with [exceptions](agents.md) |
| You want to know the rules behind a file | `standingrule explain app/checkout.py` |
| You want to know where a rule lives | `standingrule explain RET-2101`: linked code, commits that name it, similar code without a link. A start, not a complete list |
| A pull request | the check comments on what the change touches, and the [table](check.md#the-table-for-reviewers) shows owners, old and new sentences and linked places that did *not* change |
| A rule ended by its date | the weekly run fails. A pull request fails only if it touches the rule or its code |
| A question has no page | the agent asks. `standingrule answer` saves the reply as a draft, the owner confirms |
| Somebody wants to delete odd code | the agent finds the link, the ended rule, or asks |

## When a rule changes

What a named person confirmed holds until a named person confirms something else. So an edited page changes nothing yet: agents keep getting the confirmed text and `standingrule lint` says what is waiting.

1. The page changes, by hand or through a [connector](connect.md).
2. The owner confirms: `standingrule confirm RET-2101` writes the question, `standingrule confirm RET-2101 --text 6604e3fb --via mail:2026-12-27 --by "Kim Berg"` records the yes. The rule is now version 2. If only the wording was improved, add `--same-meaning` and the version stays.
3. From now on `lint` warns at every place that was not compared with version 2, and agents hear that this code may still do what an older version said.
4. Somebody, or an agent, compares each place with the new text, changes it if needed and writes `rule: RET-2101@2`. The warning for that place ends.

Page and code may change in one pull request. The check stays red until the owner has confirmed the page. That is how agents are told to work when a ticket says that the owner has decided.

| The rule | Do this |
|---|---|
| ends on a day | `Until: 2026-11-30` on its page, then `confirm`. It ends by itself on that day |
| is replaced by another one | a new page with `Replaces: RET-1200`, then confirm the **new** page. Until then the old rule holds |
| is replaced, but old orders or contracts keep it | in addition `Still governs: orders placed before 2026-02-01` on the **old** page, and confirm it. No error; agents get both rules and are told to keep both branches |
| changes from a later date on | a new page with `Replaces:` and `In effect from:`. Don't enter the later date on the page of today's rule; `confirm` refuses that |
| is in doubt | `In doubt since: 2026-12-27` on its page, then `sync`. The rule goes on as before, and everybody sees the doubt |
| was changed in two branches | merge the main branch, settle the text of the page, and let the owner confirm again. The rule gets the next free number. The check asks for this by itself |

## Merge conflicts

* **In the files for agents** (`.claude/rules/business-rules`, `.github/instructions/business-rules`, `.agents/business-rules`): take either side and run `standingrule sync`. They are written anew from pages, links and `rules.lock`.
* **In `rules.lock`**, one line per rule: keep the lines of both sides. If one rule was confirmed on both sides with different texts, the check says so and the owner confirms once more.
* **In a page**: settle the text like any other text, then confirm.

## Links

* `# rule: RET-2101` above the function or line that decides the case, also `// rule: RET-2101, PRI-0310` or `-- rule: RET-2101`. It says: this code belongs to that rule. Nothing more.
* `# rule: RET-2101@2` says in addition: somebody compared this code with version 2. Write a number only after comparing.
* For files without comments a line in `rules.map`: `config/limits.json#refund.limit  RET-2140`.
* Links in tests count separately. A rule counts as linked only if code follows it, not only a test.
* A number in the commit message helps `explain` to find more places. Don't rely on it: in six open-source projects only about 60% of commits named their issue.

## Good pages

One rule per page. The exceptions on the same page. One example with numbers, on the border. An owner who is a function, not a person: people move on. The end date, if there is one.

What a page can hold is described under [formats](formats.md).

**Next:** [the check and its findings](check.md), or [commands](commands.md)
