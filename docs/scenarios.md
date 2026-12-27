# Release scenario matrix

The review covers three boundaries. Automated checks exercise local software, the two-host audit checks existing Paseo destinations, and the adapter checks use temporary copies of installed scripts. No production prompt or external task is part of this test protocol.

## Results

| Suite | Passed | Scope |
| --- | ---: | --- |
| Engine and manifest | 15/15 | SQLite state, dependency graph, dispatch and recovery |
| Paseo transport | 7/7 | Subprocess arguments, readiness and ambiguous replies using mocks |
| Playlist adapter | 11/11 | Checkpoints, evidence, receipt handling and policy |
| Operator CLI | 5/5 | Real CLI subprocess with a local substitute for the agent executable |
| Browser | 40/40 | Offline dashboard and inspector under headless Chrome on Windows |
| **Automated total** | **78/78** | One test method per count. No skipped tests. |
| Additional native navigation | 13/13 | Existing Windows Paseo app, desktop 8 and laptop 5 |
| Additional upgrade rehearsals | 2/2 | Existing desktop and laptop scripts copied into isolated directories |

The first browser run caught a test locator that counted the event journal heading as a third host. The corrected test checks host headings and the journal separately. The first Windows probe grouped each PowerShell 5 JSON array into a single item. The corrected check enumerated all 13 agents individually. The lead agent title was reconciled with its current effort before navigation. The live identity and model checks passed before and after switching views.

## Reproduce the automated suites

From the project root, use Python 3.12. The first command needs only the standard library. The browser tests use Playwright and Chromium. To use an existing Chrome installation on Windows, set `$env:PO_BROWSER='chrome'` instead of downloading Chromium.

```sh
python -B -X utf8 -m unittest discover -v
python -m pip install "playwright>=1.51,<2"
python -m playwright install chromium
python -B -X utf8 qa/browser_scenarios.py -v
```

The browser runner uses local files and fails on page errors, console errors and non-local requests. Tests start from a fresh browser page. The delivery substitute records only synthetic task payloads in temporary directories.

## UI, motion and communication

| Browser case | Steps and acceptance criteria |
| --- | --- |
| 01. Roster | Check five counters, two host headings, eight plus five registered roles, recent six-state strips, event list, two active workflows and no transfer before playback. |
| 02. Navigation | Select every workflow node and the current issue for both harnesses. Check the exact destination and return action. Two Pilot steps can refer to one developer. |
| 03. Isolation | Leave a draft open, swap harness, send to the other lead, return. The first draft survives and neither conversation receives the other's text. |
| 04. Disconnect | Disconnect Gram. All five remote panes become unknown, their animation stops, replay and direct delivery are disabled, and the local lead stays reachable. Reconnect to check counts. |
| 05. Input | Block whitespace, IME composition, key code 229 and repeat. Verify Shift+Enter, double Enter, literal markup, one recipient and cleared history on page reload. |
| 06. Confirmation | Check the actual named recipient, read-only preview and cancel. Preserve draft and restore default lead delivery. |
| 07. Handoffs | Observe 09 to 11, 04 to 06 11 to 12, 06 to 08 and 08 to 02. Assert one transfer indicator, correct sender, correct destination and journal entry, then recipient activity. Check replay resets the sample. |
| 08. Interrupted delivery | Disconnect during transfer. Stop the moving marker, retain local work and avoid showing the recipient as started. |
| 09. Switching | Swap harnesses during playback. Verify timer cancellation, new role count, Pilot transfer and review pending. |
| 10. Accessibility | Check reduced motion, dark mode, accessible button labels, keyboard navigation and focus return. |
| 11. Inspector | Visit all 13 role summaries, switch between events and dependencies, navigate the blocker chain from 09 to 11. |
| 12. Circular overview | Verify 1/7 and 4/7, the correct current agent for each case, stopped motion on hold and a three-stage Pilot scale. |
| 13. Distinct stages | Count the two video reviewers once, move the dial only on a new stage, stop at 7/7 and leave the parallel case in progress. |
| 14. Delivery interruption | Keep accepted evidence across a laptop disconnect. Freeze the affected dial without stopping the independent local job. No phantom transfer on reconnect. |
| 15. Review pending | A submitted Pilot review stays at 2/3 until accepted. No completion animation or inferred merge. |
| 15 separate role tests | VideoFlow 01–13 and Pilot 01–02. Validate name, host, default recipient, one-time direct delivery for workers, confirmation, reset to lead and no duplicate copy. |
| 10 separate viewport tests | 320, 360, 390, 590, 640, 641, 736, 810, 1024 and 1440 CSS pixels. Check both dashboards, both composer states, long Korean input and the pane inspector. |

## Engine and transport

See [engine verification](verification.md) for state-level invariants. The [CLI tests](../test_cli_scenarios.py) restart the operator process between commands, including ten complete step deliveries across both modules. They separately check preflight without sending, wrong profiles, busy destinations, lost acknowledgements, explicit reconciliation, release after a block, rework, stale approvals and invalid reports. The substitute is a child process, not a model. No credential is needed.

## Opt-in installed-host checks

Use the [upgrade guide](../integrations/videoflow/README.md) to run the isolated adapter test separately on each machine. Neither upgrade rehearsal installs the new runtime into the active channel.

The Windows probe needs existing playlist installations, a trusted SSH host key and both Paseo hosts connected. Use your own account and hostname. Add `-HostAlias` only when that is how the server key was registered. Without `-Navigate` it reads metadata only.

```powershell
powershell.exe -NoProfile -File .\qa\verify_playlist.ps1 -Gram 'account@laptop'
powershell.exe -NoProfile -File .\qa\verify_playlist.ps1 -Gram 'account@laptop' -Navigate
```

The navigation variant switches the visible window. Start with exactly one Paseo window showing a playlist agent. Leave it idle during the test. The probe checks the installed roster, model, effort, workspace, directory, title and uniqueness of agent IDs. It opens the existing agent links one at a time and checks window titles, returns to the initial pane, then rechecks the mapping. Opening a tab can wake an idle provider. No message is submitted. The probe is limited to the original 13-role playlist.

## Exclusions

No real model generation, account login, media rendering, code merging by Pilot, Android-device interaction, production delivery fault injection or native composer interception was attempted. An offline UI passing a scenario does not establish that the corresponding action is active in the installed Paseo app. The dashboard data and separate pane inspector are sample views. Their cases do not share live state.
