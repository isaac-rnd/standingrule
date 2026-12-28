<div align="center">

<a href="https://isaac-rnd.github.io/standingrule/#film"><img src="docs/images/banner.jpg" width="880" alt="A small ferry sails at sunset on a line of code: if zone == 7: days += 2. Beside it stands: Stop deleting ferries. A button says: Watch the film."></a>

# Standing Rule

**Know why a line of code is there, before somebody deletes it.**

[![Tests](https://github.com/isaac-rnd/standingrule/actions/workflows/test.yml/badge.svg)](https://github.com/isaac-rnd/standingrule/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/isaac-rnd/standingrule?color=c3200f)](https://github.com/isaac-rnd/standingrule/releases/latest)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache_2.0-14110f)](LICENSE)
![Python 3.10 or newer](https://img.shields.io/badge/python-3.10+-14110f)

[Website](https://isaac-rnd.github.io/standingrule/) · [Try it](#try-it-in-one-minute) · [Set it up](docs/start.md) · [All documentation](docs/README.md) · [Ask for a feature](https://github.com/isaac-rnd/standingrule/issues/new?template=feature-request.yml)

</div>

## What is it?

Somebody in sales, law or customer service decides a rule. A program follows it, and nobody writes down why. Later a developer or a coding agent finds an odd line and deletes it. Or the rule ends, and the program carries on.

**Standing Rule ties the line of code to the decision behind it**: who owns it, who confirmed it, and until when it holds. It is one Python file. It needs no account, no network and no AI model.

## How it works

<img src="docs/images/how-it-works.png" alt="Three steps. One: a page in your repository says what holds, who owns it and until when. Two: a comment above the code names the rule. Three: coding agents, pull requests and a weekly check know it.">

| | You do this | For example |
|---|---|---|
| **1** | Write the rule on a short page in your repository | *Customers on the islands have 16 days to send something back, everybody else 14.* Owner: Customer service |
| **2** | Put its number in a comment above the code | `# rule: RET-2101` |
| **3** | Ask the owner, and record the yes | *Confirmed by Kim Berg on 20 December* |

From then on:

* **Your coding agent** sees the owner's words when it works on that code.
* **Every pull request** lists the rules it touches, and the places that follow the same rule and were *not* changed.
* **A weekly check** turns red when a rule has ended and code still follows it:

```
error   app/checkout.py:16  PRI-0310 is no longer in effect (until 2026-11-30); does this code still follow it?
```

Nobody had touched that code. The rule ended by its date.

## Try it in one minute

You need Python 3.10 or newer and Git. Nothing gets installed.

**macOS and Linux**

```sh
curl -LO https://github.com/isaac-rnd/standingrule/releases/latest/download/standingrule.pyz
python3 standingrule.pyz demo
```

**Windows**

```powershell
curl.exe -LO https://github.com/isaac-rnd/standingrule/releases/latest/download/standingrule.pyz
py standingrule.pyz demo
```

`demo` writes an invented shop into a temporary folder, checks it and shows three commands to try next. The rule about the ferry from the film is in there: it is `RET-2101`. Delete the folder when you are done.

## Use it in your project

In the folder of your project, with the file you have just downloaded:

| Step | Command | What happens |
|---|---|---|
| 1. Prepare | `python3 /path/to/standingrule.pyz init` | adds a folder for rules, the check for GitHub and a paragraph for coding agents. With `--dry-run` it only shows what it would do |
| 2. Write one rule | a page in `records/`, a comment above the code | [an example to copy](docs/start.md#4-write-your-first-rule) |
| 3. Check | `python3 tools/standingrule.pyz lint` | names what is missing or wrong |
| 4. Ask the owner | `python3 tools/standingrule.pyz confirm RET-2101` | writes the message to the owner. It records nothing yet |

Every step, with what you should see: **[Set it up](docs/start.md)**. Plan about an hour, most of it for the first rules.

## Works with

| Coding agent | How the rule gets there | What we have tried |
|---|---|---|
| **Claude Code** | by itself, when it opens linked code | measured with the real program and model |
| **GitHub Copilot** | through instruction files for exactly the linked code | its command line finds every file. Whether the model follows them: not tried |
| **OpenAI Codex** | `AGENTS.md` tells it to ask for the rule before it changes linked code | the real program passes on the instruction, and the rule after asking. Whether the model follows them: not tried |
| Cursor, Gemini CLI, Zed and others | also `AGENTS.md` | by their documentation |

Any language that has comments. Tested on Linux, macOS and Windows. The check runs on GitHub; files for [GitLab, Bitbucket, Azure and Jenkins](docs/build-servers.md) are included and have not been tried there yet. Pages can come from [Confluence, Jira and GitHub](docs/connect.md).

## Is it for me?

| Yes, if | No, if |
|---|---|
| people outside the team decide rules that change or end | your rules change every day or by the thousand |
| the same rule lives in more than one place | not everybody with access to the code may read the rules |
| coding agents work on code whose reasons they can't see | you have to prove for an audit that every requirement is tested |

Not sure? [An afternoon without any tool](docs/need.md) answers it.

## What it doesn't do

It never edits your code, never merges and never says that code is correct. It sees comments, pages and confirmations, not behaviour. It puts the right text in front of an agent, but can't make it obey. It only knows code that somebody has linked.

<details>
<summary><b>What we measured, also where it didn't help</b></summary>

* On odd-looking code, "may we remove this?" was judged rightly by a small, cheap model in 34 to 36 of 36 cases with links, 26 with plain pages, 30 with commit history. A **stronger model needed no help**: 12 of 12 either way.
* In the real history of curl, systemd, Django and PostgreSQL, links would have named a forgotten file in 28% of 889 cases. Files that often changed together named it in 31%. **Links are not a forecast.**
* On 13 documentation sites of the UK government, 508 of 902 pages with a review date were past it.
* **Not tried yet:** a team in a company, the models of GitHub Copilot and Codex, a green approval check on GitHub, the weekly run by its schedule, Confluence and Jira with a real account, any build server except GitHub Actions.

[All measurements](docs/results.md)

</details>

## Where to go next

| You are | Read |
|---|---|
| a developer or tech lead | [Set it up](docs/start.md), then [every day](docs/daily.md) and [the check](docs/check.md) |
| the owner of a rule, a product or project manager | [For owners of rules](docs/owners.md). No Git needed |
| working with coding agents | [Coding agents](docs/agents.md) |
| an architect or security reviewer | [Design and failure modes](docs/architects.md), [security](docs/security.md) |
| looking for one command | [Commands](docs/commands.md) |

## Questions, ideas, feature requests

| You want to | Do this |
|---|---|
| ask for a feature | [fill in this short form](https://github.com/isaac-rnd/standingrule/issues/new?template=feature-request.yml) |
| say that a message was wrong, late or missing | [tell us](https://github.com/isaac-rnd/standingrule/issues/new?template=wrong-finding.yml) |
| report how it went with another tool or in a team | [tell us](https://github.com/isaac-rnd/standingrule/issues/new?template=tried-it.yml) |
| report a security hole | [privately, please](https://github.com/isaac-rnd/standingrule/security/advisories/new) |
| help with code or texts | [CONTRIBUTING.md](CONTRIBUTING.md) |

Standing Rule is made and maintained by **Isaac** ([@isaac-rnd](https://github.com/isaac-rnd)). Mention that name in an issue or pull request, and your message arrives.

## State of the project

Version 0.9.0, the first public version. Its files stay readable by every later version before 1.0 ([list](docs/formats.md#what-stays-readable)); messages and texts may still change.

Most of the code, the tests and these texts were written by AI coding agents under Isaac's direction. Several rounds of automated attacks and reviews found over a hundred faults, which were repaired. No outside person has reviewed it and no company has used it yet. Please try to break it: [SECURITY.md](SECURITY.md).

The history starts with one commit on purpose: the tool was developed in a private repository together with research notes that stay private.

## Licence

[Apache License 2.0](LICENSE): use it, change it, pass it on, in companies too, without any warranty. The two fonts of the website have [their own licences](site/fonts/LICENSES.txt). Claude Code, GitHub Copilot and Codex are products of Anthropic, GitHub and OpenAI; this project is not affiliated with them.
