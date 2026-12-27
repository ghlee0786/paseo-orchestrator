"""Integration checks in an isolated staging directory with a fake Paseo transport."""
import contextlib
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock

from . import install


def exercise(runtime, temp):
    for name in ("team.py", "pli_api.py", "AGENT-OPS.md", "GUIDE.md", "agent_workspace.py",
                 "roster.json", "native.json", "pli-agents.json"):
        shutil.copy2(runtime / name, temp / name)
    for name in (install.MODULE, install.DEPLOYED_POLICY):
        if (runtime / name).is_file():
            shutil.copy2(runtime / name, temp / name)
    install.install(temp, True)
    assert (temp / install.DEPLOYED_POLICY).read_text(encoding="utf8") == install.MANIFEST.read_text(encoding="utf8")
    before = {p: p.read_bytes() for p in temp.iterdir() if p.is_file()}
    install.install(temp, True)
    assert all(p.read_bytes() == data for p, data in before.items())
    sys.path.insert(0, str(temp))
    import team as h
    import pli_api as api
    import paseo_workflow as wf
    assert wf.MANIFEST == temp / install.DEPLOYED_POLICY
    assert h.PD == wf.policy.lead_role

    h.BASE = temp / "project"
    h.HAND = h.BASE / "HANDOFF.md"
    h.EVID = h.BASE / "operations" / "paseo"
    h.EVID.mkdir(parents=True)
    h.HAND.write_text(h.MARK, encoding="utf8")
    assert h.DB.parent == temp
    h.scope()
    h.gram = Mock(side_effect=AssertionError("No network"))
    h.wake = Mock(side_effect=AssertionError("No subprocess"))
    h.subprocess.run = Mock(side_effect=AssertionError("No subprocess"))
    agents = api.cfg()["agents"]
    agent = {"status": "idle", "waitingOn": 0}
    calls = []

    def fake_cli(*args, **kw):
        if args[0] == "ls":
            return [dict(agent, id=uid, cwd=str(h.BASE), archivedAt=None, workspaceId=h.PLAN["workspace"])
                    for uid in agents.values()]
        assert args[0] == "send" and args[2:5] == ("--behavior", "queue", "--no-wait")
        calls.append(args[1])
        return {"agentId": args[1], "status": "queued"}

    api.cli = fake_cli
    with contextlib.closing(h.connect()) as db:
        role = "03" if h.DESK else "10"
        slot = h.LOCAL[role]
        ticket = dict(id="example", token="ab1234567890", slot=slot["key"], title="check", task="example",
                      scope=h.MARK, session=slot["session"], dept=role, issuer=h.ROSTER["01"]["session"],
                      workspace=slot["ws"], created=100, due=300, after="")
        batch = [{"ticket": ticket}]
        assert h.exchange(db, batch)[0]["state"] == "sent"
        assert calls == [agents[role]]
        assert h.exchange(db, batch)[0]["state"] == "sent" and len(calls) == 1
        h.work(db, role, "take", ticket["token"])
        db.execute("UPDATE mail SET updated=10")
        agent["status"] = "running"
        h.exchange(db, batch)
        assert len(calls) == 1
        agent.update(status="idle", waitingOn=1)
        h.exchange(db, batch)
        assert len(calls) == 1
        agent["waitingOn"] = 0
        h.exchange(db, batch)
        h.exchange(db, batch)
        assert calls == [agents[role]] * 2
        h.work(db, role, "blocked", ticket["token"], "approval needed")
        db.execute("UPDATE mail SET updated=1")
        assert h.exchange(db, batch)[0]["state"] == "blocked" and len(calls) == 2
        print("PASS scoped Agent queue, busy, permission, one follow-up, blocked")
        if not h.DESK:
            return
        calls.clear()
        h.create(db, "03", "source", "synthetic prerequisite")
        h.create(db, "02", "ledger", "synthetic checkpoint")
        key = h.getorder(db, "ledger")["token"]
        item = json.loads(h.getorder(db, "ledger")["ticket"])
        h.exchange(db, [{"ticket": item}])
        h.work(db, "02", "take", key)
        h.work(db, "02", "blocked", key, "WAIT-FOR source operations/step.md")
        for operation in ("start", "report", "blocked"):
            try:
                h.work(db, "02", operation, key, "change before acceptance")
            except ValueError as error:
                assert str(error) == "dependency still blocked"
            else:
                raise AssertionError("bypassed checkpoint through " + operation)
        receipt = h.exchange(db, [{"ticket": item}])[0]
        h.receive(db, item, receipt)
        wf.tick(h, db)
        get = lambda: h.getorder(db, "ledger")["state"]
        assert get() == "blocked"
        proof = h.EVID / "source.txt"
        proof.write_bytes(b"report")
        db.execute("UPDATE orders SET state='submitted',proof=?,evidence=? WHERE id='source'",
                   (hashlib.sha256(b"report").hexdigest(), str(proof)))
        source = h.getorder(db, "source")
        assert wf.review_due(h, db, source) and not wf.review_due(h, db, source)
        h.resolve(db, "source", "accept")
        wf.tick(h, db)
        assert get() == "blocked"
        (h.BASE / "operations" / "step.md").write_text("continue", encoding="utf8")
        proof.write_bytes(b"corrupted")
        wf.tick(h, db)
        assert get() == "blocked"
        proof.write_bytes(b"report")
        db.execute("UPDATE mail SET summary='mismatch' WHERE token=?", (key,))
        wf.tick(h, db)
        assert get() == "blocked"
        db.execute("UPDATE mail SET summary=? WHERE token=?", (receipt["summary"], key))
        park = temp / "agents-parked.flag"
        park.touch()
        wf.tick(h, db)
        assert get() == "blocked"
        park.unlink()
        agent["status"] = "running"
        calls.clear()
        db.execute("UPDATE events SET at=10 WHERE notify=1")
        h.notify(db)
        h.notify(db)
        assert calls == [agents["01"]] and h.meta(db, "outbound") == "sent"
        wf.tick(h, db)
        wf.tick(h, db)
        h.receive(db, item, receipt)
        assert get() == "queued" and h.getorder(db, "ledger")["token"] == key
        assert db.execute("SELECT count(*) FROM events WHERE state='resumed'").fetchone()[0] == 1
        h.sync(db)
        assert get() == "busy"
        agent["status"] = "idle"
        h.sync(db)
        h.sync(db)
        assert get() == "sent" and calls == [agents["01"], agents["02"]]
        assert "operations/step.md" in h.work(db, "02", "take", key)
        h.work(db, "02", "start", key, "next step")
        h.work(db, "02", "report", key, "done")
        h.sync(db)
        assert get() == "submitted"
        h.resolve(db, "ledger", "accept")
        assert get() == "accepted"
        print("PASS checkpoint, corrupt evidence, receipt mismatch, park, busy chief, stale poll, single resume to acceptance")


def main():
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    with tempfile.TemporaryDirectory() as folder:
        exercise(Path(sys.argv[1]).resolve(strict=True), Path(folder))


if __name__ == "__main__":
    main()
