# For owners of rules

You decided something once: a deadline, a fee, a limit, an exception for one customer. A program follows it, or should. This page is for you if you don't write programs. You need no account and no Git, unless your team wants you to approve changes on GitHub yourself.

You can begin today, without the tool: [write down one rule](https://isaac-rnd.github.io/standingrule/write.html). The page makes a message for your colleagues out of it. What you type stays in your browser.

## What people will ask you

Now and then you get a message like this one. The tool writes it; a colleague sends it.

```
You are asked because its page names Customer service as the owner of this rule.

RET-2101: Late returns from the islands
Replaces: RET-1200
In effect from 2026-02-01, without an end.

> Customers on the islands have 16 days to send something back, everybody else 14.
>
> Example: delivered on 1 March, sent back on 17 March: accepted on an island, refused elsewhere.

Please answer with one of these:
1. Yes, this is right and complete.
2. No, it has to be different: ... (Or: I am not sure. I will find out until ...)
3. This is not my rule. Please ask: ...

Reference: RET-2101 6604e3fb
```

Answer by mail, chat or phone, as you like. All three answers help.

* **Read the text as if you had never seen it.** After your yes the program and the coding agents rely on these words. A wrong page that somebody confirmed does more harm than no page.
* **Look at the example.** Is the number right on the border: the last day, exactly 25 euros?
* **Does it end?** Say so now. Then the check finds it within a week after that day, without you having to remember.
* **"I am not sure" is a good answer.** The rule goes on as before, and everybody sees the doubt.

## What your yes means

Your name, the date and the place of your answer are recorded next to the rule. From then on **it holds until a named person confirms something else**. Somebody may edit the page, open a ticket or tell an agent that you have changed your mind: none of that changes the rule. If somebody wants another text, you get another message.

It's a note, not a signature. The tool can't prove that it was you, and says so.

## When your rule ends

The check runs with every change of the program and once a week. It tells the developers, not you. The page in the next section shows you coming dates sixty days ahead. If you want to be reminded yourself, put the last day into your own calendar; [this page](https://isaac-rnd.github.io/standingrule/write.html) makes an entry for you.

## What you can see

Ask your technical colleagues for the page they can make with one command, `standingrule report --format html --out rules.html`. It's one file; open it in any browser. It shows

* **what waits for somebody:** rules that ended while the program still follows them, rules that nobody has confirmed, changed pages that wait for an answer, with the function responsible for each
* **which dates are coming**
* **all rules**, with a search field for a word, a number or a function

Names of people are left out unless somebody asks for them. Everybody who gets the file can read all rules in it.

## For project and product managers

| Moment | What helps |
|---|---|
| before a release | the page above: which rules ended, which are confirmed by nobody |
| a rule is going to change | `standingrule explain RET-2101` lists the places in the program that are known to follow it. It's a start for an estimate, not a complete list, and it says so |
| in the review of a change | a table: rules touched, owners, old and new sentence, places that were not changed |
| somebody asks who decided this | name, date, and where the answer is |

This is what reviewers see when somebody changes 16 days to 21:

| Rule | Standing | Owner | Touched |
|---|---|---|---|
| RET-2101 Late returns from the islands | in effect | Customer service | **page**; confirmed by Kim Berg on 2026-12-27 as version 2; code `last_day` in app/checkout.py; **also linked, not changed here:** `open_windows` in sql/returns.sql |

```diff
- Customers on the islands have 16 days to send something back, everybody else 14.
+ Customers on the islands have 21 days to send something back, everybody else 14.
```

**Who does what**, with estimates, not measurements: owners need minutes per rule; developers seconds per change; one tech lead about an hour to set it up, and more where rules have to be found and written down first. Somebody has to look at the open list once in a while, best before each release.

## What it doesn't do

It doesn't check that the program is right. It doesn't notice when two pages contradict each other. It doesn't know rules that nobody wrote down; a [separate program](mine.md) can look for hints of those in a log of decisions.

**Next:** [write down one rule](https://isaac-rnd.github.io/standingrule/write.html). It takes three minutes
