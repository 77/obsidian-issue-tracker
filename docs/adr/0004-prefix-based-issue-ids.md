# Issue IDs are prefix-based, with the prefix stored in the index note

An issue is identified as `<PREFIX>-<n>`, for example `OIT-12`, with the prefix held in the project's Index Note and the counter running monotonically across that project's `issues/` and `archive/` folders. Each repository has its own Tracker Root, derived from a configurable vault-relative Trackers Directory plus one Repo Slug, so project data and counters are isolated. Archiving must never recycle an ID that other notes still reference.

## Considered Options

- **Bare numbers**: shorter, but less recognizable in cross-project references. Rejected because the prefix makes issue IDs understandable outside their isolated Tracker Root.
- **Prefix in the repo's config file**: rejected because the prefix belongs to the tracker, which may be shared by repos or used with no repo at all.

## Consequences

The counter is derived by scanning existing IDs rather than stored, so a hand-created note with a higher number is respected. Renaming a prefix is not supported; it would break every existing reference. A Tracker Root belongs to exactly one repository; projects in a shared Trackers Directory have distinct roots and independent issue counters.
