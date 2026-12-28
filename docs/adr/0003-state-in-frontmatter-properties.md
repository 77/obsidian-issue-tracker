# Issue state lives in frontmatter properties, not a `Status:` line

An issue's state, labels, dates, parent, and blockers are frontmatter properties, diverging from the `Status:` line the bundled local-markdown template uses. Obsidian Bases reads frontmatter through `note.property`, so boards, tables, and rollups become plain `.base` files with no plugin and no code; a `Status:` line is invisible to every query mechanism in the vault.

## Considered Options

- **`Status:` line, matching the local-markdown template**: keeps the two trackers textually alike. Rejected because it cannot be queried, which forfeits the reason for storing issues in a vault at all.
- **Both, kept in sync**: two sources of truth for one fact.

## Consequences

`docs/agents/issue-tracker.md` must state the divergence explicitly, so a reader comparing it to the bundled template is not surprised. Anything the CLI writes must remain valid frontmatter for Bases to read.
