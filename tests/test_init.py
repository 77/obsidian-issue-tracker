"""Acceptance tests for `obsidian-issues init` (ticket 01)."""

import json

from support import CONFIG_FILENAME, VaultCase


class InitCreatesTrackerLayout(VaultCase):
    def test_init_creates_the_tracker_root_in_one_command(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(result.returncode, 0, result)
        root = self.vault / "tracker"
        self.assertTrue(root.is_dir(), "tracker root was not created")
        self.assertTrue((root / "issues").is_dir())
        self.assertTrue((root / "archive").is_dir())
        self.assertTrue((root / "out-of-scope").is_dir())
        self.assertTrue((root / "index.md").is_file())
        self.assertTrue((root / "board.base").is_file())
        self.assertTrue((root / "issues.base").is_file())

    def test_init_records_the_tracker_in_the_committed_config_file(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "obsidian/issue_tracker",
        )

        self.assertEqual(result.returncode, 0, result)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["tracker_root"], "tracker")
        self.assertEqual(config["repo_slug"], "obsidian/issue_tracker")
        self.assertNotIn(
            str(self.vault),
            json.dumps(config),
            "the vault's absolute path must never be committed",
        )

    def test_re_running_init_without_the_slug_keeps_the_recorded_one(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "obsidian/issue_tracker",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(second.returncode, 0, second)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["repo_slug"], "obsidian/issue_tracker")

    def test_re_running_init_with_a_new_slug_replaces_the_recorded_one(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "obsidian/issue_tracker",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "obsidian/renamed",
        )

        self.assertEqual(second.returncode, 0, second)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["repo_slug"], "obsidian/renamed")

    def test_init_gitignores_the_machine_local_override(self):
        (self.repo / ".gitignore").write_text(".scratch/\n", encoding="utf-8")

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(result.returncode, 0, result)
        ignored = (self.repo / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".obsidian-issues.local.json", ignored)

    def test_init_is_idempotent_and_never_clobbers_the_index_note(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(first.returncode, 0, first)
        index = self.vault / "tracker" / "index.md"
        index.write_text(index.read_text(encoding="utf-8") + "\nhand edit\n", encoding="utf-8")

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(second.returncode, 0, second)
        self.assertIn("hand edit", index.read_text(encoding="utf-8"))

    def test_init_refuses_a_prefix_that_disagrees_with_the_existing_index_note(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OTHER",
        )

        self.assertNotEqual(second.returncode, 0, second)
        self.assertIn("OIT", second.stderr)


class IndexNoteContent(VaultCase):
    def setUp(self):
        super().setUp()
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        self.index = (self.vault / "tracker" / "index.md").read_text(encoding="utf-8")

    def test_index_note_records_the_prefix_in_frontmatter(self):
        self.assertTrue(self.index.startswith("---\n"), self.index)
        self.assertIn("prefix: OIT", self.index)

    def test_index_note_holds_empty_ordered_lists_for_open_and_archived(self):
        self.assertIn("## Open", self.index)
        self.assertIn("## Archived", self.index)
        list_items = [
            line
            for line in self.index.splitlines()
            if line[:1].isdigit() and ". " in line
        ]
        self.assertEqual(list_items, [], "the lists must start empty")

    def test_index_note_records_no_archived_property(self):
        frontmatter = self.index.split("---\n", 2)[1]
        keys = [
            line.split(":", 1)[0]
            for line in frontmatter.splitlines()
            if line and not line.startswith("- ")
        ]

        self.assertNotIn("archived", keys)


class ShippedBaseFiles(VaultCase):
    def setUp(self):
        super().setUp()
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        self.root = self.vault / "tracker"

    def test_board_base_groups_issues_by_state(self):
        board = (self.root / "board.base").read_text(encoding="utf-8")
        self.assertIn('file.inFolder("tracker/issues")', board)
        self.assertIn("type: kanban", board)
        self.assertIn("groupBy:", board)
        self.assertIn("property: note.state", board)

    def test_issues_base_is_a_table_of_open_issues(self):
        table = (self.root / "issues.base").read_text(encoding="utf-8")
        self.assertIn('file.inFolder("tracker/issues")', table)
        self.assertIn('note.state == "open"', table)
        self.assertIn("type: table", table)

    def test_base_files_are_plain_yaml_with_no_plugin_dependency(self):
        for name in ("board.base", "issues.base"):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith("filters:\n"), name)
            self.assertIn("views:\n", text)
            self.assertNotIn("dataview", text.lower(), name)
