"""All CLI invocations in these tests are simulated."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from paseo_engine.transport import PaseoTransport


def response(data, code=0):
    return subprocess.CompletedProcess([], code, json.dumps(data).encode(), b"private diagnostic")


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.run = self.enterContext(patch("paseo_engine.transport.subprocess.run"))
        self.command = ["fake-node", "/cli/bin/paseo"]
        self.binding = {"agent_id": "agent-a", "workspace_id": "w", "cwd": str(Path.cwd())}
        self.transport = PaseoTransport(self.command, {"worker": self.binding}, timeout=8)
        self.agent = {"id": "agent-a", "workspaceId": "w", "cwd": str(Path.cwd()),
                      "status": "idle", "archivedAt": None, "waitingOn": 0}

    def test_check_only_and_recheck_on_send(self):
        self.run.side_effect = [response([self.agent]), response([dict(self.agent, workspaceId="other")])]
        self.assertEqual(self.transport.check("worker"), "ready")
        self.assertEqual(self.transport.send("worker", "work"), "identity")
        self.assertEqual(self.run.call_count, 2)
        for call in self.run.call_args_list:
            self.assertEqual(call.args[0], [*self.command, "ls", "--json"])

    def test_queued_delivery_and_literal_arguments(self):
        message = '--interrupt "quoted"\n$(whoami) & work'
        for status in ("sent", "queued"):
            with self.subTest(status=status), patch.dict(os.environ, {"PASEO_AGENT_ID": "caller",
                                                                      "PASEO_HOME": "profile"}):
                self.run.reset_mock()
                self.run.side_effect = [response([self.agent]), response({"agentId": "agent-a", "status": status})]
                self.assertEqual(self.transport.send("worker", message), "sent")
                self.assertEqual(self.run.call_count, 2)
                args, kw = self.run.call_args
                self.assertEqual(args[0], [*self.command, "send", "agent-a", "--behavior", "queue",
                                           "--no-wait", "--json", "--", message])
                self.assertFalse(kw["shell"])
                self.assertEqual(kw["timeout"], 8)
                self.assertNotIn("PASEO_AGENT_ID", kw["env"])
                self.assertEqual(kw["env"]["PASEO_HOME"], "profile")

    def test_identity_errors_never_send(self):
        for rows in ([], [self.agent, self.agent], [dict(self.agent, id="agent-b")],
                     [dict(self.agent, workspaceId="other")], [dict(self.agent, cwd=".")],
                     [dict(self.agent, cwd=str(Path.cwd().parent))], [dict(self.agent, cwd=None)],
                     [dict(self.agent, archivedAt="yesterday")]):
            with self.subTest(rows=rows):
                self.run.reset_mock()
                self.run.return_value = response(rows)
                self.assertEqual(self.transport.send("worker", "work"), "identity")
                self.run.assert_called_once()
                self.assertIn("ls", self.run.call_args.args[0])

    def test_unavailable_or_permission_pending_never_send(self):
        for update, state in (({"status": "running"}, "busy"), ({"status": "error"}, "offline"),
                              ({"pendingPermissions": ["pending"]}, "busy"), ({"waitingOn": 1}, "busy")):
            with self.subTest(update=update):
                self.run.reset_mock()
                self.run.return_value = response([dict(self.agent, **update)])
                self.assertEqual(self.transport.send("worker", "work"), state)
                self.run.assert_called_once()

    def test_transport_failure_before_and_after_attempt(self):
        for failure in (OSError("private"), subprocess.TimeoutExpired("cli", 8), response([], 1),
                        subprocess.CompletedProcess([], 0, b"bad json", b"private")):
            with self.subTest(failure=failure):
                self.run.reset_mock()
                self.run.side_effect = [failure, response([self.agent]), failure]
                self.assertEqual(self.transport.send("worker", "work"), "offline")
                self.assertEqual(self.transport.send("worker", "work"), "uncertain")
                self.assertEqual(self.run.call_count, 3)

    def test_unconfirmed_delivery_is_never_replayed(self):
        ack = {"agentId": "agent-a", "status": "sent"}
        for item in (None, {}, dict(ack, agentId="other"), dict(ack, status="error"),
                     dict(ack, status="timeout"), dict(ack, accepted=False),
                     dict(ack, activeTurnBehavior="interrupt"), dict(ack, error="failed")):
            with self.subTest(reply=item):
                self.run.reset_mock()
                self.run.side_effect = [response([self.agent]), response(item)]
                self.assertEqual(self.transport.send("worker", "work"), "uncertain")
                self.assertEqual(self.run.call_count, 2)

    def test_invalid_inputs_never_call_cli(self):
        self.assertEqual(self.transport.send("unbound", "work"), "identity")
        with self.assertRaises(ValueError):
            self.transport.send("worker", "")
        for cmd, bindings in ((["wrapper.cmd"], {}), (self.command, {"a": {}, "b": self.binding}),
                              (self.command, {"a": self.binding, "b": self.binding}),
                              (self.command, {"a": dict(self.binding, agent_id="--help")})):
            with self.assertRaises(ValueError):
                PaseoTransport(cmd, bindings)
        self.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
