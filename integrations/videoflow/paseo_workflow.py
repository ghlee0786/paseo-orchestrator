"""VideoFlow adapter for hosts with an existing SQLite ledger and Paseo agent bindings."""
import json
import re
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

VERSION = "2.0.0"
HERE = Path(__file__).resolve().parent
DEPLOYED_POLICY = "paseo_videoflow.toml"
# The source package reads the selected module. Deployed hosts use a local copy.
MANIFEST = HERE.parents[1] / "modules" / "videoflow" / "module.toml" if __package__ else HERE / DEPLOYED_POLICY


@dataclass(frozen=True)
class Policy:
    lead_role: str
    ledger_role: str
    no_follow_up: frozenset[str]
    checkpoint_root: str
    received_seconds: int
    started_seconds: int
    review_seconds: int

    @classmethod
    def parse(cls, manifest):
        parsed = tomllib.loads(manifest)
        module = parsed.get("module")
        if (not isinstance(module, dict) or module.get("id") != "videoflow"
                or type(module.get("api")) is not int or module["api"] != 1):
            raise ValueError("Expected a VideoFlow API 1 manifest")
        data = parsed.get("legacy")
        if not isinstance(data, dict) or set(data) != set(cls.__annotations__):
            raise ValueError("Expected complete VideoFlow legacy policy")
        disabled = data["no_follow_up"]
        if not isinstance(disabled, list):
            raise ValueError("Expected no_follow_up role list")
        for role in [data["lead_role"], data["ledger_role"], *disabled]:
            if not isinstance(role, str) or not re.fullmatch("[0-9]{2}", role):
                raise ValueError("Invalid VideoFlow role")
        if data["lead_role"] == data["ledger_role"] or data["lead_role"] not in disabled:
            raise ValueError("The lead must be distinct and excluded from follow-ups")
        root = data["checkpoint_root"]
        if not isinstance(root, str) or not re.fullmatch("[a-zA-Z0-9_-]+", root):
            raise ValueError("Invalid checkpoint directory")
        for key in ("received_seconds", "started_seconds", "review_seconds"):
            if type(data[key]) is not int or data[key] <= 0:
                raise ValueError("Expected a positive integer for " + key)
        return cls(**dict(data, no_follow_up=frozenset(disabled)))


policy = Policy.parse(MANIFEST.read_text(encoding="utf-8"))
WAIT = re.compile(r"WAIT-FOR ([a-z0-9][a-z0-9_-]{1,59}) (" + re.escape(policy.checkpoint_root) +
                  r"/[\w./-]+\.md)")
FREE = ("idle", "closed", "stopped")


def allowed(agent, inbox=False):
    if agent.get("waitingOn") or agent.get("pendingPermissions"):
        return False
    return agent["status"] in FREE or (inbox and agent["status"] == "running")


def active(host):
    return not (host.DIR / "agents-parked.flag").exists()


def resume(host, db, job, after):
    """Manual and automatic paths use the same durable one-shot claim."""
    with host.atomic(db):
        row = host.getorder(db, job)
        t = json.loads(row["ticket"])
        host.validate(t)
        match = WAIT.fullmatch(row["summary"])
        host.require(host.DESK and active(host) and row["dept"] == t["dept"] == policy.ledger_role
                     and row["state"] == "blocked" and t["id"] == job != after
                     and row["token"] == t["token"] and match and match[1] == after
                     and host.marker(t) in host.read(host.HAND), "invalid checkpoint")
        root = (host.BASE / policy.checkpoint_root).resolve()
        checkpoint = (host.BASE / match[2]).resolve()
        host.require(root.is_relative_to(host.BASE.resolve()) and checkpoint.is_relative_to(root)
                     and checkpoint.is_file() and checkpoint.stat().st_size, "missing checkpoint")
        prior = host.getorder(db, after)
        path = Path(prior["evidence"]).resolve()
        host.require(prior["state"] == "accepted" and prior["proof"]
                     and path.is_relative_to(host.EVID.resolve())
                     and host.sha(path.read_bytes()) == prior["proof"], "missing dependency proof")
        flag = "resume:" + job + ":" + after
        host.require(not host.meta(db, flag), "already resumed")
        m = db.execute("SELECT * FROM mail WHERE token=?", (t["token"],)).fetchone()
        host.require(m and m["state"] == "blocked" and json.loads(m["ticket"]) == t
                     and m["summary"] == row["summary"], "receipt mismatch")
        now = time.time()
        host.setmeta(db, flag, row["summary"])
        db.execute("UPDATE mail SET state='waiting',updated=?,detail='' WHERE token=?", (now, t["token"]))
        db.execute("UPDATE orders SET state='queued',updated=?,alert='' WHERE id=?", (now, job))
        host.event(db, job, "resumed", after + " " + prior["proof"])
    return job + " resumed"


def tick(host, db):
    if not host.DESK or not active(host):
        return
    host.setmeta(db, "paseo-workflow", VERSION)
    rows = db.execute("SELECT id,summary FROM orders WHERE state='blocked' AND dept=? "
                      "AND summary LIKE 'WAIT-FOR %'", (policy.ledger_role,)).fetchall()
    for row in rows:
        match = WAIT.fullmatch(row["summary"])
        prior = db.execute("SELECT state FROM orders WHERE id=?", (match[1],)).fetchone() if match else None
        if prior and prior[0] not in ("accepted", "cancelled"):
            continue
        try:
            host.require(prior and prior[0] == "accepted", "missing or cancelled dependency")
            resume(host, db, row["id"], match[1])
        except (ValueError, OSError, KeyError, TypeError):
            if host.getorder(db, row["id"])["state"] == "blocked" and active(host):
                host.alert(db, row["id"], "자동 재개 보류. 선행 인수, 증거, 체크포인트와 수신 기록 확인 필요")


def notify(host, db):
    """One queued notice per unread batch. Never replay an ambiguous send."""
    if not active(host):
        return
    with host.atomic(db):
        seq, oldest = db.execute("SELECT MAX(seq),MIN(at) FROM events WHERE notify=1 AND seen IS NULL").fetchone()
        if seq is None or time.time() - oldest < 4:
            return
        if host.meta(db, "outbound", "idle") != "idle":
            return
        host.require(host.PD == policy.lead_role, "unexpected lead agent")
        agent = host.obj("pli-agents")["agents"][policy.lead_role]
        host.setmeta(db, "inbox_agent", agent)
        host.setmeta(db, "pending_check", time.time())
        host.setmeta(db, "outbound", "sending")
    status = host.ring(policy.lead_role, "inbox")
    with host.atomic(db):
        if host.meta(db, "outbound") == "sending":
            retry = status in ("busy", "offline", "identity")
            host.setmeta(db, "outbound", "idle" if retry else status)
            if not retry:
                host.event(db, policy.lead_role, "inbox-" + status, str(seq))


def follow_up(host, db, t):
    """At most one status request per unchanged receipt. Delivery is never a second assignment."""
    if not active(host) or t["dept"] in policy.no_follow_up:
        return
    key = t["token"]
    with host.atomic(db):
        r = db.execute("SELECT state,updated FROM mail WHERE token=?", (key,)).fetchone()
        limit = {"received": policy.received_seconds, "started": policy.started_seconds}.get(r["state"])
        if not limit or time.time() - r["updated"] < limit:
            return
        flag = f"follow:{key}:{r['updated']}"
        if host.meta(db, flag):
            return
        host.setmeta(db, flag, "sending")
    result = host.ring(t["dept"], "follow", key)
    with host.atomic(db):
        if result in ("busy", "offline", "identity"):
            db.execute("DELETE FROM meta WHERE key=?", (flag,))
        else:
            host.setmeta(db, flag, result)
            host.event(db, t["id"], "follow-up", result)


def review_due(host, db, row):
    # Never infer acceptance from age. Keep the item visible in status.
    key = "review:" + row["id"] + ":" + row["proof"]
    with host.atomic(db):
        now = time.time()
        if now - float(host.meta(db, key, "0")) < policy.review_seconds:
            return False
        host.setmeta(db, key, now)
        return True
