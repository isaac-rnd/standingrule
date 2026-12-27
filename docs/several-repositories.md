# Several repositories, and one big one

**The short version:** each repository has its own pages, links and confirmations. Only the page for people joins them.

## One rule in several repositories

The shop and the warehouse both follow RET-2101.

1. Give both the same pages. Either fetch them in each repository with a [connector](connect.md), or let one repository hold the pages and copy the folder `records/` to the others with your usual means.
2. The owner confirms once, and the line in `rules.lock` is copied too. It holds the digest of the text, so it fits exactly where the text is the same. Where it differs, `lint` says `page-changed`.
3. Each repository links and checks its own code.

That is copying, and copies can become old. What helps is that nothing old goes unnoticed for long: `import` and the connectors report pages that differ, and a rule with an end date ends everywhere on the same day.

## One page for all

In each repository, for example in the weekly run:

```sh
standingrule report --format json --out rules-report.json
```

Then collect the files and make one page:

```sh
standingrule report --format html --also warehouse/rules-report.json --also till/rules-report.json --out rules.html
```

It shows what waits, the coming dates and all rules, with the repository next to each place in the code. There is no server and no search across repositories; the tool never opens another repository by itself.

## A big repository with many projects

One `rules.json` per project works: `svc/orders/rules.json`, `svc/orders/records/`. Run the commands with `--root svc/orders`; links outside that folder are not seen.

Or one folder of pages at the top for all. Then numbers have to be unique across projects, which is usually a good thing. 20,000 files with 10,000 pages take 2 to 5 seconds per command.

**Not tried:** more than 20,000 files, and a company with many teams.
