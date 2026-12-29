#!/usr/bin/env python3
"""Check that every test cited in the story matrix exists in the suite and passed.

Runs the acceptance suite itself, so this is a traceability gate: rename or delete
a cited test and this fails loudly instead of the citation silently rotting.
"""

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

suite = subprocess.run(
    [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
    cwd=str(REPO), capture_output=True, text=True,
)
if suite.returncode != 0:
    print("the acceptance suite is not green; fix that before checking the matrix")
    print(suite.stderr.strip().splitlines()[-1] if suite.stderr.strip() else "")
    sys.exit(1)

passed = set()
for line in suite.stderr.splitlines():
    m = re.match(r"^(test_\w+) \((test_\w+)\.(\w+)\.", line)
    if m and line.rstrip().endswith("ok"):
        passed.add("%s.%s.%s" % (m.group(2), m.group(3), m.group(1)))

MATRIX = {
    1: ["test_init.InitCreatesTrackerLayout.test_init_creates_the_tracker_root_in_one_command"],
    2: ["test_init.IndexNoteContent.test_index_note_records_the_prefix_in_frontmatter"],
    3: ["test_issues.IssueIdAllocation.test_archived_ids_are_counted_so_numbers_are_never_recycled",
        "test_archive.AnArchivedIssueKeepsItsId.test_archiving_does_not_renumber_the_issue_or_recycle_its_number"],
    4: ["test_issues.CreateWritesAnIssueNote.test_create_writes_a_note_and_prints_its_id"],
    5: ["test_issues.CreateTakesMetadataInOneInvocation.test_create_accepts_labels_parent_blockers_and_assignee"],
    6: ["test_issues.CreateWritesAnIssueNote.test_create_writes_a_note_and_prints_its_id"],
    7: ["test_issues.ListShowsWhatIsInFlight.test_list_excludes_closed_issues_by_default"],
    8: ["test_issues.ListShowsWhatIsInFlight.test_list_filters_by_label",
        "test_issues.ListShowsWhatIsInFlight.test_list_filters_by_state_open",
        "test_issues.ListShowsWhatIsInFlight.test_list_filters_by_parent",
        "test_issues.ListShowsWhatIsInFlight.test_list_filters_by_assignee"],
    9: ["test_issues.ListShowsWhatIsInFlight.test_list_excludes_closed_issues_by_default",
        "test_lifecycle.ClosedIssuesLeaveTheDefaultList.test_a_closed_issue_disappears_from_the_default_list"],
    10: ["test_issues.ListShowsWhatIsInFlight.test_list_opts_into_closed_issues",
         "test_issues.ListShowsWhatIsInFlight.test_list_opts_into_all_issues"],
    11: ["test_issues.ViewPrintsOneIssue.test_view_prints_properties_body_and_comments"],
    12: ["test_issues.ViewPrintsOneIssue.test_view_json_carries_properties_body_and_comments",
         "test_issues.ListShowsWhatIsInFlight.test_list_json_is_an_array_of_issues",
         "test_blocking.FrontierAnswersWhatCanStartNow.test_frontier_json_is_an_array_of_issues"],
    13: ["test_edit_comment.EditChangesIssueProperties.test_edit_changes_title_body_labels_assignee_parent_and_blockers"],
    14: ["test_edit_comment.CommentAppendsDatedBlocks.test_comment_appends_a_dated_attributed_block_under_the_heading"],
    15: ["test_edit_comment.CommentAppendsDatedBlocks.test_comment_appends_a_dated_attributed_block_under_the_heading"],
    16: ["test_lifecycle.CloseLeavesTheNoteInPlace.test_close_sets_state_and_records_the_closing_date",
         "test_lifecycle.CloseLeavesTheNoteInPlace.test_close_leaves_the_note_in_the_issues_folder"],
    17: ["test_lifecycle.ReopenReturnsItToOpen.test_reopen_sets_state_open_and_clears_the_closing_date"],
    18: ["test_archive.ArchiveMovesAClosedNote.test_archive_moves_the_note_and_reports_the_new_path"],
    19: ["test_archive.ArchiveRefusesAnOpenIssue.test_archive_refuses_an_open_issue_and_moves_nothing"],
    20: ["test_archive.UnarchiveReturnsTheNoteToIssues.test_unarchive_moves_the_note_back_and_reports_the_new_path"],
    21: ["test_archive.ArchiveClosedSweepsEveryClosedIssue.test_archive_closed_moves_every_closed_issue_in_one_invocation"],
    22: ["test_lifecycle.LabelAddAppendsWithoutDuplicating.test_label_add_appends_to_the_existing_labels",
         "test_lifecycle.LabelRemoveRemovesAndForgivesAbsence.test_label_remove_removes_the_label"],
    23: ["test_blocking.BlockRecordsAnEdge.test_block_writes_the_blockers_id_into_blocked_by"],
    24: ["test_blocking.UnblockRemovesAnEdge.test_unblock_removes_the_edge"],
    25: ["test_blocking.FrontierAnswersWhatCanStartNow.test_frontier_returns_open_unblocked_unassigned_children",
         "test_blocking.FrontierAnswersWhatCanStartNow.test_frontier_includes_a_child_once_every_blocker_is_closed"],
    26: ["test_blocking.FrontierAnswersWhatCanStartNow.test_frontier_excludes_children_that_are_already_assigned",
         "test_blocking.FrontierAnswersWhatCanStartNow.test_frontier_excludes_children_whose_blockers_are_still_open"],
    27: ["test_blocking.FrontierAnswersWhatCanStartNow.test_the_map_is_an_ordinary_issue_carrying_the_wayfinder_label"],
    28: ["test_blocking.FrontierAnswersWhatCanStartNow.test_children_link_to_the_map_by_the_parent_property"],
    29: ["test_init.IndexNoteContent.test_index_note_holds_empty_ordered_lists_for_open_and_archived",
         "test_issues.IndexNoteListsStayCurrent.test_create_adds_the_issue_to_the_open_list_in_order"],
    30: ["test_config.StartupRefusals.test_the_cli_refuses_to_run_where_there_is_no_index_note",
         "test_issues.ListRequiresAnIndexNote.test_list_refuses_a_folder_with_no_index_note",
         "test_archive.ArchiveClosedRequiresAnIndexNote.test_archive_closed_refuses_a_folder_with_no_index_note"],
    31: ["test_init.ShippedBaseFiles.test_board_base_groups_issues_by_state"],
    32: ["test_init.ShippedBaseFiles.test_issues_base_is_a_table_of_open_issues"],
    33: ["test_init.ShippedBaseFiles.test_base_files_are_plain_yaml_with_no_plugin_dependency"],
    34: ["test_archive.ArchivedIssuesLeaveTheViews.test_the_board_and_table_query_a_folder_the_archived_note_is_not_in"],
    35: ["test_config.ConfigResolution.test_tracker_root_resolves_from_the_committed_config_file",
         "test_init.InitCreatesTrackerLayout.test_init_records_the_tracker_in_the_committed_config_file"],
    36: ["test_config.ConfigResolution.test_vault_location_resolves_from_the_environment_variable"],
    37: ["test_config.ConfigResolution.test_vault_location_resolves_from_the_machine_local_override",
         "test_config.MachineLocalOverrideIsGitignored.test_the_local_override_filename_is_the_gitignored_one",
         "test_init.InitCreatesTrackerLayout.test_init_gitignores_the_machine_local_override"],
    38: ["test_config.StartupRefusals.test_a_tracker_root_that_resolves_to_the_vault_root_is_refused",
         "test_config.StartupRefusals.test_init_refuses_a_tracker_root_that_resolves_to_the_vault_root"],
    39: ["test_confinement.EveryCommandRefusesAnEscapingPath.test_every_command_refuses_an_escaping_symlinked_path",
         "test_confinement.WritesInsideTheRootAreRefusedWhenTheyEscape.test_a_symlinked_subfolder_pointing_out_is_refused"],
    40: ["test_confinement.EveryCommandRefusesAnEscapingPath.test_every_command_refuses_a_traversal_tracker_root",
         "test_confinement.EveryCommandRefusesAnEscapingPath.test_every_command_refuses_an_absolute_tracker_root",
         "test_confinement.EveryCommandRefusesAnEscapingPath.test_every_command_refuses_an_escaping_symlinked_path"],
    41: ["test_issues.ViewPrintsOneIssue.test_an_unknown_id_exits_non_zero_with_a_clear_message",
         "test_commands.ExitCodesAreMeaningful.test_an_unknown_id_exits_one"],
    42: ["test_parser.StandardLibraryOnlyImports.test_importing_the_module_loads_nothing_outside_the_standard_library",
         "test_parser.StandardLibraryOnlyImports.test_the_cli_runs_with_pyyaml_unimportable"],
    43: ["test_parser.ParserSelection.test_pyyaml_is_used_when_importable",
         "test_frontmatter.PyYamlFrontmatterContract.test_hand_edited_scalars_are_read_back"],
    44: ["test_parser.ParserSelection.test_the_subset_parser_is_used_when_pyyaml_is_absent",
         "test_frontmatter.SubsetFrontmatterContract.test_hand_edited_scalars_are_read_back"],
    45: ["test_parser.ParserSelection.test_the_environment_variable_forces_pyyaml",
         "test_parser.ParserSelection.test_the_environment_variable_forces_subset"],
    46: ["test_frontmatter.SubsetFrontmatterContract.test_a_note_the_active_parser_cannot_read_fails_loudly",
         "test_frontmatter.PyYamlFrontmatterContract.test_a_note_the_active_parser_cannot_read_fails_loudly"],
    47: ["test_demo.DemoBuildsASampleTracker.test_the_demo_builds_a_complete_tracker_layout"],
    48: ["test_commands.CommandTable.test_commands_lists_the_registered_commands_one_per_line"],
    49: ["test_confinement.EveryCommandRefusesAnEscapingPath.test_the_sweep_covers_every_registered_command"],
    50: ["test_demo.DemoBuildsASampleTracker.test_the_demo_builds_a_complete_tracker_layout",
         "test_demo.DemoBuildsASampleTracker.test_the_demo_answers_the_frontier_query"],
    53: ["test_parser.StandardLibraryOnlyImports.test_the_cli_runs_with_pyyaml_unimportable"],
    54: ["test_demo.DemoBuildsASampleTracker.test_the_demo_records_no_absolute_vault_path_in_the_tracker",
         "test_config.ConfigResolution.test_info_never_prints_the_vault_absolute_path"],
    55: ["test_commands.ExitCodesAreMeaningful.test_a_refusal_exits_two"],
}

missing = []
for story, tests in MATRIX.items():
    for t in tests:
        if t not in passed:
            missing.append((story, t))

print("stories mapped: %d of 55" % len(MATRIX))
print("test citations: %d" % sum(len(v) for v in MATRIX.values()))
print("citations that are not a passing test: %d" % len(missing))
for story, t in missing:
    print("  story %s -> %s" % (story, t))
sys.exit(1 if missing else 0)
