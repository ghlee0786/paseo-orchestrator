"""Non-interrupting delivery through one operator-configured Paseo CLI profile.

Use the native CLI executable or ["/path/to/node", "/path/to/cli/bin/paseo"].
The command and role bindings are trusted local configuration. Keep credentials
in the local CLI profile. On a second machine, configure that host separately.
The runtime never interprets a workflow message as a command or a CLI option.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path


class PaseoTransport:
    """Check the current agent identity immediately before each delivery.

    A "sent" result acknowledges transport only. Agents may still need to start
    work. Reconcile an "uncertain" result against receipts before any retry.
    """

    def __init__(self, command: list[str], bindings: dict, *, timeout: int = 30):
        def text(value):
            return isinstance(value, str) and bool(value.strip()) and "\0" not in value

        if not isinstance(command, list) or not command or not all(map(text, command)):
            raise ValueError("Expected Paseo executable and optional arguments")
        executable = shutil.which(command[0]) or command[0]
        if Path(executable).suffix.lower() in (".bat", ".cmd"):
            raise ValueError("Use a native executable or Node with the Paseo CLI entry point")
        if type(timeout) is not int or timeout <= 0:
            raise ValueError("Expected a positive timeout in seconds")
        if not isinstance(bindings, dict):
            raise ValueError("Expected role bindings")
        self._command = (executable, *command[1:])
        self._timeout = timeout
        self._targets = {}
        seen = set()
        for role, bound in bindings.items():
            if not text(role) or not isinstance(bound, dict):
                raise ValueError("Invalid role binding")
            agent, workspace, cwd = (bound.get(k) for k in ("agent_id", "workspace_id", "cwd"))
            if not all(map(text, (agent, workspace, cwd))) or agent.startswith("-") or agent in seen:
                raise ValueError("Expected unique agents and complete role bindings")
            directory = Path(cwd).expanduser()
            if not directory.is_absolute():
                raise ValueError("Agent working directory must be absolute")
            self._targets[role] = (agent, workspace, directory.resolve())
            seen.add(agent)

    def _cli(self, *args):
        env = os.environ.copy()
        for key in ("PASEO_AGENT_ID", "PASEO_WORKSPACE_ID", "PASEO_PROJECT_ID", "PASEO_PARENT_AGENT_ID"):
            env.pop(key, None)
        try:
            result = subprocess.run(
                [*self._command, *args], shell=False, env=env, stdin=subprocess.DEVNULL,
                capture_output=True, timeout=self._timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0:
                return json.loads(result.stdout)
        except (OSError, ValueError, subprocess.SubprocessError, RecursionError):
            # CLI diagnostics can contain operator data. Do not return them.
            pass
        return None

    def target(self, role):
        if role not in self._targets:
            raise ValueError("Unknown role")
        agent, workspace, cwd = self._targets[role]
        return agent, workspace, str(cwd)

    def check(self, role: str) -> str:
        """Read-only readiness check. Only a verified idle target is ready."""
        if role not in self._targets:
            return "identity"
        agent, workspace, cwd = self._targets[role]
        listing = self._cli("ls", "--json")
        if not isinstance(listing, list):
            return "offline"
        matches = [a for a in listing if isinstance(a, dict) and a.get("id") == agent]
        if len(matches) != 1:
            return "identity"
        row = matches[0]
        if row.get("workspaceId") != workspace or row.get("archivedAt", True) is not None:
            return "identity"
        try:
            directory = Path(row.get("cwd")).expanduser()
            if not directory.is_absolute() or directory.resolve() != cwd:
                return "identity"
        except (OSError, RuntimeError, TypeError, ValueError):
            return "identity"
        if row.get("waitingOn") or row.get("pendingPermissions"):
            return "busy"
        if row.get("status") in ("idle", "closed", "stopped"):
            return "ready"
        return "busy" if row.get("status") == "running" else "offline"

    def send(self, role: str, message: str) -> str:
        """Attempt one queued send. A preflight refusal never sends a message."""
        if not isinstance(message, str) or not message.strip() or "\0" in message:
            raise ValueError("Expected a nonempty text message")
        state = self.check(role)
        if state != "ready":
            return state
        agent = self._targets[role][0]
        reply = self._cli("send", agent, "--behavior", "queue", "--no-wait", "--json", "--", message)
        if (isinstance(reply, dict) and reply.get("agentId") == agent
                and reply.get("status") in ("sent", "queued")
                and reply.get("activeTurnBehavior", "queue") == "queue"
                and reply.get("accepted", True) is True and not reply.get("error")):
            return "sent"
        return "uncertain"
