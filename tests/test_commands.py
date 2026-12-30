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
        self.write_config(trackers_dir="empty")
        (self.vault / "empty" / "repo").mkdir(parents=True)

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


class EveryTrackerCommandRefusesAFolderWithNoIndexNote(VaultCase):
    COMMANDS = {
        "archive": ["archive", "OIT-1"],
        "archive --closed": ["archive", "--closed"],
        "block": ["block", "OIT-1", "OIT-2"],
        "close": ["close", "OIT-1"],
        "comment": ["comment", "OIT-1", "--body", "a comment"],
        "create": ["create", "--title", "an issue"],
        "edit": ["edit", "OIT-1", "--title", "a title"],
        "frontier": ["frontier", "--parent", "OIT-1"],
        "info": ["info", "--json"],
        "label add": ["label", "add", "OIT-1", "a-label"],
        "label remove": ["label", "remove", "OIT-1", "a-label"],
        "list": ["list"],
        "list --json": ["list", "--json"],
        "reopen": ["reopen", "OIT-1"],
        "unarchive": ["unarchive", "OIT-1"],
        "unblock": ["unblock", "OIT-1", "OIT-2"],
        "view": ["view", "OIT-1"],
    }

    def setUp(self):
        super().setUp()
        self.write_config(trackers_dir="tracker")
        (self.vault / "tracker" / "repo").mkdir(parents=True)

    def test_every_tracker_command_refuses_a_folder_with_no_index_note(self):
        before = self.snapshot(self.vault)

        for name, argv in sorted(self.COMMANDS.items()):
            with self.subTest(command=name):
                result = self.run_cli(*argv, env=self.cli_env)

                self.assertEqual(result.returncode, 1, result)
                self.assertEqual(result.stdout, "", result)
                self.assertTrue(result.stderr.strip(), "a refusal must explain itself")
                self.assertEqual(
                    self.snapshot(self.vault), before, "nothing may be written"
                )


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
