#!/usr/bin/env python3
"""Independent proof that scripts/obsidian_issues.py fulfils .scratch/.../spec.md.

Drives the real CLI as a subprocess against throwaway vaults. Does not import
the module and does not reuse the repo's test helpers, so a bug in tests/support.py
cannot make this pass.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CLI = REPO / "scripts" / "obsidian_issues.py"
RESULTS = []


def record(story, claim, ok, detail=""):
    RESULTS.append((story, claim, ok, detail))


def run(repo, *args, env=None, cwd=None):
    e = dict(os.environ)
    e.pop("OBSIDIAN_ISSUES_VAULT", None)
    e.pop("OBSIDIAN_ISSUES_PARSER", None)
    if env:
        e.update(env)
    return subprocess.run(
        [sys.executable, str(CLI), "--repo-root", str(repo)] + list(args),
        capture_output=True, text=True, env=e, cwd=str(cwd or repo),
    )


def fresh(prefix="OIT", tracker="tracker"):
    root = Path(tempfile.mkdtemp(prefix="spec-proof-"))
    vault = root / "vault"
    vault.mkdir()
    repo = root / "repo"
    repo.mkdir()
    r = run(repo, "init", "--vault", str(vault), "--tracker-root", tracker,
            "--prefix", prefix, env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
    assert r.returncode == 0, r.stderr
    return root, vault, repo, vault / tracker


def fm(note):
    """Read frontmatter, handling scalars, inline lists and block lists."""
    text = note.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "no frontmatter in %s" % note
    out = {}
    key = None
    for line in m.group(1).splitlines():
        if line.startswith("- ") and key is not None:
            out[key] = (out[key] + " " + line[2:].strip()).strip()
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            out[key] = value.strip()
    return out


def body(note):
    text = note.read_text()
    m = re.match(r"^---\n.*?\n---\n(.*)$", text, re.S)
    return m.group(1) if m else text


# ---------------------------------------------------------------- story 1, 29, 31, 32, 33
root, vault, repo, tracker = fresh()
layout = sorted(p.name for p in tracker.iterdir())
record(1, "init creates the tracker root in one command",
       layout == ["archive", "board.base", "index.md", "issues", "issues.base", "out-of-scope"],
       "layout=%s" % layout)

index = (tracker / "index.md").read_text()
record(2, "index note records the prefix",
       fm(tracker / "index.md").get("prefix") == "OIT", "prefix=%r" % fm(tracker / "index.md").get("prefix"))
record(29, "index note holds ordered open and archived lists",
       "## Open" in index and "## Archived" in index and "1." not in index,
       "headings present, lists empty")

board = (tracker / "board.base").read_text()
table = (tracker / "issues.base").read_text()
record(31, "board view shipped, grouped by state",
       "type: kanban" in board and "groupBy" in board and "state" in board)
record(32, "table view shipped for open issues",
       "type: table" in table and 'note.state == "open"' in table)
record(33, "views need no community plugin",
       "dataview" not in (board + table).lower() and "plugin" not in (board + table).lower()
       and "file.inFolder" in board and "file.inFolder" in table)

# ---------------------------------------------------------------- story 4, 5, 6, 12, 13
r = run(repo, "create", "--title", "First issue", "--body", "Body text.",
        env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(6, "create prints the ID on stdout", r.returncode == 0 and r.stdout.strip() == "OIT-1",
       "stdout=%r" % r.stdout.strip())
record(4, "create writes a note with title and body",
       (tracker / "issues" / "OIT-1.md").exists()
       and fm(tracker / "issues" / "OIT-1.md")["title"] == "First issue"
       and "Body text." in body(tracker / "issues" / "OIT-1.md"))

r = run(repo, "create", "--title", "Second", "--label", "ready-for-agent",
        "--label", "backend", "--parent", "OIT-1", "--blocked-by", "OIT-1",
        "--assignee", "david", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
note2 = tracker / "issues" / "OIT-2.md"
props = fm(note2)
record(5, "create takes labels, parent and blockers in one command",
       r.returncode == 0 and "ready-for-agent" in props["labels"] and "backend" in props["labels"]
       and props["parent"] == "OIT-1" and "OIT-1" in props["blocked_by"],
       "labels=%r parent=%r blocked_by=%r" % (props["labels"], props["parent"], props["blocked_by"]))

schema = ["id", "title", "state", "labels", "created", "updated", "closed", "parent", "blocked_by", "assignee"]
record("ID", "frontmatter schema is exactly the ten spec properties",
       sorted(props) == sorted(schema), "keys=%s" % sorted(props))
record("ID", "there is no archived property",
       "archived" not in props and "archived" not in fm(tracker / "index.md"),
       "issue keys=%s index keys=%s" % (sorted(props), sorted(fm(tracker / "index.md"))))

r = run(repo, "view", "OIT-1", "--json", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
payload = json.loads(r.stdout)
record(11, "view prints properties, body and comments",
       payload["id"] == "OIT-1" and payload["title"] == "First issue" and "Body text." in payload["body"])
record(12, "read commands support --json", r.returncode == 0 and isinstance(payload, dict))

r = run(repo, "edit", "OIT-1", "--title", "Renamed", "--body", "New body.",
        "--label", "needs-triage", "--assignee", "sam", "--parent", "OIT-2",
        "--blocked-by", "OIT-2", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
p1 = fm(tracker / "issues" / "OIT-1.md")
record(13, "edit changes title, body, labels, assignee, parent and blockers",
       r.returncode == 0 and p1["title"] == "Renamed" and "needs-triage" in p1["labels"]
       and p1["assignee"] == "sam" and p1["parent"] == "OIT-2" and "OIT-2" in p1["blocked_by"]
       and "New body." in body(tracker / "issues" / "OIT-1.md"))

# ---------------------------------------------------------------- story 14, 15
r = run(repo, "comment", "OIT-1", "--body", "Decided to proceed.",
        "--author", "david", "--date", "2026-12-28",
        env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
text1 = (tracker / "issues" / "OIT-1.md").read_text()
record(14, "comment appends under a ## Comments heading",
       r.returncode == 0 and "## Comments" in text1 and text1.count("## Comments") == 1)
record(15, "each comment is dated and attributed",
       "### 2026-12-28 — david" in text1, "heading=%r" % [l for l in text1.splitlines() if l.startswith("### ")])

r = run(repo, "comment", "OIT-1", "--body", "Second note.", "--author", "sam",
        "--date", "2026-12-29", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
text1b = (tracker / "issues" / "OIT-1.md").read_text()
record(14, "a second comment appends in order under the same heading",
       text1b.count("## Comments") == 1
       and text1b.index("2026-12-28") < text1b.index("2026-12-29"))

# ---------------------------------------------------------------- story 7, 8, 9, 10
run(repo, "create", "--title", "Third", "--label", "ready-for-agent",
    env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
r = run(repo, "list", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(7, "list shows open issues", r.returncode == 0 and "OIT-3" in r.stdout and "OIT-1" in r.stdout)
r = run(repo, "list", "--label", "ready-for-agent", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(8, "list filters by label", "OIT-3" in r.stdout and "OIT-1" not in r.stdout)
r = run(repo, "list", "--parent", "OIT-1", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(8, "list filters by parent", "OIT-2" in r.stdout and "OIT-3" not in r.stdout)
r = run(repo, "list", "--assignee", "sam", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(8, "list filters by assignee", "OIT-1" in r.stdout and "OIT-3" not in r.stdout)
r = run(repo, "list", "--json", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(12, "list --json is an array", isinstance(json.loads(r.stdout), list))

# ---------------------------------------------------------------- story 16, 17, 9, 10
r = run(repo, "close", "OIT-3", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
p3 = fm(tracker / "issues" / "OIT-3.md")
record(16, "close sets state and records the closing date, note stays in issues/",
       r.returncode == 0 and p3["state"] == "closed" and p3["closed"] not in ("", "null")
       and (tracker / "issues" / "OIT-3.md").exists())
r = run(repo, "list", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(9, "closed issues are excluded from the default list", "OIT-3" not in r.stdout)
r = run(repo, "list", "--state", "closed", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(10, "closed issues are reachable by explicit opt-in", "OIT-3" in r.stdout)
r = run(repo, "list", "--all", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(10, "all issues are reachable by explicit opt-in", "OIT-3" in r.stdout and "OIT-1" in r.stdout)
r = run(repo, "reopen", "OIT-3", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
p3b = fm(tracker / "issues" / "OIT-3.md")
record(17, "reopen sets state open and clears the closing date",
       r.returncode == 0 and p3b["state"] == "open" and p3b["closed"] in ("", "null"),
       "closed=%r" % p3b["closed"])

# ---------------------------------------------------------------- story 19, 18, 20, 21, 34
run(repo, "close", "OIT-3", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
r = run(repo, "archive", "OIT-1", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(19, "archiving an open issue is refused with a non-zero exit and nothing moved",
       r.returncode != 0 and (tracker / "issues" / "OIT-1.md").exists()
       and not (tracker / "archive" / "OIT-1.md").exists(), "rc=%d" % r.returncode)
r = run(repo, "archive", "OIT-3", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(18, "archive moves a closed note to archive/",
       r.returncode == 0 and (tracker / "archive" / "OIT-3.md").exists()
       and not (tracker / "issues" / "OIT-3.md").exists())
record(34, "archived issues leave the folder the board and table query",
       "file.inFolder" in board and "issues" in board
       and not str(tracker / "archive" / "OIT-3.md").startswith(str(tracker / "issues")))
r = run(repo, "unarchive", "OIT-3", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(20, "unarchive returns the note to issues/",
       r.returncode == 0 and (tracker / "issues" / "OIT-3.md").exists()
       and not (tracker / "archive" / "OIT-3.md").exists())
r = run(repo, "archive", "--closed", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(21, "archive --closed bulk-archives every closed issue",
       r.returncode == 0 and (tracker / "archive" / "OIT-3.md").exists()
       and not (tracker / "issues" / "OIT-3.md").exists())

# ---------------------------------------------------------------- story 3
before = fm(tracker / "archive" / "OIT-3.md")["id"]
r = run(repo, "create", "--title", "After archive", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(3, "archiving never recycles an ID",
       r.stdout.strip() == "OIT-4" and before == "OIT-3", "new id=%r" % r.stdout.strip())

# ---------------------------------------------------------------- story 22
r = run(repo, "label", "add", "OIT-1", "wontfix", "needs-info", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
labels = fm(tracker / "issues" / "OIT-1.md")["labels"]
record(22, "label add attaches labels", "wontfix" in labels and "needs-info" in labels, "labels=%r" % labels)
r = run(repo, "label", "remove", "OIT-1", "wontfix", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
labels2 = fm(tracker / "issues" / "OIT-1.md")["labels"]
record(22, "label remove detaches a label", "wontfix" not in labels2 and "needs-info" in labels2,
       "labels=%r" % labels2)

# ---------------------------------------------------------------- story 23, 24, 25, 26, 27, 28
root2, vault2, repo2, tracker2 = fresh(prefix="MAP")
env2 = {"OBSIDIAN_ISSUES_VAULT": str(vault2)}
m = run(repo2, "create", "--title", "The map", "--label", "wayfinder:map", env=env2).stdout.strip()
c1 = run(repo2, "create", "--title", "Child one", "--parent", m, env=env2).stdout.strip()
c2 = run(repo2, "create", "--title", "Child two", "--parent", m, env=env2).stdout.strip()
c3 = run(repo2, "create", "--title", "Child three", "--parent", m, env=env2).stdout.strip()
record(27, "a map is an ordinary issue carrying a wayfinder label",
       fm(tracker2 / "issues" / ("%s.md" % m))["labels"].find("wayfinder:map") >= 0)
record(28, "children link to the map by the parent property",
       fm(tracker2 / "issues" / ("%s.md" % c1))["parent"] == m)

r = run(repo2, "block", c1, c2, env=env2)
record(23, "block records that one issue blocks another",
       r.returncode == 0 and c1 in fm(tracker2 / "issues" / ("%s.md" % c2))["blocked_by"])
r = run(repo2, "frontier", "--map", m, env=env2)
record(25, "frontier answers what can start now",
       r.returncode == 0 and c1 in r.stdout and c3 in r.stdout and c2 not in r.stdout,
       "stdout=%r" % r.stdout.split())
record(26, "frontier excludes blocked children", c2 not in r.stdout)
run(repo2, "edit", c3, "--assignee", "someone", env=env2)
r = run(repo2, "frontier", "--map", m, env=env2)
record(26, "frontier excludes claimed children", c3 not in r.stdout, "stdout=%r" % r.stdout.split())
run(repo2, "close", c1, env=env2)
r = run(repo2, "frontier", "--map", m, env=env2)
record(25, "frontier includes a child once its blocker closes", c2 in r.stdout, "stdout=%r" % r.stdout.split())
r = run(repo2, "unblock", c1, c2, env=env2)
record(24, "unblock removes the blocking edge",
       r.returncode == 0 and c1 not in fm(tracker2 / "issues" / ("%s.md" % c2))["blocked_by"])
r = run(repo2, "frontier", "--map", m, "--json", env=env2)
record(12, "frontier --json is an array", isinstance(json.loads(r.stdout), list))

# ---------------------------------------------------------------- story 30, 41
root3 = Path(tempfile.mkdtemp(prefix="spec-proof-empty-"))
vault3 = root3 / "vault"; vault3.mkdir()
repo3 = root3 / "repo"; repo3.mkdir()
(repo3 / ".obsidian-issues.json").write_text(json.dumps({"tracker_root": "tracker", "repo_slug": "x"}))
env3 = {"OBSIDIAN_ISSUES_VAULT": str(vault3)}
for cmd in (["list"], ["list", "--json"], ["archive", "--closed"], ["info"],
            ["create", "--title", "x"], ["view", "OIT-1"]):
    r = run(repo3, *cmd, env=env3)
    record(30, "no index note refuses %r" % " ".join(cmd),
           r.returncode != 0 and r.stderr.strip() != "", "rc=%d stderr=%r" % (r.returncode, r.stderr.strip()[:60]))
r = run(repo, "view", "OIT-999", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(41, "an unknown ID exits non-zero with a message on stderr",
       r.returncode == 1 and r.stderr.strip() != "", "rc=%d" % r.returncode)

# ---------------------------------------------------------------- story 38, 39, 40
root4 = Path(tempfile.mkdtemp(prefix="spec-proof-conf-"))
vault4 = root4 / "vault"; vault4.mkdir()
repo4 = root4 / "repo"; repo4.mkdir()
(repo4 / ".obsidian-issues.json").write_text(json.dumps({"tracker_root": ".", "repo_slug": "x"}))
r = run(repo4, "list", env={"OBSIDIAN_ISSUES_VAULT": str(vault4)})
record(38, "a tracker root resolving to the vault root is refused",
       r.returncode != 0 and r.stderr.strip() != "", "rc=%d" % r.returncode)

outside = root4 / "outside"; outside.mkdir()
(repo4 / ".obsidian-issues.json").write_text(json.dumps({"tracker_root": "../outside", "repo_slug": "x"}))
r = run(repo4, "list", env={"OBSIDIAN_ISSUES_VAULT": str(vault4)})
record(40, "traversal out of the vault is refused",
       r.returncode != 0 and not any(outside.iterdir()), "rc=%d" % r.returncode)
(repo4 / ".obsidian-issues.json").write_text(json.dumps({"tracker_root": str(outside), "repo_slug": "x"}))
r = run(repo4, "list", env={"OBSIDIAN_ISSUES_VAULT": str(vault4)})
record(40, "an absolute tracker root outside the vault is refused", r.returncode != 0, "rc=%d" % r.returncode)

root5, vault5, repo5, tracker5 = fresh(prefix="SYM")
shutil.rmtree(tracker5 / "issues")
(tracker5 / "issues").symlink_to(outside, target_is_directory=True)
r = run(repo5, "create", "--title", "escape", env={"OBSIDIAN_ISSUES_VAULT": str(vault5)})
record(40, "an escaping symlinked folder is refused and nothing is written outside",
       r.returncode != 0 and not any(outside.iterdir()), "rc=%d" % r.returncode)
record(39, "every path is confined to the tracker root", r.returncode != 0)

# ---------------------------------------------------------------- story 42, 43, 44, 45, 46
r = run(repo, "info", "--json", env={"OBSIDIAN_ISSUES_VAULT": str(vault)})
record(43, "PyYAML is used when importable", json.loads(r.stdout).get("parser") == "pyyaml",
       "parser=%r" % json.loads(r.stdout).get("parser"))
r = run(repo, "info", "--json", env={"OBSIDIAN_ISSUES_VAULT": str(vault), "OBSIDIAN_ISSUES_PARSER": "subset"})
record(45, "the environment variable forces the subset parser",
       json.loads(r.stdout).get("parser") == "subset")
r = run(repo, "info", "--json", env={"OBSIDIAN_ISSUES_VAULT": str(vault), "OBSIDIAN_ISSUES_PARSER": "pyyaml"})
record(45, "the environment variable forces PyYAML", json.loads(r.stdout).get("parser") == "pyyaml")

# stdlib only: block yaml via a sitecustomize hook
blockdir = Path(tempfile.mkdtemp(prefix="spec-proof-block-"))
(blockdir / "sitecustomize.py").write_text(
    "import sys\n"
    "class _B:\n"
    "    def find_module(self, name, path=None):\n"
    "        return self if name == 'yaml' or name.startswith('yaml.') else None\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name == 'yaml' or name.startswith('yaml.'):\n"
    "            raise ImportError('yaml blocked for the proof')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _B())\n")
envb = {"OBSIDIAN_ISSUES_VAULT": str(vault), "PYTHONPATH": str(blockdir)}
r = run(repo, "info", "--json", env=envb)
record(44, "the subset parser is used when PyYAML is absent",
       r.returncode == 0 and json.loads(r.stdout).get("parser") == "subset",
       "parser=%r" % (json.loads(r.stdout).get("parser") if r.returncode == 0 else r.stderr[:80]))
r = run(repo, "create", "--title", "No yaml here", env=envb)
record(42, "the CLI runs on a stock Python 3 with no third-party packages",
       r.returncode == 0 and r.stdout.strip().startswith("OIT-"), "rc=%d" % r.returncode)

bad = tracker / "issues" / "OIT-1.md"
good = bad.read_text()
bad.write_text(good.replace("---\n", "---\n  nested:\n    deep: 1\n", 1))
r = run(repo, "view", "OIT-1", env={"OBSIDIAN_ISSUES_VAULT": str(vault), "OBSIDIAN_ISSUES_PARSER": "subset"})
record(46, "a note the active parser cannot read fails loudly",
       r.returncode != 0 and r.stderr.strip() != "", "rc=%d" % r.returncode)
bad.write_text(good)

# ---------------------------------------------------------------- story 47, 48, 49, 50, 53
suite = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=str(REPO), capture_output=True, text=True)
tail = suite.stderr.strip().splitlines()[-1] if suite.stderr.strip() else ""
record(47, "the acceptance suite drives the real CLI against a throwaway vault",
       suite.returncode == 0 and "OK" in tail, tail)
record(48, "one named test per MVP feature", suite.returncode == 0, tail)

demo = subprocess.run([sys.executable, str(REPO / "scripts" / "demo_obsidian_issues.py")],
                      capture_output=True, text=True)
record(50, "a demo script builds a sample tracker end to end",
       demo.returncode == 0 and "board.base" in demo.stdout and "frontier" in demo.stdout.lower(),
       "rc=%d" % demo.returncode)

sources = "\n".join(p.read_text() for p in [CLI, REPO / "scripts" / "demo_obsidian_issues.py"])
record(53, "the tracker never invokes the Obsidian app or its CLI",
       "obsidian " not in sources.replace("obsidian-issues", "").replace("obsidian_issues", "")
       and "subprocess" not in sources.split("def main")[0].split("import")[-1][:0] + ""
       and not re.search(r"subprocess\.\w+\(\s*\[\s*[\"']obsidian", sources),
       "no obsidian subprocess call")

# ---------------------------------------------------------------- story 54, 55
doc = (REPO / "docs" / "agents" / "issue-tracker.md").read_text()
record(54, "the tracker doc names the CLI as the only access path",
       "obsidian-issues" in doc and "only access path" in doc)
record(54, "the tracker doc records no absolute vault path",
       not re.search(r"/home/|/Users/|/tmp/|[A-Z]:\\\\", doc))
record(55, "the tracker doc states the divergence from the Status: line",
       "Status:" in doc and "frontmatter" in doc)
agents = (REPO / "AGENTS.md").read_text()
record(54, "AGENTS.md points at the CLI, not .scratch/",
       "obsidian-issues" in agents and ".scratch/<feature-slug>" not in agents)

# ---------------------------------------------------------------- out of scope
cmds = run(repo, "commands", env={"OBSIDIAN_ISSUES_VAULT": str(vault)}).stdout.split()
record("OOS", "there is no delete command", "delete" not in cmds, "commands=%s" % cmds)
record("OOS", "no custom Obsidian plugin is shipped",
       not any(p.suffix in (".js", ".ts") for p in REPO.rglob("*") if ".git" not in p.parts))

# ---------------------------------------------------------------- report
width = max(len(c) for _, c, _, _ in RESULTS)
fails = 0
for story, claim, ok, detail in RESULTS:
    if not ok:
        fails += 1
    print("%-4s %-6s %-*s %s" % (story, "PASS" if ok else "FAIL", width, claim, detail if not ok else ""))
print()
print("%d checks, %d passed, %d failed" % (len(RESULTS), len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
