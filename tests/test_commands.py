"""Acceptance tests for the CLI's command table (ticket 01)."""

from support import VaultCase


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
