# Set it up

From nothing to a rule that your coding agent and your pull requests know.

| | |
|---|---|
| **Time** | one minute to see it run, about an hour for your own project |
| **You need** | Git and Python 3.10 or newer. No account, nothing to install |
| **You get** | one confirmed rule, a check for every change, and instructions for your coding agents |

> [!NOTE]
> On these pages `standingrule` is short for `python3 tools/standingrule.pyz`, on Windows `py tools/standingrule.pyz`. The messages of the tool print the full form, ready to copy.

## 1. Get the file

Everything is one file, `standingrule.pyz`.

```sh
curl -LO https://github.com/isaac-rnd/standingrule/releases/latest/download/standingrule.pyz
```

On Windows write `curl.exe` instead of `curl`, or [download it by hand](https://github.com/isaac-rnd/standingrule/releases/latest).

> [!WARNING]
> Standing Rule isn't on PyPI yet. Please don't install a package with a similar name from there: `standing` belongs to somebody else and is about physics.

Do you want to be sure where the file comes from? `gh attestation verify standingrule.pyz --repo isaac-rnd/standingrule` names the commit it was made from. You can also build it yourself: `git clone https://github.com/isaac-rnd/standingrule`, then `python3 build_pyz.py` in that folder. The same sources give the same bytes.

## 2. See it run

```sh
python3 standingrule.pyz demo
```

It writes an invented shop with six rules into a temporary folder and checks it.

**You should see** one error. A rule ended on 30 November, and the program still follows it:

```
error   app/checkout.py:16  PRI-0310 is no longer in effect (until 2026-11-30); does this code still follow it?
```

Below it stand three commands to try. Nothing in your own projects has changed.

## 3. Prepare your repository

Go to your project. The first command only shows what would be written, the second writes it:

```sh
cd your-project
python3 /path/to/standingrule.pyz init --dry-run
python3 /path/to/standingrule.pyz init
```

Do you work with Codex? Then name the agents: `init --agents claude,copilot,codex`. [Which exist](agents.md)

**You should see** a list of new files. What you already have in `CLAUDE.md` and `AGENTS.md` stays.

| File | What for |
|---|---|
| `records/README.md` | the folder for your rules, one page each. Another folder: `--pages docs/rules` |
| `rules.json` | the settings: folder and agents |
| `tools/standingrule.pyz`, `tools/standingrule-check.sh` | the tool itself and the script for build servers, so that nobody has to install anything |
| `.github/workflows/rules.yml` | the check on GitHub. Without it: `--no-workflow`. For GitLab, Bitbucket, Azure and Jenkins see [other build servers](build-servers.md) |
| `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.claude/skills/business-rules/SKILL.md` | a marked paragraph for coding agents. Only for the agents you name; the default is `claude,copilot` |

## 4. Write your first rule

**Which number in your code can nobody explain?** That's your first rule.

**a) Write the page.** One page per rule, here `records/RET-2101.md`. Copy this and change it:

```markdown
# RET-2101: Late returns from the islands

Status: approved | Function: Returns | Owner: Customer service | In effect from: 2026-02-01

Customers on the islands have 16 days to send something back, everybody else 14.

Example: delivered on 1 March, sent back on 17 March: accepted on an island, refused elsewhere.
```

The first line and the text are required, the rest helps. The number can be anything like `RET-2101`; many teams take the number of the ticket. Does the rule end? Add `Until: 2026-11-30` to the header. Do you have the pages already? [Fetch or import them](connect.md).

**b) Put the comment above the code** that decides the case:

```python
# rule: RET-2101
def last_day(delivered, zone):
```

**c) Check it:**

```sh
standingrule lint
```

**You should see** no error and two warnings. That's right at this point: the files for your agents are still missing, and nobody has confirmed the rule. The next step settles both.

> [!TIP]
> Link the few places that decide a rule, not everything that has to do with it. An agent can do it for you: *"Link existing code for RET-2101 as described in the business-rules skill."* Read what it proposes. A link on the wrong code is worse than none.

## 5. Ask the owner

A rule counts once the person who decides it has said yes. The first command writes the message to them. It records nothing:

```sh
standingrule confirm RET-2101
```

Send it by mail or chat. When the answer is yes, record it with the reference from the message:

```sh
standingrule confirm RET-2101 --text 998a317e --via mail:2026-12-20 --by "Kim Berg"
```

| Part | Meaning |
|---|---|
| `--text` | the reference from the message. If the page has changed since, nothing is recorded |
| `--via` | where the answer can be found: a mail, chat, call, meeting or ticket |
| `--by` | who said yes |

**You should see** `RET-2101 confirmed by Kim Berg`, and `standingrule lint` now says `0 errors, 0 warnings`. From now on this text holds until a named person confirms another one. The files for your coding agents have been written too.

**Try it:** `standingrule explain app/checkout.py` shows the rule behind a file. Or ask your coding agent to remove the odd line, and see what it says.

Whenever you add or move a comment later, run `standingrule sync` once. The check reminds you.

## 6. Commit and protect

Commit everything. **You are done**, if you work alone.

In a team, make sure that nobody can confirm a rule or switch off the check alone. On GitHub that is a file `.github/CODEOWNERS`:

```
/records/                      @your-org/rule-owners
/rules.lock                    @your-org/rule-owners
/rules.json                    @your-org/rule-owners
AGENTS.md                      @your-org/platform
CLAUDE.md                      @your-org/platform
/.claude/                      @your-org/platform
/.github/                      @your-org/platform
/tools/                        @your-org/platform
/.claude/rules/business-rules/
/.github/instructions/business-rules/
```

The last two lines have no owner on purpose: every new link changes these files, and the check compares them word by word. No other line may stay without an owner.

Then under *Settings, Rules, Rulesets* for the main branch: require a pull request with review from code owners, and require the check `business-rules` with branches up to date. Private repositories need GitHub Pro or Team for this. [Why each of these matters](security.md#what-to-protect).

If you use a formatter such as Prettier, exclude `records/`, `.claude/rules/business-rules/` and `.github/instructions/business-rules/`.

## If something doesn't work

| You see | Do this |
|---|---|
| `python3: command not found` on Windows | write `py` instead of `python3` |
| a warning that files for coding agents are missing or out of date | `standingrule sync` |
| `unknown-rule` | the number in the comment has no page. Often a typing error |
| `unconfirmed` | [ask the owner](#5-ask-the-owner). Until then it stays a warning |
| `ended-rule` | the rule is over. Change the code, or write on the page which old cases it [still governs](daily.md#when-a-rule-changes) |
| something else | [all findings](check.md#findings), or [tell us](https://github.com/isaac-rnd/standingrule/issues/new?template=wrong-finding.yml) |

## Updating

Two pull requests, because a change is judged by the tool on the main branch: first only the new `tools/standingrule.pyz`, then the result of `standingrule init`. It replaces its marked paragraphs, keeps your text and shows you the current workflow if yours is older. Every week the check says when its copy is more than half a year old.

## Leaving

Delete `tools/standingrule.pyz`, `tools/standingrule-check.sh`, the workflow, `rules.json`, `rules.lock`, the folders `.claude/rules/business-rules`, `.github/instructions/business-rules`, `.agents/business-rules`, the skill `business-rules`, and the marked paragraphs in `AGENTS.md`, `CLAUDE.md` and `.github/copilot-instructions.md`. Pages and comments stay useful without the tool.

**Next:** [what happens every day](daily.md)
