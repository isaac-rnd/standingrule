"""`standingrule init`: prepare a repository so that coding agents use the rules and every change is checked. Safe to run again."""
from __future__ import annotations

import json
import re
from pathlib import Path

from standingrule.links import SCRIPT

BEGIN, END = "<!-- business-rules:begin -->", "<!-- business-rules:end -->"
SKILL_FILE = ".claude/skills/business-rules/SKILL.md"                  # Copilot reads this folder too
SKILL_OTHERS = ".agents/skills/business-rules/SKILL.md"                # Codex, Gemini CLI, Zed, Junie and Antigravity, by their documentation

INSTRUCTIONS = """## Business rules

`{pages}/` holds one page per policy, decision or recorded answer. A page binds once a named person has confirmed it; `rules.lock` lists those. What was confirmed holds until a person confirms something else, also when somebody has edited the page since. An approved page that nobody confirmed is good information: keep what it describes, and say in your summary that nobody has confirmed it. Drafts, proposals and chat decide nothing.

- A comment `rule: ID` links code to the page with that ID. Before you change that code, also with a command or script that changes many files, run `python3 tools/standingrule.pyz explain FILE`. It prints the confirmed text, what holds today, and all code that follows the rule. If it cannot run, read the page and `rules.lock`.
- If the task would change what a rule says, do the rest of the task, leave those places as they are, and ask one question that quotes the rule. If the task says that the owner of the rule has decided, write the decision on the page and change the code with it, never the code alone. State how you read every case it leaves open, and say that the owner still has to confirm the page: until then the check stays red.
- Code without a link: a clear request is enough, do it. No comment only means that nobody linked it yet, so first work out what the code does and search `{pages}/` for that in business words, because pages rarely use the names in the code.
- Never make up a missing number, date or group of customers, and never remove a special case that nobody can explain. Ask one precise question instead.
- When you write or move code because of a rule, put `rule: ID` in a comment directly above the function or line that decides it, and only there. Add the version from `rules.lock` (`rule: ID@1`) only when you have compared that code with the rule. For files without comments add a line to `rules.map`.
- Never run `standingrule confirm` with a name. Confirming a rule is a person's decision.
"""

SKILL_HEAD = """---
name: business-rules
description: "Use when a task changes business behaviour (prices, fees, limits, deadlines, eligibility, approvals), when a policy or decision changes, when code contains a `rule: ID` comment, or when special-case code looks pointless and might be removed."
---
"""

SKILL = """# Business rules in this repository

`standingrule` below stands for `python3 tools/standingrule.pyz`. If that file does not exist, say so and stop. Do not install a package with a similar name.

**A rule changes: which code must change?**
1. `standingrule explain ID` prints the confirmed text, the changes that wait for the owner, the code linked to the rule, files from commits that name it, and similar code without a link.
2. The list holds known links only. Also search the code for the behaviour itself: follow the data, look in configuration and SQL.
3. Change the code, keep or move the `rule: ID` comments, run the tests, then `standingrule lint`.

**Special-case code looks pointless.** Look for a `rule: ID` comment and search `{pages}/`. In effect: keep it and name the rule. Ended or replaced: it may go; name the page that ended it. Nothing found: ask, do not remove.

**No page decides the case.** Ask one question. When a person has answered:
`standingrule answer --question "..." --answer "their exact words" --by "Name"` saves a draft page. A person makes it binding with `standingrule confirm`. Never confirm a rule yourself; `standingrule confirm ID` without a name only prints the message for its owner. Before you hand that message over, add an example with numbers to the page if it has none: the owner should see it with the question, because every later change of the text needs a new answer.

**You wrote code because of a rule.** Put `rule: ID` in a comment directly above the function or line that decides it, only there. The number in `rule: ID@2` says that this code was compared with version 2 of the page: take it from `rules.lock`, and write it only after comparing. Then `standingrule lint` and `standingrule sync`. An ID in the commit message helps `standingrule explain` to find more places.

**The rule changed after the code was written** (`older-version` in `standingrule lint`, or `rules.lock` has a higher number than the comment). A person has confirmed the new text, so it decides. Compare every linked place, bring the code in line, write the new number, and state how you read each case the page leaves open.

**Code and page differ although the rule has not changed** (same number, or no number in `rules.lock`). Nobody knows which is right. Change neither, write no number, report where, what the code does and what the page says, and ask the owner.

**A new rule replaces an old one.** Give the new page `Replaces: OLD`. If the old rule still decides older cases, its page needs `Still governs: orders placed before 2026-02-01`, and the code keeps both branches.

**Link existing code.** `standingrule lint` lists rules in effect without a link. Take them one at a time: read the page, work out how code would express it (its inputs, numbers, exceptions), search code, configuration and SQL for that, and propose the comments. Say which places you are unsure about. A person reviews the diff.
"""

CHECK = """#!/bin/sh
# The check of the business rules, for any build server. Written by `standingrule init`.
#
#   sh tools/standingrule-check.sh TARGET      a change: TARGET is the branch or commit it goes into, such as origin/main
#   sh tools/standingrule-check.sh             all rules, once a week: rules also end without a change
#
# The full Git history has to be there. Ends with 0 (fine), 1 (errors) or 2 (the check could not work), and leaves a table in rules-review.md.
set -eu
target=${1:-}
[ -z "${REVIEWS:-}" ] || REVIEWS=$(cd "$(dirname "$REVIEWS")" && pwd)/$(basename "$REVIEWS")
stop() { echo "$1" >&2; exit 2; }
case "${GITHUB_EVENT_NAME:-}" in pull_request*|merge_group) [ -n "$target" ] || stop "No target branch was given, so this change cannot be checked." ;; esac
python=$(command -v python3 || command -v python) || stop "Python 3.10 or newer is needed."
format=text; [ -z "${GITHUB_ACTIONS:-}" ] || format=github
work=$(mktemp -d); here=$(pwd); trap 'cd "$here"; rm -rf "$work"; git worktree prune' EXIT
status=0
if [ -z "$target" ]; then
  "$python" tools/standingrule.pyz report > "$work/review.md"
  "$python" tools/standingrule.pyz lint --format $format || status=$?
else
  base=$(git rev-parse --verify --quiet "$target^{commit}") || stop "$target is not in this copy of the repository. Fetch the full history first."
  if git cat-file -e "$base:tools/standingrule.pyz" 2>/dev/null; then
    git show "$base:tools/standingrule.pyz" > "$work/standingrule.pyz"        # no change is checked by its own copy
  else
    cp tools/standingrule.pyz "$work/standingrule.pyz"                        # only the change that brings standingrule in
  fi
  if ! git merge-base --is-ancestor "$base" HEAD; then                         # some hosts check out the branch and not the result of the merge
    echo "This branch does not hold everything from $target. The check looks at both merged, in a temporary folder. What is not committed is not in it." >&2
    inside=$(git rev-parse --show-prefix)
    git worktree add -q --detach "$work/merged" HEAD >&2
    cd "$work/merged"
    git -c user.name=check -c user.email=check@example.invalid merge -q --no-edit "$base" >&2 || stop "This change does not merge into $target without conflicts."
    cd "./$inside"
  fi
  "$python" "$work/standingrule.pyz" review --base "$base" > "$work/review.md"
  "$python" "$work/standingrule.pyz" lint --format $format --base "$base" ${REVIEWS:+"--reviews=$REVIEWS"} || status=$?
fi
cp "$work/review.md" "$here/rules-review.md"
[ -z "${GITHUB_STEP_SUMMARY:-}" ] || cat "$work/review.md" >> "$GITHUB_STEP_SUMMARY"
exit $status
"""

WORKFLOW = """name: rules
on:
  pull_request:
  merge_group:                       # without this a merge queue waits for a check that never comes
  schedule:                          # rules also end without a pull request
    - cron: "17 4 * * 1"
  workflow_dispatch:
permissions:
  contents: read
jobs:
  business-rules:                    # the name of the check in the settings; keep it unique in this repository
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1    # v7.0.1
        with:
          fetch-depth: 0                 # the history shows whether two branches confirmed different texts
          persist-credentials: false
      - name: Business rules
        env:                             # a pull request is checked out as the result of its merge, so its first parent is the target
          TARGET: ${{ github.event.merge_group.base_sha || github.event.pull_request && 'HEAD^1' || '' }}
        run: sh tools/standingrule-check.sh "$TARGET"
"""

PAGES_README = """# Rule pages

One file per policy, decision or answer, named after its id, for example `RET-2101.md`:

    # RET-2101: Late returns from the islands

    Status: approved | Function: Returns | Owner: Customer service | In effect from: 2026-02-01 | Until: - | Replaces: RET-1200

    Customers on the islands have 16 days to send something back, everybody else 14.
    Example: delivered on 1 March, sent back on 17 March: accepted on an island, refused elsewhere.

    Reason: the ferry runs only every second day in winter
    Source: minutes of 14 January 2026

Put the rule first, with its exceptions and one example with numbers. Other fields, such as `Reason`, `Source` or `If broken`, are up to you; they stand below and are part of what is confirmed. `Function` and `Owner` are not, so a new contact voids nothing.

A named person confirms a page with `standingrule confirm`. From then on that text and those dates hold until a person confirms something else.

Do not delete a page when a rule ends. Set `Until:`, or name the old rule in the new page (`Replaces: RET-1200`), so that `standingrule lint` can find the code that still follows it. If the old rule still decides older cases, add `Still governs: orders placed before 2026-02-01` to its page.
Everybody who can read this repository, and every coding agent, can read these pages. Leave out personal data and chat exports.
"""

APPROVALS = [                                             # what `init --approvals` adds to the workflow: text in it -> text after that
    ("  pull_request:\n", "  pull_request_review:               # an approval arrives after the last push\n    types: [submitted, dismissed]\n"),
    ("  contents: read\n", "  pull-requests: read\n"),
    ("persist-credentials: false\n", """      - name: Read who has approved this pull request
        if: github.event.pull_request    # in a merge queue every pull request has passed before
        env:
          GH_TOKEN: ${{ github.token }}
          NUMBER: ${{ github.event.pull_request.number }}
        run: |
          gh api --paginate "repos/$GITHUB_REPOSITORY/pulls/$NUMBER/reviews" > "$RUNNER_TEMP/reviews.json"
          echo "REVIEWS=$RUNNER_TEMP/reviews.json" >> "$GITHUB_ENV"
""")]


def workflow(approvals: bool = False) -> str:
    text = WORKFLOW
    for here, more in APPROVALS if approvals else []:
        text = text.replace(here, here + more, 1)
    return text


def _block(path: Path, text: str) -> str | None:
    """Insert or refresh the marked block, leaving everything else as it is. Returns new content, or None if nothing changes."""
    block = f"{BEGIN}\n{text.strip()}\n{END}"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old.count(BEGIN) != old.count(END) or old.count(BEGIN) > 1:
        raise ValueError(f"{path}: the markers '{BEGIN}' and '{END}' do not match, perhaps after a merge. Repair or remove them, then run init again")
    if BEGIN in old:
        new = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: block, old, count=1, flags=re.S)
    else:
        new = (old.rstrip() + "\n\n" if old.strip() else "") + block + "\n"
    return new if new != old else None


def plan(root: Path, pages: str, agents: list[str], checks: bool = True, approvals: bool = False) -> dict[str, str]:
    """Every file that would be written, with its content."""
    out: dict[str, str] = {}

    def add(name: str, content: str | None) -> None:
        if content is not None:
            out[name] = content

    text = INSTRUCTIONS.format(pages=pages)
    add("AGENTS.md", _block(root / "AGENTS.md", text))
    if "copilot" in agents:
        add(".github/copilot-instructions.md", _block(root / ".github/copilot-instructions.md", text))
    claude = root / "CLAUDE.md"                            # Claude Code reads AGENTS.md by itself only when there is no CLAUDE.md
    old = claude.read_text(encoding="utf-8") if claude.exists() else ""
    same = claude.exists() and claude.resolve() == (root / "AGENTS.md").resolve()           # one is a link to the other
    if "claude" in agents and "@AGENTS.md" not in old and not same:
        add("CLAUDE.md", (old.rstrip() + "\n\n" if old.strip() else "") + "@AGENTS.md\n")
    for name, wanted in ((SKILL_FILE, {"claude", "copilot"} & set(agents)), (SKILL_OTHERS, set(agents) - {"claude", "copilot"})):
        skill = _block(root / name, SKILL.replace("{pages}", pages)) if wanted else None
        add(name, skill if skill is None or (root / name).exists() else SKILL_HEAD + skill)
    if not (root / pages).exists():
        add(f"{pages}/README.md", PAGES_README)
    if checks and not (root / ".github/workflows/rules.yml").exists():
        add(".github/workflows/rules.yml", workflow(approvals))
    if not (root / SCRIPT).exists() or (root / SCRIPT).read_text(encoding="utf-8", errors="replace") != CHECK:
        add(SCRIPT, CHECK)
    config = json.loads((root / "rules.json").read_text(encoding="utf-8")) if (root / "rules.json").exists() else {}
    if not config or config.get("agents", ["claude", "copilot"]) != agents:
        add("rules.json", json.dumps({**config, "pages": pages, "agents": agents}, ensure_ascii=False) + "\n")
    return out


def altered(root: Path, pages: str) -> list[tuple[str, str]]:
    """Files whose marked block is not the one that this version writes, with the reason."""
    out = []
    for name, text in (("AGENTS.md", INSTRUCTIONS.format(pages=pages)), (".github/copilot-instructions.md", INSTRUCTIONS.format(pages=pages)), (SKILL_FILE, SKILL.replace("{pages}", pages)), (SKILL_OTHERS, SKILL.replace("{pages}", pages))):
        try:
            if (root / name).is_file() and BEGIN in (root / name).read_text(encoding="utf-8", errors="replace") and _block(root / name, text) is not None:
                out.append((name, "the block between the standingrule marks is not what this version writes, so agents may follow other instructions. Compare it, then run: "))
        except (ValueError, OSError):
            out.append((name, "the standingrule marks do not match, perhaps after a merge. Repair or remove them, then run: "))
    return out


def old_workflow(root: Path, approvals: bool = False) -> str:
    """What a workflow from an earlier version lacks. `init` never changes one that exists."""
    f = root / ".github/workflows/rules.yml"
    if not f.exists() or "standingrule" not in (text := f.read_text(encoding="utf-8")) or all(x in text for x in ("schedule:", SCRIPT, *(["REVIEWS="] if approvals else []))):
        return ""
    return ".github/workflows/rules.yml is not changed, but it is not what this version writes: a check once a week, and one script that takes standingrule from the main branch" + (", and approvals" if approvals else "") + ". Take over what you need:\n\n" + "".join(f"    {x}\n" for x in workflow(approvals).splitlines())


def write(root: Path, files: dict[str, str]) -> None:
    for name, content in files.items():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8", newline="\n")               # also on Windows: a build server runs the script on Linux
