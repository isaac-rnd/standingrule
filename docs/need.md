# Do you need this?

Perhaps not. Find out in one afternoon, without installing anything.

Take up to twenty changes of business rules from the last two years: prices, deadlines, limits, approvals, exceptions for one customer. For each one look into the tracker and the history of the code:

| Rule change | Places changed at first | Places found later | What the delay cost |
|---|---|---|---|
| | | | |

Then ask three questions in the team:

1. Which number in our code can nobody here explain?
2. Which rule has ended, and would we have noticed?
3. When a coding agent finds an odd exception, how does it learn that a contract depends on it?

**If fewer than 2 of 20 changes needed a second repair because a place had been forgotten, and nobody hesitates at the three questions, you don't need Standing Rule.** Name the rule in your commit messages and be done. The threshold is a proposal, not a measurement.

## It fits when

* rules are decided outside the team, by sales, law, finance or operations, and change or end
* the same rule is implemented in more than one place: Python and SQL, shop and till
* coding agents work on code whose reasons they can't see
* somebody has to answer "who decided this, and when?"

## It doesn't fit when

* the rules change every day or by the thousand. Then you want a rules engine or a table in the database, not comments
* not everybody with access to the repository may read the rules. The pages lie next to the code, and everybody with the repository can read all of them
* you have to prove for an audit that every requirement is implemented and tested. [OpenFastTrace](https://github.com/itsallcode/openfasttrace), [Doorstop](https://github.com/doorstop-dev/doorstop) and [StrictDoc](https://github.com/strictdoc-project/strictdoc) were made for that
* you want documentation of what the code does. [lat.md](https://github.com/vercel-labs/lat.md) and similar tools do that

## The smallest version

A folder with one page per decision, one paragraph for the agent and the rule's number in the commit message. It needs no tool at all and did as well as everything else in our first experiment: [the setup without a tool](without-the-tool.md). Start there if you doubt; the pages are the same.

## A trial in four weeks

| Week | Do | Go on if |
|---|---|---|
| 1 | one repository, five rules that hurt when broken, an owner for each | the owners answer within the week |
| 2 | links reviewed, check switched on | under one false alarm per week and developer |
| 3, 4 | work as usual. Note every alarm, every question an agent asked, every rule somebody would have missed | at least one real catch, or three owners who want to keep the list |

Stop otherwise. The limits are proposals too; change them before you start, not afterwards. Pages and comments keep their value without the tool, and [removing it](start.md#leaving) takes a minute.

**Next:** [set it up](start.md), or begin [without the tool](without-the-tool.md)
