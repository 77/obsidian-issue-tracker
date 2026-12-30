# obsidian-issue-tracker

A command-line issue tracker whose storage is a folder inside an Obsidian vault, so agent-driven
issue tracking and human reading of that tracking share one set of files.

The tracker is a single-file Python 3 CLI with no dependencies outside the standard library. It
ships as the `setup-obsidian-issue-tracker` skill, which configures a repository to use it.

This tracker is designed to plug into [Matt Pocock's workflow](https://www.aihero.dev/skills). 
While this tracker is useful on its own, it is best utilitized when paired with this workflow.

## The CLI

The `skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py` CLI handles issue management
so the tracker files are consistent and ordered instead of letting an agent access vault files 
directly. The CLI supports the following commands:

| Command | What it does |
| --- | --- |
| `init` | Create the tracker root, index note, folders, and views |
| `info` | Report the resolved tracker root and the index properties |
| `commands` | List the registered commands, one per line |
| `create` | Create an issue; prints its ID on stdout |
| `view` | Print one issue's properties, body, and comments |
| `edit` | Change title, body, labels, assignee, parent, or blockers |
| `comment` | Append a dated, attributed comment |
| `list` | List issues, excluding closed ones by default |
| `close` / `reopen` | Set state to `closed` / back to `open` |
| `archive` / `unarchive` | Move a closed note to `archive/` / back to `issues/` |
| `label add` / `label remove` | Attach or detach labels |
| `block` / `unblock` | Record or remove a blocking edge |
| `frontier` | List a parent's open, unblocked, unclaimed children |

Exit codes are `0` on success, `1` when the issue or tracker is not found, and `2` on a refusal,
with the message on stderr.

The CLI contrains access to the tracker root configured in `.obsidian-issues.json` and will
reject any reads or writes that attempt to leave this folder. This is to prevent an agent from
accessing or modifying other files in your Obsidian vault.

## Use it

Run from the repository root. Python 3 is required; on Windows use `py -3` in place of `python3`.

```bash
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py create --title "Fix the parser" --body "..."
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py list
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py view OIT-1 --json
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py comment OIT-1 --body "..."
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py close OIT-1
```

The `create` command prints the new issue ID for use in later commands. Closing sets the issue's 
`state` and leaves the file in the `issues/` folder. Archiving an issue with the `archive` command 
is a separate from closing.

## Install the skill

The skill is distributed two ways.

From the repository through skills.sh:

```bash
npx skills@latest add 77/obsidian-issue-tracker --skill=setup-obsidian-issue-tracker
```

From a release ZIP: download `setup-obsidian-issue-tracker-<version>.zip` from the repository's
releases and extract it into your agent skills directory, for example `~/.agents/skills`, so the
skill lands at `~/.agents/skills/setup-obsidian-issue-tracker/`.

The skill needs Python 3 and its setup flow requires the `setup-matt-pocock-skills` skill. See
[mattpocock/skills](https://github.com/mattpocock/skills) for installation instructions.

## Configure a repository

Run the skill's single entry point from the repository you want to track:

```text
/setup-obsidian-issue-tracker
```

It follows the installed `setup-matt-pocock-skills` workflow, asks for the vault path and issue
prefix, shows the proposed repository docs for approval, then initializes and verifies the tracker.

To initialize without the skill, run `init` from the repository root with the resolved skill
directory:

```bash
python3 "<skill dir>/scripts/obsidian_issues.py" init --vault "<absolute vault path>" --trackers-dir trackers --prefix OIT
```

`--repo-slug` is optional and defaults to the repository directory name. The tracker root is
exactly `<vault>/<trackers-dir>/<repo-slug>/`, with the slug appended once.

`init` writes the committed `.obsidian-issues.json`, which records `trackers_dir` and `repo_slug`
only, and appends the machine-specific `.obsidian-issues.local.json` to `.gitignore`. Later
commands resolve the vault from `--vault` where supported, then `OBSIDIAN_ISSUES_VAULT`, then
`.obsidian-issues.local.json` holding `{"vault": "<absolute vault path>"}`. No committed file
records an absolute vault path.

Verify the result:

```bash
python3 "<skill dir>/scripts/obsidian_issues.py" info --json
```

The tracker is initialized only when `info` succeeds and reports the expected tracker root and
prefix. Re-running `init` preserves existing issues, the index note, and user-edited base views.

## Tests

```bash
python3 -m unittest discover -s tests
```