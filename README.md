# Standing Rule

**A rule stands until its owner changes it, or until the day it ends.**

Business rules live in wiki pages, tickets and people's heads. The code that follows them rarely says so. Then a rule ends and the program carries on, or somebody deletes a strange-looking exception that a customer contract depends on.

Standing Rule connects the two with one comment:

```python
# rule: PRI-0310
def surcharge(basket_cents, month):
    return 490 if basket_cents < 4000 else 0
```

and tells people, build servers and coding agents what holds today:

```
error   app/checkout.py:16  PRI-0310 is no longer in effect (until 2026-11-30); does this code still follow it?
```

Nobody had touched that code. The rule ended by its date.

## Try it in one minute

You need Git and Python 3.10 or newer. No account, no network, no model, nothing to install.

```sh
git clone https://github.com/isaac-rnd/standingrule && cd standingrule
python3 build_pyz.py
python3 dist/standingrule.pyz demo
```

`demo` writes an invented shop into a temporary folder, runs the check and names three commands to try next. On Windows write `py` instead of `python3`.

## What you get

| | |
|---|---|
| **A check for every change** | Which rules does this pull request touch, who owns them, what did the page say before and what now, which other places follow the same rule and were *not* changed |
| **An alarm when a rule has ended** | The check also looks at everything once a week. Nobody has to touch the code |
| **Confirmations that hold** | What a named person confirmed holds until a named person confirms something else. An edited page, a ticket or a remark to an agent doesn't change that text. Who may write into `rules.lock`, [you have to protect](docs/start.md#6-commit-and-protect) |
| **The right rule in front of a coding agent** | Claude Code and GitHub Copilot get the confirmed text when they open linked code; others through `AGENTS.md` |
| **A page for people without Git** | `report --format html`: what waits for whom, which dates are coming, all rules with a search field. One file, sent by mail |
| **Pages from where they are** | a separate program fetches pages from Confluence, Jira and GitHub ([what was tried](docs/connect.md)); `import` reads HTML, Markdown and CSV exports |

It never edits your code, never merges, and never says that code is correct: it sees links, pages and confirmations, not behaviour.

## Where to go

| You are | Read |
|---|---|
| wondering whether this is for you | [Do you need this?](docs/need.md) An afternoon without any tool answers it |
| a developer or tech lead | [Set it up](docs/start.md), then [every day](docs/daily.md) and [the check](docs/check.md) |
| the owner of a rule, a product or project manager | [For owners of rules](docs/owners.md). No Git needed |
| an architect or security reviewer | [Design and failure modes](docs/architects.md), [security](docs/security.md), [formats](docs/formats.md) |
| a sceptic | [What was measured](docs/results.md), including what did not work |

More: [commands](docs/commands.md), [coding agents](docs/agents.md), [other build servers](docs/build-servers.md), [several repositories](docs/several-repositories.md), [unwritten rules](docs/mine.md), [the same idea without this tool](docs/without-the-tool.md).

## What we know and what we don't

* On odd-looking code, "may we remove this?" was judged rightly by a small, cheap model in 34 to 36 of 36 cases with links, 26 with plain pages, 30 with commit history. A **stronger model needed no help**: 12 of 12 either way.
* In the real history of curl, systemd, Django and PostgreSQL, links would have named a forgotten file in 28% of 889 cases. Files that often changed together named it in 31%. **Links are not a forecast.**
* On 13 documentation sites of the UK government, 508 of 902 pages with a review date were past it.
* **Not tried yet:** a team in a company, a model in GitHub Copilot (its program finds the files), a green approval check on GitHub, the weekly run by its schedule, Confluence and Jira with a real account, any build server except GitHub Actions.

## State of the project

Version 0.9.0, first public version. Its files stay readable by every later version before 1.0 ([list](docs/formats.md#what-stays-readable)); messages and texts may still change.

The history of this repository starts with one commit on purpose. The tool was developed in a private repository together with research notes that stay private. Most of the code, the tests and these texts were written by AI coding agents under the direction of one person; several rounds of automated attacks and reviews found over a hundred faults, which were repaired. No outside person has reviewed it. Please try to break it: [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

[Apache License 2.0](LICENSE): use it, change it, pass it on, in companies too, without any warranty. The two fonts of the website have [their own licences](site/fonts/LICENSES.txt).
