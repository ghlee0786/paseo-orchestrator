# Paseo Orchestration

Paseo Orchestration coordinates VideoFlow playlist agents across a desktop and a laptop. It queues reports for the lead agent and resumes ledger work when a prerequisite has been accepted and verified.

This extension runs on Python 3.12 with the standard library. It requires an existing Paseo playlist runtime, registered agents, a ledger, and a configured connection between the two machines. The repository does not include accounts, session data, production files, or live ledgers.

## How it works

- The desktop owns assignments. Each machine keeps its own receipts and runs its assigned Paseo agents. Existing project files and handoff notes stay in place. Avoid opening the same active conversation in Herdr at the same time.
- Reports enter the lead agent’s queue even during an active turn. Permission requests pause delivery. If delivery is uncertain, the watcher avoids resending the message. Unread reports remain visible to the periodic check.
- When a prerequisite is the only blocker, the ledger agent saves a checkpoint and records `WAIT-FOR <task-id> operations/<filename>.md`. Use a normal blocked status for authentication, approval, or other dependencies.
- The watcher verifies the accepted prerequisite, evidence digest, assignment scope, checkpoint, and receipt. It requeues the same task once per dependency without waiting for the lead agent’s heartbeat. Remote latency can extend the polling interval.
- An idle agent gets one follow-up per unchanged receipt after five minutes without starting or fifteen minutes without progress. Editors, blocked tasks, pending permissions, and unconfirmed deliveries are excluded. The lead agent still sees unresolved alerts.
- Periodic review requests for unchanged evidence are limited to one per hour. Submission, acceptance, and user approval remain separate steps.
- Restoration allows the lead agent to keep a live effort setting of `max` when the saved plan specifies `high`. Model and session checks remain in place.

## Test and install

Run the unit tests from the repository root.

```powershell
python.exe -B -X utf8 -m unittest -v
```

On each machine, preview the changes and run the isolated integration checks. These checks use a temporary directory and simulated agent delivery. They do not exercise live model responses.

```powershell
$runtime = Join-Path $env:LOCALAPPDATA 'Paseo-Connect\playlist'
python.exe -B -X utf8 install.py $runtime
python.exe -B -X utf8 verify_runtime.py $runtime
```

Apply the update on the laptop first, then on the desktop.

```powershell
python.exe -B -X utf8 install.py $runtime --apply
python.exe -B -X utf8 "$runtime\agent_workspace.py" check
python.exe -B -X utf8 "$runtime\team.py" health
```

The installer saves changed files under the runtime’s `backup` directory. If an older watcher is running, wait for deliveries to finish, stop only that watcher, and run `python.exe -B -X utf8 "$runtime\team.py" wake` on the desktop. The watcher starts when work is pending.

## Rollback

Once deliveries finish, stop the watcher and restore the backed-up files to their original locations. Restart the watcher. Older code ignores the new module. Leave the ledger and conversation files in place.
