# Set it up

About an hour in an existing repository; a minute if you only want to see it run (step 2). You need Git and Python 3.10 or newer. In these pages `standingrule` stands for `python3 tools/standingrule.pyz`, on Windows `py tools/standingrule.pyz`; the messages of the tool print the full form where they give you a command.

## 1. Get the file

Everything is one file, `standingrule.pyz`. Take it from the [releases](https://github.com/isaac-rnd/standingrule/releases), or build it yourself; the same sources give the same bytes, so you can compare the checksums.

```sh
git clone https://github.com/isaac-rnd/standingrule && cd standingrule
python3 build_pyz.py
```

A file from the releases can be checked: `gh attestation verify standingrule.pyz --repo isaac-rnd/standingrule` says which commit it was made from. We aren't on PyPI yet, so please don't install a package with a similar name from there: `standing` belongs to somebody else and is about physics.

## 2. See it run

```sh
python3 dist/standingrule.pyz demo
```

It writes an invented shop with six rules into a temporary folder, runs the check and prints three commands to try. One rule ended on 30 November and the program still follows it.

## 3. Prepare your repository

```sh
cd your-repository
python3 /path/to/standingrule.pyz init --dry-run     # shows what it would write
python3 /path/to/standingrule.pyz init
```

It adds these files and keeps what you already have in `CLAUDE.md` and `AGENTS.md`:

| File | What for |
|---|---|
| `records/README.md` | the folder for the rule pages. Another folder: `--pages docs/rules` |
| `rules.json` | the settings: folder and agents |
| `tools/standingrule.pyz`, `tools/standingrule-check.sh` | the tool itself and the script for build servers. Nobody has to install anything |
| `.github/workflows/rules.yml` | the check on GitHub. Without it: `--no-workflow`. For GitLab, Bitbucket, Azure and Jenkins see [other build servers](build-servers.md) |
| `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.claude/skills/business-rules/SKILL.md` | a marked paragraph for coding agents. Only for the agents you name with `--agents`; the default is `claude,copilot` ([which exist](agents.md)) |

## 4. Your first rule

Which number in this code can nobody explain? Write its rule down, one page per rule, as `records/RET-2101.md`:

```markdown
# RET-2101: Late returns from the islands

Status: approved | Function: Returns | Owner: Customer service | In effect from: 2026-02-01

Customers on the islands have 16 days to send something back, everybody else 14.

Example: delivered on 1 March, sent back on 17 March: accepted on an island, refused elsewhere.
```

The first line and the text are required, the rest helps. If you have the pages already, fetch or import them: [connectors](connect.md).

Then put the comment above the code that decides the case:

```python
# rule: RET-2101
def last_day(delivered, zone):
```

An agent can do this for you: *"Link existing code for RET-2101, PRI-0310 and RET-2140 as described in the business-rules skill."* Read what it proposes. A link on the wrong code is worse than none.

**Link the few places that decide a rule, not everything that has to do with it.**

Then run `standingrule lint`, which lists what is missing or wrong, and `standingrule sync`, which writes the files for coding agents. Repeat both whenever you add or move a comment; the check reminds you.

## 5. Ask the owner

```sh
standingrule confirm RET-2101
```

This records nothing. It prints a message with the text, the dates and three possible answers, ready to send. When the owner has said yes:

```sh
standingrule confirm RET-2101 --text 998a317e --via mail:2026-12-20 --by "Kim Berg"
```

`--text` is the reference from the message: if the page has changed since, nothing is recorded. `--via` says where the answer can be found. From now on this text holds until a named person confirms another one.

## 6. Commit and protect

Commit everything. Then make sure that nobody can confirm a rule or switch off the check alone. On GitHub that is a file `.github/CODEOWNERS`:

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

## Updating

Two pull requests, because a change is judged by the tool on the main branch: first only the new `tools/standingrule.pyz`, then the result of `standingrule init`. It replaces its marked paragraphs, keeps your text and shows you the current workflow if yours is older. Every week the check says when its copy is more than half a year old.

## Leaving

Delete `tools/standingrule.pyz`, `tools/standingrule-check.sh`, the workflow, `rules.json`, `rules.lock`, the folders `.claude/rules/business-rules`, `.github/instructions/business-rules`, `.agents/business-rules`, the skill `business-rules`, and the marked paragraphs in `AGENTS.md`, `CLAUDE.md` and `.github/copilot-instructions.md`. Pages and comments stay useful without the tool.
