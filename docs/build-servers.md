# Other build servers

**These files have never run on the services they are for.** They follow the documentation. Their shell part is tested here on a small repository in the state each service documents; login, images, triggers and artifacts are not. If one works for you, or doesn't, please tell us.

`standingrule init --no-workflow` prepares the repository without the GitHub file. All services run the same script, `tools/standingrule-check.sh TARGET`, where TARGET is the commit the change goes into. Without it the script does the weekly run.

| Service | File | Set as well |
|---|---|---|
| GitLab | [hosts/gitlab.yml](../hosts/gitlab.yml) as `.gitlab/rules.yml`, included from `.gitlab-ci.yml` | *Settings, Merge requests, Pipelines must succeed*; a schedule for the weekly run |
| Bitbucket Cloud | [hosts/bitbucket-pipelines.yml](../hosts/bitbucket-pipelines.yml) | a merge check for successful builds. It blocks only with Premium |
| Azure DevOps | [hosts/azure-pipelines-rules.yml](../hosts/azure-pipelines-rules.yml) | *Branch policies, Build validation, Required* |
| Jenkins | [hosts/Jenkinsfile](../hosts/Jenkinsfile) | the option that builds the merge with the target branch |

The script leaves the table in `rules-review.md`, which the files above keep as an artifact.

## What each service checks out

| | GitHub | GitLab | Bitbucket Cloud | Azure Repos |
|---|---|---|---|---|
| In the folder | the merged result | the source branch; the merged result needs Premium | the source branch, into which the target was merged | the merged result |
| History | needs `fetch-depth: 0` | needs `GIT_DEPTH: "0"` | complete | needs `fetchDepth: 0` |
| When both sides conflict | no run at all | a run on the source branch; the script stops | the preparation fails | unknown |

If the folder doesn't hold the merged result, the script merges by itself, in the working copy of the build server only.

## Another service

```sh
git fetch origin "+refs/heads/$TARGET_BRANCH:refs/remotes/origin/rules-target"
sh tools/standingrule-check.sh refs/remotes/origin/rules-target
```

Exit codes: 0 fine, 1 errors found, 2 could not check. It needs Git, Python 3.10 or newer, `sh` and the full history. The four files are for build machines with Linux. On Windows the script needs Git's own `sh`; our tests run it there.

## Who protects the file that describes the check?

On all of them a change can alter that file, so somebody has to review it: `/.github/` in CODEOWNERS on GitHub, a configuration file in another project on GitLab, required reviewers for its path on Azure. On Bitbucket only the choice of who may merge helps.

`--approvals` works only on GitHub.
