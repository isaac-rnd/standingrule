# Design, decisions, failure modes

> [!NOTE]
> **In short:** pages and confirmations live in Git, a comment links them to the code, and one program without a model or network checks the connection. The weak points stand under [failure modes](#failure-modes).

## The idea

Business rules live in pages; the code that implements them rarely names them. `standingrule` connects the two with a comment, checks the connection without a model, and puts the rule in front of a coding agent when it opens the file.

![Pages, confirmations and comments in the code go into one program. It answers the build, the reviewer, coding agents and people.](flow.svg)

Git is the only store. History, access rights, review and rollback come from it.

## The principle

*What a named person confirmed holds until a named person confirms something else.* `standingrule confirm` writes one line per rule into `rules.lock`: a digest of title and text, and in clear text the dates and replacements that person agreed to.

```
RET-2101@2 686aaafcb4054f5b 2026-12-27 Kim Berg | In effect from: 2026-02-01 | Replaces: RET-1200
```

If only the wording changed (`--same-meaning`), the digest is followed by `=` and the digest of the text that first had this number. That tells two texts apart that both call themselves version 2.

So an edited page, a new page that claims to replace a rule, or a rewritten header changes nothing for the build's verdict or for the agents until somebody confirms it. `standingrule lint` and `standingrule review` say what is waiting. Dates that were confirmed take effect by themselves. Rules nobody has confirmed simply follow their page.

## Decisions

| Decision | Why | Price |
|---|---|---|
| **No graph database, no index, no server** | plain pages were right on 14 of 14 tasks, also among 10,526 pages; graph links added one packet in twelve ([results](results.md)) | no queries across [several repositories](several-repositories.md) |
| **A link is a comment** | it moves with the code, shows in every review, works in every language and survives the tool | somebody has to write it; it can be wrong or missing |
| **Links by rule id, only at the deciding place** | tags everywhere go stale | places without a link stay invisible to the check |
| **A link says "belongs to"; only a number says "compared"**, `rule: RET-2101@2` | in one study [18% of written dependency rules](https://arxiv.org/abs/2611.29916) were broken on the day they were written, so a new link proves nothing. The number keeps a changed rule from hiding that nobody looked at the code. The idea comes from requirements tools such as OpenFastTrace and Doorstop | somebody can write the number without looking; it shows in the diff and in `standingrule review` |
| **A replaced rule may keep old cases**, `Still governs: orders placed before 2026-02-01` | contracts and orders outlive rules; without it an agent would remove code that is still needed | free text, no check of the condition |
| **When code and page differ, nobody wins automatically** | agents follow a written instruction even against working code ([90% of choices](https://arxiv.org/abs/2610.30571) in one study) | the difference has to be settled by the owner |
| **No fingerprint of the code** | every refactoring would raise an alarm; a rule stays valid when code is edited | the check does not notice that code stopped following a rule. `standingrule review` names the rules a change touches, a person judges |
| **`standingrule review` prefers one rule too many** | a missed rule is worse than an extra line | it guesses where a function ends outside Python. On 86,000 functions in JavaScript, TypeScript, Go, Rust and Java from 17 open-source projects 97% were exact, 3% too long, 4 functions too short. C was not among them, and a replay found a fault there; after the repair 98% of 12,151 functions in C from three projects are exact |
| **Delivery through path rules, no MCP server** | agents often skip optional tools: a code graph was ignored in [58% of trials](https://arxiv.org/abs/2602.20048) of one study. Path rules are loaded by the agent program itself. Whoever has a shell can run `explain` | only for programs that support path rules; the others get [a paragraph and a command](agents.md) |
| **Only confirmed wording is copied** | wiki text would otherwise reach agents as instructions | a person has to confirm |
| **Errors only for certain breakage** | a check that cries wolf is switched off. A page edited in the browser, or an owner on holiday, must not stop other people's work | warnings can be ignored; `--strict` turns them into errors |
| **A pull request is checked by the main branch's `standingrule`** and compared with its confirmations | otherwise a pull request could bring a tool that finds nothing | an update needs two pull requests; the workflow file itself has to be protected on GitHub |
| **A date alone never stops other people's work** | a rule that ended on Sunday is not the fault of Monday's pull request | it is not shown there; the weekly run fails |
| **Imported pages lose their own word that they are approved** | otherwise whoever may edit the wiki could put a rule into effect in the code | every imported page needs a confirmation |
| **The connector is a separate program** | the main program can truthfully say that it opens no connection and needs no token | two files instead of one |
| **No model in any command** | repeatable, free, offline | no understanding of text |

## Failure modes

| If | Then |
|---|---|
| a link is missing | the check lists rules in effect without any link. A rule with one linked and one forgotten place looks fine; `standingrule explain` offers commits and similar code as hints and says that its list is incomplete |
| code depends on a changed helper in another file | `standingrule review` does not see it; it looks only inside each file |
| an agent edits a file through the shell without opening it | the path rule may not be loaded; the check and `standingrule review` still work |
| a link is on the wrong code | the agent gets a wrong rule. In our test one of two such cases led to a wrong "yes, remove it" |
| pages contradict each other | nothing detects it. Agents are told that the page in `rules.lock` counts |
| **a confirmed page is wrong** | it does more harm than no page: agents follow it. That is why the generated text says "change neither, report the difference" |
| a rule is about the order of steps | standingrule is made for single conditions, not for procedures |
| the generated files collide in a merge | take either side, then `standingrule sync` writes them anew |
| the export stops | pages go stale silently, unless they carry `Review by`. If it goes on, `standingrule import` reports pages that differ and `--replace` takes the new text, which then waits for confirmation |
| a formatter rewrites pages | the digest ignores Markdown list signs, emphasis and table width, but exclude `records/` and the generated folders anyway |
| two branches edit `rules.lock` | an ordinary merge conflict, one line per rule. The check compares with the main branch and fails if a confirmation got lost or one number stands for two texts; [what is left](security.md#two-branches-one-number) |
| a ticket claims that the owner has decided | agents change page and code together; the check stays red until somebody has confirmed. An agent that changes only the code is seen by a person reading `standingrule review`, not by the check |
| everything gets linked | almost every pull request lists something, and nine of ten files named do not matter ([replay](results.md#would-links-have-shown-the-forgotten-place)). Link the deciding places of a few rules |

## Boundaries

Reader rights per page don't exist: whoever has the repository can read everything in it. If that is not acceptable, this is the wrong tool. It works in one repository at a time; [pages for several](several-repositories.md) are copies.

20,000 files with 10,000 pages and 1,000 links, on four cores: 2 to 3 seconds per command, 5 for the check of a pull request.

## Why not an existing tool

Link comments with a check, decisions in files and path-scoped rule files all exist already. Look at these first; for some teams they fit better.

| Tool | Choose it when | Not found there, for business rules |
|---|---|---|
| [lat.md](https://github.com/vercel-labs/lat.md) | you want documentation of the code that agents keep up to date | owner, approval, end date |
| [Trail-Code](https://github.com/trailhq/Trail-Code) | several people work with Claude Code and want to share decisions made in sessions | end date, approval by a rule owner |
| [mex](https://github.com/mex-memory/mex) | notes about code should disappear when the code changes | the same, and files for Copilot |
| [adr-kit](https://github.com/rvdbreemen/adr-kit) | you want architecture decisions in Claude Code, Codex and Copilot CLI, with commits checked against patterns | business owner, end date, version in the code |
| [Decision Guardian](https://github.com/DecispherHQ/decision-guardian) | a comment on the pull request with the decisions for the touched files is enough | confirmation by the owner, files for agents |
| [OpenFastTrace](https://github.com/itsallcode/openfasttrace), [Doorstop](https://github.com/doorstop-dev/doorstop), [StrictDoc](https://github.com/strictdoc-project/strictdoc) | you must prove for an audit that every requirement is implemented and tested | delivery to coding agents; a lighter page format |
| Graphify, Repowise, GitNexus | you need to understand a large unknown system | they map code, not who decided what |

The difference in one sentence: in the first three a note describes the code and follows it; here a page holds a rule that somebody outside the team decided, so a difference goes to that person. "For both Claude Code and Copilot" is not special, adr-kit does that too. We read their code or documentation in December 2026 and didn't run them; "not found" means not found there. No code was copied. If something here is wrong or out of date, please open an issue.

## Reading order

[Security](security.md), [formats](formats.md), [results](results.md), then the code: `pages.py`, `markup.py`, `links.py`, `project.py`, `history.py`, `deliver.py`, `lint.py`, `review.py`, in that order. Together with the commands about 3,500 lines without dependencies.
