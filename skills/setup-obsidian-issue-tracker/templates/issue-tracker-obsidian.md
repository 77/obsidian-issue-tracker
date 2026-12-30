# Issue tracker: Obsidian issue tracker

Issues for this repository live in its own Tracker Root inside an Obsidian vault. Use the bundled `obsidian-issues` Python CLI as the only access path; do not open, glob, grep, or edit tracker notes directly.

## CLI access

Python 3 is required. Resolve the installed `setup-obsidian-issue-tracker` skill directory from the agent harness's available-skill metadata or instructions, then invoke its bundled script from the repository root. Do not assume an absolute install path or universal environment variable, and do not copy the CLI into this repository.

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" <command> [options]
```

On Windows, use `py -3` in place of `python3`. Pass arguments directly; no Bash or POSIX utilities are required.

## Initialize and locate this repository's Tracker Root

Initialize once with a relative parent directory inside the vault and a project prefix:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" init --vault "<absolute vault path>" --trackers-dir trackers --prefix <PREFIX>
```

`--vault` may be omitted when `OBSIDIAN_ISSUES_VAULT` or `.obsidian-issues.local.json` already supplies the vault. `--repo-slug` is optional; when omitted, it is the repository's actual directory name. The resulting path is exactly `<vault>/<trackers-dir>/<repo-slug>/`. `trackers_dir` is a configurable relative parent (nested paths such as `teams/trackers` are valid); it must not include the repo slug. The CLI appends the effective, nonempty `repo_slug` exactly once.

The committed `.obsidian-issues.json` records only `trackers_dir` and `repo_slug`, not a personal absolute vault path. For subsequent commands, vault lookup uses `OBSIDIAN_ISSUES_VAULT` first and then `.obsidian-issues.local.json` with this shape:

```json
{
  "vault": "<absolute vault path>"
}
```

Set `OBSIDIAN_ISSUES_VAULT` for the environment that runs the CLI, or keep the local JSON file in the repository root. The CLI's `init` adds `.obsidian-issues.local.json` to `.gitignore`; verify that this machine-specific file is not committed. `init --vault` chooses the vault for that invocation but does not persist the vault mapping by itself.

After initialization, verify the selected tracker:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" info --json
```

Check the reported `tracker_root` and `prefix` against the repository's approved configuration. `info` must succeed before treating the tracker as initialized. Legacy `.obsidian-issues.json` files containing only `tracker_root` require an explicit `init` using `--trackers-dir` and the effective `--repo-slug`; the CLI does not move or delete old tracker contents. Re-running `init` for the same project is non-destructive: it preserves issue notes, the Index Note, and user-edited `board.base` / `issues.base` views. Do not manually delete or move existing tracker data as part of setup.

Each repository owns one Tracker Root and its `index.md`, `issues/`, `archive/`, `out-of-scope/`, `board.base`, and `issues.base`. Keep project trackers under unique children of the configured trackers directory; never share one Tracker Root across repositories or create multiple Index Notes inside it. Invalid, absolute, empty, traversal, and escaping paths are refused by the CLI.

## Triage-label mapping

The five canonical Matt Pocock triage roles use these exact tracker label strings:

| Canonical role | Tracker label | Meaning |
| --- | --- | --- |
| `needs-triage` | `needs-triage` | Maintainer needs to evaluate the issue |
| `needs-info` | `needs-info` | Waiting on the reporter for more information |
| `ready-for-agent` | `ready-for-agent` | Fully specified and ready for an agent |
| `ready-for-human` | `ready-for-human` | Requires human implementation |
| `wontfix` | `wontfix` | Will not be actioned |

A triage role is a label, not issue state. Issue `state` is `open` or `closed`; closing does not archive the note. Archive only closed issues.

## Repository guidance pointers

The consuming repository should keep the approved `docs/agents/issue-tracker.md` guidance and Agent skills pointer created through Matt's setup flow. Its `docs/agents/domain.md` should direct agents to the root `GLOSSARY.md` (or `GLOSSARY-MAP.md` when present) and relevant `docs/adr/` files; its triage mapping should use the five labels above when the triage skill is installed. Never replace or bypass Matt's draft and user-approval checkpoint.

## Commands

Run commands from the repository root through the same resolved bundled script:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" commands
python3 "<resolved skill directory>/scripts/obsidian_issues.py" create --title "Example issue" --label needs-triage
python3 "<resolved skill directory>/scripts/obsidian_issues.py" list
python3 "<resolved skill directory>/scripts/obsidian_issues.py" view <ISSUE-ID> --json
```

See the CLI's `--help` output for the full command and option surface. Use the CLI's reported exit status and stderr; do not infer success from files or from Obsidian's separate desktop CLI.
