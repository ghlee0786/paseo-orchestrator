import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paseo_engine import Run, load_module
from paseo_engine.__main__ import Simulation, demo, execute, parser

ROOT = Path(__file__).parent / "modules"
VIDEO = load_module(ROOT / "videoflow")
PILOT = load_module(ROOT / "dev.pilot")


class Fake(Simulation):
    def __init__(self, outcome="sent", cwd="/a"):
        self.messages = []
        self.outcome = outcome
        self.cwd = cwd

    def target(self, role):
        return role, "workspace", self.cwd

    def send(self, role, message):
        self.messages.append((role, message))
        return self.outcome


def job(run, step="intake"):
    return next(j for j in run.status() if j["step"] == step)


class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(temp)
        self.file = self.folder / "test.sqlite"
        self.service = Fake()
        self.run = self.open()

    def open(self, module=PILOT, name="case", brief="brief"):
        run = self.enterContext(Run(self.file, module, name))
        run.create(brief)
        return run

    def dispatched(self, run=None, key="intake"):
        run = run or self.run
        self.assertEqual(run.dispatch(key, self.service), "sent")
        return job(run, key)["ticket"]

    def finish(self, run, key):
        ticket = self.dispatched(run, key)
        proof = run.report(key, ticket, "verified " + key)
        run.review(key, ticket, proof)

    def test_module_switch_same_database_run_and_step_names(self):
        first = self.dispatched()
        video = self.open(VIDEO)
        other = self.open(PILOT, "other")
        for run in (video, other):
            t = self.dispatched(run)
            with self.assertRaises(ValueError):
                run.report("intake", first, "wrong run")
            proof = run.report("intake", t, "done")
            run.review("intake", t, proof)
        self.assertEqual(job(self.open())["state"], "sent")
        self.assertEqual(job(video, "research")["state"], "ready")
        self.assertEqual(job(other, "implement")["state"], "ready")
        self.assertTrue(all(r["scope"] == "dev.pilot/case" for r in self.run.history()))

    def test_full_demos_without_sending(self):
        with patch("subprocess.run", side_effect=AssertionError("unexpected external call")):
            for module in (VIDEO, PILOT):
                self.assertEqual(demo(module)["accepted"], [s.id for s in module.steps])

    def test_report_replay_and_wrong_review(self):
        t = self.dispatched()
        proof = self.run.report("intake", t, "abc")
        self.assertEqual(proof, self.run.report("intake", t, "abc"))
        self.assertRaises(ValueError, self.run.report, "intake", t, "different")
        self.assertRaises(ValueError, self.run.review, "intake", t, "invalid")
        self.assertRaises(ValueError, self.run.dispatch, "implement", self.service)
        self.assertEqual(len(self.service.messages), 1)

    def test_attempt_scoped_review(self):
        t = self.dispatched()
        proof = self.run.report("intake", t, "abc")
        self.run.review("intake", t, proof, rework="fix metadata")
        second = self.dispatched()
        self.assertNotEqual(second, t)
        self.assertIn("fix metadata", self.service.messages[-1][1])
        self.assertEqual(proof, self.run.report("intake", second, "abc"))
        self.assertRaises(ValueError, self.run.review, "intake", t, proof)
        self.run.review("intake", second, proof)

    def test_block_cannot_submit_and_requires_release(self):
        t = self.dispatched()
        self.run.report("intake", t, "requires permission", blocked=True)
        self.assertRaises(ValueError, self.run.report, "intake", t, "abc")
        self.assertRaises(ValueError, self.run.dispatch, "intake", self.service)
        self.run.release("intake", t, "approved for read-only review")
        self.assertNotEqual(t, self.dispatched())
        self.assertRaises(ValueError, self.run.report, "intake", t, "abc")

    def test_corrupted_evidence_rejected_at_handoff(self):
        self.finish(self.run, "intake")
        self.run.db.execute("UPDATE jobs SET evidence='other' WHERE step='intake'")
        self.assertRaises(ValueError, self.run.dispatch, "implement", self.service)
        self.assertEqual(len(self.service.messages), 1)

    def test_cannot_reconcile_in_flight(self):
        observer = self.open()
        def during_send(role, message):
            ticket = job(observer)["ticket"]
            with self.assertRaisesRegex(ValueError, "in progress"):
                observer.reconcile("intake", ticket, False, "too soon")
            with self.assertRaisesRegex(ValueError, "in progress"):
                observer.dispatch("intake", Fake())
            return "sent"
        self.service.send = during_send
        self.dispatched()
        self.assertEqual(job(observer)["state"], "sent")

    def test_crash_requires_explicit_recovery(self):
        def crash(role, message):
            raise SystemExit()
        self.service.send = crash
        self.assertRaises(SystemExit, self.run.dispatch, "intake", self.service)
        restored = self.open()
        self.assertEqual(job(restored)["state"], "dispatching")
        self.assertRaises(ValueError, restored.dispatch, "intake", Fake())
        restored.reconcile("intake", job(restored)["ticket"], True, "agent receipt confirmed")
        self.assertEqual(job(restored)["state"], "sent")

    def test_uncertain_not_automatically_repeated(self):
        self.service.outcome = "ambiguous"
        self.assertEqual(self.run.dispatch("intake", self.service), "uncertain")
        self.assertRaises(ValueError, self.run.dispatch, "intake", self.service)
        self.run.reconcile("intake", job(self.run)["ticket"], False, "confirmed absent")
        self.assertEqual(job(self.run)["state"], "ready")
        self.assertEqual(len(self.service.messages), 1)

    def test_profile_pinning_after_delivery(self):
        for outcome in ("busy", "offline", "identity"):
            self.assertEqual(self.run.dispatch("intake", Fake(outcome, "/wrong")), outcome)
        self.finish(self.run, "intake")
        self.assertRaises(ValueError, self.run.dispatch, "implement", Fake(cwd="/drift"))
        self.dispatched(key="implement")
        self.assertIn("verified intake", self.service.messages[-1][1])

    def test_duplicate_or_changed_brief(self):
        self.open()
        self.assertEqual(len(self.run.history()), len(PILOT.steps))
        self.assertRaises(ValueError, self.open, brief="another task")

    def test_reject_foreign_ledger(self):
        path = self.folder / "original.sqlite"
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE orders (task)")
        db.close()
        self.assertRaises(ValueError, Run, path, PILOT, "case")

    def manifest(self, body, skill="Short skill."):
        (self.folder / "module.toml").write_text(body, encoding="utf8")
        (self.folder / "SKILL.md").write_text(skill, encoding="utf8")
        return load_module(self.folder)

    def test_manifest_errors_and_skill_drift(self):
        raw = (ROOT / "dev.pilot" / "module.toml").read_text(encoding="utf8")
        for invalid in [raw.replace("api = 1", "api = 2"), raw.replace('"developer"', '"missing"'),
                        raw.replace('["intake"]', '["review"]'), raw.replace('["intake"]', '["absent"]'),
                        raw.replace('id = "review"', 'id = "intake"'), raw.replace("api = 1", "api = true")]:
            self.assertRaises(ValueError, self.manifest, invalid)
        self.assertRaises(ValueError, self.open, self.manifest(raw, "changed skill"))

    def test_third_module_fan_in(self):
        module = self.manifest("""[module]
id="tiny"
name="Tiny"
api=1
version="1"
[roles]
owner="Owner"
[[steps]]
id="join"
role="owner"
after=["left","right"]
task="Collect both"
[[steps]]
id="left"
role="owner"
task="First"
[[steps]]
id="right"
role="owner"
task="Second"
""")
        run = self.open(module)
        self.finish(run, "left")
        self.assertEqual(job(run, "join")["state"], "waiting")
        self.finish(run, "right")
        self.finish(run, "join")
        data = json.loads(self.service.messages[-1][1].splitlines()[-1])
        self.assertEqual(data["accepted_inputs"], {"left": "verified left", "right": "verified right"})

    def test_cli_preflight_never_sends(self):
        path = self.folder / "local.toml"
        path.write_text('module="dev.pilot"\ncommand=["mock"]\n[bindings.developer]\n'
                        'agent_id="agent"\nworkspace_id="ws"\ncwd=' + json.dumps(str(self.folder)), encoding="utf8")
        args = ["--module", str(ROOT / "dev.pilot"), "--run", "case", "--db", str(self.file),
                "dispatch", "intake", "--profile", str(path)]
        with patch("paseo_engine.transport.PaseoTransport.check", return_value="ready"), \
                patch("paseo_engine.transport.PaseoTransport.send", side_effect=AssertionError("send")):
            self.assertFalse(execute(parser().parse_args(args))["sent"])
        self.assertEqual(job(self.run)["state"], "ready")
