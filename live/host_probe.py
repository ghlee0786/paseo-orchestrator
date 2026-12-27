"""Run in the local playlist folder, or via the existing trusted Gram SSH connection."""
import json
import os
import re
import sqlite3
from contextlib import closing
import sys
import time
from pathlib import Path


def send_verified(api, row, n, request):
    # Only new orders to the designated chief may join the active turn. Never
    # interrupt existing work or retry on an ambiguous delivery.
    behavior = ("steer" if n == "01" and request.get("assignment") is True
                and request["side"] == "desk" else "queue")
    try:
        response = api.cli("send", row["agent"], "--behavior", behavior, "--no-wait",
                           request["text"], timeout=45)
    except Exception:
        return {"status": "uncertain"}
    if (not isinstance(response, dict) or response.get("agentId") != row["agent"]
            or response.get("error") or response.get("accepted", True) is not True):
        return {"status": "uncertain"}
    status = response.get("status")
    return {"status": status if status in ("sent", "queued") else "uncertain"}


def run(request):
    channel = request.get("channel", "playlist")
    if channel not in ("playlist","invest","instashop","curation3d"):
        raise ValueError("channel")
    home = Path(os.environ["LOCALAPPDATA"]) / "Paseo-Connect" / channel
    os.chdir(home)
    sys.path.insert(0, str(home))
    import team
    if channel == "playlist":
        import pli_api as api
    else:
        import vf_agents as api

    team.scope()
    cfg = api.cfg()
    expected = {f"{i:02}" for i in (range(1, 9) if request["side"] == "desk" else range(9, 14))}
    other = channel != "playlist"
    if other:
        expected = set(team.LOCAL)
        if team.DESK != (request["side"]=="desk"):
            raise ValueError("wrong machine")
        if channel=="instashop" and team.DESK:
            expected.add("08")
        plan = team.obj("vf-plan")
    if set(cfg["agents"]) != expected or (not other and set(team.LOCAL) != expected):
        raise ValueError("wrong profile")
    server = (home.parent / "daemon" / "server-id").read_text("utf-8-sig").strip()
    if not re.fullmatch("srv_[A-Za-z0-9_-]+", server):
        raise ValueError("bad server")
    active = api.active()
    rows = {}
    listing = api.cli("ls", timeout=12)
    for n, agent in sorted(cfg["agents"].items()):
        records = [a for a in listing if a["id"] == agent]
        a = records[0] if len(records) == 1 else {}
        spec = plan["slots"][n] if other else team.PLAN["slots"][team.LOCAL[n]["key"]]
        folder = Path(plan["cwd"]) if other else team.BASE
        valid = bool(a and not a.get("archivedAt", True) and a["workspaceId"] == cfg["workspace"]
                     and Path(a["cwd"]).expanduser().resolve() == folder.resolve()
                     and re.fullmatch("[a-fA-F0-9-]{36}", agent)
                     and a["provider"] == spec["provider"] + "/" + spec["model"]
                     and (a["thinking"] == spec["effort"] or
                          (n == "01" and spec["effort"] == "high" and a["thinking"] == "max")))
        if valid and not other and int(n) > 2:
            saved = team.obj("agent-" + n)
            valid = saved["id"] == agent and saved["session"] == spec["session"]
        state = "identity" if not valid else "parked" if not active else (
            "permission" if a.get("waitingOn") or a.get("pendingPermissions") else a["status"])
        rows[n] = {"agent": agent, "state": state, "model": a.get("provider", ""),
                   "effort": a.get("thinking", ""), "updated": a.get("updatedAt"),
                   "last_input": a.get("lastUserMessageAt")}
        if other:
            rows[n]["title"] = spec["title"]
    info = {"server": server, "workspace": cfg["workspace"], "panes": rows}
    if request["op"] == "list":
        if request["side"] == "gram":
            try:
                with closing(sqlite3.connect(team.DB.as_uri() +
                                             "?mode=ro", uri=True, timeout=1)) as db:
                    # Short turns can take, start and submit between desktop syncs.
                    history = {}
                    for oid, phase, at in db.execute("""select id,
                        case when state='transport' then 'sent' else state end, min(at)
                        from events where (state in ('received','started','submitted')
                         or (state='transport' and info='sent'))
                        and id in (select id from events order by seq desc limit 900)
                        group by 1,2"""):
                        if re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,59}", oid):
                            history.setdefault(oid, {}).setdefault(phase, at)
                    info["worker_steps"] = history
                    info["measured"] = time.time()
            except sqlite3.Error:
                info["worker_steps"] = None
        return info
    n = request["role"]
    row = rows[n]
    if [server, cfg["workspace"], row["agent"]] != request["target"]:
        return {"status": "identity"}
    if request["op"] == "check" and row["state"] == "permission" and api.active():
        return {"status": "verified"}
    if row["state"] not in ("idle", "closed", "stopped", "running") or not api.active():
        return {"status": "busy" if row["state"] == "permission" else "unavailable"}
    if request["op"] == "check":
        return {"status": "verified"}
    if request["op"] != "send":
        raise ValueError("unknown operation")
    return send_verified(api, row, n, request)


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin.buffer)
        print(json.dumps(run(payload), ensure_ascii=True))
    except Exception:
        sys.exit(2)
