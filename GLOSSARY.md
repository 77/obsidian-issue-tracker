# Obsidian Issue Tracker

A command-line issue tracker whose storage is a folder inside an Obsidian vault, so that agent-driven issue tracking and human reading of that tracking share one set of files.

## Language

### Issues

**Issue**:
A unit of tracked work: one markdown note with frontmatter properties and a body.
_Avoid_: card, item

**Ticket**:
The skill pack's word for an **Issue** published by `to-tickets`. The tracker makes no distinction between a ticket and any other **Issue**.
_Avoid_: task

**Tracker**:
One project's **Index Note** and the `issues/` and `archive/` folders it governs.
_Avoid_: board, backlog

**Index Note**:
The tracker's root note. Holds the project's **Prefix** and the ordered lists of open and archived **Issues**, and is the entry point for any status view built in Obsidian.
_Avoid_: config file, root note, home

**Tracker Root**:
The project-specific folder containing exactly one **Index Note** and its `issues/`, `archive/`, and `out-of-scope/` folders and base views.
_Avoid_: vault root, shared tracker folder

**Trackers Directory**:
The configurable relative parent directory inside the **Vault** under which each repository has one child **Tracker Root**.
_Avoid_: tracker root

**Repo Slug**:
The single path-component project identifier naming the child **Tracker Root** under the **Trackers Directory**. It defaults to the repository directory's actual name. Equal slugs under the same Trackers Directory intentionally identify the same project and resolve to the same Tracker Root; independent projects, including repositories with the same name, must choose distinct slugs.
_Avoid_: issue ID, multi-index key

**Confinement**:
The rule that the tracker reads and writes nothing outside its **Tracker Root**. Enforced in one path-resolution chokepoint, and proven by a test.
_Avoid_: sandbox, jail, scope

### Identity

**Issue ID**:
A **Prefix** and a number, such as `OIT-12`. Unique within a **Tracker Root** and never reused.
_Avoid_: key, slug, number

**Prefix**:
The short uppercase code identifying a **Tracker**, stored in its **Index Note**.
_Avoid_: project code, tag

### Lifecycle

**State**:
Whether an **Issue** is `open` or `closed`. Recorded as a frontmatter property.
_Avoid_: status, stage, phase

**Close**:
Setting an **Issue**'s **State** to `closed`. Leaves the note where it is.
_Avoid_: resolve, finish, done

**Archive**:
Moving an **Issue**'s note from `issues/` to `archive/`. Only a closed **Issue** can be archived.
_Avoid_: delete, hide, stash

**Archived**:
The location of an **Issue** whose note sits in `archive/`. A location, not a **State**: an archived issue is still `open` or `closed`.
_Avoid_: archived state, inactive

### Triage

**Label**:
A string attached to an **Issue**, including the **Triage Roles**.
_Avoid_: tag, category

**Triage Role**:
One of the five canonical states an **Issue** moves through during triage: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. A **Label**, not a **State**.
_Avoid_: status, triage state

### Wayfinding

**Map**:
The **Issue** labelled `wayfinder:map` that indexes a wayfinding effort and holds its destination, decisions so far, and fog.
_Avoid_: epic, parent issue, roadmap

**Spec**:
The **Issue** published by `to-spec` that states a problem, its solution, and the decisions taken, and whose children are the **Tickets** that implement it. A **Map**'s destination is often a **Spec**, giving the hierarchy Map → Spec → Tickets.
_Avoid_: plan, design doc, requirements

**Task Graph**:
The **Tickets** under one **Spec**, taken together with their **Blocked By** edges. The **Tickets** are not an ordered list of steps; the graph is what makes a **Frontier** meaningful.
_Avoid_: checklist, backlog, plan

**Blocked By**:
The **Issue IDs** that must be closed before an **Issue** can start.
_Avoid_: depends on, prerequisite

**Frontier**:
The open, unblocked, unclaimed children of a parent **Issue**: the ones takeable now. A parent is a **Map** (its decision tickets) or a **Spec** (its **Task Graph**); `implement-spec` works a **Spec**'s frontier, `wayfinder` works a **Map**'s.
_Avoid_: backlog, ready queue

### Vault

**Vault**:
The Obsidian vault a **Tracker Root** lives inside. The tracker reaches only its own **Tracker Root**, never the rest of the vault.
_Avoid_: notebook, workspace

**Comment**:
A dated block appended under an **Issue**'s `## Comments` heading.
_Avoid_: note, reply, message

**Obsidian CLI**:
The command-line interface shipped with the Obsidian desktop app, enabled per **Vault**. Used by setup to confirm enablement, never by the tracker to read or write **Issues**.
_Avoid_: obsidian-issues, the CLI
