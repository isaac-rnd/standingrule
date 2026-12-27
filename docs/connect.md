# Connectors: fetch pages from Confluence, Jira or GitHub

`standingrule-connect` is a program of its own. It copies rule pages from a wiki or tracker into a folder on your computer. Then `standingrule import` takes that folder over. The main program never opens a connection and never sees your token.

| It does | It doesn't |
|---|---|
| read pages, with a token that you give it | write anything at the source, not even a comment |
| write into one folder that you name | touch `records/` or your code |
| tell you what is new, changed, held back or gone | decide that a rule holds or has ended. A person does that |
| fetch only what has changed since the last run | run by itself. You start it |

## Tried for real?

| Source | Real run | What that means |
|---|---|---|
| GitHub, Markdown files of a folder | **yes**, on 27 December 2026 in a private repository: first run, second run, import | Our test environment adds its own login. So the reading is proven, the login with your token isn't |
| GitHub, issues with a label | **no**, the repository had none | only against a test server built from the documentation |
| Confluence Cloud | **no** | only against a test server built from the documentation |
| Jira Cloud | **no** | only against a test server built from the documentation |

Confluence and Jira on your own servers (Data Center), GitHub discussions and Windows: not built or not tried. If you are the first with a real Confluence or Jira, start with `--dry-run` and a small label, and compare three pages by eye.

## 1. Get a token that can only read

A token is a password for programs. Make a new one for this purpose, with an end date. The names of menus can differ from what stands here.

**GitHub.** Settings, Developer settings, Personal access tokens, **Fine-grained tokens**. Choose only the one repository. Under repository permissions give `Contents: Read-only` for files, or `Issues: Read-only` for issues. Nothing else.

**Confluence Cloud.** On <https://id.atlassian.com/manage-profile/security/api-tokens> create an API token **with scopes**, for Confluence:

* `search:confluence` to find the pages
* `read:page:confluence` to read them
* `read:content.metadata:confluence` to see which pages stand above them

One gap: the program also asks who may see a page. The documentation we could read doesn't say which scope that needs. If Confluence refuses the question, all pages are held back and the report names the question.

**Jira Cloud.** The same place, for Jira, with the scope `read:jira-work`.

A token with scopes needs the number of your site. Open `https://YOUR-SITE.atlassian.net/_edge/tenant_info` in a browser and copy the value of `cloudId` for `--cloud-id`. A token without scopes works without it, but it can do everything you can do. Avoid it.

Can the token write as well? For old GitHub tokens the program sees that and warns. In all other cases the source doesn't tell, and the report says so.

## 2. Hand over the token

Only through an environment variable, never in the command itself: other people can see commands in the list of running programs and in the history.

```sh
read -rs CONFLUENCE_TOKEN && export CONFLUENCE_TOKEN      # paste the token, press Enter; nothing is shown
export CONFLUENCE_USER=you@example.com                    # leave this out for a service account
```

For Jira the names are `JIRA_TOKEN` and `JIRA_USER`, for GitHub `GITHUB_TOKEN`.

## 3. Look first

```sh
python3 standingrule-connect.pyz pull confluence --site example.atlassian.net --cloud-id NUMBER --space RET --label decision --out export/ --dry-run
python3 standingrule-connect.pyz pull jira --site example.atlassian.net --cloud-id NUMBER --jql "project = RET AND labels = decision" --out export/ --dry-run
python3 standingrule-connect.pyz pull github --repo your-company/shop --folder docs/rules --out export/ --dry-run
```

`--dry-run` reads the pages and shows the report, but writes nothing. For Confluence you can combine `--space`, `--label` and `--tree PAGE_ID` (a page and all pages below it). For GitHub, `--label decision` instead of `--folder` takes issues, and `--ref` names a branch.

Choose few pages: a label that means "this is a rule" is better than a whole space.

## 4. Fetch, read the report, import

Repeat the command without `--dry-run`. Use one folder per source, outside your repository or listed in `.gitignore`. Read `export/README.md`: this is the report. Then, in your repository:

```sh
standingrule import export/            # shows what it would do
standingrule import export/ --yes
```

`import` mentions that it leaves out `README.md` and `.connect.json`. That is right: they are the report and the memory of the last run.

**No page arrives as approved.** `Status: approved` becomes `Status at the source: approved`, which is only text. `Draft` and `superseded` stay as they are, and the report lists them first. Each page ends with a line such as `Source: https://... (version 7)`. A closed ticket is not a decision, so the state of a Jira or GitHub issue stands only in the report.

## 5. Again, whenever you like

Run the same command with the same folder. It fetches only pages with a new version. If only the version number is new and the text is the same, the file stays as it is, so that nobody has to confirm the same text twice.

If a page is gone at the source, the file stays and the report says so in every run. Perhaps somebody deleted the page, moved it, removed the label, or your token may no longer see it. Ask the owner what holds now. To end the message, delete the file.

## What is held back, and why

| Held back | Because | To take it anyway |
|---|---|---|
| pages that only some people may see, and pages below them; Jira issues with a security level | more people may be able to read your repository | `--include-restricted` |
| pages where we can't find out who may see them | the same | `--include-restricted` |
| pages with an e-mail address or something like a phone number | personal data doesn't belong in a repository | better: take it off the page. Otherwise `--include-contacts` |
| `README`, `AGENTS`, `CLAUDE` and similar files | agents read them as instructions | rename the file |
| pages that are very long or damaged | they can't be read safely | - |

The report names each page with the reason, never the address that was found. If a page is restricted later, its file is removed from the folder in the next run. **It is not removed from your repository.**

**What this doesn't find:** names of people in the text, addresses in a picture, and who may see the whole space or repository. Look at that yourself before you import.

Pictures, embedded pages and most macros can't become text. The report lists them for each new or changed page.

## If it stops

| Message | What to do |
|---|---|
| error 401 | the token is wrong or expired, or lacks a scope. Personal tokens also need `CONFLUENCE_USER` or `JIRA_USER` |
| error 403 or 404 | the token or its account may not see this. The message names the scopes |
| asks us to slow down, or to wait | run the same command later. It goes on where it stopped |
| sends us on to another address | your site has moved. Give the new address; the token was not sent there |
| is not an address like example.atlassian.net | the token goes only to Atlassian Cloud and GitHub themselves. With an address of your own (`wiki.example.com`), take the one that ends in `.atlassian.net` |

Exit codes: 0 the run is complete, 2 it is not.

**Safety in short:** the token goes only to `*.atlassian.net`, `api.atlassian.com` and `api.github.com`, only over `https://` (a server on this very computer is allowed for tests), only reading, at most four attempts per question, limits for time and size, no token in files or messages, nothing written outside the folder, no usage data sent to anybody. Text from the source is treated as text and never run.
