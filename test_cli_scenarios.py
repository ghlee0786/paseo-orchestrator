"""End-to-end exercise of the CLI with a real child process and no model traffic."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from paseo_engine import load_module

ROOT = Path(__file__).resolve().parent
STAND_IN = """
import json, sys
from pathlib import Path
folder = Path(__file__).parent
mode = (folder/'mode').read_text()
ids = (folder/'ids').read_text().splitlines()
if sys.argv[1:] == ['ls','--json']:
    print(json.dumps([dict(id=k, archivedAt=None, workspaceId='test', cwd=str(folder),
                           status='running' if mode=='busy' else 'idle', waitingOn=0) for k in ids]))
elif sys.argv[1]=='send':
    assert sys.argv[2] in ids
    assert sys.argv[3:8] == ['--behavior','queue','--no-wait','--json','--']
    payload=json.loads(sys.argv[8].splitlines()[-1])
    assert payload['role']==sys.argv[2]
    with (folder/'deliveries').open('a',encoding='utf8') as log:
        print(json.dumps(payload),file=log)
    if mode=='ambiguous':
        print('no acknowledgement')
    else:
        print(json.dumps(dict(agentId=sys.argv[2],status='queued')))
else:
    raise ValueError('unexpected call')
"""


class OperatorCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.profile = self.tmp / "local.toml"
        self.report = self.tmp / "report.md"
        self.report.write_text("검증 근거", encoding="utf8")
        (self.tmp / "standin.py").write_text(STAND_IN, encoding="utf8")
        self.mode("ready")
        self.prepare("dev.pilot")

    def mode(self, value):
        (self.tmp / "mode").write_text(value, encoding="utf8")

    def prepare(self, name):
        self.module = load_module(ROOT / "modules" / name)
        roles = sorted(set(s.role for s in self.module.steps))
        (self.tmp / "ids").write_text("\n".join(roles), encoding="utf8")
        args = [sys.executable, "-B", "-X", "utf8", str(self.tmp / "standin.py")]
        lines = ["module=" + json.dumps(name), "command=" + json.dumps(args)]
        for role in roles:
            lines.extend([f"[bindings.{role}]", f'agent_id="{role}"', 'workspace_id="test"',
                          "cwd=" + json.dumps(str(self.tmp), ensure_ascii=False)])
        self.profile.write_text("\n".join(lines), encoding="utf8")
        self.cli("init", "--brief", "작업 지시", code=0)

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "paseo_engine",
                               "--module", str(ROOT / "modules" / self.module.id),
                               "--run", "scenario", "--db", str(self.tmp / "ledger.sqlite"), *args],
                              cwd=ROOT, capture_output=True, encoding="utf8", timeout=25)
        self.assertEqual(proc.returncode, code, (args[0], proc.stderr))
        if code == 2:
            self.assertNotIn("Traceback", proc.stderr)
            return None
        return json.loads(proc.stdout)

    def dispatch(self, step="intake", code=0, send=True):
        args = ["dispatch", step, "--profile", str(self.profile)]
        if send:
            args.append("--send")
        return self.cli(*args, code=code)

    def logs(self):
        f = self.tmp / "deliveries"
        return [json.loads(line) for line in f.read_text(encoding="utf8").splitlines()] if f.exists() else []

    def submit(self, ticket, key="intake", code=0):
        return self.cli("submit", key, "--ticket", ticket, "--file", str(self.report), code=code)

    def test_both_modules_every_stage_and_restart(self):
        for name in ("dev.pilot", "videoflow"):
            self.prepare(name)
            self.assertEqual(self.cli("check")["module"], name)
            for step in self.module.steps:
                ticket = self.dispatch(step.id)["step"]["ticket"]
                receipt = self.logs()[-1]
                self.assertEqual(receipt["scope"], name + "/scenario")
                self.assertEqual(receipt["brief"], "작업 지시")
                self.assertEqual(receipt["ticket"], ticket)
                self.assertEqual(set(receipt["accepted_inputs"]), set(step.after))
                proof = self.submit(ticket, step.id)["proof"]
                self.assertEqual(self.cli("evidence", step.id)["report"], "검증 근거")
                self.cli("accept", step.id, "--ticket", ticket, "--proof", proof)
            self.assertTrue(all(row["state"] == "accepted" for row in self.cli("status")))
            self.assertEqual(self.cli("history")[-1]["state"], "accepted")
        self.assertEqual(len(self.logs()), 10)

    def test_no_delivery_during_preflight_busy_or_wrong_profile(self):
        self.assertEqual(self.dispatch(send=False), {"preflight": "ready", "sent": False})
        self.mode("busy")
        self.assertEqual(self.dispatch(code=3)["delivery"], "busy")
        self.profile.write_text('module="other"', encoding="utf8")
        self.dispatch(code=2)
        self.assertEqual(self.logs(), [])

    def test_receipt_recovery_no_double_send(self):
        self.mode("ambiguous")
        row = self.dispatch(code=3)["step"]
        self.assertEqual(row["state"], "uncertain")
        self.dispatch(code=2)
        self.cli("reconcile", "intake", "--ticket", row["ticket"], "--outcome", "delivered",
                 "--reason", "receipt visible")
        self.submit(row["ticket"])
        self.assertEqual(len(self.logs()), 1)

    def test_rework_release_and_replayed_ticket(self):
        t = self.dispatch()["step"]["ticket"]
        self.cli("block", "intake", "--ticket", t, "--reason", "hold")
        self.submit(t, code=2)
        self.cli("release", "intake", "--ticket", t, "--reason", "approved")
        t2 = self.dispatch()["step"]["ticket"]
        self.submit(t, code=2)
        proof = self.submit(t2)["proof"]
        self.cli("rework", "intake", "--ticket", t2, "--proof", proof, "--reason", "revise")
        t3 = self.dispatch()["step"]["ticket"]
        self.assertEqual(self.logs()[-1]["previous_note"], "revise")
        self.assertEqual(self.submit(t3)["proof"], proof)
        self.cli("accept", "intake", "--ticket", t2, "--proof", proof, code=2)
        self.cli("accept", "intake", "--ticket", t3, "--proof", proof)

    def test_invalid_report_does_not_advance(self):
        t = self.dispatch()["step"]["ticket"]
        for invalid in [b"", b" ", b"\xff", b"\0", b"x" * 2049]:
            self.report.write_bytes(invalid)
            self.submit(t, code=2)
        self.assertEqual(self.cli("status")[0]["state"], "sent")
