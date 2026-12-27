# Paseo Orchestration

A local workflow engine for replaceable skill modules and Paseo agents. It records assignments, receipts, review decisions and dependencies in SQLite. Each module supplies its own workflow and instructions. Python 3.12, standard library only.

## Live playlist dashboard

The [native Paseo plugin](plugin/) adds a **플리 대시보드** item to the sidebar. It uses the existing desktop daemon and a short-lived Python helper, with no web listener. Review the plugin on a trusted desktop before installing via [install_plugin.ps1](live/install_plugin.ps1). Its client needs your approval inside Paseo. See the [Korean setup and verification guide](docs/live-playlist.ko.md) for requirements, privacy and removal.

### Standalone browser option

Run [live/serve.py](live/serve.py) on a Windows desktop with the existing two-machine playlist runtime. It reads both registered Paseo hosts and the team ledger. Messages and assignments reach real agents. See the [setup, routing and verification guide](docs/live-playlist.ko.md). The loopback service uses only Python's standard library and the existing local Paseo and OpenSSH tools.

## Explore the offline prototype

Open [dashboard/index.html](dashboard/index.html) from a local checkout. Keep the adjacent scripts and stylesheets together. Select a harness, play a handoff, disconnect the simulated laptop or open a pane. [Pane inspector](dashboard/panes.html) is the companion detail view. The UI uses Korean labels.

![VideoFlow desktop and laptop dashboard with sample data](docs/dashboard.png)

The rings count accepted stages with equal weights, not elapsed time. Blue segments are accepted. A green sweep marks active work. A moving dot marks a stage transition. Permission waits and disconnected destinations stay still. The examples draw on the [Apache ECharts progress gauge](https://github.com/apache/echarts-examples/blob/gh-pages/public/examples/ts/gauge-progress.ts), [Grafana gauge](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/gauge/) and [React Flow edge animation](https://reactflow.dev/examples/edges/animating-edges) patterns. The implementation uses native SVG and CSS.

[Preview the Pilot layout](docs/pilot.png) · [Scenario matrix](docs/scenarios.md) · [Dashboard plan in Korean](docs/paseo-orchestration-dashboard-plan.ko.md)

These are offline interactive prototypes with synthetic fixtures. Text stays in that page until reload. No model receives it. The prototypes do not override the native Paseo composer or read production ledgers. The CLI below is separate and can send actual assignments when explicitly enabled.

## Test the engine without credentials

Run these commands from the repository root. The demos use temporary databases and simulated reports. They reopen the run between steps and never contact a model.

```sh
python -B -m unittest discover
python -B -m paseo_engine --module modules/videoflow demo
python -B -m paseo_engine --module modules/dev.pilot demo
```

| Layer | Owns |
| --- | --- |
| [Engine](paseo_engine/engine.py) | Transactional handoffs, run identity, claim recovery, evidence and review |
| [Module loader](paseo_engine/manifest.py) | Data-only manifests, dependency checks and skill version pinning |
| [Transport](paseo_engine/transport.py) | Agent, workspace and directory checks, busy or permission waits, queued delivery |
| [VideoFlow](modules/videoflow) | Production brief, research, sources, storyboard, editing, independent review and handoff |
| [Pilot](modules/dev.pilot) | Project and lane inspection, isolated changes, testing and review using the project's [dev.pilot harness](https://github.com/ghlee0786/dev.pilot) |
| [Existing playlist adapter](integrations/videoflow/README.md) | Upgrades for the original two-host runtime with its own watcher, session mappings and receipt books |

The engine can run without either existing harness installed. Actual production and development require their respective tools and authorization. A skill hands the task to an agent. It does not install the harness or run local scripts on load. The shared engine is operator-driven. It does not import live conversations or automatically collect model replies. The existing two-host playlist still runs through its adapter. Do not dispatch the same work through both ledgers.

## Add or swap a module

Copy a module folder, choose a new ID, write a short `SKILL.md` and declare roles and steps in `module.toml`. No Python registration is required. Keep environment bindings outside the module. Run `check` and `demo` before connecting a real profile.

- API 1 requires a module ID, name and version, role labels, and 1–100 steps. A step has an ID, role, task and up to four dependencies in `after`. The loader rejects cycles, unknown references, missing text and unexpected fields. The optional legacy section belongs to the compatibility adapter.
- Use a local database outside the repository. The pair of module ID and run ID identifies one run. Modules can reuse run and step names. Each run pins the manifest and skill digest. To resume after editing a module, restore the original version. Use a fresh run for a new version.
- Only load trusted local profiles and skills. Skill text enters the agent context. The profile selects the executable and its arguments. Keep credentials in the local Paseo profile. The SQLite file contains cleartext briefs and receipts and is intended for one trusted operator.

## Operator example

Use a local TOML profile with one entry per role. Point the command at a native executable or Node and the Paseo CLI entry point. Configure the active host in the local CLI environment. The example has placeholder values and covers only the first role.

```toml
module = "dev.pilot"
command = ["node", "/absolute/path/to/cli/bin/paseo"]
[bindings.developer]
agent_id = "replace-with-current-agent"
workspace_id = "replace-with-current-workspace"
cwd = "/absolute/project/path"
```

```powershell
$run = @('--module','modules/dev.pilot','--db',"$HOME/paseo-demo.sqlite",'--run','example')
python -m paseo_engine @run init --brief 'Inspect the test failure and propose a scoped change'
python -m paseo_engine @run dispatch intake --profile "$HOME/pilot.local.toml"
python -m paseo_engine @run status
```

Dispatch defaults to read-only preflight. Only add `--send` when you intend to send work to a verified agent. A ticket identifies one attempt. Record the resulting short UTF-8 report from a trusted source, read it and check its supporting artifacts. Accept only after independent review.

```powershell
python -m paseo_engine @run submit intake --ticket $ticket --file "$HOME/report.txt"
python -m paseo_engine @run evidence intake
python -m paseo_engine @run accept intake --ticket $ticket --proof $proof
python -m paseo_engine @run history
```

- The CLI returns the ticket on dispatch and the proof on submission. A digest checks the recorded text, not the truth of its claims or the contents of referenced files. Keep reports within 2,048 UTF-8 bytes. Each handoff includes the original brief and accepted **direct** predecessor reports.
- `block` and `release` require a ticket and reason. `rework` requires a ticket, proof and reason. Releasing or requesting rework makes another attempt eligible. The next explicit dispatch generates a fresh ticket. Accepting a report never merges code, publishes media or grants external permissions.
- A successful queued send is a delivery receipt. A busy, offline or mismatched destination stays ready. An ambiguous reply or process loss requires an operator to inspect the original destination and call `reconcile` with the ticket, reason and explicit outcome. Never mark a message undelivered without checking the destination. Reconciliation cannot run during live delivery. Keep the SQLite file and lock files on a local filesystem.
- When all prerequisites are accepted, the next step becomes ready in the same transaction. Dispatch it separately. The standalone CLI uses one configured host per invocation. Live dashboard synchronization, automated replies and native composer integration remain separate deployment work.

See the [verification notes](docs/verification.md) and [playlist upgrade guide](integrations/videoflow/README.md).
