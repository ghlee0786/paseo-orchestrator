"""Local delivery receipts. Orders and acceptance belong exclusively to the host ledger."""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from pathlib import Path

from playlist import HOME, SIDEBY, SIDES, SLOTS, probe, DB_NAME, CHANNEL, COMMAND, LABEL, AUXILIARY

TTL = 22
SENDABLE = ("idle", "closed", "stopped", "running")
RESULTS = ("sent", "queued", "uncertain", "unavailable", "busy", "identity")


def ledger(home):
    db = (home / DB_NAME).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(db, uri=True, timeout=1)) as c:
        c.row_factory = sqlite3.Row
        c.execute("begin")
        hb = c.execute("select val from meta where key='heartbeat'").fetchone()
        rows = c.execute("""select id, dept, state, updated, summary, proof, ticket, alert from orders
            where state not in ('accepted','cancelled')
            or rowid in (select rowid from orders order by updated desc limit 40)
            or rowid in (select rowid from orders where id like 'po-%' order by updated desc limit 160)
            or rowid in (select max(rowid) from orders group by dept) order by updated desc""")
        orders = []
        for r in rows:
            t = json.loads(r["ticket"])
            if t["id"] != r["id"] or t["dept"] != r["dept"] or r["dept"] not in SLOTS:
                continue
            # The watcher may record sent, received and submitted again after the
            # real worker has finished. Use the first observed milestone per job.
            steps = dict(c.execute("""select case when state='transport' then 'sent' else state end,
                    min(at) from events where id=? and
                    (state in ('queued','sent','received','started','submitted','accepted')
                     or (state='transport' and info='sent')) group by 1""", (r["id"],)))
            orders.append(dict(id=r["id"], role=r["dept"], state=r["state"], updated=r["updated"],
                               title=t["title"][:120], summary=(r["summary"] or "")[:500],
                               evidence=bool(r["proof"]), alert=(r["alert"] or "")[:160], steps=steps))
        standby = all(o["state"] in ("submitted", "cancelled", "accepted") for o in orders)
        return {"orders": orders, "heartbeat": float(hb[0]) if hb else 0, "standby": standby}


def format_message(req):
    mode, n, rid = req["mode"], req["role"], req["id"]
    if n not in SLOTS or not re.fullmatch("[a-f0-9]{32}", rid):
        raise ValueError("target")
    text = req["text"].strip()
    if not 1 <= len(text) <= 3200 or "\x00" in text:
        raise ValueError("text")
    tag = "po-" + rid[:16]
    prefix = f"[{LABEL} 대시보드 {tag} · 선택 패널 {n} {SLOTS[n]}] "
    if mode == "chief":
        return "01", prefix + "총괄에게 보낸 사용자 메시지\n" + text, {}
    if mode == "direct" and n != "01" and req.get("confirm") == n:
        return n, prefix + "사용자가 이 담당자에게 직접 보낸 메시지\n" + text, {}
    roles = req.get("departments")
    if (mode != "assign" or not isinstance(roles, list) or not 1 <= len(roles) <= 12
            or len(set(roles)) != len(roles) or any(k not in SLOTS or k == "01" or k in AUXILIARY for k in roles)):
        raise ValueError("departments")
    ids = {k: tag + "-" + k for k in roles}
    commands = "\n".join(f'{COMMAND} assign {k} {v} "<담당별 업무>" --title "<업무 제목>"'
                         for k, v in ids.items())
    msg = (prefix + "01 총괄 신규 배정. 기존 작업은 취소하지 말고 다음 안전한 도구 호출에서 "
           "새 배정부터 처리한 뒤 이전 작업도 이어가세요. 기존 승인·보류·편집 슬롯·선행 조건을 지키세요.\n"
           "본인 PowerShell에서 아래 ID와 부서로 배정하세요. 사용자 요청에서 담당별 업무와 제목을 작성해 "
           "안전하게 인용하고, 독립 건은 한 번의 도구 호출에서 각 명령을 실행해 종료 코드를 확인하세요. "
           "기등록 ID는 반복하지 마세요. 기존 업무 종료나 전체 현황 보고를 기다리지 마세요. "
           f"결과가 오면 해당 ID의 증거를 확인하고 합당한 건만 {COMMAND} accept 후 보고하세요. "
           "막힌 건은 사유를 알리고 다른 업무를 변경하지 마세요.\n"
           + commands + "\n사용자 요청\n" + text)
    return "01", msg, ids


class Bridge:
    def __init__(self, home=HOME, transport=probe):
        self.home, self.transport = home, transport
        self.db = home / "dashboard-receipts.sqlite"
        self.hosts = {}
        self.lock = threading.Lock()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("""create table if not exists delivery
                (id text primary key, digest text, dest text, mode text, tasks text, at real, status text)""")

    def refresh(self, side):
        try:
            data = self.transport(side)
            if set(data["panes"]) != set(SIDES[side]):
                raise ValueError("roles")
        except Exception:
            with self.lock:
                self.hosts.setdefault(side, {})["ok"] = False
            return
        with self.lock:
            self.hosts[side] = dict(data, at=time.time(), ok=True)

    def host(self, side):
        with self.lock:
            h = self.hosts.get(side, {}).copy()
        h["checked"] = "ok" in h
        h["ok"] = bool(h.get("ok") and time.time() - h["at"] < TTL)
        return h

    def target(self, n, inspect=False):
        h = self.host(SIDEBY[n])
        if not h["ok"] or h["panes"][n]["state"] not in (SENDABLE + (("permission",) if inspect else ())):
            raise ValueError("unavailable")
        return [h["server"], h["workspace"], h["panes"][n]["agent"]]

    def open_agent(self, n):
        dest = self.target(n, inspect=True)
        reply = self.transport(SIDEBY[n], "check", role=n, target=dest)
        if reply["status"] != "verified":
            raise ValueError("target changed")
        exe = Path(os.environ["ProgramFiles"]) / "Paseo" / "Paseo.exe"
        subprocess.Popen([str(exe), f"paseo://h/{dest[0]}/agent/{dest[2]}"], cwd=exe.parent,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"status": "opened"}

    def state(self):
        hosts = {}
        for side, roles in SIDES.items():
            h = self.host(side)
            panes = {}
            for n in roles:
                row = h.get("panes", {}).get(n, {})
                panes[n] = {k: row.get(k) for k in ("state", "model", "effort", "updated", "last_input")}
                panes[n]["title"] = row.get("title") or SLOTS[n]
                if not h["ok"]:
                    panes[n]["state"] = "offline" if h["checked"] else "checking"
            hosts[side] = dict(ok=h["ok"], at=h.get("at"), panes=panes)
        try:
            book = ledger(self.home)
            gram = self.host("gram")
            history = gram.get("worker_steps") or {}
            # Approximate only the displayed time. Do not modify either ledger.
            skew = (gram["at"] - gram["measured"]) if gram.get("measured") else 0
            book["gram_clock_delta"] = round(skew, 2)
            for order in book["orders"]:
                if SIDEBY[order["role"]] == "gram":
                    evidence = history.get(order["id"], {})
                    for step in ("sent", "received", "started", "submitted"):
                        if step not in evidence:
                            continue
                        # Only a verified desktop receipt can advance submission.
                        if step == "submitted" and not order["evidence"]:
                            continue
                        order["steps"][step] = evidence[step] + skew
                    if order["state"] not in ("accepted", "submitted", "cancelled", "blocked"):
                        order["worker_submitted"] = "submitted" in evidence
            book["remote_events"] = gram["ok"] and gram.get("worker_steps") is not None
        except Exception:
            book = None
        with closing(sqlite3.connect(self.db)) as db:
            deliveries = [dict(id=i, dest=d, mode=m, tasks=json.loads(t), at=a, status=s)
                          for i, d, m, t, a, s in db.execute(
                              "select id,dest,mode,tasks,at,status from delivery order by at desc limit 25")]
        return dict(hosts=hosts, book=book, deliveries=deliveries, now=time.time(),
                    channel=CHANNEL, label=LABEL, auxiliary=AUXILIARY)

    def send(self, req):
        n, text, ids = format_message(req)
        rid = req["id"]
        digest = hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("begin immediate")
            prev = db.execute("select digest,status from delivery where id=?", (rid,)).fetchone()
            if prev:
                if prev[0] != digest:
                    raise ValueError("request changed")
                return dict(status=prev[1], dest=n, tasks=ids, duplicate=True)
            dest = self.target(n)
            if ids:
                book = ledger(self.home)
                if not book["standby"] and time.time() - book["heartbeat"] > 100:
                    raise ValueError("watcher offline")
                for k in ids:
                    self.target(k)
                if any(o["id"] in ids.values() for o in book["orders"]):
                    raise ValueError("duplicate task")
            db.execute("insert into delivery values(?,?,?,?,?,?,?)",
                       (rid, digest, n, req["mode"], json.dumps(ids), time.time(), "uncertain"))
        try:
            result = self.transport(SIDEBY[n], "send", role=n, target=dest, text=text,
                                    assignment=bool(ids))
            status = result["status"] if result["status"] in RESULTS else "uncertain"
        except Exception:
            status = "uncertain"
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("update delivery set status=? where id=?", (status, rid))
        return dict(status=status, dest=n, tasks=ids)
