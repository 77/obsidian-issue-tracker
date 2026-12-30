"""Acceptance tests for frontmatter read and write, run once per parser (tickets 01, 07)."""

import json
import unittest

from support import PARSER_ENV, PYYAML_AVAILABLE, VAULT_ENV, VaultCase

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

DATED = """---
prefix: OIT
created: 2026-12-28
updated: 2026-12-28T09:30:00
---

# OIT — Issue Tracker

## Open

## Archived
"""

UNREADABLE = """---
prefix: OIT
this line has no colon
---

# OIT — Issue Tracker
"""

NESTED = """---
prefix: OIT
meta:
  owner: david
  nested:
    deep: value
---

# OIT — Issue Tracker

## Open

## Archived
"""


class FrontmatterContract:
    """The frontmatter contract. Each concrete case pins one parser."""

    PARSER = None

    def parser_env(self):
        return {VAULT_ENV: str(self.vault), PARSER_ENV: self.PARSER}

    def init_tracker(self):
        result = self.run_cli(
            "init",
            "--vault",
            str(self.vault),
            "--trackers-dir",
            "tracker",
            "--prefix",
            "OIT",
            "--created",
            "2026-12-28",
        )
        self.assertEqual(result.returncode, 0, result)
        return self.vault / "tracker" / "repo" / "index.md"

    def info_frontmatter(self):
        result = self.run_cli("info", "--json", env=self.parser_env())
        self.assertEqual(result.returncode, 0, result)
        return json.loads(result.stdout)["frontmatter"]

    def test_scalars_written_by_init_read_back_unchanged(self):
        self.init_tracker()

        frontmatter = self.info_frontmatter()

        self.assertEqual(frontmatter["prefix"], "OIT")
        self.assertEqual(frontmatter["created"], "2026-12-28")

    def test_hand_edited_scalars_are_read_back(self):
        index = self.init_tracker()
        index.write_text(HAND_EDITED, encoding="utf-8")

        frontmatter = self.info_frontmatter()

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

    def test_dates_are_read_back_as_iso_strings(self):
        index = self.init_tracker()
        index.write_text(DATED, encoding="utf-8")

        frontmatter = self.info_frontmatter()

        self.assertEqual(frontmatter["created"], "2026-12-28")
        self.assertEqual(frontmatter["updated"], "2026-12-28T09:30:00")

    def test_a_note_the_active_parser_cannot_read_fails_loudly(self):
        index = self.init_tracker()
        index.write_text(UNREADABLE, encoding="utf-8")

        result = self.run_cli("info", "--json", env=self.parser_env())

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("frontmatter", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_unterminated_frontmatter_fails_loudly(self):
        index = self.init_tracker()
        index.write_text("---\nprefix: OIT\n\n# no closing fence\n", encoding="utf-8")

        result = self.run_cli("info", "--json", env=self.parser_env())

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("frontmatter", result.stderr)
        self.assertEqual(result.stdout, "")


class SubsetFrontmatterContract(FrontmatterContract, VaultCase):
    PARSER = "subset"

    def test_a_nested_mapping_is_refused_rather_than_guessed_at(self):
        index = self.init_tracker()
        index.write_text(NESTED, encoding="utf-8")

        result = self.run_cli("info", "--json", env=self.parser_env())

        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn("frontmatter", result.stderr)
        self.assertEqual(result.stdout, "")


@unittest.skipUnless(PYYAML_AVAILABLE, "PyYAML is not importable in this interpreter")
class PyYamlFrontmatterContract(FrontmatterContract, VaultCase):
    PARSER = "pyyaml"

    def test_a_nested_mapping_is_read(self):
        index = self.init_tracker()
        index.write_text(NESTED, encoding="utf-8")

        frontmatter = self.info_frontmatter()

        self.assertEqual(frontmatter["meta"], {"owner": "david", "nested": {"deep": "value"}})
