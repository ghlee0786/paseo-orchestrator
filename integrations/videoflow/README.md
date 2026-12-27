# VideoFlow playlist adapter

Use this adapter to keep an existing two-machine Paseo playlist deployment running with its current conversations, handoff notes, and SQLite ledger. The independent platform can run module workflows without this installer. Each deployment owns its own work queue. Sending the same production job to both queues would create two separate jobs.

## Boundary

The installer reads the [VideoFlow manifest](../../modules/videoflow/module.toml) and deploys a copy as `paseo_videoflow.toml` alongside `paseo_workflow.py`. On startup the adapter validates the module ID, API version and `[legacy]` policy. A missing or invalid policy stops startup. The adapter consumes only that policy. Its host retains its original agent registry, permission checks, session mappings, and remote transport.

The host uses numeric department IDs. Keep the lead, ledger role, editing exclusions and checkpoint path aligned with the actual deployment. Do not remap roles for outstanding jobs. The follow-up and review intervals are in seconds.

## Upgrade

Run from the repository root with Python 3.12 on each host. Preview the changes and test on a temporary runtime copy.

```powershell
$runtime = Join-Path $env:LOCALAPPDATA 'Paseo-Connect\playlist'
python.exe -B -X utf8 install.py $runtime
python.exe -B -X utf8 verify_runtime.py $runtime
```

The verification script uses a local, synthetic ledger and simulated delivery. It checks that a second installation has no changes. On the desktop it also checks that a ledger worker cannot report success before its dependency clears.

When there are no deliveries in progress, stop the playlist watcher and apply the upgrade on the laptop first and the desktop second. Record the backup path printed by the installer on each host.

```powershell
python.exe -B -X utf8 install.py $runtime --apply
python.exe -B -X utf8 "$runtime\agent_workspace.py" check
python.exe -B -X utf8 "$runtime\team.py" health
```

Restart the watcher on the desktop.

```powershell
python.exe -B -X utf8 "$runtime\team.py" wake
```

The installer handles original and v1 hooks. Unsupported source layouts fail during preview. To roll back, stop the watcher, restore changed files from the corresponding backup on each host, and restart the watcher. Old versions ignore the added policy file. Preserve the ledger and session files.

## Operational checks

- A lead agent can receive a queued inbox notice while working. Pending permissions delay it. An uncertain delivery stays unresolved for inspection.
- A ledger worker waiting solely on a prerequisite records `WAIT-FOR <task-id> operations/<file>.md`. The watcher verifies scope, checkpoint, accepted evidence and the matching receipt before requeueing once. Other blocks need their original resolution.
- A status follow-up requires a confirmed receipt or start, a stale timestamp and an available worker. Editors are excluded. Confirming receipt, submitting evidence and accepting work remain separate transitions.
