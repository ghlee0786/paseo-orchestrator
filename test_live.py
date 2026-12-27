"""Offline guard tests. No production messages, SSH access or local daemon needed."""
import concurrent.futures
import http.client
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "live"))
from bridge import Bridge, format_message
from playlist import SIDES
from serve import Server
from native import handle
from host_probe import send_verified
from integrations.videoflow.install import install_file


class LiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.calls = []
        self.b = Bridge(self.home, self.fake)
        self.req = dict(role="10", mode="chief", id="a"*32, text="한글 테스트")
        with closing(self.connect()) as c, c:
            c.executescript("""
              create table orders(id text,dept text,state text,updated real,summary text,
                                  proof text,ticket text,alert text);
              create table events(id text,state text,at real,info text);
              create table meta(key text,val real);
              insert into meta values('heartbeat',0);
            """)
            c.execute("update meta set val=?", (time.time(),))
        for s in SIDES:
            self.b.refresh(s)

    def connect(self):
        return sqlite3.connect(self.home / "paseo-pli.sqlite")

    def fake(self, side, op="list", **params):
        if op == "list":
            return {"server": "hidden-host", "workspace": "hidden-workspace",
                    "panes": {n: dict(state="idle", agent="private-" + n) for n in SIDES[side]},
                    "worker_steps": {"po-sample": {"received": 3, "started": 4, "submitted": 5}}}
        self.calls.append((side, params))
        return {"status": "queued"}

    def test_two_hosts_no_private_ids(self):
        data = self.b.state()
        self.assertEqual([len(h["panes"]) for h in data["hosts"].values()], [8,5])
        self.assertNotIn("hidden-", json.dumps(data))
        self.assertNotIn("private-", json.dumps(data))

    def test_default_chief(self):
        self.assertEqual(self.b.send(self.req)["dest"], "01")
        self.assertEqual(self.calls[0][0], "desk")
        self.assertIn(self.req["text"], self.calls[0][1]["text"])
        self.assertNotIn(self.req["text"], json.dumps(self.b.state(), ensure_ascii=False))

    def test_direct_requires_exact_role(self):
        direct = dict(self.req, mode="direct")
        for bad in ("", "01", "11"):
            with self.assertRaises(ValueError):
                self.b.send(dict(direct, confirm=bad))
        self.assertFalse(self.calls)
        self.assertEqual(self.b.send(dict(direct, confirm="10"))["dest"], "10")
        self.assertEqual(self.calls[0][0], "gram")

    def test_only_chief_assigns(self):
        req = dict(self.req, mode="assign", departments=["03", "10"])
        result = self.b.send(req)
        self.assertEqual(result["dest"], "01")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(set(result["tasks"].values())), 2)
        for n, task in result["tasks"].items():
            self.assertIn(f"assign {n} {task}", self.calls[0][1]["text"])
        self.assertEqual(self.b.state()["book"]["orders"], [])

    def test_running_chief_priority_is_limited_to_assignments(self):
        self.b.hosts["desk"]["panes"]["01"]["state"] = "running"
        req = dict(self.req, mode="assign", departments=["02","03"])
        first = self.b.send(req)
        self.assertTrue(self.b.send(req)["duplicate"])
        self.b.send(dict(self.req, id="b"*32))
        self.b.send(dict(self.req, id="c"*32, mode="direct", confirm="10"))
        self.assertEqual([(s, p["role"], p["assignment"]) for s, p in self.calls],
                         [("desk","01",True), ("desk","01",False), ("gram","10",False)])
        self.assertEqual(first["status"], "queued")
        for role, task in first["tasks"].items():
            self.assertEqual(self.calls[0][1]["text"].count(f"assign {role} {task} "), 1)

    def test_transport_never_interrupts_or_steers_ordinary_messages(self):
        for role, side, assign, behavior in [
                ("01","desk",True,"steer"), ("01","desk",False,"queue"),
                ("01","gram",True,"queue"), ("02","desk",True,"queue"),
                ("10","gram",False,"queue"), ("01","desk","true","queue")]:
            for status in ("sent","queued"):
                with self.subTest(role=role, side=side, assign=assign, status=status):
                    api = Mock()
                    api.cli.return_value = dict(agentId="lead", status=status)
                    actual = send_verified(api, {"agent":"lead"}, role,
                                           dict(text="t", side=side, assignment=assign))
                    api.cli.assert_called_once_with("send", "lead", "--behavior", behavior,
                                                    "--no-wait", "t", timeout=45)
                    self.assertEqual(actual, {"status":status})

    def test_priority_delivery_uncertain_never_retries(self):
        for reply in (None, TimeoutError(), {"agentId":"wrong","status":"sent"},
                      {"agentId":"lead","status":"sent","accepted":False},
                      {"agentId":"lead","status":"unknown"}):
            api = Mock()
            api.cli.side_effect = [reply]
            self.assertEqual(send_verified(api, {"agent":"lead"}, "01",
                                           dict(side="desk", text="t", assignment=True)),
                             {"status":"uncertain"})
            self.assertEqual(api.cli.call_count, 1)

    def test_native_assignment_probes_only_required_hosts(self):
        checks = []
        def offline(side, op="list", **params):
            if op == "list":
                checks.append(side)
                if side == "gram":
                    raise TimeoutError()
            return self.fake(side, op, **params)
        self.b.transport = offline
        req = dict(self.req, op="send", mode="assign", departments=["02","03"])
        self.assertEqual(handle(req, self.b)["dest"], "01")
        self.assertEqual(checks, ["desk"])
        for roles in (["10"], ["02","10"]):
            checks.clear()
            with self.assertRaises(ValueError):
                handle(dict(req, id="d"*32, departments=roles), self.b)
            self.assertCountEqual(checks, ["desk","gram"])
        self.assertEqual(len(self.calls), 1)

    def test_reject_invalid_routes(self):
        for roles in (["01"], ["14"], ["10","10"], [], ["10","xy"]):
            with self.assertRaises(ValueError):
                self.b.send(dict(self.req,mode="assign",departments=roles))
        for text in (" ", "a"*3201, "\x00"):
            with self.assertRaises(ValueError):
                format_message(dict(self.req,text=text))
        self.assertFalse(self.calls)

    def test_parallel_duplicate_one_delivery(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(self.b.send, [self.req]*6))
        self.assertEqual(len(self.calls),1)
        with self.assertRaises(ValueError):
            self.b.send(dict(self.req,text="other"))

    def test_uncertain_not_replayed_after_restart(self):
        def broken(*a, **kw):
            raise TimeoutError()
        self.b.transport = broken
        self.assertEqual(self.b.send(self.req)["status"], "uncertain")
        again = Bridge(self.home, self.fake).send(self.req)
        self.assertTrue(again["duplicate"])
        self.assertFalse(self.calls)

    def test_offline_gram_does_not_freeze_desktop(self):
        self.b.hosts["gram"]["at"] -= 60
        self.assertEqual(self.b.state()["hosts"]["gram"]["panes"]["10"]["state"],"offline")
        with self.assertRaises(ValueError):
            self.b.send(dict(self.req,mode="assign",departments=["10"]))
        self.assertEqual(self.b.send(self.req)["dest"],"01")

    def test_permission_blocks_send(self):
        for state in ("permission","identity","parked","error"):
            self.b.hosts["desk"]["panes"]["01"]["state"] = state
            with self.assertRaises(ValueError):
                self.b.send(self.req)
        self.assertFalse(self.calls)

    def test_ledger_unavailable(self):
        with closing(self.connect()) as c, c:
            c.execute("update meta set val=0")
            c.execute("insert into orders values ('work','10','started',3,'','',?,'')",
                      (json.dumps(dict(id="work", dept="10", title="test")),))
        with self.assertRaises(ValueError):
            self.b.send(dict(self.req, mode="assign", departments=["03"]))
        self.assertFalse(self.calls)

    def test_empty_ledger_can_wake(self):
        with closing(self.connect()) as c, c:
            c.execute("update meta set val=0")
        self.assertEqual(self.b.send(dict(self.req,mode="assign",departments=["03"]))["dest"],"01")

    def test_worker_phases_cannot_accept(self):
        with closing(self.connect()) as c, c:
            t = dict(id="po-sample", dept="10", title="test", token="hidden-key")
            c.execute("insert into orders values ('po-sample','10','sent',2,'','',?,'')",
                      (json.dumps(t),))
            c.execute("insert into events values ('po-sample','queued',1,'')")
        o = self.b.state()["book"]["orders"][0]
        self.assertEqual(set(o["steps"]), {"queued","received","started"})
        self.assertTrue(o["worker_submitted"])
        self.assertEqual(o["state"], "sent")
        self.assertNotIn("hidden-key",str(o))

    def test_late_sync_does_not_shift_earlier_steps(self):
        with closing(self.connect()) as c, c:
            t = dict(id="timing", dept="02", title="test")
            c.execute("insert into orders values ('timing','02','accepted',9,'done','ok',?,'')",
                      (json.dumps(t),))
            c.executemany("insert into events values ('timing',?,?,?)", [
                ("queued",1,""), ("transport",1.5,"uncertain"), ("transport",2,"sent"),
                ("received",3,"02"), ("started",4,""), ("submitted",5,""),
                ("sent",6,""), ("received",7,"confirmed by receipt book"),
                ("submitted",8,""), ("accepted",9,"")])
        o = self.b.state()["book"]["orders"][0]
        self.assertEqual(o["steps"],dict(queued=1,sent=2,received=3,started=4,submitted=5,accepted=9))

    def test_gram_clock_offset_only_changes_display(self):
        with closing(self.connect()) as c, c:
            t = dict(id="po-sample", dept="10", title="test")
            c.execute("insert into orders values ('po-sample','10','accepted',10,'ok','hash',?,'')",
                      (json.dumps(t),))
            c.executemany("insert into events values ('po-sample',?,?,'')",
                          [("queued",4), ("sent",7), ("accepted",10)])
        host = self.b.hosts["gram"]
        host["measured"] = host["at"] - 3
        host["worker_steps"]["po-sample"]["sent"] = 2
        steps = self.b.state()["book"]["orders"][0]["steps"]
        self.assertEqual(steps, dict(queued=4,sent=5,received=6,started=7,submitted=8,accepted=10))
        with closing(self.connect()) as c:
            self.assertEqual(c.execute("select at from events where state='sent'").fetchone()[0],7)

    def test_stale_workspace_never_sends_or_opens(self):
        for op in ["open","send"]:
            with self.assertRaises(ValueError):
                handle(dict(self.req, op=op, channel="invest"), self.b)
        self.assertEqual(self.calls, [])

    def test_native_snapshot_has_no_local_server_dependency(self):
        data = handle({"op": "state"}, self.b)
        self.assertTrue(data["book"]["remote_events"])
        self.assertEqual(sum(len(h["panes"]) for h in data["hosts"].values()), 13)
        self.assertEqual(self.calls, [])

    def test_native_navigation_is_scoped(self):
        for n in ("01","04","09","13"):
            self.assertEqual(handle(dict(op="open",role=n),self.b),
                             dict(agentId="private-"+n,serverId="hidden-host"))
        with self.assertRaises(KeyError):
            handle(dict(op="open",role="14"),self.b)
        with self.assertRaises(ValueError):
            handle(dict(op="exec",role="01"),self.b)
        self.assertEqual(self.calls, [])

    def test_native_and_web_share_delivery_receipts(self):
        req = dict(self.req,op="send",mode="assign",departments=["07","13"])
        result = handle(req,self.b)
        self.assertEqual(result["dest"],"01")
        self.assertTrue(self.b.send(req)["duplicate"])
        self.assertEqual(len(self.calls),1)

    def test_loopback_only(self):
        with Server(self.b) as server:
            def query(method, path, **headers):
                t = threading.Thread(target=server.handle_request)
                t.start()
                with closing(http.client.HTTPConnection(server.address, timeout=3)) as cli:
                    cli.request(method, path, headers=headers)
                    res = cli.getresponse()
                    res.read()
                t.join()
                return res.status
            auth = {"X-Dashboard": server.token}
            self.assertEqual(query("GET","/state"),403)
            self.assertEqual(query("GET","/state", **auth),200)
            self.assertEqual(query("GET","/state",Host="untrusted",**auth),403)
            self.assertEqual(query("POST","/send",Origin="https://example.org",**auth),403)
            self.assertEqual(query("GET","/../live/bridge.py",**auth),404)
            self.assertFalse(self.calls)

    def test_same_directory_install(self):
        path = self.home / "worker.py"
        install_file(path,"first")
        install_file(path,"second")
        self.assertEqual(path.read_text(),"second")
        self.assertFalse(list(self.home.glob(".worker.py.*")))


if __name__ == "__main__":
    unittest.main()
