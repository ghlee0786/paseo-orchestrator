# Verification and integration boundaries

See [the release scenario matrix](scenarios.md) for the browser, real CLI subprocess, and native window checks. The browser fixtures, engine ledgers and existing two-host workspace are independent test environments.

## Acceptance checks

| Failure mode | Expected result | Test |
| --- | --- | --- |
| Same run and step IDs across different modules | Each receipt belongs only to the correct run | test_module_switch_same_database_run_and_step_names |
| Missing or cyclic prerequisite, unknown role, skill changed on restart | Reject configuration or resume | test_manifest_errors_and_skill_drift |
| New workflow with two prerequisites | Join becomes eligible only after both acceptances | test_third_module_fan_in |
| Conflicting receipt, altered evidence or approval for an old attempt | Refuse the transition | test_report_replay_and_wrong_review, test_corrupted_evidence_rejected_at_handoff, test_attempt_scoped_review |
| Delivery and reconciliation overlap | Only one writer may deliver or reconcile that step | test_cannot_reconcile_in_flight |
| Process stops during send or the response is ambiguous | Preserve claim for explicit investigation, no blind resend | test_crash_requires_explicit_recovery, test_uncertain_not_automatically_repeated |
| Operator intervention is required | Refuse a report until explicit release and a new attempt | test_block_cannot_submit_and_requires_release |
| Changed agent directory, wrong workspace, missing identity or permission wait | Stop before issuing the assignment | test_profile_pinning_after_delivery, test_transport.py |
| Foreign SQLite ledger | Refuse to initialize the engine | test_reject_foreign_ledger |
| Upgrade existing playlist | Copy only runtime files in a temporary folder, check second install, verify dependency and receipt transitions | verify_runtime.py |

## What was exercised

Both included workflows completed in simulation with the ledger reopened between steps. A third fixture loaded through the same API without a registration change. A conflicting review and an in-flight delivery race were reproduced before adding attempt checks and delivery locks. The new tests cover both cases. The separately installed production playlist is not switched to the demo ledger.

Live model quality, costs, cross-machine delivery under network failure, simultaneous operating-system crashes and end-to-end rendering or merging require separate acceptance work. The local CLI controls review. There is no signed attestation, automatic inbox bridge or exactly-once guarantee for external work. Keep the existing production launcher until controlled trials are complete.

## Deployment decision

Use the data-only skill contract for workflow selection. Use an MCP tool only when a particular agent actually needs a tool capability. Treat permissions, credentials, host identity and production data as local configuration. Keep the two-host compatibility adapter isolated. A future replacement should map real receipts to the shared engine in a read-only trial first, then assign a single writer per job before enabling live dispatch.
