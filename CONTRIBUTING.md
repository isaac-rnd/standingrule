# Contributing

**The most useful thing you can send is a sentence that begins with "It should have told me, and it didn't"**, or the other way round. A finding that was wrong, a rule nobody noticed, a message you had to read twice. Please replace the names and numbers of your company first; people paste business rules without thinking.

Second best: try one of the things [we haven't tried](docs/results.md#not-measured).

Code:

* What you send is under the [licence](LICENSE) of this project, as its section 5 says. Send only what is yours to give.
* An idea as an issue before the code, so that nobody works in vain.
* `python3 -m pip install pytest pytest-xdist pyyaml`, then `python3 -m pytest -q -n auto tests`, about a minute.
* The main program has no dependencies and opens no connection. That stays.
* Every fault gets a test that fails without the repair.
* A new error that could turn somebody's green check red comes first as a warning, for one version.
* Whoever changes a sentence that agents read says how it was tried. We once wrote one that sounded harmless and stopped agents from doing ordinary work, ten times out of ten.
