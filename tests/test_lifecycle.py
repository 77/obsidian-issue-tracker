"""Acceptance tests for `close`, `reopen`, `label add`, and `label remove` (ticket 04)."""

import datetime
import json
import re

from support import VaultCase

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class LifecycleCase(VaultCase):
    """A tracker with one issue, plus helpers shared by the lifecycle tests."""

    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def make(self, title, labels=(), body=""):
        args = ["create", "--title", title]
        for label in labels:
            args += ["--label", label]
        if body:
            args += ["--body", body]
        result = self.run_cli(*args, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)

    def index_sections(self):
        text = (self.root / "index.md").read_text(encoding="utf-8")
        open_section = text.split("## Open", 1)[1].split("## Archived", 1)[0]
        archived_section = text.split("## Archived", 1)[1]
        return open_section, archived_section

    def assert_iso_date(self, value):
        self.assertIsInstance(value, str, value)
        self.assertRegex(value, ISO_DATE)
        parsed = datetime.date.fromisoformat(value)
        today = datetime.date.today()
        self.assertLessEqual(abs((today - parsed).days), 1, value)


class CloseLeavesTheNoteInPlace(LifecycleCase):
    def test_close_sets_state_and_records_the_closing_date(self):
        issue_id = self.make("Finished work")

        result = self.run_cli("close", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), issue_id)
        issue = self.view(issue_id)
        self.assertEqual(issue["state"], "closed")
        self.assert_iso_date(issue["closed"])

    def test_close_leaves_the_note_in_the_issues_folder(self):
        issue_id = self.make("Finished work")

        result = self.run_cli("close", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertTrue((self.root / "issues" / ("%s.md" % issue_id)).is_file())
        self.assertFalse((self.root / "archive" / ("%s.md" % issue_id)).exists())
        self.assertEqual(self.view(issue_id)["path"], "issues/%s.md" % issue_id)

    def test_close_keeps_the_body_and_the_comments(self):
        issue_id = self.make("Finished work", body="The body explains the work.")
        note = self.root / "issues" / ("%s.md" % issue_id)
        note.write_text(
            note.read_text(encoding="utf-8")
            + "\n### 2026-12-28 \u2014 david\n\nA decision recorded on the issue.\n",
            encoding="utf-8",
        )

        result = self.run_cli("close", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issue = self.view(issue_id)
        self.assertEqual(issue["body"], "The body explains the work.")
        self.assertEqual(len(issue["comments"]), 1)
        self.assertEqual(
            issue["comments"][0]["body"], "A decision recorded on the issue."
        )

    def test_close_drops_the_issue_from_the_index_open_list(self):
        first = self.make("First thing")
        second = self.make("Second thing")

        result = self.run_cli("close", first, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        open_section, archived_section = self.index_sections()
        self.assertNotIn("[[%s]]" % first, open_section)
        self.assertIn("1. [[%s]] \u2014 Second thing" % second, open_section)
        self.assertNotIn("[[%s]]" % first, archived_section)

    def test_closing_an_already_closed_issue_keeps_its_closing_date(self):
        issue_id = self.make("Finished work")
        self.run_cli("close", issue_id, env=self.cli_env)
        first_close = self.view(issue_id)["closed"]

        result = self.run_cli("close", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view(issue_id)["closed"], first_close)


class ClosedIssuesLeaveTheDefaultList(LifecycleCase):
    def test_a_closed_issue_disappears_from_the_default_list(self):
        issue_id = self.make("Finished work")
        self.make("Live work")

        result = self.run_cli("close", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        listing = self.run_cli("list", env=self.cli_env)
        self.assertEqual(listing.returncode, 0, listing)
        self.assertNotIn(issue_id, listing.stdout)
        self.assertIn("Live work", listing.stdout)

    def test_the_closed_issue_is_still_reachable_by_state(self):
        issue_id = self.make("Finished work")

        self.run_cli("close", issue_id, env=self.cli_env)
        listing = self.run_cli("list", "--state", "closed", env=self.cli_env)

        self.assertEqual(listing.returncode, 0, listing)
        self.assertIn(issue_id, listing.stdout)


class ReopenReturnsItToOpen(LifecycleCase):
    def test_reopen_sets_state_open_and_clears_the_closing_date(self):
        issue_id = self.make("Finished work")
        self.run_cli("close", issue_id, env=self.cli_env)

        result = self.run_cli("reopen", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), issue_id)
        issue = self.view(issue_id)
        self.assertEqual(issue["state"], "open")
        self.assertIsNone(issue["closed"])

    def test_reopened_issue_returns_to_the_default_list_and_the_index(self):
        issue_id = self.make("Finished work")
        self.run_cli("close", issue_id, env=self.cli_env)

        result = self.run_cli("reopen", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        listing = self.run_cli("list", env=self.cli_env)
        self.assertIn(issue_id, listing.stdout)
        open_section, _archived = self.index_sections()
        self.assertIn("[[%s]]" % issue_id, open_section)

    def test_reopen_keeps_the_body_and_the_comments(self):
        issue_id = self.make("Finished work", body="The body explains the work.")
        note = self.root / "issues" / ("%s.md" % issue_id)
        note.write_text(
            note.read_text(encoding="utf-8")
            + "\n### 2026-12-28 \u2014 david\n\nA decision recorded on the issue.\n",
            encoding="utf-8",
        )
        self.run_cli("close", issue_id, env=self.cli_env)

        result = self.run_cli("reopen", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        issue = self.view(issue_id)
        self.assertEqual(issue["body"], "The body explains the work.")
        self.assertEqual(len(issue["comments"]), 1)


class ReopenRefusesAnArchivedIssue(LifecycleCase):
    """Reopening an archived note in place would desync the index from `list`."""

    def setUp(self):
        super().setUp()
        self.issue_id = self.make("Finished work")
        self.run_cli("close", self.issue_id, env=self.cli_env)
        archived = self.run_cli("archive", self.issue_id, env=self.cli_env)
        self.assertEqual(archived.returncode, 0, archived)

    def test_reopen_of_an_archived_issue_is_refused(self):
        before = self.snapshot(self.root)

        result = self.run_cli("reopen", self.issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("unarchive", result.stderr)
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")
        self.assertTrue(
            (self.root / "archive" / ("%s.md" % self.issue_id)).is_file(),
            "the note must stay where it is",
        )

    def test_the_refusal_leaves_the_index_and_list_agreeing(self):
        refused = self.run_cli("reopen", self.issue_id, env=self.cli_env)
        self.assertEqual(refused.returncode, 2, refused)

        _open_section, archived_section = self.index_sections()
        listing = self.run_cli("list", "--state", "all", env=self.cli_env)

        self.assertEqual(listing.returncode, 0, listing)
        self.assertIn("[[%s]]" % self.issue_id, archived_section)
        self.assertIn(self.issue_id, listing.stdout)
        self.assertEqual(self.view(self.issue_id)["state"], "closed")


class LabelAddAppendsWithoutDuplicating(LifecycleCase):
    def test_label_add_appends_to_the_existing_labels(self):
        issue_id = self.make("Triage me", labels=["needs-triage"])

        result = self.run_cli(
            "label", "add", issue_id, "ready-for-agent", env=self.cli_env
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), issue_id)
        self.assertEqual(
            self.view(issue_id)["labels"], ["needs-triage", "ready-for-agent"]
        )

    def test_label_add_does_not_duplicate_a_label_already_present(self):
        issue_id = self.make("Triage me", labels=["needs-triage"])

        result = self.run_cli("label", "add", issue_id, "needs-triage", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view(issue_id)["labels"], ["needs-triage"])

    def test_label_add_takes_several_labels_and_skips_the_repeats(self):
        issue_id = self.make("Triage me", labels=["needs-triage"])

        result = self.run_cli(
            "label",
            "add",
            issue_id,
            "ready-for-human",
            "needs-triage",
            "ready-for-human",
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(
            self.view(issue_id)["labels"], ["needs-triage", "ready-for-human"]
        )

    def test_label_add_shows_up_in_a_label_filtered_list(self):
        issue_id = self.make("Triage me")

        self.run_cli("label", "add", issue_id, "ready-for-agent", env=self.cli_env)
        listing = self.run_cli("list", "--label", "ready-for-agent", env=self.cli_env)

        self.assertEqual(listing.returncode, 0, listing)
        self.assertIn(issue_id, listing.stdout)


class LabelRemoveRemovesAndForgivesAbsence(LifecycleCase):
    def test_label_remove_removes_the_label(self):
        issue_id = self.make("Triage me", labels=["needs-triage", "ready-for-agent"])

        result = self.run_cli("label", "remove", issue_id, "needs-triage", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), issue_id)
        self.assertEqual(self.view(issue_id)["labels"], ["ready-for-agent"])

    def test_label_remove_is_a_no_op_when_the_label_is_absent(self):
        issue_id = self.make("Triage me", labels=["needs-triage"])
        before = self.snapshot(self.root)

        result = self.run_cli("label", "remove", issue_id, "wontfix", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), issue_id)
        self.assertEqual(self.view(issue_id)["labels"], ["needs-triage"])
        self.assertEqual(self.snapshot(self.root), before, "a no-op must write nothing")

    def test_label_remove_of_the_last_label_leaves_an_empty_list(self):
        issue_id = self.make("Triage me", labels=["needs-triage"])

        result = self.run_cli("label", "remove", issue_id, "needs-triage", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(self.view(issue_id)["labels"], [])


class UnknownIdWritesNothing(LifecycleCase):
    def assert_refused_and_untouched(self, result, issue_id):
        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn(issue_id, result.stderr)

    def test_close_of_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("close", "OIT-99", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_reopen_of_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("reopen", "OIT-99", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_label_add_on_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("label", "add", "OIT-99", "wontfix", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_label_remove_on_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("label", "remove", "OIT-99", "wontfix", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")

    def test_an_empty_label_is_refused(self):
        issue_id = self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("label", "add", issue_id, "   ", env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be written")


class LifecycleCommandsAreRegistered(LifecycleCase):
    def test_the_command_table_lists_the_lifecycle_commands(self):
        result = self.run_cli("commands")

        self.assertEqual(result.returncode, 0, result)
        names = result.stdout.splitlines()
        for name in ("close", "reopen", "label add", "label remove"):
            self.assertIn(name, names)
        self.assertEqual(names, sorted(names), "the table must be listed in a stable order")
