import contextlib
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from integrations.videoflow import paseo_workflow as workflow


class Host:
    DESK = True
    PD = "01"

    def __init__(self, root):
        self.DIR = self.BASE = root
        self.EVID = root / "operations" / "paseo"
        self.EVID.mkdir(parents=True)
        self.HAND = root / "handoff"
        self.HAND.write_text("marker", encoding="utf8")
        self.ring = Mock(return_value="sent")
        self.event = Mock()
        self.alert = Mock()

    @staticmethod
    @contextlib.contextmanager
    def atomic(db):
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield

    @staticmethod
    def require(value, reason):
        if not value:
            raise ValueError(reason)

    def validate(self, ticket):
        self.require(ticket["dept"] == "02", "wrong department")

    def getorder(self, db, job):
        return db.execute("SELECT * FROM orders WHERE id=?", (job,)).fetchone()

    def meta(self, db, key, default=""):
        row = db.execute("SELECT val FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def setmeta(self, db, key, value):
        db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, str(value)))

    marker = staticmethod(lambda t: "marker")
    read = staticmethod(lambda p: p.read_text(encoding="utf8"))
    sha = staticmethod(lambda body: hashlib.sha256(body).hexdigest())
    obj = staticmethod(lambda name: {"agents": {"01": "chief"}})


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        h = self.h = Host(Path(folder.name))
        db = self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE orders(id,dept,token,ticket,state,summary,evidence,proof,updated,alert);
        CREATE TABLE meta(key PRIMARY KEY,val);
        CREATE TABLE mail(token,ticket,state,updated,summary,detail);
        CREATE TABLE events(seq,at,notify,seen);
        INSERT INTO events VALUES(1,0,1,NULL);
        """)
        path = h.EVID / "proof"
        path.write_bytes(b"evidence")
        self.checkpoint = h.BASE / "operations" / "checkpoint.md"
        self.checkpoint.write_bytes(b"saved")
        db.execute("INSERT INTO orders(id,state,evidence,proof) VALUES('source','accepted',?,?)",
                   (str(path), h.sha(b"evidence")))
        self.ticket = dict(id="job", dept="02", token="one")
        self.wait = "WAIT-FOR source operations/checkpoint.md"
        args = json.dumps(self.ticket), self.wait
        db.execute("INSERT INTO orders(id,dept,token,state,ticket,summary) VALUES('job','02','one','blocked',?,?)", args)
        db.execute("INSERT INTO mail(token,state,ticket,summary) VALUES('one','blocked',?,?)", args)

    def state(self):
        return self.h.getorder(self.db, "job")["state"]

    def test_policy_rejects_cross_module_and_invalid_settings(self):
        source = workflow.MANIFEST.read_text(encoding="utf8")
        for key, replacement in (('id = "videoflow"', 'id = "codeflow"'),
                                 ('api = 1', 'api = true'),
                                 ('checkpoint_root = "operations"', 'checkpoint_root = "../other"'),
                                 ('ledger_role = "02"', 'ledger_role = "01"'),
                                 ('started_seconds = 900', 'started_seconds = false')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                workflow.Policy.parse(source.replace(key, replacement))

    def test_module_drives_role_and_follow_up_window(self):
        source = workflow.MANIFEST.read_text(encoding="utf8")
        custom = source.replace('ledger_role = "02"', 'ledger_role = "08"')
        custom = custom.replace("started_seconds = 900", "started_seconds = 20")
        self.db.execute("UPDATE mail SET state='started',updated=100")
        with patch.object(workflow, "policy", workflow.Policy.parse(custom)), patch.object(workflow.time, "time") as now:
            now.return_value = 119
            workflow.tick(self.h, self.db)
            self.h.alert.assert_not_called()
            self.assertEqual(self.state(), "blocked")
            workflow.follow_up(self.h, self.db, self.ticket)
            self.h.ring.assert_not_called()
            now.return_value = 120
            workflow.follow_up(self.h, self.db, self.ticket)
            self.h.ring.assert_called_once_with("02", "follow", "one")

    def test_one_shot_even_if_paused_again(self):
        workflow.tick(self.h, self.db)
        self.assertEqual(self.state(), "queued")
        self.db.execute("UPDATE orders SET state='blocked' WHERE id='job'")
        self.db.execute("UPDATE mail SET state='blocked'")
        workflow.tick(self.h, self.db)
        self.assertEqual(self.state(), "blocked")
        self.h.event.assert_called_once()

    def test_rollback(self):
        self.h.event.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            workflow.tick(self.h, self.db)
        self.assertEqual(self.state(), "blocked")
        self.assertFalse(self.h.meta(self.db, "resume:job:source"))
        self.assertEqual(self.db.execute("SELECT state FROM mail").fetchone()[0], "blocked")

    def test_reject_approval_and_escape(self):
        for reason in ["approval", self.wait + " pending", "WAIT-FOR source operations/../bad.md"]:
            (self.h.BASE / "bad.md").write_bytes(b"invalid")
            self.db.execute("UPDATE orders SET summary=? WHERE id='job'", (reason,))
            self.db.execute("UPDATE mail SET summary=?", (reason,))
            workflow.tick(self.h, self.db)
            self.assertEqual(self.state(), "blocked")

    def test_unaccepted_and_corrupt(self):
        self.db.execute("UPDATE orders SET state='submitted' WHERE id='source'")
        workflow.tick(self.h, self.db)
        self.assertEqual(self.state(), "blocked")
        self.db.execute("UPDATE orders SET state='accepted',proof='bad' WHERE id='source'")
        workflow.tick(self.h, self.db)
        self.assertEqual(self.state(), "blocked")

    def test_park(self):
        (self.h.DIR / "agents-parked.flag").touch()
        workflow.tick(self.h, self.db)
        workflow.notify(self.h, self.db)
        self.h.ring.assert_not_called()
        self.assertEqual(self.state(), "blocked")

    def test_queue_for_running_chief_only(self):
        self.assertTrue(workflow.allowed({"status": "running"}, inbox=True))
        self.assertFalse(workflow.allowed({"status": "running"}))
        self.assertFalse(workflow.allowed({"status": "running", "waitingOn": 1}, inbox=True))
        self.assertFalse(workflow.allowed({"status": "error"}, inbox=True))

    def test_uncertain_is_not_replayed(self):
        self.h.ring.side_effect = ["busy", "uncertain"]
        for _ in range(3):
            workflow.notify(self.h, self.db)
        self.assertEqual(self.h.ring.call_count, 2)
        self.assertEqual(self.h.meta(self.db, "outbound"), "uncertain")

    def test_review_dedup_by_digest(self):
        row = {"id": "job", "proof": "first"}
        self.assertTrue(workflow.review_due(self.h, self.db, row))
        self.assertFalse(workflow.review_due(self.h, self.db, row))
        self.assertTrue(workflow.review_due(self.h, self.db, dict(row, proof="updated")))

    def test_no_follow_up_on_unconfirmed_or_editing(self):
        for state in ["sent", "uncertain", "blocked", "cancelled", "submitted"]:
            self.db.execute("UPDATE mail SET state=?,updated=1", (state,))
            workflow.follow_up(self.h, self.db, self.ticket)
        self.db.execute("UPDATE mail SET state='started',updated=1")
        workflow.follow_up(self.h, self.db, dict(self.ticket, dept="04"))
        self.h.ring.assert_not_called()
        workflow.follow_up(self.h, self.db, self.ticket)
        workflow.follow_up(self.h, self.db, self.ticket)
        self.h.ring.assert_called_once_with("02", "follow", "one")


if __name__ == "__main__":
    unittest.main()
