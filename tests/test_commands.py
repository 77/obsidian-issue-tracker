"""Acceptance tests for the CLI's command table (ticket 01)."""

from support import VaultCase


class ExitCodesAreMeaningful(VaultCase):
    """Not-found is 1 and refusal is 2, so a regression collapsing them fails."""

    NOT_FOUND = 1
    REFUSED = 2

    def setUp(self):
        super().setUp()
        self.init_tracker()
        created = self.run_cli("create", "--title", "Live work", env=self.cli_env)
        self.assertEqual(created.returncode, 0, created)

    def test_an_unknown_id_exits_one(self):
        for argv in (
            ("view", "OIT-99"),
            ("close", "OIT-99"),
            ("archive", "OIT-99"),
            ("unarchive", "OIT-99"),
        ):
            with self.subTest(command=argv[0]):
                result = self.run_cli(*argv, env=self.cli_env)

                self.assertEqual(result.returncode, self.NOT_FOUND, result)
                self.assertEqual(result.stdout, "")
                self.assertIn("OIT-99", result.stderr)

    def test_a_missing_index_note_exits_one(self):
        self.write_config(tracker_root="empty")
        (self.vault / "empty").mkdir()

        result = self.run_cli("list", env=self.cli_env)

        self.assertEqual(result.returncode, self.NOT_FOUND, result)
        self.assertIn("index note", result.stderr)

    def test_a_refusal_exits_two(self):
        cases = {
            "archive an open issue": ("archive", "OIT-1"),
            "block an issue with itself": ("block", "OIT-1", "OIT-1"),
            "edit with no changes": ("edit", "OIT-1"),
            "create with no title": ("create", "--title", "   "),
        }
        for name, argv in cases.items():
            with self.subTest(case=name):
                result = self.run_cli(*argv, env=self.cli_env)

                self.assertEqual(result.returncode, self.REFUSED, result)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.strip(), "a refusal must explain itself")

    def test_reopening_an_archived_issue_exits_two(self):
        self.run_cli("close", "OIT-1", env=self.cli_env)
        self.run_cli("archive", "OIT-1", env=self.cli_env)

        result = self.run_cli("reopen", "OIT-1", env=self.cli_env)

        self.assertEqual(result.returncode, self.REFUSED, result)


class CommandTable(VaultCase):
    def test_commands_lists_the_registered_commands_one_per_line(self):
        result = self.run_cli("commands")

        self.assertEqual(result.returncode, 0, result)
        # One command per line: two-word commands such as `label add` stay whole.
        names = result.stdout.splitlines()
        self.assertIn("init", names)
        self.assertIn("info", names)
        self.assertEqual(names, sorted(names), "the table must be listed in a stable order")

    def test_commands_needs_no_tracker_to_run(self):
        result = self.run_cli("commands", cwd=self.base)

        self.assertEqual(result.returncode, 0, result)
        self.assertIn("init", result.stdout.splitlines())

    def test_an_unknown_command_is_refused(self):
        result = self.run_cli("frobnicate")

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("frobnicate", result.stderr)

    def test_no_command_is_refused(self):
        result = self.run_cli()

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("command", result.stderr)
