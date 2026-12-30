"""Acceptance tests for the wikilink boundary (OIT-9).

Bodies take wikilinks; frontmatter takes bare IDs. A wikilink in `parent` or
`blocked_by` is refused on write and on read, because every graph query compares
bare IDs and would otherwise drop the issue silently.
"""

import json

from support import VaultCase

WIKILINK = "[[OIT-1]]"


class WikilinkCase(VaultCase):
    """A tracker with helpers for creating, hand-editing, and reading issues."""

    def setUp(self):
        super().setUp()
        self.root = self.init_tracker()

    def create(self, title, *extra):
        result = self.run_cli("create", "--title", title, *extra, env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return result.stdout.strip()

    def note(self, issue_id):
        return self.root / "issues" / ("%s.md" % issue_id)

    def note_bytes(self, issue_id):
        return self.note(issue_id).read_bytes()

    def view(self, issue_id):
        result = self.run_cli("view", issue_id, "--json", env=self.cli_env)
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)

    def set_property(self, issue_id, key, value):
        """Rewrite one frontmatter line by hand, as a human editing the vault would."""
        path = self.note(issue_id)
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        rewritten = [
            "%s: %s\n" % (key, value) if line.startswith("%s:" % key) else line
            for line in lines
        ]
        path.write_text("".join(rewritten), encoding="utf-8")


class CreateRefusesAWikilinkInFrontmatter(WikilinkCase):
    def test_create_refuses_a_wikilink_parent_and_writes_no_note(self):
        before = self.snapshot(self.root)

        result = self.run_cli(
            "create",
            "--title",
            "Child of a link",
            "--parent",
            WIKILINK,
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("parent", result.stderr)
        self.assertEqual(self.snapshot(self.root), before)

    def test_create_refuses_a_wikilink_blocker_and_writes_no_note(self):
        before = self.snapshot(self.root)

        result = self.run_cli(
            "create",
            "--title",
            "Blocked by a link",
            "--blocked-by",
            WIKILINK,
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("blocked_by", result.stderr)
        self.assertEqual(self.snapshot(self.root), before)

    def test_create_refuses_a_closing_marker_on_its_own(self):
        result = self.run_cli(
            "create",
            "--title",
            "Half a link",
            "--parent",
            "OIT-1]]",
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertIn("parent", result.stderr)


class EditRefusesAWikilinkInFrontmatter(WikilinkCase):
    def setUp(self):
        super().setUp()
        self.create("The map", "--label", "wayfinder:map")
        self.create("The work", "--body", "Original body.")

    def test_edit_refuses_a_wikilink_parent_and_leaves_the_note_unchanged(self):
        before = self.note_bytes("OIT-2")

        result = self.run_cli(
            "edit", "OIT-2", "--parent", WIKILINK, env=self.cli_env
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("parent", result.stderr)
        self.assertEqual(self.note_bytes("OIT-2"), before)

    def test_edit_refuses_a_wikilink_blocker_and_leaves_the_note_unchanged(self):
        before = self.note_bytes("OIT-2")

        result = self.run_cli(
            "edit", "OIT-2", "--blocked-by", WIKILINK, env=self.cli_env
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertEqual(result.stdout, "")
        self.assertIn("blocked_by", result.stderr)
        self.assertEqual(self.note_bytes("OIT-2"), before)

    def test_edit_refuses_one_wikilink_among_several_blockers(self):
        before = self.note_bytes("OIT-2")

        result = self.run_cli(
            "edit",
            "OIT-2",
            "--blocked-by",
            "OIT-1",
            "--blocked-by",
            WIKILINK,
            env=self.cli_env,
        )

        self.assertEqual(result.returncode, 2, result)
        self.assertIn("blocked_by", result.stderr)
        self.assertEqual(self.note_bytes("OIT-2"), before)


class AHandEditedWikilinkFailsToRead(WikilinkCase):
    def setUp(self):
        super().setUp()
        self.create("The map", "--label", "wayfinder:map")
        self.create("The child", "--parent", "OIT-1")

    def test_a_wikilink_parent_is_an_error_for_list_and_frontier(self):
        self.set_property("OIT-2", "parent", WIKILINK)

        listed = self.run_cli("list", "--parent", "OIT-1", env=self.cli_env)
        frontier = self.run_cli("frontier", "--parent", "OIT-1", env=self.cli_env)

        for result in (listed, frontier):
            self.assertEqual(result.returncode, 2, result)
            self.assertEqual(result.stdout, "")
            self.assertIn("parent", result.stderr)

    def test_a_wikilink_blocker_is_an_error_for_list_and_frontier(self):
        self.set_property("OIT-2", "blocked_by", "[%s]" % WIKILINK)

        listed = self.run_cli("list", "--parent", "OIT-1", env=self.cli_env)
        frontier = self.run_cli("frontier", "--parent", "OIT-1", env=self.cli_env)

        for result in (listed, frontier):
            self.assertEqual(result.returncode, 2, result)
            self.assertEqual(result.stdout, "")
            self.assertIn("blocked_by", result.stderr)

    def test_a_wikilink_parent_is_an_error_for_view_and_plain_list(self):
        self.set_property("OIT-2", "parent", WIKILINK)

        viewed = self.run_cli("view", "OIT-2", env=self.cli_env)
        listed = self.run_cli("list", env=self.cli_env)

        for result in (viewed, listed):
            self.assertEqual(result.returncode, 2, result)
            self.assertEqual(result.stdout, "")
            self.assertIn("parent", result.stderr)

    def test_the_error_names_the_note_that_carries_the_wikilink(self):
        self.set_property("OIT-2", "parent", WIKILINK)

        result = self.run_cli("list", env=self.cli_env)

        self.assertEqual(result.returncode, 2, result)
        self.assertIn("OIT-2.md", result.stderr)


class ABodyWikilinkRoundTrips(WikilinkCase):
    def test_a_body_wikilink_survives_an_edit_and_a_view(self):
        self.create("The target")
        self.create("The referrer", "--body", "See %s for context." % WIKILINK)

        edited = self.run_cli(
            "edit", "OIT-2", "--title", "The referrer, renamed", env=self.cli_env
        )

        self.assertEqual(edited.returncode, 0, edited)
        self.assertEqual(self.view("OIT-2")["body"], "See %s for context." % WIKILINK)
        self.assertIn(WIKILINK, self.note("OIT-2").read_text(encoding="utf-8"))

    def test_a_body_wikilink_can_be_written_by_edit(self):
        self.create("The target")
        self.create("The referrer", "--body", "No link yet.")

        edited = self.run_cli(
            "edit", "OIT-2", "--body", "Now see [[OIT-1|the target]].", env=self.cli_env
        )

        self.assertEqual(edited.returncode, 0, edited)
        self.assertEqual(
            self.view("OIT-2")["body"], "Now see [[OIT-1|the target]]."
        )


class ABareIssueIdInABodyBecomesAWikilink(WikilinkCase):
    def test_create_links_a_bare_issue_id_in_the_body(self):
        self.create("The target")
        self.create("The referrer", "--body", "See OIT-1 for context.")

        self.assertEqual(self.view("OIT-2")["body"], "See [[OIT-1]] for context.")
        self.assertIn("[[OIT-1]]", self.note("OIT-2").read_text(encoding="utf-8"))

    def test_edit_links_a_bare_issue_id_in_the_body(self):
        self.create("The target")
        self.create("The referrer", "--body", "No link yet.")

        edited = self.run_cli(
            "edit", "OIT-2", "--body", "Blocked by OIT-1.", env=self.cli_env
        )

        self.assertEqual(edited.returncode, 0, edited)
        self.assertEqual(self.view("OIT-2")["body"], "Blocked by [[OIT-1]].")

    def test_linking_is_idempotent_across_repeated_edits(self):
        self.create("The target")
        self.create("The referrer", "--body", "See OIT-1 for context.")

        for title in ("Renamed once", "Renamed twice"):
            edited = self.run_cli("edit", "OIT-2", "--title", title, env=self.cli_env)
            self.assertEqual(edited.returncode, 0, edited)

        self.assertEqual(self.view("OIT-2")["body"], "See [[OIT-1]] for context.")

    def test_an_id_shaped_token_that_is_not_an_issue_is_left_alone(self):
        self.create("The target")
        self.create("The referrer", "--body", "Encoded as UTF-8, see OIT-99.")

        self.assertEqual(
            self.view("OIT-2")["body"], "Encoded as UTF-8, see OIT-99."
        )

    def test_an_existing_wikilink_is_not_linked_twice(self):
        self.create("The target")
        self.create("The referrer", "--body", "See [[OIT-1]] and OIT-1 again.")

        self.assertEqual(
            self.view("OIT-2")["body"], "See [[OIT-1]] and [[OIT-1]] again."
        )


class ABareIssueIdInACommentBecomesAWikilink(WikilinkCase):
    def test_comment_links_a_bare_issue_id(self):
        self.create("The target")
        self.create("The referrer")

        added = self.run_cli(
            "comment", "OIT-2", "--body", "Blocked by OIT-1.", env=self.cli_env
        )

        self.assertEqual(added.returncode, 0, added)
        self.assertEqual(
            self.view("OIT-2")["comments"][0]["body"], "Blocked by [[OIT-1]]."
        )
        self.assertIn("[[OIT-1]]", self.note("OIT-2").read_text(encoding="utf-8"))

    def test_a_comment_wikilink_survives_a_later_edit(self):
        self.create("The target")
        self.create("The referrer")
        self.run_cli("comment", "OIT-2", "--body", "See OIT-1.", env=self.cli_env)

        edited = self.run_cli("edit", "OIT-2", "--title", "Renamed", env=self.cli_env)

        self.assertEqual(edited.returncode, 0, edited)
        self.assertEqual(self.view("OIT-2")["comments"][0]["body"], "See [[OIT-1]].")

    def test_a_comment_leaves_an_id_shaped_token_alone(self):
        self.create("The target")
        self.create("The referrer")

        self.run_cli(
            "comment", "OIT-2", "--body", "Encoded as UTF-8.", env=self.cli_env
        )

        self.assertEqual(
            self.view("OIT-2")["comments"][0]["body"], "Encoded as UTF-8."
        )


class TheIndexKeepsItsWikilinks(WikilinkCase):
    def test_index_md_still_renders_wikilink_entries(self):
        self.create("First")
        self.create("Second")

        index = (self.root / "index.md").read_text(encoding="utf-8")

        self.assertIn("[[OIT-1]]", index)
        self.assertIn("[[OIT-2]]", index)
