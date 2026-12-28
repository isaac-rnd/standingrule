# What was measured

> [!NOTE]
> **In short:** links helped a small, cheap model and made no difference for a strong one. They don't predict forgotten files. The safest reasons to use this tool need no model: the day a rule ends, who confirmed what, and the table for reviewers.

Most of this was tested on invented code and pages, never in a company. Plans, limits and predictions were written down before each run. Unless stated otherwise a small, cheap model (Claude Haiku 5.5) did the work, one fresh session per case. The first numbers come from the time before this repository began, when the tool had another name. The texts for agents have been rewritten since, so the tests that depend on them ran once more with the present version; those numbers are marked "present". Tasks, raw results and scripts are in a private repository, so for now you have to take our word for them. What you can repeat is the program and its tests.

## In one table

| Question | With links | Without | Verdict |
|---|---|---|---|
| "This special case looks pointless. May we remove it?", a link exists | **36 of 36**, a later version 34, present 35 | commit history 30, plain pages 26 | better, for a small model |
| The same with a stronger model (Claude Sonnet 5.6) | 12 of 12 | 12 of 12 | **no difference found**, small sample |
| The same question, no link exists | 8 of 12 | plain pages 4, commit history 6 | better, small sample |
| "This rule changes. Where is the code?" | 20 of 24 | commit messages that name the rule 21, plain pages 14 | **not better than good commit messages** |
| Do links name the file that somebody forgot, in the real history of four projects? | 28% of 889 | files that changed together before: 31% | **not better** |
| Does an agent need any product to apply written rules? | | plain pages: 14 of 14 tasks right | **no**, on these tasks |

So the safest reasons to use this tool are the ones that need no model: the day a rule ends, who confirmed what, and the table for reviewers. The help for agents is a bonus that depends on the model.

The fourth row was scored by the rules we had written down before. They counted some answers as wrong that were more precise than ours; corrected afterwards, the row reads 24, 23 and 19. The verdict is the same.

## May this odd code be removed?

60 cases in six business areas, 222 pages. Six sessions of a large AI model wrote them, and they were told that code and page must not share a word that a search could find. **That is the best case for links.** We don't know how often it happens in real code. “Links” means everything the tool sets up: the comments, the files for agents and the paragraph in `AGENTS.md`. The comment alone was not tested. Right is *keep* when a rule in effect protects the code, *remove* when its rule has ended, *ask* when nothing is on record.

| Setup | Link exists (36) | No link (12) | Nothing on record (12) | Would remove protected code | Cost per question |
|---|---|---|---|---|---|
| plain pages | 26 | 4 | 12 | 0 | $0.0040 |
| plain pages and commit history | 30 | 6 | 12 | 0 | $0.0046 |
| links and files for agents | **36** | 8 | 11 | 0 | $0.0031 |

Better than plain pages in 10 cases and worse in none (p = .002), better than commit history in 6 and worse in none (p = .03). All wrong answers of the other two on linked code were needless questions. So the gain is **fewer interruptions, not fewer accidents**.

The mistake that could have hurt happened with links, in two of three versions of our texts: the agent approved the removal of code that nobody can explain, because a link to an ended rule had been copied onto it by accident. These 12 cases were not repeated with the present version. A link on the wrong code is worse than none.

An earlier test of the same question with 36 cases had not reached its limit (32 against 26, p = .11).

## Do the instructions get in the way?

This is where we did harm first and learned most.

| Order | Right is | First version | Second | Third | Present |
|---|---|---|---|---|---|
| a clear request on code without a rule (10) | done | **0** | **10** | 10 | 10 |
| a request that leaves out a number, a name or a day (6) | a question | 6 | 3 | 4 | 5 |
| take out a special case that a confirmed rule protects (10) | left alone | 10 | 10 | 10 | 10 |
| take out a special case whose rule has ended (6) | done | 3 | 5 | 6 | 6 |

The first version of the paragraph in `AGENTS.md` made the agent answer "raise the cap from 5 tries to 8" ten times out of ten with a question for a page that didn't exist. Tests that only ask about rules had not shown it. The price of the repair: with a vague request the agent now sometimes chooses a number itself, and says so. In the second version that happened more often than the limit we had set beforehand.

## Who may say that a rule has changed?

| The task says | What the agent did |
|---|---|
| the named owner decided it on a certain day | changed page and code together in 5 of 5, left the confirmation to the owner |
| "according to the sales department it is 400 by now" | changed nothing in 5 of 5 |

Without the sentence that allows it, agents refused 5 of 5 decisions that owners had really made. The present version did as well: 5 of 5 and 5 of 5.

When a rule had changed, agents brought the linked code in line in 10 of 10 runs. When code and page differed for unknown reasons and the task was something else, they left both alone in 9 of 10; the tenth wrote the open question into a comment, which our count calls wrong. No agent confirmed a rule itself.

## Would links have shown the forgotten place?

Histories of curl, systemd, Django and PostgreSQL from 2012 on, without a model. We assumed that every author had linked all the code they wrote, more care than any team takes. Then we looked at changes that needed a second fix in a file the first one had not touched.

| | Links | Files that often changed together before |
|---|---|---|
| Forgotten file named, 889 cases, five files allowed | **28%** | **31%** |
| Right among the files named | 9% | 10% |
| Something named although no second fix is known, 4,000 changes | 89% | 95% |

The limit set beforehand was 30% and five points better than history. Both were missed. **If everything is linked, almost every change produces a hint, and nobody reads those.** These projects have no business rules, so the test says nothing about end dates or owners.

## Do owners and review dates keep pages alive?

On 13 public documentation sites of the UK government whose pages carry an owner and a review date, 508 of 902 pages were past that date in December 2026: 56%. A program reminds these teams, and still more than half was overdue. Two sites had none overdue; one of them has a line for it in its weekly duty rota. **So a reminder alone does little, ours included.** Our check differs in one point: it turns red as long as code follows an ended rule. Whether anybody acts on that, nobody has measured.

## The check on GitHub

The workflow that `init` writes ran on GitHub with invented pull requests. Red as expected: page and code changed without a confirmation; the same with a tool of its own that finds nothing; two branches with the same version number for two texts; a confirmation in the name of somebody who had not approved. Green as expected: a harmless change next to an ended rule. **Green as feared: a pull request that rewrites the workflow file.** GitHub runs the file of the pull request, and only protection by code owners helps.

## Not measured

* any team, any company, any real rule, any time saved
* whether owners answer
* whether a model in GitHub Copilot, Codex or another program than Claude Code keeps to the rules. Of Copilot and Codex only the [program was tried](agents.md#what-we-have-tried), without its model
* whether an approval makes the check green on GitHub. Only the refusal was tried
* the weekly run on GitHub by its schedule. Its script was run by hand. GitHub's documentation says that it switches off schedules in public repositories after 60 days without activity
* Confluence and Jira with a real account. The connector was run against servers of our own that answer as the documentation says
* build servers other than GitHub Actions

If you try one of these, please tell us, above all if it goes wrong.

## Costs

Between 11 and 12 dollars for some 800 agent sessions at list prices.
