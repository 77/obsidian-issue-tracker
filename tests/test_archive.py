"""Acceptance tests for `archive` and `unarchive` (ticket 05, ADR 0005)."""

import json
import os
import re

from support import VaultCase

FOLDER_FILTER = re.compile(r'file\.inFolder\("([^"]+)"\)')


class ArchiveCase(VaultCase):
    """A tracker plus the helpers every archive test needs."""

    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def make(self, title, body=""):
        args = ["create", "--title", title]
        if body:
            args += ["--body", body]
        result = self.run_cli(*args, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def close(self, issue_id):
        result = self.run_cli("close", issue_id, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)

    def note(self, dirname, issue_id):
        return self.root / dirname / ("%s.md" % issue_id)

    def index_sections(self):
        text = (self.root / "index.md").read_text(encoding="utf-8")
        open_section = text.split("## Open", 1)[1].split("## Archived", 1)[0]
        archived_section = text.split("## Archived", 1)[1]
        return open_section, archived_section


class ArchiveRefusesAnOpenIssue(ArchiveCase):
    def test_archive_refuses_an_open_issue_and_moves_nothing(self):
        issue_id = self.make("Still in flight")
        before = self.snapshot(self.root)

        result = self.run_cli("archive", issue_id, env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn(issue_id, result.stderr)
        self.assertIn("close", result.stderr)
        self.assertEqual(self.snapshot(self.root), before, "nothing may be moved")
        self.assertTrue(self.note("issues", issue_id).is_file())
        self.assertFalse(self.note("archive", issue_id).exists())


class ArchiveClosedSweepsEveryClosedIssue(ArchiveCase):
    def test_archive_closed_moves_every_closed_issue_in_one_invocation(self):
        first = self.make("First finished")
        second = self.make("Second finished")
        live = self.make("Still in flight")
        self.close(first)
        self.close(second)

        result = self.run_cli("archive", "--closed", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(
            result.stdout.splitlines(),
            ["archive/%s.md" % first, "archive/%s.md" % second],
        )
        for issue_id in (first, second):
            self.assertFalse(self.note("issues", issue_id).exists())
            self.assertTrue(self.note("archive", issue_id).is_file())
        self.assertTrue(self.note("issues", live).is_file())
        self.assertFalse(self.note("archive", live).exists())

    def test_archive_closed_with_nothing_closed_writes_nothing(self):
        self.make("Still in flight")
        before = self.snapshot(self.root)

        result = self.run_cli("archive", "--closed", env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertEqual(self.snapshot(self.root), before, "a no-op must write nothing")


class UnarchiveReturnsTheNoteToIssues(ArchiveCase):
    def test_unarchive_moves_the_note_back_and_reports_the_new_path(self):
        issue_id = self.make("Finished work", body="The body explains the work.")
        self.close(issue_id)
        self.run_cli("archive", issue_id, env=self.cli_env)

        result = self.run_cli("unarchive", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "issues/%s.md" % issue_id)
        self.assertTrue(self.note("issues", issue_id).is_file())
        self.assertFalse(self.note("archive", issue_id).exists())
        issue = self.view(issue_id)
        self.assertEqual(issue["path"], "issues/%s.md" % issue_id)
        self.assertEqual(issue["state"], "closed")
        self.assertEqual(issue["body"], "The body explains the work.")

    def test_unarchiving_an_issue_already_in_issues_is_a_no_op(self):
        issue_id = self.make("Finished work")
        self.close(issue_id)
        before = self.snapshot(self.root)

        result = self.run_cli("unarchive", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "issues/%s.md" % issue_id)
        self.assertEqual(self.snapshot(self.root), before, "a no-op must write nothing")


class AnArchivedIssueKeepsItsId(ArchiveCase):
    def test_archiving_does_not_renumber_the_issue_or_recycle_its_number(self):
        first = self.make("Finished work")
        self.close(first)
        self.run_cli("archive", first, env=self.cli_env)

        created = self.run_cli("create", "--title", "After the archive", env=self.cli_env)

        self.assertEqual(created.returncode, 0, created)
        self.assertEqual(created.stdout.strip(), "OIT-2")
        issue = self.view(first)
        self.assertEqual(issue["id"], first)
        self.assertEqual(issue["path"], "archive/%s.md" % first)
        self.assertTrue(self.note("archive", first).is_file())


class TheIndexListsFollowTheMove(ArchiveCase):
    def test_archive_moves_the_issue_from_the_open_list_to_the_archived_list(self):
        issue_id = self.make("Finished work")
        self.close(issue_id)

        result = self.run_cli("archive", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        open_section, archived_section = self.index_sections()
        self.assertNotIn("[[%s]]" % issue_id, open_section)
        self.assertIn("1. [[%s]] \u2014 Finished work" % issue_id, archived_section)

    def test_unarchive_takes_the_issue_out_of_the_archived_list(self):
        issue_id = self.make("Finished work")
        self.close(issue_id)
        self.run_cli("archive", issue_id, env=self.cli_env)

        result = self.run_cli("unarchive", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        _open_section, archived_section = self.index_sections()
        self.assertNotIn("[[%s]]" % issue_id, archived_section)

        reopened = self.run_cli("reopen", issue_id, env=self.cli_env)
        self.assertEqual(reopened.returncode, 0, reopened)
        open_section, archived_section = self.index_sections()
        self.assertIn("[[%s]]" % issue_id, open_section)
        self.assertNotIn("[[%s]]" % issue_id, archived_section)


class ArchivedIssuesLeaveTheViews(ArchiveCase):
    def test_the_board_and_table_query_a_folder_the_archived_note_is_not_in(self):
        issue_id = self.make("Finished work")
        self.close(issue_id)
        self.run_cli("archive", issue_id, env=self.cli_env)
        archived_path = "tracker/repo/archive/%s.md" % issue_id
        self.assertTrue((self.vault / archived_path).is_file())

        for name in ("board.base", "issues.base"):
            text = (self.root / name).read_text(encoding="utf-8")
            folders = FOLDER_FILTER.findall(text)
            self.assertTrue(folders, "%s must filter on a folder" % name)
            for folder in folders:
                self.assertFalse(
                    archived_path == folder or archived_path.startswith(folder + "/"),
                    "%s must not reach the archived note %s" % (name, archived_path),
                )


class UnknownIdMovesNothing(ArchiveCase):
    def assert_refused_and_untouched(self, result, issue_id):
        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, "")
        self.assertIn(issue_id, result.stderr)

    def test_archiving_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("archive", "OIT-99", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be moved")

    def test_unarchiving_an_unknown_id_is_refused(self):
        self.make("Live work")
        before = self.snapshot(self.root)

        result = self.run_cli("unarchive", "OIT-99", env=self.cli_env)

        self.assert_refused_and_untouched(result, "OIT-99")
        self.assertEqual(self.snapshot(self.root), before, "nothing may be moved")


class AMoveNeverFollowsASymlinkOutOfTheRoot(ArchiveCase):
    def test_archiving_through_a_symlinked_archive_folder_is_refused(self):
        issue_id = self.make("Finished work")
        self.close(issue_id)
        outside = self.base / "outside"
        outside.mkdir()
        (self.root / "archive").rmdir()
        os.symlink(outside, self.root / "archive")
        before = self.snapshot(outside)

        result = self.run_cli("archive", issue_id, env=self.cli_env)

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("outside the tracker root", result.stderr)
        self.assertEqual(self.snapshot(outside), before, "nothing may be written outside")
        self.assertTrue(self.note("issues", issue_id).is_file())


class ArchiveCommandsAreRegistered(ArchiveCase):
    def test_the_command_table_lists_archive_and_unarchive(self):
        result = self.run_cli("commands")

        self.assertEqual(result.returncode, 0, result)
        names = result.stdout.splitlines()
        for name in ("archive", "unarchive"):
            self.assertIn(name, names)
        self.assertEqual(names, sorted(names), "the table must be listed in a stable order")


class ArchiveClosedRequiresAnIndexNote(VaultCase):
    """`archive --closed` sweeps the tracker, so it refuses a folder that is not one."""

    def setUp(self):
        super().setUp()
        self.write_config(trackers_dir="tracker")
        (self.vault / "tracker" / "repo").mkdir(parents=True)

    def test_archive_closed_refuses_a_folder_with_no_index_note(self):
        result = self.run_cli("archive", "--closed", env=self.cli_env)

        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("index note", result.stderr)


class ArchiveMovesAClosedNote(ArchiveCase):
    def test_archive_moves_the_note_and_reports_the_new_path(self):
        issue_id = self.make("Finished work", body="The body explains the work.")
        self.close(issue_id)

        result = self.run_cli("archive", issue_id, env=self.cli_env)

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout.strip(), "archive/%s.md" % issue_id)
        self.assertFalse(self.note("issues", issue_id).exists())
        self.assertTrue(self.note("archive", issue_id).is_file())
        self.assertEqual(self.view(issue_id)["path"], "archive/%s.md" % issue_id)
