"""One JSON request on standard input from the local Paseo plugin. No listener."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys

from bridge import Bridge
from playlist import SIDES, SIDEBY, CHANNEL, active_channel


def handle(req, bridge):
    op = req["op"]
    if op != "state" and (req.get("channel","playlist") != CHANNEL
                          or (__name__ == "__main__" and active_channel() != CHANNEL)):
        raise ValueError("channel changed")
    if op not in ("state", "open", "send"):
        raise ValueError("operation")
    if op == "open":
        role = req["role"]
        bridge.refresh(SIDEBY[role])
        host, _, agent = bridge.target(role, inspect=True)
        return dict(serverId=host, agentId=agent)
    sides = list(SIDES)
    if op == "send":
        if req["mode"] == "direct":
            sides = [SIDEBY[req["role"]]]
        elif req["mode"] == "chief":
            sides = ["desk"]
        elif req["mode"] == "assign":
            # An unavailable laptop must not stall a desktop-only request.
            roles = req["departments"]
            if not isinstance(roles, list) or not roles:
                raise ValueError("departments")
            sides = sorted({"desk", *(SIDEBY[n] for n in roles)})
    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(bridge.refresh, sides))
    if op == "send":
        if __name__ == "__main__" and active_channel() != CHANNEL:
            raise ValueError("channel changed")
        return bridge.send(req)
    data = bridge.state()
    # Keep active work, one recent record per role and recent dashboard orders.
    book = data["book"]
    if book:
        seen = set()
        recent = {v for d in data["deliveries"][:10] for v in d["tasks"].values()}
        rows = []
        for i, o in enumerate(book["orders"]):
            if (i < 16 or o["role"] not in seen or o["id"] in recent
                    or o["state"] not in ("accepted", "cancelled")):
                rows.append(o)
                seen.add(o["role"])
        book["orders"] = rows
    return data


if __name__ == "__main__":
    try:
        result = handle(json.load(sys.stdin.buffer), Bridge())
    except (ValueError, KeyError, TypeError, AttributeError):
        result = {"status": "refused"}
    except Exception:
        result = {"status": "uncertain"}
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
