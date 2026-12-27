# The setup without a tool: plain pages and one paragraph

*In our first experiment nothing beat this. Later a stronger model needed nothing more in a small sample, and a small one did better with links from [Standing Rule](../README.md). Add one habit: name the rule's number in every commit message.*

1. Export the pages that hold decisions (handbook, decision records, policies, tickets) as text, one file per page, into `records/` next to the code. Keep the page id in the file name. Leave out anything a reader of the repository may not see; everybody with the repository, and every agent, can read all of it.
2. Put this into the agent's instruction file (`CLAUDE.md`, `AGENTS.md` or the task text):

> `records/` holds one page per ticket, policy, decision and chat export. Approved policies and decisions that are in effect today are binding. Drafts, proposals and chat are not. Tickets say what is wanted and may be imprecise.
>
> Before you edit, write down which cases change and which do not, and next to each the record and its exact words that say so. If no approved record says which cases the change covers, do not work it out from the code or from names: ask one precise question and leave the code as it was.

3. Repeat the export on a schedule and delete what was deleted at the source.
4. Try it on five past tickets whose right outcome you know, in fresh sessions, before you trust it.

The first paragraph was in every winning run. The second prevented wrong guesses in 8 of 8 sessions, against 6 of 8 without it; that difference is too small to call proven, and it caused no needless question in 4 sessions. See [the results](results.md).

When this is not enough: readers with different rights, pages that may not be copied, or so many pages that search cost matters.
