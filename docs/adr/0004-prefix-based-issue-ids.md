# Issue IDs are prefix-based, with the prefix stored in the index note

An issue is identified as `<PREFIX>-<n>`, for example `OIT-12`, with the prefix held in the tracker's index note and the counter running monotonically per prefix across both `issues/` and `archive/`. A tracker root holds several trackers sharing one `issues/` folder, so bare numbers would collide the moment a second project appeared, and archiving must never recycle an ID that other notes still reference.

## Considered Options

- **Bare numbers**: shorter, and sufficient while a tracker root holds one project. Rejected because the collision arrives with the second project, after IDs are already referenced from commits, specs, and comments.
- **Prefix in the repo's config file**: rejected because the prefix belongs to the tracker, which may be shared by repos or used with no repo at all.

## Consequences

The counter is derived by scanning existing IDs rather than stored, so a hand-created note with a higher number is respected. Renaming a prefix is not supported; it would break every existing reference.
