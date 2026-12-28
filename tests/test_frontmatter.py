"""Acceptance tests for frontmatter scalar read and write (ticket 01)."""

import json

from support import PARSER_ENV, VAULT_ENV, VaultCase

HAND_EDITED = """---
prefix: OIT
title: "A title: with a colon"
empty_value:
quoted_single: 'it''s fine'
flag: true
count: 12
ratio: 0.5
labels: [needs-triage, ready-for-agent]
blocked_by:
  - OIT-1
  - OIT-2
created: 2026-12-28
---

# OIT — Issue Tracker

## Open

## Archived
"""


class FrontmatterRoundTrip(VaultCase):
    def init_tracker(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--tracker-root",
            "tracker",
            "--prefix",
            "OIT",
            "--created",
            "2026-12-28",
        )
        self.assertEqual(result.returncode, 0, result)
        return self.vault / "tracker" / "index.md"

    def test_scalars_written_by_init_read_back_unchanged(self):
        self.init_tracker()

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        frontmatter = json.loads(result.stdout)["frontmatter"]
        self.assertEqual(frontmatter["prefix"], "OIT")
        self.assertEqual(frontmatter["created"], "2026-12-28")

    def test_hand_edited_scalars_are_read_back(self):
        index = self.init_tracker()
        index.write_text(HAND_EDITED, encoding="utf-8")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertEqual(result.returncode, 0, result)
        frontmatter = json.loads(result.stdout)["frontmatter"]
        self.assertEqual(frontmatter["prefix"], "OIT")
        self.assertEqual(frontmatter["title"], "A title: with a colon")
        self.assertIsNone(frontmatter["empty_value"])
        self.assertEqual(frontmatter["quoted_single"], "it's fine")
        self.assertIs(frontmatter["flag"], True)
        self.assertEqual(frontmatter["count"], 12)
        self.assertEqual(frontmatter["ratio"], 0.5)
        self.assertEqual(frontmatter["labels"], ["needs-triage", "ready-for-agent"])
        self.assertEqual(frontmatter["blocked_by"], ["OIT-1", "OIT-2"])
        self.assertEqual(frontmatter["created"], "2026-12-28")

    def test_the_subset_parser_can_be_forced(self):
        self.init_tracker()

        result = self.run_cli(
            "info",
            "--json",
            env={VAULT_ENV: str(self.vault), PARSER_ENV: "subset"},
        )

        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["prefix"], "OIT")

    def test_an_unknown_parser_selection_is_refused(self):
        self.init_tracker()

        result = self.run_cli(
            "info",
            "--json",
            env={VAULT_ENV: str(self.vault), PARSER_ENV: "nonsense"},
        )

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn(PARSER_ENV, result.stderr)

    def test_unterminated_frontmatter_fails_loudly(self):
        index = self.init_tracker()
        index.write_text("---\nprefix: OIT\n\n# no closing fence\n", encoding="utf-8")

        result = self.run_cli("info", "--json", env={VAULT_ENV: str(self.vault)})

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("frontmatter", result.stderr)
        self.assertEqual(result.stdout, "")
