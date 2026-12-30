# Issue tracker: Obsidian

Issues and specs for this repo live in a Tracker Root inside an Obsidian vault. Use the bundled `obsidian-issues` Python CLI for all operations; it is the only access path, so do not open, glob, grep, or edit tracker notes directly.

## Conventions

- **Run the CLI** from the repository root. Resolve the installed `setup-obsidian-issue-tracker` skill directory from the agent harness's available-skill metadata or instructions; do not hardcode an absolute install path, assume a universal environment variable, or copy the script into this repo.

  ```text
  python3 "<resolved skill directory>/scripts/obsidian_issues.py" <command> [options]
  ```

  Python 3 is required. On Windows use `py -3` in place of `python3`. Pass arguments directly; no Bash or POSIX utilities are required.
- **Configuration**: the committed `.obsidian-issues.json` records `trackers_dir` and `repo_slug` only. The Tracker Root is exactly `<vault>/<trackers-dir>/<repo-slug>/`, with the slug appended once. `trackers_dir` is a relative parent inside the vault and may be nested (`teams/trackers`); it must not include the slug.
- **Vault location**: resolved from `OBSIDIAN_ISSUES_VAULT`, then from `.obsidian-issues.local.json` holding `{"vault": "<absolute vault path>"}`. The local file is machine-specific, `init` adds it to `.gitignore`, and it must not be committed. No committed file records an absolute vault path.
- **Verify**: `info --json` reports the resolved Tracker Root, the index note, and the prefix. A tracker is initialized only when it succeeds.
- **Create an issue**: `create --title "..." --body "..."`. It prints the new ID on stdout; use that ID in later commands rather than searching for the note.
- **Read an issue**: `view <ID> --json`.
- **List issues**: `list` excludes closed issues by default; `--state all` or `--all` includes them, `--parent <ID>` narrows to one issue's children, and `--json` emits every property.
- **Comment on an issue**: `comment <ID> --body "..."` appends a dated, attributed comment.
- **Apply / remove labels**: `label add <ID> <label>` / `label remove <ID> <label>`. Triage state is a label, not issue state: apply the role string from `triage-labels.md`.
- **Close**: `comment` the explanation, then `close <ID>`. Closing sets `state` and leaves the note in `issues/`; `archive <ID>` moves a closed note to `archive/` and is a separate step. `reopen` refuses an archived issue, so run `unarchive` first.
- **Issue IDs** are `<prefix>-<n>`, allocated monotonically across `issues/` and `archive/`, so archiving never recycles an ID.
- **References**: an issue body takes wikilinks (`[[OIT-1]]`); frontmatter takes bare IDs (`parent: OIT-1`, `blocked_by: [OIT-2]`). Frontmatter is the data model the graph queries compare against, so a wikilink there is refused on write and on read rather than silently dropping the issue out of `list --parent` and `frontier`. `index.md` keeps its wikilinks.
- **Confinement**: every path resolves against the Tracker Root and is refused if it leaves it. Traversal, absolute paths, and symlinks pointing out exit non-zero and write nothing.
- **Exit codes**: zero on success, `1` when the issue or the tracker is not found, `2` on a refusal, with the message on stderr. Read the exit status rather than inferring success from files.

## When a skill says "publish to the issue tracker"

Create an issue with the CLI and keep the printed ID:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" create --title "..." --body "..." --label <triage-label>
```

Use `--parent` for a child of a map and `--blocked-by` for each blocker.

## When a skill says "fetch the relevant ticket"

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" view <ID> --json
```

## Wayfinding operations

Used by `/wayfinder`. The **map** is an issue labelled `wayfinder:map`; each **child** is an issue whose `parent` is the map.

- **Map**: `create --title "..." --label wayfinder:map`.
- **Child ticket**: `create --parent <map> ...`, with the question in the body.
- **Blocking**: `block <blocker> <blocked>`. A child is unblocked when every ID in its `blocked_by` exists and is `closed`; a blocker ID that names no issue is dangling and holds the child back.
- **Frontier**: `frontier --parent <parent>` lists the open, unblocked, unclaimed children of a map or a spec. `--label <label>` narrows it to children carrying that label, so triage-only children do not surface as spec work.
- **Claim**: `edit <ID> --assignee <who>` before any work.
- **Resolve**: append the answer with `comment`, then `close <ID>`.

`frontier` answers for any parent issue, so `/implement-spec` can ask a spec for its next ready ticket and `/wayfinder` can ask a map for its next decision ticket. An issue with no children, or whose children are all closed, blocked, or assigned, yields an empty result rather than an error. `list --json --all` still returns the whole graph in one call when you need every child regardless of readiness.

## Linking a spec to its tickets

When you write a spec body, link its tickets as wikilinks so a reader in Obsidian can click through from the spec to the work it spawned:

```markdown
Tickets:

- [[OIT-2]] — first ticket
- [[OIT-3]] — second ticket
```

The link lives in the body, never in frontmatter. Tickets already point back through their `parent` property, so this is the forward half of the same edge. Nothing rewrites the spec when a ticket is added later: the agent composing the body writes the links, and `frontier --parent <spec>` remains the query an agent uses to discover the task graph.
