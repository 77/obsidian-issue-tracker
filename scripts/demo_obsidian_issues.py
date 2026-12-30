#!/usr/bin/env python3
"""Build a sample obsidian-issues tracker end to end in a temporary vault.

Run it with `python3 scripts/demo_obsidian_issues.py`, then open the printed
vault folder in Obsidian: `board.base` renders the board and `issues.base` the
table. Nothing here is mocked; every step shells out to the real CLI, so the
demo doubles as a smoke test of the commands it drives: `init`, `create`,
`comment`, `close`, `archive`, `frontier`, and `list`. The rest of the command
surface is covered by the acceptance suite, not by this script.

Standard library only.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "setup-obsidian-issue-tracker" / "scripts" / "obsidian_issues.py"
PROGRAM = "obsidian-issues"
AUTHOR = "demo"


def environment(vault):
    """A clean environment pointed at the demo vault, with a fixed comment author."""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("OBSIDIAN_ISSUES_")
    }
    env["OBSIDIAN_ISSUES_VAULT"] = str(vault)
    env["OBSIDIAN_ISSUES_AUTHOR"] = AUTHOR
    return env


class Transcript:
    """Echo each CLI invocation and its output, and stop at the first failure."""

    def __init__(self, stream):
        self.stream = stream

    def step(self, argv, cwd, env):
        self.stream.write("$ %s %s\n" % (PROGRAM, " ".join(argv)))
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), *argv],
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
        )
        for line in completed.stdout.splitlines():
            self.stream.write("    %s\n" % line)
        if completed.returncode != 0:
            self.stream.flush()
            sys.stderr.write(completed.stderr)
            raise SystemExit(
                "demo step failed with exit %d: %s %s"
                % (completed.returncode, PROGRAM, " ".join(argv))
            )
        return completed.stdout.strip()


def build(transcript, vault, repo, trackers_dir, prefix):
    """Run the demo, returning the IDs it created."""
    env = environment(vault)

    transcript.step(
        [
            "init",
            "--vault",
            str(vault),
            "--trackers-dir",
            trackers_dir,
            "--prefix",
            prefix,
            "--repo-slug",
            "demo-obsidian-issues",
        ],
        repo,
        env,
    )

    map_id = transcript.step(
        [
            "create",
            "--title",
            "Ship the demo tracker",
            "--label",
            "wayfinder:map",
            "--body",
            "The destination: one set of files a human opens in Obsidian and an "
            "agent drives from the command line.",
        ],
        repo,
        env,
    )

    sweep_id = transcript.step(
        [
            "create",
            "--title",
            "Prove confinement for every command",
            "--parent",
            map_id,
            "--label",
            "ready-for-agent",
            "--body",
            "Drive every command from the command table with an escaping path.",
        ],
        repo,
        env,
    )

    doc_id = transcript.step(
        [
            "create",
            "--title",
            "Rewrite the tracker doc",
            "--parent",
            map_id,
            "--label",
            "ready-for-agent",
            "--blocked-by",
            sweep_id,
            "--body",
            "Name the CLI as the only access path and drop the `Status:` line.",
        ],
        repo,
        env,
    )

    claimed_id = transcript.step(
        [
            "create",
            "--title",
            "Record the demo run",
            "--parent",
            map_id,
            "--label",
            "needs-triage",
            "--assignee",
            AUTHOR,
            "--body",
            "Held by a session already, so the frontier leaves it out.",
        ],
        repo,
        env,
    )

    transcript.step(
        [
            "comment",
            sweep_id,
            "--body",
            "Swept every command from the command table: each escape exits "
            "non-zero and writes nothing.",
            "--date",
            "2026-12-28",
        ],
        repo,
        env,
    )

    transcript.step(["close", sweep_id], repo, env)
    transcript.step(["archive", sweep_id], repo, env)

    transcript.step(["frontier", "--parent", map_id], repo, env)
    transcript.step(["list"], repo, env)
    transcript.step(["list", "--state", "all"], repo, env)

    return {
        "map": map_id,
        "sweep": sweep_id,
        "doc": doc_id,
        "claimed": claimed_id,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="demo_obsidian_issues",
        description="Build a sample obsidian-issues tracker in a temporary vault.",
    )
    parser.add_argument(
        "--vault", help="vault folder to build in (default: a fresh temporary folder)"
    )
    parser.add_argument(
        "--trackers-dir",
        default="trackers",
        help="parent directory for project trackers inside the vault (default: trackers)",
    )
    parser.add_argument(
        "--prefix", default="DEMO", help="issue ID prefix (default: DEMO)"
    )
    parser.add_argument(
        "--repo-root",
        help="folder holding the tracker config (default: a fresh temporary folder)",
    )
    args = parser.parse_args(argv)

    scratch = None
    if args.vault:
        vault = Path(args.vault).expanduser().resolve()
    else:
        scratch = Path(tempfile.mkdtemp(prefix="obsidian-issues-demo-"))
        vault = scratch / "vault"
    vault.mkdir(parents=True, exist_ok=True)

    if args.repo_root:
        repo = Path(args.repo_root).expanduser().resolve()
    elif scratch is not None:
        repo = scratch / "repo"
    else:
        repo = Path(tempfile.mkdtemp(prefix="obsidian-issues-demo-repo-"))
    repo.mkdir(parents=True, exist_ok=True)

    transcript = Transcript(sys.stdout)
    ids = build(transcript, vault, repo, args.trackers_dir, args.prefix)

    repo_slug = "demo-obsidian-issues"
    tracker_root = (Path(args.trackers_dir) / repo_slug).as_posix()
    sys.stdout.write(
        "\nDemo tracker built.\n"
        "\n"
        "  vault:        %s\n"
        "  tracker root: %s\n"
        "  config:       %s\n"
        "  map:          %s\n"
        "  frontier:     %s\n"
        "\n"
        "Open the vault folder in Obsidian, then select %s/%s for the board or\n"
        "%s/%s for the table. Both are core Bases files: no community plugin\n"
        "is needed, and the archived issue stays out of both views.\n"
        % (
            vault,
            tracker_root,
            repo / ".obsidian-issues.json",
            ids["map"],
            ids["doc"],
            tracker_root,
            "board.base",
            tracker_root,
            "issues.base",
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
