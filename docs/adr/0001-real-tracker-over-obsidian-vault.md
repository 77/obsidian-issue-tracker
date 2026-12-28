# Issue tracking is a real tracker backed by an Obsidian vault, reached only through a CLI

The skill pack offers a local-markdown tracker (`.scratch/`) and real trackers (GitHub, GitLab). We configure this repo with a real tracker whose storage happens to be a folder in an Obsidian vault, and every read and write goes through an `obsidian-issues` CLI rather than through direct file access. This keeps the skills' existing "real tracker" language intact, gives the human an Obsidian view of the same files, and makes history containment structural: the agent's only handle on the tracker is a tool whose root is the tracker root and whose default queries exclude closed issues.

## Considered Options

- **Local markdown in `.scratch/`**: the path `to-tickets` hardcodes, and no CLI to build. Rejected because the agent's working directory then contains the whole history, so token containment rests on an instruction the agent can drift from.
- **GitHub Issues**: the default the skills were designed for. Rejected because the tracker must be readable and editable as an Obsidian vault, offline, with no remote.
- **Direct file access without a CLI**: rejected for the same reason as local markdown; the abstraction is what contains the agent.

## Consequences

`docs/agents/issue-tracker.md` must name the CLI as the only access path and must never record the vault's absolute path. The CLI's default `list` excludes closed issues, so "don't read history" is a property of the tool rather than a rule to remember.
