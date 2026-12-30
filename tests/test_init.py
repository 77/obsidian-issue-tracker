"""Acceptance tests for `obsidian-issues init` (ticket 01)."""

import json

from support import CONFIG_FILENAME, VaultCase


class InitCreatesTrackerLayout(VaultCase):
    def test_tracker_root_is_parent_directory_plus_default_repository_name(self):
        self.repo.rename(self.base / "repository-with-actual-name")
        self.repo = self.base / "repository-with-actual-name"
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "teams/trackers",
            "--prefix",
            "OIT",
        )

        self.assertEqual(result.returncode, 0, result)
        root = self.vault / "teams" / "trackers" / "repository-with-actual-name"
        self.assertTrue((root / "index.md").is_file())
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(
            config,
            {
                "trackers_dir": "teams/trackers",
                "repo_slug": "repository-with-actual-name",
            },
        )

    def test_init_creates_the_tracker_root_in_one_command(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(result.returncode, 0, result)
        root = self.vault / "tracker" / self.repo.name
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
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "issue_tracker",
        )

        self.assertEqual(result.returncode, 0, result)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["trackers_dir"], "tracker")
        self.assertEqual(config["repo_slug"], "issue_tracker")
        project_root = self.vault / "tracker" / "issue_tracker"
        self.assertTrue((project_root / "index.md").is_file())
        self.assertFalse((project_root / "issue_tracker").exists())
        self.assertNotIn(
            str(self.vault),
            json.dumps(config),
            "the vault's absolute path must never be committed",
        )

    def test_omitting_slug_defaults_to_repo_name_even_after_an_explicit_slug(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "issue_tracker",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(second.returncode, 0, second)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["repo_slug"], self.repo.name)
        self.assertTrue(
            (self.vault / "tracker" / "issue_tracker" / "index.md").is_file()
        )

    def test_re_running_init_with_a_new_slug_uses_a_distinct_project_root(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "issue_tracker",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--repo-slug",
            "renamed",
        )

        self.assertEqual(second.returncode, 0, second)
        config = json.loads((self.repo / CONFIG_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(config["repo_slug"], "renamed")
        self.assertTrue((self.vault / "tracker" / "issue_tracker" / "index.md").is_file())
        self.assertTrue((self.vault / "tracker" / "renamed" / "index.md").is_file())

    def test_init_gitignores_the_machine_local_override(self):
        (self.repo / ".gitignore").write_text(".scratch/\n", encoding="utf-8")

        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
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
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(first.returncode, 0, first)
        index = self.vault / "tracker" / self.repo.name / "index.md"
        index.write_text(
            index.read_text(encoding="utf-8") + "\nhand edit\n", encoding="utf-8"
        )

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(second.returncode, 0, second)
        self.assertIn("hand edit", index.read_text(encoding="utf-8"))

    def test_rerun_preserves_user_edited_views_and_issue_notes(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(first.returncode, 0, first)
        root = self.vault / "tracker" / self.repo.name
        issue = self.run_cli("create", "--title", "Keep this issue", env=self.cli_env)
        self.assertEqual(issue.returncode, 0, issue)
        issue_path = root / "issues" / (issue.stdout.strip() + ".md")
        issue_before = issue_path.read_bytes()
        index = root / "index.md"
        board = root / "board.base"
        table = root / "issues.base"
        for path in (index, board, table):
            path.write_bytes(path.read_bytes() + b"\nuser edit\n")
        edited = {path: path.read_bytes() for path in (index, board, table)}

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )

        self.assertEqual(second.returncode, 0, second)
        self.assertEqual(issue_path.read_bytes(), issue_before)
        for path, content in edited.items():
            self.assertEqual(path.read_bytes(), content)

    def test_init_refuses_a_prefix_that_disagrees_with_the_existing_index_note(self):
        first = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(first.returncode, 0, first)

        second = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OTHER",
        )

        self.assertNotEqual(second.returncode, 0, second)
        self.assertIn("OIT", second.stderr)


class ProjectsOwnIndependentTrackerRoots(VaultCase):
    def run_in_repo(self, repo, *args):
        result = self.run_cli(
            *args, cwd=repo, env={"OBSIDIAN_ISSUES_VAULT": str(self.vault)}
        )
        self.assertEqual(result.returncode, 0, result)
        return result

    def test_two_repositories_share_a_parent_but_not_tracker_data_or_id_counters(self):
        second_repo = self.base / "other-repo"
        second_repo.mkdir()
        first_root = self.vault / "teams" / "trackers" / self.repo.name
        second_root = self.vault / "teams" / "trackers" / second_repo.name

        for repo in (self.repo, second_repo):
            self.run_in_repo(
                repo,
                "init",
                "--vault",
                str(self.vault),
                "--trackers-dir",
                "teams/trackers",
                "--prefix",
                "OIT",
            )

        first_id = self.run_in_repo(self.repo, "create", "--title", "First repo")
        second_id = self.run_in_repo(second_repo, "create", "--title", "Second repo")
        self.assertEqual(first_id.stdout.strip(), "OIT-1")
        self.assertEqual(second_id.stdout.strip(), "OIT-1")

        self.run_in_repo(self.repo, "close", "OIT-1")
        self.run_in_repo(self.repo, "archive", "OIT-1")
        first_next = self.run_in_repo(self.repo, "create", "--title", "First next")
        second_list = self.run_in_repo(second_repo, "list", "--json")

        self.assertEqual(first_next.stdout.strip(), "OIT-2")
        self.assertEqual([item["id"] for item in json.loads(second_list.stdout)], ["OIT-1"])
        for root in (first_root, second_root):
            for name in (
                "index.md",
                "board.base",
                "issues.base",
                "issues",
                "archive",
                "out-of-scope",
            ):
                path = root / name
                self.assertTrue(path.exists(), path)
        self.assertTrue((first_root / "archive" / "OIT-1.md").is_file())
        self.assertTrue((second_root / "issues" / "OIT-1.md").is_file())
        self.assertFalse((second_root / "archive" / "OIT-1.md").exists())


class IndexNoteContent(VaultCase):
    def setUp(self):
        super().setUp()
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        self.index = (self.vault / "tracker" / self.repo.name / "index.md").read_text(encoding="utf-8")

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
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
        )
        self.assertEqual(result.returncode, 0, result)
        self.root = self.vault / "tracker" / self.repo.name

    def test_board_base_groups_issues_by_state(self):
        board = (self.root / "board.base").read_text(encoding="utf-8")
        self.assertIn('file.inFolder("tracker/repo/issues")', board)
        self.assertIn("type: kanban", board)
        self.assertIn("groupBy:", board)
        self.assertIn("property: note.state", board)

    def test_issues_base_is_a_table_of_open_issues(self):
        table = (self.root / "issues.base").read_text(encoding="utf-8")
        self.assertIn('file.inFolder("tracker/repo/issues")', table)
        self.assertIn('note.state == "open"', table)
        self.assertIn("type: table", table)

    def test_base_files_are_plain_yaml_with_no_plugin_dependency(self):
        for name in ("board.base", "issues.base"):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith("filters:\n"), name)
            self.assertIn("views:\n", text)
            self.assertNotIn("dataview", text.lower(), name)
