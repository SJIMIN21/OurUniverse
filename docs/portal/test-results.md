# Test run 2026-12-08T05:18Z on feature/portal-integration

## dev server (apps/admin-portal): python -m pytest dev_server/tests -v
dev_server/tests/test_integration.py::test_end_to_end_user_and_admin_see_the_same_worker_work_and_credit PASSED [  2%]
dev_server/tests/test_integration.py::test_stop_releases_the_lease_and_admin_sees_it PASSED [  5%]
dev_server/tests/test_integration.py::test_consent_withdrawal_stops_work_and_blocks_restart PASSED [  8%]
dev_server/tests/test_integration.py::test_removed_worker_loses_its_token PASSED [ 11%]
dev_server/tests/test_integration.py::test_user_and_admin_sessions_cannot_cross PASSED [ 14%]
dev_server/tests/test_integration.py::test_users_cannot_touch_each_others_workers PASSED [ 17%]
dev_server/tests/test_integration.py::test_admin_roles_are_checked_on_the_server PASSED [ 20%]
dev_server/tests/test_integration.py::test_mock_simulations_need_the_dev_flag PASSED [ 22%]
dev_server/tests/test_integration.py::test_duplicate_submission_and_reverification_pay_once PASSED [ 25%]
dev_server/tests/test_integration.py::test_expired_lease_retry_pays_only_the_retry PASSED [ 28%]
dev_server/tests/test_integration.py::test_wrong_result_fails_verification_and_earns_nothing PASSED [ 31%]
dev_server/tests/test_integration.py::test_verification_credit_and_audit_commit_together PASSED [ 34%]
dev_server/tests/test_integration.py::test_every_credit_has_its_audit_event_and_chains_verify PASSED [ 37%]
dev_server/tests/test_integration.py::test_errors_and_lists_use_one_shape PASSED [ 40%]
dev_server/tests/test_server.py::test_every_admin_route_declares_a_permission PASSED [ 42%]
dev_server/tests/test_server.py::test_sessions_do_not_cross_portals PASSED [ 45%]
dev_server/tests/test_server.py::test_viewer_cannot_change_anything PASSED [ 48%]
dev_server/tests/test_server.py::test_create_validates_against_engine_capabilities PASSED [ 51%]
dev_server/tests/test_server.py::test_lifecycle_audit_and_confirmation PASSED [ 54%]
dev_server/tests/test_server.py::test_config_is_frozen_and_branch_makes_new_simulation PASSED [ 57%]
dev_server/tests/test_server.py::test_ledger_is_append_only_in_the_database PASSED [ 60%]
dev_server/tests/test_server.py::test_no_credit_without_passed_system_verification PASSED [ 62%]
dev_server/tests/test_server.py::test_no_admin_route_creates_or_deletes_credit PASSED [ 65%]
dev_server/tests/test_server.py::test_correction_needs_a_second_admin_and_reverses PASSED [ 68%]
dev_server/tests/test_server.py::test_credited_result_cannot_be_rejected_silently PASSED [ 71%]
dev_server/tests/test_server.py::test_mock_and_live_totals_are_separate PASSED [ 74%]
dev_server/tests/test_server.py::test_admin_cannot_exceed_consent PASSED [ 77%]
dev_server/tests/test_server.py::test_quarantine_requeues_work_and_needs_security_to_lift PASSED [ 80%]
dev_server/tests/test_server.py::test_expired_lease_is_requeued PASSED   [ 82%]
dev_server/tests/test_server.py::test_public_contract_shapes PASSED      [ 85%]
dev_server/tests/test_server.py::test_engine_status_reports_engine_results_without_relaxing PASSED [ 88%]
dev_server/tests/test_snapshots.py::test_ranges_come_from_the_checkpoint_files PASSED [ 91%]
dev_server/tests/test_snapshots.py::test_particles_line_up_between_snapshots PASSED [ 94%]
dev_server/tests/test_snapshots.py::test_tampered_checkpoint_is_refused PASSED [ 97%]
dev_server/tests/test_snapshots.py::test_phase_2a_initial_and_final PASSED [100%]
============================= 35 passed in 13.90s ==============================

## user-portal viewer exporter: python -m visualization.test_portal_export
portal_export format tests: PASS (v1 ids, v2 hash verify + tamper reject, multi-snapshot id order, LOD prefix)

## user portal: pnpm typecheck && pnpm build
typecheck ok
✓ built in 3.40s

## admin portal: tsc + vite build
✓ built in 965ms

## browser E2E: node scripts/e2e/portals-e2e.mjs
ok
PASS User signs up and gets a pairing code  · KMU-EX4
PASS Worker pairs; consent is not implied  · wkr_2db8e65f4b46fc09
PASS User grants consent and starts computing  · desired_state=started
PASS Admin portal shows the same worker, owner switch and consent  · usr_20d5b808992dddba
PASS Admin creates and starts a mock-compute simulation (labelled mock)  · sim_afd1957d1f46855d
PASS Worker leases a work unit; user portal shows it computing  · wu_44075ef3567d00ca077e57bc
PASS Server validator verifies submitted results
PASS Approved credits match in both portals  · user 7 · admin 7 · entries 5/5
PASS User stop is reflected in the admin portal; no lease remains  · last assignment cancelled
PASS No credit accrues after stop  · 10
PASS Phase 2A run is listed with ranges read from its checkpoints  · z 49.0 → 24.0, 20 steps
