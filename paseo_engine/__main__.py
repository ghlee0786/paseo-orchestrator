"""Operator CLI. Only dispatch with --send can contact an agent to assign work."""
import argparse
import json
import sqlite3
import sys
import tempfile
import tomllib
from pathlib import Path

from . import Run, load_module
from .manifest import require
from .transport import PaseoTransport


def parser():
    p = argparse.ArgumentParser(prog="python -m paseo_engine")
    p.add_argument("--module", required=True, type=Path)
    p.add_argument("--db", type=Path)
    p.add_argument("--run")
    actions = p.add_subparsers(dest="action", required=True)
    for name in ("check", "demo", "status", "history"):
        actions.add_parser(name)
    init = actions.add_parser("init")
    init.add_argument("--brief", required=True)
    steps = {}
    for name in ("dispatch", "evidence", "submit", "block", "release", "accept", "rework", "reconcile"):
        steps[name] = actions.add_parser(name)
        steps[name].add_argument("step")
    for name in ("submit", "block", "release", "reconcile", "accept", "rework"):
        steps[name].add_argument("--ticket", required=True)
    for name in ("accept", "rework"):
        steps[name].add_argument("--proof", required=True)
    for name in ("block", "release", "rework", "reconcile"):
        steps[name].add_argument("--reason", required=True)
    steps["reconcile"].add_argument("--outcome", choices=("delivered", "not-delivered"), required=True)
    steps["submit"].add_argument("--file", type=Path, required=True)
    steps["dispatch"].add_argument("--profile", type=Path, required=True)
    steps["dispatch"].add_argument("--send", action="store_true")
    return p


class Simulation:
    def target(self, role):
        return role, "demo", "/example"

    def send(self, role, message):
        return "sent"


def demo(module):
    # Never open a production database or connect to Paseo in this mode.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "demo.sqlite"
        with Run(path, module, "example") as run:
            run.create("Simulation only")
        steps = []
        for step in module.steps:
            with Run(path, module, "example") as run:
                run.dispatch(step.id, Simulation())
                ticket = next(r["ticket"] for r in run.status() if r["step"] == step.id)
                proof = run.report(step.id, ticket, "Simulated evidence for " + step.id)
                run.review(step.id, ticket, proof)
                steps.append(step.id)
        with Run(path, module, "example") as run:
            require(all(r["state"] == "accepted" for r in run.status()), "incomplete simulation")
        return {"mode": "simulation", "module": module.id, "accepted": steps}


def execute(a):
    module = load_module(a.module)
    op = a.action
    if op == "check":
        return {"module": module.id, "version": module.version, "digest": module.digest,
                "steps": [s.id for s in module.steps]}
    if op == "demo":
        return demo(module)
    require(a.db and a.run, "--db and --run required")
    require(op == "init" or a.db.is_file(), "database missing")
    with Run(a.db, module, a.run) as run:
        if op == "init":
            run.create(a.brief)
        if op in ("init", "status"):
            return run.status()
        if op == "history":
            return run.history()
        if op == "evidence":
            return {"report": run.evidence(a.step)}
        if op == "dispatch":
            role = module.step(a.step).role
            rows = run.status()
            require(any(r["step"] == a.step and r["state"] == "ready" for r in rows), "step not ready")
            profile = tomllib.loads(a.profile.read_text(encoding="utf-8-sig"))
            require(profile.get("module") == module.id, "profile for different module")
            require("command" in profile and "bindings" in profile, "incomplete profile")
            bindings = profile["bindings"]
            transport = PaseoTransport(profile["command"], bindings)
            require(role in bindings, "missing target")
            if not a.send:
                return {"preflight": transport.check(role), "sent": False}
            result = run.dispatch(a.step, transport)
            return {"delivery": result, "step": next(r for r in run.status() if r["step"] == a.step)}
        if op == "submit":
            require(a.file.is_file() and a.file.stat().st_size <= 2048, "expected a small UTF-8 report")
            return {"proof": run.report(a.step, a.ticket, a.file.read_text(encoding="utf-8-sig"))}
        if op == "block":
            run.report(a.step, a.ticket, a.reason, blocked=True)
        elif op == "release":
            run.release(a.step, a.ticket, a.reason)
        elif op == "reconcile":
            run.reconcile(a.step, a.ticket, a.outcome == "delivered", a.reason)
        elif op in ("accept", "rework"):
            run.review(a.step, a.ticket, a.proof, rework=a.reason if op == "rework" else None)
        return run.status()


def main():
    try:
        result = execute(parser().parse_args())
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if isinstance(result, dict):
            if result.get("delivery", "sent") != "sent" or result.get("preflight", "ready") != "ready":
                return 3
    except (ValueError, OSError, sqlite3.Error) as err:
        print(str(err), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
