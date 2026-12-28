# Close and archive are distinct operations, and the `archive/` folder is the only record of archived

Closing sets an issue's state to `closed` and leaves its note in `issues/`; archiving moves the note to `archive/` and is refused for an open issue. There is no `archived` frontmatter property: the folder is the single source of truth, so the two can never disagree, and Bases can filter on `file.inFolder("archive")`.

## Considered Options

- **An `archived` property with notes left in place**: one folder, and filtering by property. Rejected because it duplicates a fact the filesystem already holds, and the two drift the moment a note is moved by hand in Obsidian.
- **Auto-chaining close into archive**: fewer commands. Rejected because it erases the distinction the two operations exist to draw.

## Consequences

Moving a note breaks nothing the CLI depends on, but it does break Obsidian wikilinks into that note; the CLI reports the new path after archiving. Bulk sweeps use `archive --closed`.
