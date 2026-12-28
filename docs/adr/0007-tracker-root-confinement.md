# The tracker CLI is confined to its tracker root and refuses any path outside it

Every path `obsidian-issues` touches is resolved against the configured tracker root and rejected unless it stays inside it. The rule is enforced in one place — a single path-resolution function every read and write goes through — rather than at each call site, so a new command cannot forget it. Traversal (`..`), absolute paths, and symlinks that resolve outside the root are all refused with a non-zero exit. A unit test proves the confinement.

The vault is the human's whole working memory: years of notes, daily entries, and personal material. The tracker's reason for existing is that an agent can be pointed at issue tracking without being pointed at any of that. A CLI that happens to be well-behaved is not the same guarantee as one that cannot reach outside its root, and the difference is exactly what a test can hold.

## Considered Options

- **Trust the caller to pass sane paths**: no code. Rejected because the caller is an agent, and the failure mode is silent reads of unrelated notes that then enter a context window.
- **Check at each call site**: rejected because the check is then only as good as the least careful command, and new commands arrive without it.
- **Rely on filesystem permissions**: rejected because the tracker root sits inside the vault the human must also use; permissions cannot separate them.

## Consequences

Path resolution is a single chokepoint, and the acceptance suite includes a test that drives every command with an escaping path (`../`, an absolute path outside the root, and a symlink pointing out) and asserts a non-zero exit with nothing written. The tracker root itself must be resolved once at startup, so a config pointing at the vault root is refused rather than silently granting the whole vault.

One exception is documented rather than enforced: the repo root, not the tracker root, holds `.obsidian-issues.json`, `.obsidian-issues.local.json`, and the `.gitignore` append that `init` performs. The spec mandates those three files at the repo root, and none of them is inside the vault, so the chokepoint does not cover them. Every path inside the tracker still goes through it.
