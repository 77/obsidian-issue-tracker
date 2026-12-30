# Issue tracker: obsidian-issues CLI

Issues for this repo live in a tracker inside an Obsidian vault, and the
`obsidian-issues` CLI is the only access path to them. Do not open, glob, grep, or
edit tracker files directly: the CLI is what knows the tracker root, and it is the
only thing that keeps an agent inside it.

## Access path

Run the CLI from the repo root:

```
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py <command> [options]
```

- `init` creates the committed `.obsidian-issues.json`, which records the
  vault-relative `trackers_dir` and the effective `repo_slug`, and appends the
  gitignored `.obsidian-issues.local.json` to `.gitignore`. Neither file is in the
  tree before the first `init`.
- The vault location comes from `OBSIDIAN_ISSUES_VAULT`, or from the gitignored
  `.obsidian-issues.local.json` when that variable is unset.
- Neither file records an absolute vault path, and neither should. The vault lives
  wherever the human keeps it; the tracker is reached by name, not by path.

## Project-specific Tracker Root

Initialize with a relative parent directory and a project slug:

```
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py init --trackers-dir trackers --prefix OIT
```

`--trackers-dir` may be nested (for example `teams/trackers`) and is resolved
inside the Vault. `--repo-slug` names exactly one child Tracker Root; when omitted,
the CLI uses the actual repository directory name. Thus the resolved Tracker Root
is exactly `<vault>/<trackers-dir>/<repo-slug>/`. The committed config stores only
those two relative identity values, so the slug is appended once at resolution,
not pre-appended in `trackers_dir`.

Each project identity owns its own `index.md`, `issues/`, `archive/`, `out-of-scope/`,
`board.base`, and `issues.base` beneath that root. The `repo_slug` is that identity:
repositories in separate checkouts using the same slug under one `trackers_dir`
intentionally share a Tracker Root. Independent projects must use distinct slugs;
repositories with the same actual name need an explicit unique slug when they are
not the same project. Do not create multiple Index Notes inside one root.
Invalid/empty values, absolute paths,
traversal, and symlinks escaping the selected parent or Vault are refused before
initialization writes. Re-running `init` preserves existing issue notes, the Index
Note, and user-edited base views. Updating a legacy config that contains only
`tracker_root` requires running `init` with the new `--trackers-dir` contract; the
CLI does not move or delete the old tracker contents.

Every path inside the tracker is resolved against the tracker root and refused if
it leaves it (ADR 0007). Traversal, absolute paths, and symlinks pointing out exit
non-zero and write nothing.

The one documented exception is the repo root, not the tracker root: `init` writes
`.obsidian-issues.json`, reads `.obsidian-issues.local.json`, and appends
`.obsidian-issues.local.json` to `.gitignore`, all at the repo root as the spec
mandates. Those three are the only paths outside the tracker root the CLI touches,
and none of them is inside the vault.

## Divergence from the local-markdown template

The skill pack's local-markdown tracker records triage state as a `Status:` line
near the top of each issue file. This tracker does not. State lives in frontmatter
properties:

- `state` is `open` or `closed`.
- The triage role is a label, one of the five strings in `triage-labels.md`
  (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).

There is no `Status:` line to read or write, and one added by hand is ignored.
Closing sets `state` and leaves the note in place; archiving moves a closed note to
`archive/`. The two are distinct (ADR 0005).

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

Issue IDs are `<prefix>-<n>`, allocated monotonically across `issues/` and
`archive/`, so archiving never recycles an ID. The index note's presence is what
identifies a tracker root.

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

Every read command accepts `--json`. Exit codes are meaningful: zero on success,
`1` when the issue or the tracker is not found, `2` on a refusal, with the message
on stderr.

`reopen` refuses an archived issue: reopening it in place would leave the index
note and `list` disagreeing, so run `unarchive` first.

`info` and `commands` are meta commands: `info` reports the resolved tracker root
and the index note's properties, and `commands` lists the command table without
needing a tracker at all. Both are deliberate additions to the spec's command
surface, as are the global `--repo-root` flag, `init --vault`, `init --created`,
and `create --assignee`.

## When a skill says "publish to the issue tracker"

```
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py create --title "..." --body "..." --label ready-for-agent
```

Use `--parent` for a child of a map and `--blocked-by` for each blocker. The
command prints the new issue ID; use that ID in later commands rather than
searching for the note.

## When a skill says "fetch the relevant ticket"

```
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py view <ID> --json
```

## Wayfinding operations

Used by `/wayfinder`. The **map** is an issue labelled `wayfinder:map`; each
**child** is an issue whose `parent` is the map.

- **Map**: `create --title "..." --label wayfinder:map`.
- **Child**: `create --parent <map> ...`, with the question in the body.
- **Blocking**: `block <blocker> <blocked>`. A child is unblocked when every ID in
  its `blocked_by` exists and is `closed`; a blocker ID that names no issue is
  dangling and holds the child back.
- **Frontier**: `frontier --map <map>` lists the open, unblocked, unclaimed
  children.
- **Claim**: `edit <ID> --assignee <who>` before any work.
- **Resolve**: append the answer with `comment`, then `close <ID>`.

`frontier` refuses an issue that does not carry `wayfinder:map`, so it does not
answer for a spec issue with children. Read the graph directly instead:

```
python3 skills/setup-obsidian-issue-tracker/scripts/obsidian_issues.py list --json --all
```

`list --json` drops only `body` and `comments`, so every issue arrives with `id`,
`parent`, `blocked_by`, `state`, `assignee`, and `labels`: one call returns the
whole task graph. `list --parent <ID> --all` narrows it to one issue's children.
Filter that in context for the open, unblocked, unassigned children of a spec.

## Out of scope here

Enabling the official Obsidian CLI for a vault at setup time (user stories 51–52)
lives in the separate skills repository, not in this tracker. This repo neither
shells out to that CLI nor documents its enablement (ADR 0006).
