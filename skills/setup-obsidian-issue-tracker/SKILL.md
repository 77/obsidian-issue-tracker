---
name: setup-obsidian-issue-tracker
description: Configure a repository to track issues in an Obsidian vault through the bundled Python CLI, inside Matt Pocock's setup workflow. Use when asked to set up the Obsidian issue tracker or run /setup-obsidian-issue-tracker.
compatibility: Requires Python 3 and the installed setup-matt-pocock-skills skill.
---

# Set up the Obsidian issue tracker

This is the only user-invoked entry point: `/setup-obsidian-issue-tracker`. Coordinate the Obsidian tracker setup inside Matt Pocock's established repository setup workflow. Do not create a standalone setup flow, modify or install Matt's skill, copy the CLI into the consuming repository, or require a second skill invocation.

## Required preflight

1. Find the installed skill named `setup-matt-pocock-skills` using the agent's available-skill metadata or instructions. Do not assume a fixed install directory or a universal environment variable.
2. If it is unavailable, stop before exploring or changing the repository and tell the user to install it with `npx skills@latest add mattpocock/skills --skill=setup-matt-pocock-skills`, then rerun `/setup-obsidian-issue-tracker`. Do not substitute a standalone flow.
3. Read the complete installed `setup-matt-pocock-skills/SKILL.md` and follow it as written. Do not edit that skill. It owns discovery, question order, the draft, the user's approval checkpoint, and writing the consuming repository's setup guidance.

## Coordinate through Matt's flow

- Follow Matt's Explore and Present findings steps. Respect its skip rules, ask only its questions, one section at a time, and wait for the user's answer before advancing when it requires one.
- In Section A, recommend **Other** and use the bundled [`templates/issue-tracker-other.md`](templates/issue-tracker-other.md): give Matt's workflow its opening Other-answer paragraph as the workflow description, and use the remaining template content as the source for the proposed `docs/agents/issue-tracker.md`. Tell Matt's workflow that this tracker uses the bundled Python CLI and setup initializes and verifies it. Do not silently select GitHub, GitLab, or local markdown.
- Once the user selects Other, collect any missing initialization inputs in one focused prompt before advancing: the absolute vault path and uppercase issue prefix. Recommend `trackers` as the relative `trackers_dir` and the actual repository directory name as `repo_slug`; accept user-selected overrides. Recommend the ignored local vault mapping for persistence unless the user prefers `OBSIDIAN_ISSUES_VAULT`. Never guess a vault path or prefix, and do not include the absolute vault path in committed docs/config.
- Preserve Matt's exact draft and approval sequence. Show the complete proposed docs and Agent skills block for review; do not write repo files, initialize a tracker, or create a vault mapping before the user approves the draft. Make only the user-approved changes.
- After approval and before declaring setup complete, initialize the tracker in the consuming repository with the bundled CLI, then verify it with `info --json`. If initialization or verification fails, stop and report the observed error; do not claim setup completed. Then let Matt's flow write the approved repo docs and pointer.
- If the user declines or changes the Other workflow, follow their answer and Matt's instructions; do not force the template or broaden the scope.

## Run the bundled CLI

Resolve this installed skill's directory from the current agent harness's available-skill metadata or instructions. Run `scripts/obsidian_issues.py` from that directory against the consuming repo; never copy the script into that repo or record an absolute skill-install path. Python 3 is required. On POSIX systems use `python3`; on Windows use `py -3` (or the user's Python 3 launcher). Pass paths as normal process arguments; do not require Bash, shell scripts, or POSIX utilities.

From the consuming repository root, initialize with the selected Obsidian vault, relative trackers parent, and issue prefix:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" init --vault "<absolute vault path>" --trackers-dir trackers --prefix <PREFIX>
```

On Windows, replace `python3` with `py -3`. `--vault` is optional only when `OBSIDIAN_ISSUES_VAULT` or the repo-local override is already configured. `--repo-slug` is optional and defaults to the consuming repository's actual directory name; use an explicit slug only if the user chooses one. The exact tracker root is `<vault>/<trackers-dir>/<repo-slug>`: `trackers_dir` is the relative parent inside the vault, and the slug is appended once by the CLI. A nested parent such as `teams/trackers` is valid.

The committed `.obsidian-issues.json` stores only `trackers_dir` and `repo_slug`, not the absolute vault location. For later commands, the vault is resolved in this order: explicit `--vault` where supported, `OBSIDIAN_ISSUES_VAULT`, then `.obsidian-issues.local.json` containing `{"vault": "<absolute vault path>"}`. The local file is machine-specific and must not be committed; `init` adds its name to the consuming repo's `.gitignore`. `init --vault` does not itself save a vault mapping. If the environment variable is not suitable for later use, offer the ignored local mapping and ensure it is present before verification.

Verify from the repository root:

```text
python3 "<resolved skill directory>/scripts/obsidian_issues.py" info --json
```

Use `py -3` on Windows. Confirm the reported tracker root and prefix match the approved configuration. If an existing repository has a legacy `tracker_root` config, explain that `init` with the new `--trackers-dir` and effective slug contract is required; it will not move or delete old tracker contents. Reruns with the same project identity preserve existing issue notes, the Index Note, and user-edited base views; do not manually clean up old roots.

## Bundled files

- `scripts/obsidian_issues.py` is the current single-file Python CLI. Keep it inside this skill package.
- `templates/issue-tracker-other.md` is the truthful Matt Other-tracker template. Keep its command paths relative to the resolved installed skill and its vault configuration aligned with CLI behavior.
