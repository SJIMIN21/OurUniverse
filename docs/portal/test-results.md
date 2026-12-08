# Test run 2026-12-08T06:57Z on feature/portal-integration

## dev server (apps/admin-portal): python -m pytest dev_server/tests -v
dev_server/tests/test_integration.py::test_end_to_end_user_and_admin_see_the_same_worker_work_and_credit PASSED [  2%]
dev_server/tests/test_integration.py::test_stop_releases_the_lease_and_admin_sees_it PASSED [  4%]
dev_server/tests/test_integration.py::test_consent_withdrawal_stops_work_and_blocks_restart PASSED [  7%]
dev_server/tests/test_integration.py::test_removed_worker_loses_its_token PASSED [  9%]
dev_server/tests/test_integration.py::test_user_and_admin_sessions_cannot_cross PASSED [ 12%]
dev_server/tests/test_integration.py::test_users_cannot_touch_each_others_workers PASSED [ 14%]
dev_server/tests/test_integration.py::test_admin_roles_are_checked_on_the_server PASSED [ 17%]
dev_server/tests/test_integration.py::test_mock_simulations_need_the_dev_flag PASSED [ 19%]
dev_server/tests/test_integration.py::test_duplicate_submission_and_reverification_pay_once PASSED [ 21%]
dev_server/tests/test_integration.py::test_expired_lease_retry_pays_only_the_retry PASSED [ 24%]
dev_server/tests/test_integration.py::test_wrong_result_fails_verification_and_earns_nothing PASSED [ 26%]
dev_server/tests/test_integration.py::test_verification_credit_and_audit_commit_together PASSED [ 29%]
dev_server/tests/test_integration.py::test_every_credit_has_its_audit_event_and_chains_verify PASSED [ 31%]
dev_server/tests/test_integration.py::test_errors_and_lists_use_one_shape PASSED [ 34%]
dev_server/tests/test_remote_pm.py::test_absent_results_are_404_not_invented PASSED [ 36%]
dev_server/tests/test_remote_pm.py::test_exact_results_pass_and_are_served_to_both_portals PASSED [ 39%]
dev_server/tests/test_remote_pm.py::test_thresholds_are_not_relaxed PASSED [ 41%]
dev_server/tests/test_remote_pm.py::test_failed_regression_or_missing_reassignment_fails PASSED [ 43%]
dev_server/tests/test_remote_pm.py::test_validated_distributed_modes_stay_unselectable PASSED [ 46%]
dev_server/tests/test_remote_pm.py::test_codex_phase_2b_results PASSED   [ 48%]
dev_server/tests/test_server.py::test_every_admin_route_declares_a_permission PASSED [ 51%]
dev_server/tests/test_server.py::test_sessions_do_not_cross_portals PASSED [ 53%]
dev_server/tests/test_server.py::test_viewer_cannot_change_anything PASSED [ 56%]
dev_server/tests/test_server.py::test_create_validates_against_engine_capabilities PASSED [ 58%]
dev_server/tests/test_server.py::test_lifecycle_audit_and_confirmation PASSED [ 60%]
dev_server/tests/test_server.py::test_config_is_frozen_and_branch_makes_new_simulation PASSED [ 63%]
dev_server/tests/test_server.py::test_ledger_is_append_only_in_the_database PASSED [ 65%]
dev_server/tests/test_server.py::test_no_credit_without_passed_system_verification PASSED [ 68%]
dev_server/tests/test_server.py::test_no_admin_route_creates_or_deletes_credit PASSED [ 70%]
dev_server/tests/test_server.py::test_correction_needs_a_second_admin_and_reverses PASSED [ 73%]
dev_server/tests/test_server.py::test_credited_result_cannot_be_rejected_silently PASSED [ 75%]
dev_server/tests/test_server.py::test_mock_and_live_totals_are_separate PASSED [ 78%]
dev_server/tests/test_server.py::test_admin_cannot_exceed_consent PASSED [ 80%]
dev_server/tests/test_server.py::test_quarantine_requeues_work_and_needs_security_to_lift PASSED [ 82%]
dev_server/tests/test_server.py::test_expired_lease_is_requeued PASSED   [ 85%]
dev_server/tests/test_server.py::test_public_contract_shapes PASSED      [ 87%]
dev_server/tests/test_server.py::test_engine_status_reports_engine_results_without_relaxing PASSED [ 90%]
dev_server/tests/test_snapshots.py::test_ranges_come_from_the_checkpoint_files PASSED [ 92%]
dev_server/tests/test_snapshots.py::test_particles_line_up_between_snapshots PASSED [ 95%]
dev_server/tests/test_snapshots.py::test_tampered_checkpoint_is_refused PASSED [ 97%]
dev_server/tests/test_snapshots.py::test_phase_2a_initial_and_final PASSED [100%]
============================= 41 passed in 11.53s ==============================

## user-portal viewer exporter: python -m visualization.test_portal_export
portal_export format tests: PASS (v1 ids, v2 hash verify + tamper reject, multi-snapshot id order, LOD prefix)

## both portals: pnpm -r typecheck && pnpm -r build
apps/admin-portal typecheck: Done
apps/user-portal typecheck: Done
apps/admin-portal build: ✓ built in 910ms
apps/user-portal build: ✓ built in 2.97s

## browser E2E: PW_CHANNEL=chrome node scripts/e2e/portals-e2e.mjs
ok
PASS User signs up and gets a pairing code  · YXH-CF2
PASS Worker pairs; consent is not implied  · wkr_7776068ffab9e0dd
PASS User grants consent and starts computing  · desired_state=started
PASS Admin portal shows the same worker, owner switch and consent  · usr_f921b55fdea21e13
PASS Admin creates and starts a mock-compute simulation (labelled mock)  · sim_a96767255c585424
PASS Worker leases a work unit; user portal shows it computing  · wu_abbb9c43840fbd6c0ab60cf9
PASS Server validator verifies submitted results
PASS Approved credits match in both portals  · user 5 · admin 5 · entries 4/4
PASS User stop is reflected in the admin portal; no lease remains  · last assignment cancelled
PASS No credit accrues after stop  · 9
PASS Phase 2A run is listed with ranges read from its checkpoints  · z 49.0 → 24.0, 20 steps
PASS Phase 2B loopback validation is served identically to both portals, not as a live Coordinator  · verdict pass, 6 cases, source feature/remote-pm@6fc4625
PASS Admin Distributed PM page shows the global field stages and per-case reassignment and traffic

## Explore playback stabilization (2026-12-08)

Real-browser playback of all 33 snapshots of the visualization reference run, before and after the fix: details in
[playback-stabilization.md](playback-stabilization.md), summaries in `playback/`. After: 33/33 snapshots in order, only
262,144 particles ever drawn (no LOD flash), 0 frames where the HUD differs from the drawn frame, 0 density-map frames
without a decoded image; served positions match the HDF5 to 3×10⁻⁸ box; smooth-mode interpolation exact at saved
snapshots with no cross-box jumps over 32,313 face crossings.
