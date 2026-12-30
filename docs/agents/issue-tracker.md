# Issue tracker: Obsidian

Issues for this repo live in a Tracker Root inside an Obsidian vault. Use the `obsidian-issues` Python CLI for all operations; it is the only access path, so do not open, glob, grep, or edit tracker notes directly.

## Conventions

- **Run the CLI** from the repo root:

  ```text
  python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py <command> [options]
  ```

  A consuming repo resolves the installed skill directory from the agent harness's available-skill metadata or instructions instead of this repo-relative path. Python 3 is required; on Windows use `py -3` in place of `python3`.
- **Configuration**: the committed `.obsidian-issues.json` records `trackers_dir` and `repo_slug` only. The Tracker Root is exactly `<vault>/<trackers-dir>/<repo-slug>/`, with the slug appended once. `trackers_dir` is a relative parent inside the vault and may be nested (`teams/trackers`); it must not include the slug. `init` creates the committed file and appends the gitignored `.obsidian-issues.local.json` to `.gitignore`; neither exists before the first `init`.
- **Vault location**: resolved from `OBSIDIAN_ISSUES_VAULT`, then from `.obsidian-issues.local.json` holding `{"vault": "<absolute vault path>"}`. The local file is machine-specific and must not be committed. Neither file records an absolute vault path: the vault is reached by name, not by path.
- **Verify**: `info --json` reports the resolved Tracker Root, the index note, and the prefix. A tracker is initialized only when it succeeds.
- **Create an issue**: `create --title "..." --body "..."`. It prints the new ID on stdout; use that ID in later commands rather than searching for the note.
- **Read an issue**: `view <ID> --json`.
- **List issues**: `list` excludes closed issues by default; `--state all` or `--all` includes them, `--parent <ID>` narrows to one issue's children, and `--json` emits every property.
- **Comment on an issue**: `comment <ID> --body "..."` appends a dated, attributed comment.
- **Apply / remove labels**: `label add <ID> <label>` / `label remove <ID> <label>`. Triage state is a label, not issue state: apply the role string from `triage-labels.md`.
- **Close**: `comment` the explanation, then `close <ID>`. Closing sets `state` and leaves the note in `issues/`; `archive <ID>` moves a closed note to `archive/` and is a separate step (ADR 0005). `reopen` refuses an archived issue, so run `unarchive` first.
- **Issue IDs** are `<prefix>-<n>`, allocated monotonically across `issues/` and `archive/`, so archiving never recycles an ID (ADR 0004).
- **References**: an issue body takes wikilinks (`[[OIT-1]]`); frontmatter takes bare IDs (`parent: OIT-1`, `blocked_by: [OIT-2]`). Frontmatter is the data model the graph queries compare against, so a wikilink there is refused on write and on read rather than silently dropping the issue out of `list --parent` and `frontier`. `index.md` keeps its wikilinks.
- **Confinement**: every path resolves against the Tracker Root and is refused if it leaves it. Traversal, absolute paths, and symlinks pointing out exit non-zero and write nothing (ADR 0007).
- **Exit codes**: zero on success, `1` when the issue or the tracker is not found, `2` on a refusal, with the message on stderr. Read the exit status rather than inferring success from files.

The one documented exception to confinement is the repo root, not the Tracker Root: `init` writes `.obsidian-issues.json`, reads `.obsidian-issues.local.json`, and appends `.obsidian-issues.local.json` to `.gitignore`, all at the repo root as the spec mandates. Those three are the only paths outside the Tracker Root the CLI touches, and none of them is inside the vault.

## Layout

```
<tracker root>/
  index.md        index note: the prefix and the ordered open and archived lists
  issues/         open and closed issues that are not archived
  archive/        archived issues
  out-of-scope/   issues set aside as out of scope
  board.base      board grouped by state
  issues.base     table of open issues
```

Each project identity owns its own `index.md`, `issues/`, `archive/`, `out-of-scope/`, `board.base`, and `issues.base` beneath that root. The `repo_slug` is that identity: repositories in separate checkouts using the same slug under one `trackers_dir` intentionally share a Tracker Root. Independent projects must use distinct slugs; repositories with the same actual name need an explicit unique slug when they are not the same project. Do not create multiple Index Notes inside one root.

Invalid or empty values, absolute paths, traversal, and symlinks escaping the selected parent or vault are refused before initialization writes. Re-running `init` preserves existing issue notes, the Index Note, and user-edited base views. Updating a legacy config that contains only `tracker_root` requires running `init` with the new `--trackers-dir` contract; the CLI does not move or delete the old tracker contents.

## Command surface

| Command                   | What it does                                              |
| ------------------------- | --------------------------------------------------------- |
| `init`                    | Create the tracker root, index note, folders, and views    |
| `info`                    | Report the resolved tracker root and the index properties  |
| `commands`                | List the registered commands, one per line                 |
| `create`                  | Create an issue; prints its ID on stdout                   |
| `view`                    | Print one issue's properties, body, and comments           |
| `edit`                    | Change title, body, labels, assignee, parent, or blockers  |
| `comment`                 | Append a dated, attributed comment                         |
| `list`                    | List issues, excluding closed ones by default              |
| `close` / `reopen`        | Set state to `closed` / back to `open`                     |
| `archive` / `unarchive`   | Move a closed note to `archive/` / back to `issues/`       |
| `label add` / `label remove` | Attach or detach labels                                |
| `block` / `unblock`       | Record or remove a blocking edge                           |
| `frontier`                | List a map's open, unblocked, unclaimed children           |

`info` and `commands` are meta commands: `info` reports the resolved tracker root and the index note's properties, and `commands` lists the command table without needing a tracker at all. Both are deliberate additions to the spec's command surface, as are the global `--repo-root` flag, `init --vault`, `init --created`, and `create --assignee`.

## When a skill says "publish to the issue tracker"

```text
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py create --title "..." --body "..." --label <triage-label>
```

Use `--parent` for a child of a map and `--blocked-by` for each blocker. The command prints the new issue ID; use that ID in later commands rather than searching for the note.

## When a skill says "fetch the relevant ticket"

```text
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py view <ID> --json
```

## Wayfinding operations

Used by `/wayfinder`. The **map** is an issue labelled `wayfinder:map`; each **child** is an issue whose `parent` is the map.

- **Map**: `create --title "..." --label wayfinder:map`.
- **Child ticket**: `create --parent <map> ...`, with the question in the body.
- **Blocking**: `block <blocker> <blocked>`. A child is unblocked when every ID in its `blocked_by` exists and is `closed`; a blocker ID that names no issue is dangling and holds the child back.
- **Frontier**: `frontier --parent <parent>` lists the open, unblocked, unclaimed children of the map. `--label <label>` narrows it to children carrying that label.
- **Claim**: `edit <ID> --assignee <who>` before any work.
- **Resolve**: append the answer with `comment`, then `close <ID>`.

An issue with no children, or whose children are all closed, blocked, or assigned, yields an empty result rather than an error. `list --json --all` still returns the whole graph in one call when you need every child regardless of readiness.

## Implementation operations

Used by `/implement-spec`. When given a parent issue as a **spec** to implement, the tickets that implement it are its children, discovered through the `parent` property. Do not assume you already hold them: a session that did not create the tickets starts with no task graph in context.

- **Discover the task graph**: `frontier --parent <spec>` lists the open, unblocked, unclaimed children, which is the work takeable now. `--label <label>` narrows it further when a spec mixes ticket kinds.
- **See every child regardless of readiness**: `list --parent <spec> --all` returns closed, blocked, and assigned children too, which is what you need to report progress rather than just the next step.
- **Claim**: `edit <ID> --assignee <who>` before starting a ticket.
- **Resolve**: append the outcome with `comment`, then `close <ID>`. The ticket leaves the frontier and its dependents become takeable.

`frontier` answers for any parent issue, so the same command serves a spec and a map; only the meaning of a child differs.

## Out of scope here

Enabling the official Obsidian CLI for a vault at setup time (user stories 51–52) lives in the separate skills repository, not in this tracker. This repo neither shells out to that CLI nor documents its enablement (ADR 0006).
