# Unwritten rules

A separate program, `dist/standingrule-mine.pyz`. It is not part of `standingrule` and `standingrule init` does not copy it.

It reads a CSV with the result a system proposed, the result a person chose, and columns that describe the case. Where staff overrule the system in the same direction for the same kind of case, it prints a question for the owner of the process, for example on an invented log: *"When channel is phone and region is East, staff chose "refuse" in 106 of 116 cases although the system said otherwise; usually they do so in 8%. Is this a rule, a mistake, or something that has ended?"* It never says that something is a rule.

```sh
python3 build_pyz.py
python3 dist/standingrule-mine.pyz log.csv --system proposed --final decided --person clerk --date day --together order_no
python3 dist/standingrule-mine.pyz log.csv --self-test        # plants invented rules in a copy: how small a rule can this log show?
```

**Before you start: data protection.** Such a log describes decisions of real people. In many companies and countries a works council, a data protection officer or both have to agree first. Name the staff column with `--person`: it is then used only to notice habits of one person, and is not printed. Take out free text and customer names.

**Measured on invented logs** (24 logs with planted rules, 200 without): 48 of 48 common rules, 31 to 44 of 48 rare ones, no question in 200 logs without a rule.

**Known weaknesses.** Rows that were decided together, such as the lines of one order, produce false questions unless `--together` names the column they share. A pattern can be a favour, a mistake or fraud. It has never seen real data.
