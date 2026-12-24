# Where each old clause went

Each claim of v3.0.0's requirement rows, and what holds it now: `text` is a sentence of `docs/specification.md`, else a test that asserts it.

| Requirement | Clause | Held by |
|---|---|---|
| R1 (new-project) | install sets up a new project in an empty folder from the answers | text |
| R1 (new-project) | the tree holds alpha's files and no app code | `tests/integration/test_apply.py::test_R1_a_new_project_gets_the_layout` |
| R1 (new-project) | every check passes and the tree is clean on main | `tests/end-to-end/test_install_slow.py::test_R1_empty_folder_becomes_a_checked_project` |
| R2 (folder-states) | each folder state is told apart | text, `tests/integration/test_status.py::test_R2_each_folder_state_is_told_apart` |
| R2 (folder-states) | a worktree running the main checkout's hooks is installed | `tests/integration/test_status.py::test_R2_a_worktree_running_the_main_checkouts_hooks_has_them_on` |
| R3 (repo-adoption) | an adoption commits on `chore/adopt-alpha` and never writes the repo's own files | text, `tests/end-to-end/test_adopt_slow.py::test_R3_legacy_findings_pass_and_new_ones_fail` |
| R3 (repo-adoption) | legacy findings pass and a new one fails | `tests/end-to-end/test_adopt_slow.py::test_R3_legacy_findings_pass_and_new_ones_fail` |
| R3 (repo-adoption) | fixing a finding lowers its baseline | `tests/integration/test_baseline.py::test_R3_the_ratchet_only_tightens` |
| R3 (repo-adoption) | the repo's own root files stay, with alpha's versions as proposals | `tests/integration/test_adopt.py::test_R3_root_files_get_proposals` |
| R3 (repo-adoption) | the plan is `docs/alpha/adoption.md` | `tests/integration/test_adopt.py::test_R3_adoption_installs_on_its_branch` |
| R4 (compliance-steps) | steps are worked one at a time, each done only when its acceptance holds | text, `tests/integration/test_adopt_steps.py::test_R4_a_step_is_done_only_when_its_acceptance_holds` |
| R4 (compliance-steps) | status prints installed with the next step | `tests/integration/test_status.py::test_R4_an_adopted_repo_names_its_next_step` |
| R4 (compliance-steps) | status says why a plan can't be read | `tests/integration/test_status.py::test_status_says_why_the_plan_cant_be_read` |
| R4 (compliance-steps) | done refuses while a condition fails | `tests/integration/test_adopt_steps.py::test_done_needs_every_condition` |
| R4 (compliance-steps) | drop needs a reason | `tests/integration/test_adopt_steps.py::test_drop_needs_a_reason_and_keeps_it` |
| R5 (install-areas) | install needs only the install areas | text, `tests/unit/test_answers.py::test_R5_install_needs_only_the_install_areas` |
| R5 (install-areas) | one product area may be settled at install | `tests/unit/test_answers.py::test_R5_a_product_area_may_be_settled_at_install` |
| R5 (install-areas) | an open install area is refused by name | `tests/unit/test_answers.py::test_R5_an_install_area_cant_stay_open` |
| R5 (install-areas) | principles of open areas are off | `tests/unit/test_principles.py::test_R5_open_areas_keep_their_principles_off` |
| R6 (docs-layout) | the process goes in `CONTRIBUTING.md`, every other doc under `docs/alpha/` | text, `tests/integration/test_apply.py::test_R6_docs_go_to_contributing_and_docs_alpha` |
| R6 (docs-layout) | `CONTRIBUTING.md` opens with how alpha runs the project | `tests/unit/test_render_docs.py::test_R6_contributing_describes_the_alpha_workflow` |
| R6 (docs-layout) | the README and the licence hold what they should | `tests/unit/test_render_docs.py::test_R6_root_docs_are_generated` |
| R6 (docs-layout) | the project's own doc is linked instead | text, `tests/unit/test_render_docs.py::test_R6_an_existing_doc_is_referred_to` |
| R6 (docs-layout) | the stop checks read the project's own dependency log | `tests/integration/hooks/test_stop_checks.py::test_R6_the_dependency_log_path_comes_from_the_principles` |
| R7 (product-areas) | settling an area adds its sections and turns its principles on | text, `tests/integration/test_update.py::test_R7_settling_areas_writes_their_docs` |
| R8 (update-keeps-edits) | an update keeps the user's edits | text, `tests/integration/test_update.py::test_R8_a_changed_answer_merges_and_keeps_an_edit` |
| R8 (update-keeps-edits) | an added component merges, and a second dry run changes nothing | `tests/integration/test_update.py::test_R8_a_new_component_merges_and_keeps_an_edit` |
| R8 (update-keeps-edits) | a newer kit merges, and a renamed hook's old file goes | `tests/integration/test_update.py::test_R8_a_kit_change_merges_and_replaces_alphas_files` |
| R8 (update-keeps-edits) | lines both sides insert at one place are both kept, the user's first | `tests/unit/test_merge.py::test_R8_insertions_at_one_place_keep_both` |
| R9 (render-base) | the render base follows history | text, `tests/integration/test_update.py::test_R9_the_base_is_the_render_alpha_last_committed` |
| R9 (render-base) | a discarded update is offered again | text, `tests/integration/test_update.py::test_R9_a_discarded_update_is_planned_again` |
| R9 (render-base) | a render committed only on another branch is ignored | `tests/integration/test_update.py::test_R9_an_update_ignores_a_render_from_another_branch` |
| R9 (render-base) | a squash keeps the base | `tests/integration/test_update.py::test_R9_the_base_survives_a_squash` |
| R9 (render-base) | `log.showSignature` doesn't break the search | `tests/integration/test_update.py::test_R9_the_base_is_found_when_git_shows_signatures` |
| R9 (render-base) | a folder inside another repository has no base | `tests/integration/test_update.py::test_R9_a_folder_inside_another_repo_has_no_render_base` |
| R9 (render-base) | another path to the project keeps its base | `tests/integration/test_update.py::test_R9_a_project_reached_by_another_path_keeps_its_base` |
| R9 (render-base) | a folder name that ends in a space keeps its base | `tests/integration/test_update.py::test_R9_a_folder_name_ending_in_a_space_keeps_its_base` |
| R10 (fresh-clone) | a clone without a render base has nothing to change | text, `tests/integration/test_update.py::test_R10_fresh_clone_update_changes_nothing` |
| R10 (fresh-clone) | a clone names no new component but the one added | `tests/integration/test_update.py::test_R10_a_clone_names_only_the_component_it_adds` |
| R11 (commit-groups) | an update is one commit with the component's folder and lockfile | text, `tests/integration/test_update.py::test_R11_an_update_is_one_commit_that_builds` |
| R11 (commit-groups) | the subject names what was added | `tests/integration/test_update.py::test_R11_the_update_subject_names_what_it_adds` |
| R11 (commit-groups) | an update without `--body` is refused, committing nothing | `tests/integration/test_update.py::test_R11_an_update_commit_without_a_why_is_refused` |
| R11 (commit-groups) | an install with `--body` is refused | `tests/integration/test_generate.py::test_R11_an_install_commit_refuses_a_body` |
| R11 (commit-groups) | files committed by hand first still get their render recorded | `tests/integration/test_update.py::test_R11_an_update_says_alpha_commit_makes_its_commit` |
| R11 (commit-groups) | an unmerged proposal refuses the commit by name | text, `tests/integration/test_update.py::test_R11_an_unmerged_proposal_refuses_the_commit` |
| R11 (commit-groups) | the body names one group per line | `tests/integration/test_update.py::test_commit_update_commits_only_alphas_files_in_one_commit` |
| R12 (new-component) | principles of the project's own that leave a new component out are named | text, `tests/integration/test_update.py::test_R12_a_new_component_names_the_project_principles_it_misses` |
| R12 (new-component) | docs-map rows are proposed for it | text, `tests/integration/test_update.py::test_R12_a_new_component_gets_its_docs_map_rows_proposed` |
| R12 (new-component) | an unreadable principles file is a note | `tests/integration/test_update.py::test_R12_an_unreadable_principles_file_is_named_not_fatal` |
| R13 (update-branch) | where an update commits, printed without changing anything | text, `tests/integration/test_status.py::test_R13_update_branch_says_where_an_update_commits` |
| R13 (update-branch) | each refusal names what to do | `tests/integration/test_status.py::test_R13_update_branch_refuses_what_would_bury_work` |
| R14 (version-gap) | a session in a project behind the plugin asks first | text, `tests/integration/test_status.py::test_R14_session_start_asks_when_the_project_is_behind` |
| R14 (version-gap) | one ahead says to update the plugin | text, `tests/integration/test_status.py::test_R14_session_start_names_a_plugin_older_than_the_project` |
| R14 (version-gap) | a waiting update is named | text, `tests/integration/test_status.py::test_R14_session_start_waits_on_the_update_branch` |
| R14 (version-gap) | the hook runs only where `project.json` exists | `tests/integration/test_plugin_hook.py::test_R14_the_hook_runs_no_python_outside_alpha_projects` |
| R14 (version-gap) | the hook finds the project from a subfolder | `tests/integration/test_plugin_hook.py::test_R14_the_hook_finds_the_project_from_a_subfolder` |
| R14 (version-gap) | the hook is silent when Python fails | `tests/integration/test_plugin_hook.py::test_R14_a_failing_check_stays_silent` |
| R15 (hooks-off) | only alpha's wiring goes, and HEAD stays | text, `tests/integration/test_hooks_wiring.py::test_R15_hooks_off_removes_only_the_hook_wiring` |
| R15 (hooks-off) | a hook manager keeps its `core.hooksPath` | text, `tests/integration/test_hooks_wiring.py::test_R15_a_chained_repo_keeps_its_hooks_path` |
| R15 (hooks-off) | without markers the line to remove is named | `tests/integration/test_hooks_wiring.py::test_R15_an_unmarked_chained_call_is_left_to_the_user` |
| R16 (hooks-on) | the wiring comes back as it was, in both modes | text, `tests/integration/test_hooks_wiring.py::test_R16_hooks_on_restores_what_hooks_off_removed` |
| R17 (wiring-guards) | edits of the wiring are blocked | text, `tests/integration/hooks/test_guard_paths.py::test_R17_edits_to_the_hook_wiring_are_blocked` |
| R17 (wiring-guards) | shell ways to switch the hooks off are blocked | `tests/integration/hooks/test_guard_bash.py::test_R17_shell_ways_to_switch_the_hooks_off_are_blocked` |
| R17 (wiring-guards) | the guards hold without the principles file | text, `tests/integration/hooks/test_guard_bash.py::test_R17_the_guard_holds_without_the_principles_file` |
| R17 (wiring-guards) | adding a permission passes | `tests/integration/hooks/test_guard_paths.py::test_R17_a_new_permission_passes` |
| R17 (wiring-guards) | `alpha hooks off` passes | text, `tests/integration/hooks/test_guard_bash.py::test_R17_alpha_hooks_off_passes_the_guard` |
| R18 (purge-removes-alpha) | alpha goes in one `chore: Remove alpha` commit | text, `tests/integration/test_purge.py::test_R18_purge_removes_alpha_in_one_commit` |
| R18 (purge-removes-alpha) | task folders stay | `tests/integration/test_purge.py::test_R18_purge_keeps_task_folders` |
| R18 (purge-removes-alpha) | no kept file names a removed path | `tests/integration/test_purge.py::test_R18_no_kept_file_names_a_deleted_path` |
| R18 (purge-removes-alpha) | the project still builds and tests | text, `tests/end-to-end/test_purge_slow.py::test_R18_a_purged_project_builds_and_tests` |
| R18 (purge-removes-alpha) | baselined checks that report legacy findings again are named | `tests/integration/test_purge.py::test_ratcheted_checks_run_plain_after_purge` |
| R18 (purge-removes-alpha) | an uncommitted change stops it | `tests/integration/test_purge.py::test_R18_an_uncommitted_file_in_alphas_folder_stops_purge` |
| R18 (purge-removes-alpha) | an unfinished update stops it | `tests/integration/test_purge.py::test_R18_an_unfinished_update_stops_purge` |
| R18 (purge-removes-alpha) | a file it can't clean stops it | `tests/integration/test_purge.py::test_R18_an_uncleanable_file_stops_purge` |
| R18 (purge-removes-alpha) | the user's work is never touched | text, `tests/integration/test_purge.py::test_R18_purge_leaves_the_users_folders_alone` |
| R18 (purge-removes-alpha) | alpha's refs, notes and a `settings.json` of only its entries go | `tests/integration/test_purge.py::test_R18_purge_removes_alpha_in_one_commit` |
| R19 (edit-checks) | an edit is formatted and linted | text, `tests/integration/hooks/test_post_edit.py::test_R19_an_edit_is_formatted_and_linted` |
| R19 (edit-checks) | a function of complexity 12 blocks | `tests/integration/hooks/test_post_edit.py::test_R19_complexity_blocks_new_code` |
| R20 (stop-checks) | source without a test blocks until a test or a waiver | text, `tests/integration/hooks/test_stop_checks.py::test_R20_a_waiver_holds_until_the_file_changes` |
| R20 (stop-checks) | a session is checked on its own files only | text, `tests/integration/hooks/test_stop_checks.py::test_R20_a_session_is_not_checked_on_another_session_s_changes` |
| R20 (stop-checks) | a stop never asks for a review or runs a suite | text, `tests/integration/hooks/test_stop_checks.py::test_R20_stop_never_asks_for_a_review` |
| R20 (stop-checks) | types, structure and the stop repository checks run, no suite | text, `tests/integration/hooks/test_stop_checks.py::test_R20_stop_runs_types_structure_and_fast_checks` |
| R20 (stop-checks) | an edited migration blocks | `tests/integration/hooks/test_stop_checks.py::test_editing_a_committed_migration_blocks` |
| R20 (stop-checks) | an unignored dependency folder is named once, and the repository checks wait | `tests/integration/hooks/test_stop_checks.py::test_an_untracked_dependency_folder_is_named_once_and_never_scanned` |
| R20 (stop-checks) | a secret under any diff prefix is found | text, `tests/integration/hooks/test_stop_checks.py::test_R20_a_secret_is_found_under_any_diff_prefix` |
| R20 (stop-checks) | changed files block while the principles can't be read | `tests/integration/hooks/test_stop_checks.py::test_R20_stop_blocks_while_the_principles_cant_be_read` |
| R20 (stop-checks) | changed files block while git can't show the diff | `tests/integration/hooks/test_stop_checks.py::test_R20_stop_says_when_git_cant_show_the_changes` |
| R20 (stop-checks) | a new dependency without a log entry blocks | text, `tests/integration/hooks/test_stop_checks.py::test_a_new_direct_dependency_needs_an_entry` |
| R20 (stop-checks) | a mapped doc left unchanged blocks until a waiver | text, `tests/integration/hooks/test_stop_checks.py::test_a_doc_waiver_holds_until_the_file_changes` |
| R21 (command-guard) | `--no-verify`, a plain force push and a rewrite of main are refused | text, `tests/integration/hooks/test_guard_bash.py::test_blind_force_push_is_blocked_on_any_branch` |
| R21 (command-guard) | writing review notes is refused | `tests/integration/hooks/test_guard_bash.py::test_R26_writing_review_notes_is_blocked` |
| R21 (command-guard) | moving review notes between clones is refused | `tests/integration/hooks/test_guard_bash.py::test_R26_moving_review_notes_between_clones_is_blocked` |
| R21 (command-guard) | a subagent can't write Claude Code's settings | text, `tests/integration/hooks/test_guard_bash.py::test_R21_a_subagent_never_writes_claude_settings_from_the_shell` |
| R21 (command-guard) | the reviewers can't write | text, `tests/integration/hooks/test_guard_bash.py::test_the_reviewer_may_not_change_anything` |
| R21 (command-guard) | a command it can't parse is refused with what to rewrite | text, `tests/integration/hooks/test_guard_bash.py::test_no_verify_after_an_ansi_c_quoted_word_is_blocked` |
| R21 (command-guard) | a push with a lease to a feature branch passes | `tests/integration/hooks/test_guard_bash.py::test_a_feature_branch_is_pushed_before_its_review` |
| R22 (merge-gate) | main waits for a review | text, `tests/integration/hooks/test_review.py::test_R22_merge_waits_for_a_review_of_the_head_tree` |
| R22 (merge-gate) | main waits for a test pass | text, `tests/integration/hooks/test_guard_bash.py::test_R22_main_waits_for_a_test_pass` |
| R22 (merge-gate) | a clean review lets it through | `tests/integration/hooks/test_guard_bash.py::test_push_allowed_right_after_a_clean_review` |
| R22 (merge-gate) | uncommitted tracked files block | `tests/integration/hooks/test_review.py::test_R22_merge_waits_for_a_review_of_the_head_tree` |
| R22 (merge-gate) | a branch not checked out here blocks | `tests/integration/hooks/test_worktrees.py::test_a_merge_of_a_branch_not_checked_out_is_blocked` |
| R22 (merge-gate) | a pull request head that differs blocks | `tests/integration/hooks/test_worktrees.py::test_R22_a_pr_head_that_differs_from_local_head_blocks_the_merge` |
| R22 (merge-gate) | `gh` that can't say blocks | `tests/integration/hooks/test_worktrees.py::test_merge_is_blocked_when_gh_cannot_report_the_pr_head` |
| R22 (merge-gate) | no readable principles file blocks | `tests/integration/hooks/test_guard_bash.py::test_R22_no_readable_principles_file_blocks_the_merge` |
| R22 (merge-gate) | nothing to review lets it through | `tests/integration/hooks/test_review.py::test_R22_merge_waits_for_a_review_of_the_head_tree` |
| R23 (review-scope) | the last reviewed tree is found in history | text, `tests/integration/hooks/test_review.py::test_R23_the_last_reviewed_tree_is_found_in_history` |
| R23 (review-scope) | only files changed since are briefed | `tests/integration/hooks/test_review.py::test_R23_the_brief_holds_only_files_changed_since` |
| R23 (review-scope) | deleted files are named only | `tests/integration/hooks/test_review.py::test_R23_the_brief_names_deleted_files_without_their_text` |
| R23 (review-scope) | a bumped submodule is a change | `tests/integration/hooks/test_review.py::test_R23_a_bumped_submodule_is_changed_not_deleted` |
| R23 (review-scope) | after a rebase the newest note counts | `tests/integration/hooks/test_review.py::test_R23_a_rewritten_review_is_found_before_an_older_one` |
| R23 (review-scope) | with no note, the branch since its merge base, without alpha's own writes | `tests/integration/hooks/test_review.py::test_R23_alphas_own_writes_are_left_out` |
| R23 (review-scope) | main's merged files are left out | `tests/integration/hooks/test_review.py::test_R23_the_last_reviewed_tree_is_found_in_history` |
| R24 (follow-up-review) | a follow-up reviews what is new and lists the open findings | text, `tests/integration/hooks/test_review.py::test_R24_a_follow_up_review_reviews_only_whats_new` |
| R24 (follow-up-review) | a new finding on a reviewed line is sent back | `tests/integration/hooks/test_review.py::test_R24_a_follow_up_review_record_refuses_new_findings_on_reviewed_files` |
| R25 (review-parts) | a change over 1,500 lines is reviewed in parts, each file whole | text, `tests/integration/hooks/test_review.py::test_R25_F12_a_large_change_is_reviewed_in_parts` |
| R25 (review-parts) | the gate names the part that waits | `tests/integration/hooks/test_review.py::test_R25_F13_a_partial_review_keeps_the_merge_blocked` |
| R25 (review-parts) | source comes before tests before docs, and a plain brief refuses | `tests/integration/hooks/test_review.py::test_R25_F12_a_large_change_is_reviewed_in_parts` |
| R26 (review-notes) | a review is a note on its tree | text, `tests/integration/hooks/test_review_record.py::test_R26_a_review_is_a_note_on_its_tree` |
| R26 (review-notes) | it records from any worktree | text, `tests/integration/hooks/test_review_record.py::test_R26_a_worktree_review_records_from_the_main_checkout` |
| R26 (review-notes) | Claude can't run a record hook | `tests/integration/hooks/test_guard_bash.py::test_R26_only_claude_code_runs_a_record_hook` |
| R26 (review-notes) | a tree no brief handed out is refused | `tests/integration/hooks/test_review_record.py::test_a_tree_no_brief_handed_out_is_refused` |
| R27 (risk-accept) | only the user's exact prompt accepts a risk-path finding | text, `tests/integration/hooks/test_accept.py::test_R27_only_the_users_prompt_accepts_a_risk_path_finding` |
| R27 (risk-accept) | a near miss says so | `tests/integration/hooks/test_accept.py::test_R27_a_near_miss_on_an_id_that_isnt_open_says_so` |
| R27 (risk-accept) | the name is optional | `tests/integration/hooks/test_accept.py::test_R36_a_finding_is_accepted_by_its_id_with_its_name` |
| R27 (risk-accept) | a trailer leaves it open | `tests/integration/hooks/test_accept.py::test_R27_only_the_users_prompt_accepts_a_risk_path_finding` |
| R28 (brief-facts) | cited rules are quoted and shortcuts listed | text, `tests/integration/hooks/test_review.py::test_R28_the_brief_quotes_cited_rules_and_lists_shortcuts` |
| R28 (brief-facts) | complexity changes and new names are listed | text, `tests/integration/hooks/test_review.py::test_R28_the_brief_lists_complexity_and_names` |
| R28 (brief-facts) | new clones are listed | text, `tests/integration/hooks/test_review.py::test_R28_the_brief_lists_added_clones` |
| R28 (brief-facts) | new opt-outs are listed | text, `tests/integration/hooks/test_review.py::test_R28_the_brief_lists_added_opt_outs` |
| R28 (brief-facts) | waivers are listed | text, `tests/integration/hooks/test_stop_checks.py::test_R20_a_waiver_holds_until_the_file_changes` |
| R29 (consistency-check) | an opt-out without a row fails | text, `tests/integration/checks/test_consistency.py::test_R29_F3_an_opt_out_without_a_row_fails` |
| R29 (consistency-check) | a row for a lint that is off fails | text, `tests/integration/checks/test_consistency.py::test_R29_F1_rows_for_lints_that_are_off_fail` |
| R29 (consistency-check) | an "Enforced by" name that doesn't exist fails | text, `tests/integration/checks/test_consistency.py::test_R29_F5_enforced_by_names_must_exist` |
| R29 (consistency-check) | a docs-map key that matches nothing fails | text, `tests/integration/checks/test_consistency.py::test_R29_F6_docs_map_entries_must_match_files` |
| R29 (consistency-check) | a dead cited path fails | text, `tests/integration/checks/test_consistency.py::test_R29_F7_citations_of_deleted_docs_fail` |
| R29 (consistency-check) | an avoided word fails | text, `tests/integration/checks/test_consistency.py::test_R29_an_avoided_word_is_a_finding` |
| R29 (consistency-check) | a dead id fails | text, `tests/integration/checks/test_consistency.py::test_R29_a_dead_id_is_a_finding` |
| R29 (consistency-check) | an untested requirement fails | text, `tests/integration/checks/test_consistency.py::test_R29_an_untested_requirement_is_a_finding` |
| R29 (consistency-check) | its baseline adds `p5-baseline-consistency` | `tests/integration/test_adopt_steps.py::test_R29_F9_a_consistency_baseline_gets_a_compliance_step` |
| R30 (consistency-review) | a quote that isn't in its file is refused | text, `tests/integration/hooks/test_consistency_record.py::test_R30_a_quote_not_in_its_file_is_refused` |
| R30 (consistency-review) | a second agent must confirm | text, `tests/integration/hooks/test_consistency_record.py::test_R30_a_finding_needs_a_second_agents_yes` |
| R30 (consistency-review) | a changed tree voids it | `tests/integration/hooks/test_consistency_record.py::test_R30_a_changed_tree_voids_the_record` |
| R30 (consistency-review) | checkpoints, the end and the audit run it | text, `tests/unit/test_skills.py::test_R30_reviews_and_audit_name_the_consistency_reviewer` |
| R30 (consistency-review) | it blocks no merge | text |
| R31 (component-edges) | an unlisted import between components fails by name | text, `tests/end-to-end/test_bootstrap_slow.py::test_R31_a_generated_project_fails_on_an_unlisted_import` |
| R31 (component-edges) | an unlisted import between packages fails | text, `tests/end-to-end/test_bootstrap_slow.py::test_R31_an_unlisted_package_import_fails` |
| R31 (component-edges) | a cycle is refused with its path | text, `tests/unit/test_core_areas.py::test_R31_a_cycle_is_refused` |
| R31 (component-edges) | `workspace: false` allows one | text, `tests/unit/test_core_areas.py::test_R31_separate_services_may_call_each_other` |
| R32 (no-new-clones) | a duplicated block fails, naming both places | text, `tests/integration/checks/test_diff_checks.py::test_R32_a_new_clone_fails` |
| R32 (no-new-clones) | unused functions and unreachable code fail | text, `tests/integration/checks/test_dead_code.py::test_R32_unused_functions_and_unreachable_code_fail` |
| R32 (no-new-clones) | CI runs both | `tests/end-to-end/test_complexity_slow.py::test_R32_a_generated_project_fails_on_a_clone` |
| R33 (checks-wired) | every check is wired | text, `tests/integration/test_repo_checks.py::test_R33_every_check_is_wired` |
| R33 (checks-wired) | each fails on its seed | text, `tests/end-to-end/test_install_slow.py::test_R33_each_check_fails_on_its_seed` |
| R33 (checks-wired) | CI runs each component's checks | `tests/unit/test_render_ci.py::test_R33_ci_runs_each_components_checks` |
| R33 (checks-wired) | diff coverage gets `coverage:diff` | `tests/integration/test_render_tooling.py::test_R33_diff_coverage_runs_from_mise` |
| R33 (checks-wired) | each stack's commands are allowed | `tests/unit/test_render_settings.py::test_R33_each_stack_gets_its_permissions` |
| R33 (checks-wired) | lychee retries | `tests/integration/test_render_tooling.py::test_R33_lychee_retries_rate_limited_links` |
| R33 (checks-wired) | scheduled scans get the token | `tests/unit/test_render_ci.py::test_R33_scheduled_scans_get_a_github_token` |
| R34 (commit-message) | a message that breaks the convention is refused | text, `tests/integration/hooks/test_commit_msg.py::test_R34_a_bad_message_is_rejected` |
| R34 (commit-message) | a long line that can't wrap passes | `tests/integration/hooks/test_commit_msg.py::test_R34_a_list_line_too_long_to_wrap_passes` |
| R35 (not-code) | an edit there isn't linted | `tests/integration/hooks/test_post_edit.py::test_R35_a_not_code_file_is_left_alone` |
| R35 (not-code) | its opt-out passes | `tests/integration/hooks/test_guard_paths.py::test_R35_not_code_may_suppress_checks` |
| R35 (not-code) | a stop needs no test or doc | `tests/integration/hooks/test_stop_checks.py::test_R35_not_code_needs_no_tests_or_docs` |
| R35 (not-code) | the survey skips it | `tests/integration/test_adopt_survey.py::test_R35_the_survey_skips_not_code` |
| R35 (not-code) | the brief lists it as not reviewed | `tests/integration/hooks/test_review.py::test_R35_the_review_leaves_out_not_code` |
| R35 (not-code) | a clone there passes | `tests/integration/checks/test_diff_checks.py::test_R35_duplication_leaves_out_not_code_folders` |
| R35 (not-code) | the docs name it | text, `tests/unit/test_render_docs.py::test_R35_docs_name_the_not_code_folders` |
| R35 (not-code) | a secret there blocks | text, `tests/integration/hooks/test_stop_checks.py::test_R35_secrets_are_found_in_not_code` |
| R35 (not-code) | an entry that holds a component is refused | `tests/unit/test_answers.py::test_R35_not_code_folders_are_checked` |
| R36 (item-names) | a requirement needs its name | text, `tests/unit/test_answers.py::test_R36_a_product_requirement_needs_a_name` |
| R36 (item-names) | a ruling and a question need theirs | text, `tests/integration/test_status_run.py::test_R36_rulings_and_questions_have_names` |
| R36 (item-names) | a finding needs its name | text, `tests/integration/hooks/test_review_record.py::test_R36_a_finding_needs_a_name` |
| R36 (item-names) | a plan task needs its name | text, `tests/unit/test_plan_check.py::test_R36_a_task_needs_a_name` |
| R37 (message-names) | a question without names is blocked, naming the full form | text, `tests/integration/hooks/test_message_names.py::test_R37_a_question_without_names_is_blocked` |
| R37 (message-names) | a last message is checked at stop | text, `tests/integration/hooks/test_message_names.py::test_R37_the_last_message_is_checked_at_stop` |
| R38 (light-track) | no spec files, no branch review, and the full track is named | text |
| R39 (full-track) | spec, plan, build, reviews and build log, in order | text |
| R40 (build-record) | status prints the build's progress and state | text, `tests/unit/test_run_status.py::test_R40_status_names_the_running_agents_and_the_tasks_age` |
| R40 (build-record) | the free disk is held against 10 GiB | `tests/unit/test_run_status.py::test_R40_status_names_the_free_disk_and_the_floor` |
| R40 (build-record) | rulings for the user are listed | `tests/unit/test_run_status.py::test_R40_product_rulings_are_listed_until_covered` |
| R40 (build-record) | no build exits 1 | `tests/integration/test_status_run.py::test_R40_no_build_is_an_error_that_says_where_it_looked` |
| R40 (build-record) | a line of no known form is refused | text, `tests/unit/test_run_status.py::test_R40_build_record_refuses_a_line_of_no_known_form` |
| R40 (build-record) | an API failure interrupts the build | `tests/integration/hooks/test_stop_failure.py::test_R40_api_error_interrupts_the_run` |
| R40 (build-record) | subagents get the rules in under 2,000 characters | `tests/integration/hooks/test_session_context.py::test_R40_a_runs_subagents_get_its_rules` |
| R41 (build-clean) | the ledger, scratch and check trees go | text, `tests/integration/test_status_run.py::test_R41_build_clean_removes_the_builds_notes_and_scratch` |
| R41 (build-clean) | another ledger's heartbeat stays | `tests/integration/test_status_run.py::test_R41_build_clean_cleans_only_the_run_it_names` |
| R41 (build-clean) | `--scratch` keeps the record | text, `tests/integration/test_status_run.py::test_R41_build_clean_scratch_keeps_the_record` |
| R41 (build-clean) | the worktree and its branch stay | `tests/integration/test_status_run.py::test_R41_build_clean_removes_the_builds_notes_and_scratch` |
| R42 (plan-check) | a changed path must exist | `tests/unit/test_plan_check.py::test_R42_a_changed_path_must_exist_or_be_created_first` |
| R42 (plan-check) | a created path must be new | `tests/unit/test_plan_check.py::test_R42_a_created_path_must_be_new` |
| R42 (plan-check) | a stale `Task <N>` is reported | `tests/unit/test_plan_check.py::test_R42_task_references_name_tasks_the_plan_has` |
| R42 (plan-check) | a consumed name must be produced earlier | `tests/unit/test_plan_check.py::test_R42_a_consumed_name_must_be_produced_by_the_named_task` |
| R42 (plan-check) | no checkpoint follows the last task | `tests/unit/test_plan_check.py::test_R42_checkpoints_follow_a_task_that_isnt_the_last` |
| R42 (plan-check) | a refused subject is reported | `tests/unit/test_plan_check.py::test_R42_a_subject_the_hook_rejects_is_a_problem` |
| R42 (plan-check) | a sound plan passes | text, `tests/unit/test_plan_check.py::test_R42_a_sound_plan_has_no_problems` |
| R43 (named-agents) | read-only agents can't edit | text, `tests/unit/test_skills.py::test_R43_read_only_agents_cannot_edit` |
| R43 (named-agents) | every agent a prompt names exists | text, `tests/unit/test_skills.py::test_prompts_name_only_what_exists` |
| R44 (recipe-proofs) | a drafted recipe needs a proof made here | text, `tests/integration/test_recipe_cli.py::test_R44_a_drafted_recipe_needs_a_local_proof` |
| R44 (recipe-proofs) | an edit voids it | text, `tests/integration/test_recipe_cli.py::test_R44_any_edit_of_the_recipe_itself_voids_the_proof` |
| R44 (recipe-proofs) | an edit of the kit recipe it extends voids it | `tests/integration/test_recipe_cli.py::test_R44_a_kit_recipe_edit_voids_the_proof` |
| R44 (recipe-proofs) | saving without templates says what is missing | text, `tests/integration/test_recipe_cli.py::test_R44_saving_a_recipe_without_templates_is_refused` |
| R44 (recipe-proofs) | saving an adopted recipe is refused, saying why | `tests/integration/test_recipe_cli.py::test_R44_saving_a_recipe_without_templates_is_refused` |
| R45 (registry-freshness) | a tool reviewed 181 days ago is stale | text, `tests/integration/test_registry.py::test_R45_stale_tools_are_listed` |
| R45 (registry-freshness) | an action release past the cooldown is named | text, `tests/unit/test_registry_outdated.py::test_R45_an_action_release_past_the_cooldown_is_newer` |
| R46 (user-defaults) | the user's value wins | text, `tests/integration/test_defaults.py::test_R46_a_user_default_wins` |
| R46 (user-defaults) | `alpha defaults show` prints it | `tests/integration/test_defaults.py::test_cli_show_json_and_set` |
| R46 (user-defaults) | an interview recommends it | text |
| R47 (stack-tools) | setup leaves the checks able to run offline | text, `tests/end-to-end/test_bootstrap_slow.py::test_R47_rust_checks_run_offline_after_a_build` |
| R47 (stack-tools) | `insta` in the lock pins `cargo-insta` | `tests/integration/test_render_tooling.py::test_R47_insta_in_the_lock_pins_cargo_insta` |
| R47 (stack-tools) | an invalid `Cargo.lock` is named | `tests/integration/test_render_tooling.py::test_R47_insta_in_the_lock_pins_cargo_insta` |
| R47 (stack-tools) | the log gets its row | text, `tests/unit/test_render_docs.py::test_R47_a_pinned_cargo_insta_gets_a_dependency_row` |
| R47 (stack-tools) | logged rows keep their date | `tests/unit/test_render_docs.py::test_R47_a_logged_row_keeps_its_date_and_a_new_one_gets_today` |
| R47 (stack-tools) | a tool a lockfile adds needs its why | `tests/unit/test_recipes.py::test_R47_a_dependency_tool_needs_a_why_line` |
| R48 (project-agents) | the agents and skills are copied | text, `tests/integration/test_apply.py::test_R48_projects_get_the_agents_and_skills` |
| R49 (component-run) | the answer wins over the recipe | text, `tests/unit/test_principles.py::test_R49_the_run_command_comes_from_the_answer_then_the_recipe` |
| R49 (component-run) | the docs show it | text, `tests/unit/test_render_docs.py::test_R49_the_docs_show_the_run_command_or_the_placeholder` |
| R49 (component-run) | CI and `mise.toml` don't run it | `tests/integration/test_rust_workspace.py::test_R49_a_workspace_member_runs_by_its_answer_and_keeps_its_workspace` |
| R49 (component-run) | an empty or multi-line one is refused | `tests/unit/test_answers.py::test_R49_a_component_s_run_command_is_one_line` |
| R50 (cli-startup) | the CLI asks for Python 3.11 | text, `tests/unit/test_pyguard.py::test_R50_shim_on_old_python_prints_the_guard_message` |
| R50 (cli-startup) | the hooks run no further on an older one | text, `tests/integration/hooks/test_common.py::test_R50_other_hooks_are_silent_no_ops_on_old_python` |
| R50 (cli-startup) | `--help` starts within 200 ms | text, `tests/end-to-end/test_cli.py::test_R50_startup_budget_bin_alpha_help_under_200_ms` |
| R50 (cli-startup) | `session-start` finishes within 200 ms | text, `tests/end-to-end/test_cli.py::test_R50_startup_budget_session_start_under_200_ms` |
| R51 (no-snapshots) | no committed file holds a hash or a tree snapshot | text, `tests/integration/test_apply.py::test_R51_no_committed_file_holds_file_hashes` |
| R52 (model-skill) | it drafts, with sources, and saves only what the user confirms | text |
| R52 (model-skill) | adoption names it | `tests/unit/test_skills.py::test_R52_adoption_names_the_model_skill` |
| R52 (model-skill) | what it names exists | `tests/unit/test_skills.py::test_prompts_name_only_what_exists` |
