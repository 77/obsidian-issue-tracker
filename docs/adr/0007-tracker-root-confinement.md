# The tracker CLI is confined to its tracker root and refuses any path outside it

Every path `obsidian-issues` touches is resolved against the project's Tracker Root and rejected unless it stays inside it. The root is derived exactly once as `<vault>/<trackers_dir>/<repo_slug>`: `trackers_dir` is a nonempty relative parent inside the Vault and `repo_slug` is one nonempty relative path component. Traversal (`..`), absolute paths, and symlinks that escape the selected parent or Vault are refused with a non-zero exit before initialization writes. The rule is enforced in one place — a single path-resolution function every tracker read and write goes through — rather than at each call site, so a new command cannot forget it. Acceptance tests prove the confinement.

The vault is the human's whole working memory: years of notes, daily entries, and personal material. The tracker's reason for existing is that an agent can be pointed at issue tracking without being pointed at any of that. A CLI that happens to be well-behaved is not the same guarantee as one that cannot reach outside its root, and the difference is exactly what a test can hold.

## Considered Options

- **Trust the caller to pass sane paths**: no code. Rejected because the caller is an agent, and the failure mode is silent reads of unrelated notes that then enter a context window.
- **Check at each call site**: rejected because the check is then only as good as the least careful command, and new commands arrive without it.
- **Rely on filesystem permissions**: rejected because the tracker root sits inside the vault the human must also use; permissions cannot separate them.

## Consequences

Path resolution is a single chokepoint, and the acceptance suite includes a test that drives every command with an escaping project path (`../`, an absolute parent, and a symlink pointing out) and asserts a non-zero exit with nothing written. Startup first resolves the configured parent within the Vault, then resolves one slug child within that parent; a config cannot grant the Vault or another project as the Tracker Root. Project-root symlinks are refused, including links to a sibling folder that remains somewhere inside the Vault.

One exception is documented rather than enforced: the repo root, not the tracker root, holds `.obsidian-issues.json`, `.obsidian-issues.local.json`, and the `.gitignore` append that `init` performs. The spec mandates those three files at the repo root, and none of them is inside the vault, so the chokepoint does not cover them. Every path inside the tracker still goes through it.
