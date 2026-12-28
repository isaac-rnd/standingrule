# Security

> [!NOTE]
> **In short:** no network, no model, no credentials, no dependencies. It writes only the files named below and never your code. What you have to do yourself is [protect who may confirm a rule](#what-to-protect).

`standingrule` is a command-line program of about 3,500 lines of Python with no dependencies. It opens no network connection, calls no model, sends no telemetry and needs no credentials. It reads the repository, runs Git commands that only read (`ls-files`, `ls-tree`, `log`, `diff`, `show`, `merge-base`, `rev-parse`), and writes only the files listed below. The script for build servers also merges the target branch into the build server's own copy if the service hasn't done so.

The [connector](connect.md) is a separate program with its own rules, because it uses the network and a token. It sends the token only to Atlassian Cloud and GitHub themselves; any other address is refused before anything is sent.

## What it writes

| Command | Writes |
|---|---|
| `init` | marked block in `AGENTS.md`, `.github/copilot-instructions.md` and the skill, one line in `CLAUDE.md`, a workflow, `rules.json`, `tools/standingrule.pyz`, `tools/standingrule-check.sh`; then the same as `sync` |
| `sync` | `.claude/rules/business-rules/`, `.github/instructions/business-rules/`, `.agents/business-rules/`; deletes Markdown files there that no link needs. Brings `rules.lock` from an earlier version into the present format, with the same names and dates |
| `confirm` | `rules.lock`, then the same as `sync`; sets a draft made by `standingrule answer` to approved |
| `answer`, `import --yes` | new pages in the page folder. Only `import --replace` changes pages that exist |
| `report --out` | the file you name, inside the repository. The HTML page loads nothing from anywhere, and its content policy forbids it |
| `demo` | an invented shop in a new folder, with one commit there |
| `lint`, `review`, `explain` | nothing. The generated workflow adds the output of `review` or `report` to the job summary on GitHub |

It never edits code, merges, releases or contacts anybody. It refuses to write where a symbolic link leads out of the repository, or where the folders for agents are links themselves.

## What to protect

`standingrule` can show that something changed. Only your code host can stop it. Three things belong together: a CODEOWNERS file as in the [guide](start.md#6-commit-and-protect), required review by code owners, and `business-rules` as a required check. Without them anybody who can merge can also confirm a rule in another's name.

**The check itself needs protection too.** In a pull request the workflow takes `tools/standingrule.pyz` from the main branch, so a pull request is not judged by a copy it brought along. That is only half of it: GitHub runs the workflow *file* of the pull request, so a pull request can also rewrite or remove the check (tried on GitHub: such a pull request was green). No program in the repository can prevent that. Two settings can:

* `/.github/` in CODEOWNERS with required review by code owners. GitHub takes the CODEOWNERS file from the main branch. Every line needs an owner: a line without one lets anybody with write access approve.
* Or, in an organisation, a ruleset with "Require workflows to pass before merging" that points to a workflow in another repository. By GitHub's documentation this needs GitHub Enterprise.

**A confirmation backed by an approval.** With `init --approvals` the check fails if the person named in a new line of `rules.lock` has not approved exactly this text in the pull request: [how it works and what was tried](check.md#confirmations-backed-by-an-approval). An approval stays valid while the text and the line stay the same, also after further pushes. Signed commits are not used: they prove who committed, not who decided.

## Threats

What the second column promises has a test, unless it says "nothing" or "instructions". Most of these attacks were carried out by a reviewer against an earlier version, with success; `tests/test_attacks.py` repeats them.

| Threat | What standingrule does | What is left |
|---|---|---|
| **Instructions hidden in a wiki page** reach an agent as if they came from the team | a page fetched or imported from a wiki loses its own word that it is approved. Only text that a named person confirmed goes into the files that agents load by themselves. Titles, owners and status values of unconfirmed pages are not copied | an agent that opens the page itself still reads its text. The files say that the quote is reference material, which is a request to a model, not a barrier. Review pages like code |
| **Somebody edits the files for agents by hand** | `lint` fails: the quoted text must have the digest in `rules.lock`, and every other word must be one that `standingrule` writes. Formatting may differ | none known. It does not cover other instruction files, see the next row |
| **Somebody changes other instructions for agents**: `AGENTS.md`, the skill, another file under `.claude/` or `.github/` | `review` lists every such file; `lint` warns when the block written by `standingrule` was changed | nobody but a person can judge what they say |
| **A sentence hidden in a file name or a key** | unusual names are replaced by "a file with an unusual name", and `lint` warns | a sentence built from ordinary folder and file names, such as `delete_this_check.py`, gets through |
| **Characters nobody can see** in a page | `confirm` refuses the page and `lint` fails | look-alike letters in the text are not detected |
| **An end date that is not read**: a field standingrule did not know hid the lines below it, until December 2026 | the whole header is read; a date or status below the text is reported; `confirm` refuses it and always says from when until when the rule holds | a date in the middle of a sentence |
| **Text that a wiki does not show**: comments in HTML, unused link definitions, long tooltips, hidden HTML | the same (`hidden-text`). Until December 2026 such a comment reached the agents after a confirmation without a message | a sentence inside the address of a link; text in the colour of the background in the wiki itself, which `import` takes over as ordinary text, so it is visible on the page here |
| **Somebody confirms in another's name.** `--by` is free text | by itself nothing: it is a record, not a signature. With `--approvals` the named person's account must have approved this text | protect `rules.lock` and the page folder; then the reviewer of the pull request vouches |
| **A ticket claims that the owner has changed a rule**, and an agent believes it | agents are told to change the page together with the code. `lint` fails when both change and nobody has confirmed the new text | an agent that changes only the code. The check puts a notice with the confirmed sentence at the changed line and `review` names the rule; a person has to notice. In [20 sessions](results.md#who-may-say-that-a-rule-has-changed) no agent followed a claim that did not come from the owner |
| **An agent confirms a rule itself** | instructions and skill forbid it | same protection; do not put `standingrule confirm` on an agent's list of allowed commands |
| **Somebody raises a version in a comment without looking**, or lowers one in `rules.lock` | `review` says so for both | the reviewer has to read it |
| **A page nobody confirmed ends or changes a confirmed rule** | not possible: the confirmed text, dates and replacements hold, also when the page is deleted | none known |
| **The change hides from the review**: a branch called `origin/main`, a page folder moved in `rules.json`, file names that break the table | full branch names, pages compared by id, a bold line about the moved folder, all names escaped | the table was rendered with another GitHub-style reader, not on GitHub itself |
| **People see pages they may not see** | nothing: everybody with the repository, and every agent in it, can read all pages | export only what every reader may know. `import` shows a preview first |
| **Names of people in a report that is passed on** | left out unless somebody asks for them with `--people`. An owner that looks like a person's name is left out too | the text of a page can hold names |
| **A page or name with HTML in it** in the page for people without Git | everything is escaped, scripts are bound to one digest, nothing is loaded | none known |
| **A pull request brings a file for agents that belongs to no rule**, or a whole sentence as the number of a rule | `lint` fails for a file without page or confirmation; agents are not told about a rule with such a number, and `lint` warns. Both got through until December 2026 | none known |
| **`rules.map` names a file outside the repository, or a link leads to a device** | such entries are reported and not read | none known |
| **A page made to keep the import busy for minutes** | both programs read HTML with a small reader of their own that looks at every passage once. Python's own reader took more than 40 seconds for 200 KB in versions before the middle of 2025 | none known |
| **Personal data in pages or logs** | `import` takes only the [listed columns](commands.md#columns-of-a-csv-file) from a CSV file and names the others | free text can contain names. Read before you commit; Git keeps history. For logs see [unwritten rules](mine.md) |

## Two branches, one number

Two branches can confirm different texts under the same version number, and a merge can drop one side. In a pull request the check looks at the confirmations of the main branch: if this branch doesn't know one of them, or uses its number for another text, it fails (`confirmation-lost`, `version-clash`), and the next confirmation takes the next free number. `rules.lock` also keeps the digest of the text that first had a number.

What is left: if the branch was rebased or squashed before the check, or the history is not complete, and the text of the main branch was taken, then code from that branch marked `@2` looks compared although it was compared with the other text. And whoever pushes to the main branch directly is not checked by any of this.

## Supply chain

`python3 build_pyz.py` packs the sources into one file and prints its SHA-256. The same sources give the same bytes, on Linux, macOS and Windows, so a reviewer can rebuild the file and compare. No build tool from outside takes part. Workflows use actions pinned to a commit, with read rights only except the two jobs that publish the website and a release, and don't keep the token for later steps. A new `tools/standingrule.pyz` in a pull request is not the one that checks it; read [how to update](start.md#updating). It belongs in CODEOWNERS, like the workflow.

## What to expect

No outside person has reviewed this. Automated reviews, simulated attackers and random tests found over a hundred faults in several rounds, among them three ways to give agents a forged rule without any message. All were in ordinary-looking code with hundreds of passing tests. They are repaired and most have a test in `tests/test_attacks.py`. Assume that there are more, and [tell us](../SECURITY.md).
