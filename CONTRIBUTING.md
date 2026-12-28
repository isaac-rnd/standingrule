# Contributing

Thank you for being here! You don't have to write code to help.

| You want to | Do this |
|---|---|
| ask for a feature | [this form](https://github.com/isaac-rnd/standingrule/issues/new?template=feature-request.yml), two or three sentences are enough |
| say that a message was wrong, late, missing or hard to read | [this form](https://github.com/isaac-rnd/standingrule/issues/new?template=wrong-finding.yml) |
| tell how it went with another agent, build server or in a team | [this form](https://github.com/isaac-rnd/standingrule/issues/new?template=tried-it.yml). Here is what [nobody has tried yet](docs/results.md#not-measured) |
| report a security hole | [privately, please](https://github.com/isaac-rnd/standingrule/security/advisories/new) |
| repair or build something | read on |

The maintainer is Isaac, [@isaac-rnd](https://github.com/isaac-rnd). Mention that name in an issue or pull request, and your message arrives.

> [!IMPORTANT]
> Everybody can read issues and pull requests. Please replace the names, rules and numbers of your company with invented ones. People paste business rules without thinking.

**The most useful sentence you can send** begins with "It should have told me, and it didn't", or the other way round.

## What happens with your idea

1. You describe the situation in an issue.
2. We talk there about what would help. That comes before any code, so that nobody works in vain.
3. If it gets built, the change names your issue, and the [changelog](CHANGELOG.md) names you, if you like.

## Code and texts

```sh
git clone https://github.com/isaac-rnd/standingrule && cd standingrule
python3 -m pip install pytest pytest-xdist pyyaml
python3 -m pytest -q -n auto tests
```

The tests take about a minute. A few things stay as they are:

* **The main program has no dependencies and opens no connection.**
* **Every fault gets a test** that fails without the repair.
* **A new error that could turn somebody's green check red** comes first as a warning, for one version.
* **Whoever changes a sentence that agents read** says how it was tried. We once wrote one that sounded harmless and stopped agents from doing ordinary work, ten times out of ten.
* **The website** is built from `docs/` and `site/`: `python3 -m pip install -r site/requirements.txt && python3 site/build.py`.

What you send is under the [licence](LICENSE) of this project, as its section 5 says. Send only what is yours to give.
