# Commands

`standingrule` stands for `python3 tools/standingrule.pyz`, on Windows `py tools/standingrule.pyz`.

## The five you need

| You want to | Command |
|---|---|
| see it run | `standingrule demo` |
| know the rules behind a file | `standingrule explain app/checkout.py` |
| know what is missing or wrong | `standingrule lint` |
| ask the owner of a rule, and record the yes | `standingrule confirm RET-2101` |
| bring the files for agents up to date | `standingrule sync` |

Nothing here changes your code. The last column of the next table says which files a command writes.

## All commands

Every command takes `--help` and `--root FOLDER`. Exit codes: 0 fine, 1 the check found errors, 2 nothing done or a question left open.

| Command | What it does | Writes |
|---|---|---|
| `demo [FOLDER]` | an invented shop with a rule that has ended, to try everything | the new folder |
| `init` | prepares a repository, or updates the prepared parts. `--dry-run` shows it first; `--agents claude,copilot`; `--pages docs/rules`; `--no-workflow`; `--approvals` | [these files](start.md#3-prepare-your-repository) |
| `lint` | [the check](check.md). `--base REF` for a pull request, `--strict`, `--format text\|github\|json` | nothing |
| `review` | the table for reviewers, compared with the main branch or `--base REF` | nothing |
| `explain ID` or `explain FILE` | what holds today, who said so, where the code is. `--format json` for programs and agents | nothing |
| `confirm ID ...` | without a name: the question to the owner. With `--by NAME`: records the yes. `--text REFERENCE` refuses if the page has changed since the question; `--via mail:2026-12-20` says where the answer is; `--same-meaning` for better wording; `--base REF` if the main branch has another name | `rules.lock`, files for agents |
| `sync` | writes the files for agents anew, after a merge or a new link. `--dry-run` | files for agents |
| `answer` | saves an answer as a page: `--question "..." --answer "..." --by "Mara"`. It is a draft until somebody confirms it. `--review 2027-06-30` asks again on that day | one new page |
| `report` | all rules, owners, code, tests, confirmations. `--format html` for a [page to send](owners.md#what-you-can-see), `--format json`, `--also FILE` for [several repositories](several-repositories.md), `--people` with names, `--all`, `--out FILE` | nothing, or `--out FILE` |
| `import FOLDER` | reads an export of a wiki or tracker: HTML, Markdown, CSV. A preview first, `--yes` writes, `--replace` takes over pages that changed. [Which columns](#columns-of-a-csv-file) | new pages |

**Where an answer can be found:** `--via` takes a kind and something with a number in it: `mail:2026-12-20`, `chat:`, `call:`, `meeting:`, `ticket:SHOP-12`, `pull-request:41`. No free text, because this line ends up in front of agents and in reports.

## Two more programs

They are separate files, because they do things the main program must never do.

* `standingrule-connect.pyz` fetches pages from Confluence, Jira and GitHub. It uses the network and a token; the main program doesn't. [Connectors](connect.md)
* `standingrule-mine.pyz` looks for unwritten rules in a log of decisions. [Unwritten rules](mine.md)

## Columns of a CSV file

Separated by commas, semicolons or tabs; capitals don't matter.

| Column | Becomes |
|---|---|
| `Key` or `ID` | the number of the rule. Needed |
| `Title` or `Summary` | the title. Needed |
| `Text`, `Rule`, `Body` or `Content` | the text |
| `Description`, `Resolution`, `Decision` | the text, each under its own heading |
| `Owner`, `Function`, `In effect from`, `Until`, `Review by`, `Replaces` | the header of the page |

`import` names every other column that holds something and leaves it out. A row without any text is left out too, and named.
