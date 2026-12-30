"""Acceptance tests for the demo script (ticket 08).

The demo is driven as a subprocess against a throwaway vault, exactly like the
CLI itself, so the suite observes only what a human opening the vault would see.
"""

import json
import subprocess
from pathlib import Path

from support import PYTHON, CliResult, VaultCase

DEMO = Path(__file__).resolve().parent.parent / "scripts" / "demo_obsidian_issues.py"


class DemoBuildsASampleTracker(VaultCase):
    def setUp(self):
        super().setUp()
        completed = subprocess.run(
            [PYTHON, str(DEMO), "--vault", str(self.vault), "--repo-root", str(self.repo)],
            cwd=str(self.repo),
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.result = CliResult(completed)
        self.assertEqual(self.result.returncode, 0, self.result)
        self.root = self.vault / "trackers" / "demo-obsidian-issues"

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)

    def test_the_demo_builds_a_complete_tracker_layout(self):
        self.assertTrue(self.root.is_dir(), "the demo created no tracker root")
        for name in ("index.md", "board.base", "issues.base"):
            self.assertTrue((self.root / name).is_file(), name)
        for name in ("issues", "archive", "out-of-scope"):
            self.assertTrue((self.root / name).is_dir(), name)

    def test_the_demo_creates_issues_with_labels_a_parent_and_blockers(self):
        blocked = self.view("DEMO-3")

        self.assertEqual(blocked["parent"], "DEMO-1")
        self.assertEqual(blocked["blocked_by"], ["DEMO-2"])
        self.assertIn("ready-for-agent", blocked["labels"])

    def test_the_demo_appends_a_dated_attributed_comment(self):
        commented = self.view("DEMO-2")

        self.assertTrue(commented["comments"], "the demo appended no comment")
        self.assertEqual(commented["comments"][0]["author"], "demo")
        self.assertRegex(commented["comments"][0]["date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_the_demo_closes_and_archives_an_issue(self):
        archived = self.view("DEMO-2")

        self.assertEqual(archived["state"], "closed")
        self.assertEqual(archived["path"], "archive/DEMO-2.md")
        self.assertTrue((self.root / "archive" / "DEMO-2.md").is_file())
        self.assertFalse((self.root / "issues" / "DEMO-2.md").exists())

    def test_the_demo_answers_the_frontier_query(self):
        result = self.run_cli(
            "frontier", "--parent", "DEMO-1", "--json", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        frontier = [issue["id"] for issue in json.loads(result.stdout)]
        self.assertEqual(frontier, ["DEMO-3"])

    def test_the_demo_reports_where_the_vault_is(self):
        self.assertIn(str(self.vault), self.result.stdout)
        self.assertIn("board.base", self.result.stdout)
        self.assertIn("issues.base", self.result.stdout)

    def test_the_demo_records_no_absolute_vault_path_in_the_tracker(self):
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn(
                str(self.vault),
                text,
                "%s records the vault's absolute path" % path.name,
            )
