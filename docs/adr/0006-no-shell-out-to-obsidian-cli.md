# The tracker CLI does not shell out to the Obsidian CLI; setup verifies it instead

`obsidian-issues` reads and writes vault files directly and never invokes `obsidian`. The official Obsidian CLI is used only by the setup skill, to confirm the human has enabled it for the chosen vault. Two measured facts force this: the official CLI requires the desktop app to be running, and it exits `0` even when it reports an error (`Error: File "nope.md" not found.` returns `0`), so it cannot signal failure to a caller. Enablement is also per-vault, so a machine-wide check proves nothing about the vault in use.

## Considered Options

- **Shell out to `obsidian` for all reads and writes**: no file-format code at all. Rejected because it needs a running GUI, cannot report failure through its exit code, and would make the tracker unusable in any headless agent harness.
- **Shell out for writes only**: rejected for the same exit-code reason; a failed write would look like success.
- **Ignore the official CLI entirely**: rejected because it is the only reliable way to confirm a vault is CLI-enabled and to let a human inspect the tracker in the running app.

## Consequences

The setup skill must prompt the human to enable the CLI for the specific vault being configured (Settings → General → Advanced, which only appears once a vault is open) and then verify it, rather than assuming it. Because the official CLI cannot report failure, any check built on it must parse its output text, not its exit status. The tracker CLI's own exit codes stay meaningful and are what the acceptance suite asserts on.
