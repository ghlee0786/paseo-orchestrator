"""A data-only module contract. No plugin imports, script hooks or path interpolation."""
import hashlib
import re
import tomllib
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,62}", value),
            "invalid identifier")
    return value


def content(value, size):
    require(isinstance(value, str) and value.strip() and "\0" not in value
            and len(value.encode()) <= size, f"expected nonempty UTF-8 text up to {size} bytes")
    return value


@dataclass(frozen=True)
class Step:
    id: str
    role: str
    task: str
    after: tuple[str, ...]


@dataclass(frozen=True)
class Module:
    id: str
    name: str
    version: str
    digest: str
    skill: str
    steps: tuple[Step, ...]

    def step(self, key):
        for s in self.steps:
            if s.id == key:
                return s
        raise ValueError("unknown step")


def load_module(folder):
    root = Path(folder).resolve(strict=True)

    def read(name, limit):
        path = (root / name).resolve(strict=True)
        require(path.parent == root and path.is_file() and path.stat().st_size <= limit,
                "module file outside root or too large")
        return content(path.read_text(encoding="utf-8-sig"), limit)

    raw = read("module.toml", 65536)
    skill = read("SKILL.md", 4096)
    doc = tomllib.loads(raw)
    require({"module", "roles", "steps"} <= doc.keys() <= {"module", "roles", "steps", "legacy"},
            "unknown or missing manifest section")
    info = doc["module"]
    require(isinstance(info, dict) and set(info) == {"api", "id", "name", "version"}
            and type(info["api"]) is int and info["api"] == 1, "unsupported module API")
    roles = doc["roles"]
    require(isinstance(roles, dict) and roles, "no roles")
    for key, label in roles.items():
        identifier(key)
        content(label, 128)
    require(isinstance(doc["steps"], list) and 1 <= len(doc["steps"]) <= 100, "invalid steps")
    steps = {}
    for row in doc["steps"]:
        require(isinstance(row, dict) and {"id", "role", "task"} <= row.keys()
                <= {"id", "role", "task", "after"}, "unknown or missing step field")
        key = identifier(row["id"])
        role = identifier(row["role"])
        require(key not in steps and role in roles, "duplicate step or unknown role")
        after = row.get("after", [])
        require(isinstance(after, list) and len(after) <= 4, "expected up to four prerequisites")
        deps = tuple(identifier(item) for item in after)
        require(len(set(deps)) == len(deps), "duplicate prerequisite")
        steps[key] = Step(key, role, content(row["task"], 1536), deps)
    graph = {s.id: s.after for s in steps.values()}
    require(all(dep in steps for deps in graph.values() for dep in deps), "unknown prerequisite")
    ordered = tuple(steps[k] for k in TopologicalSorter(graph).static_order())
    digest = hashlib.sha256((raw + "\0" + skill).encode()).hexdigest()
    return Module(identifier(info["id"]), content(info["name"], 100),
                  identifier(info["version"]), digest, skill, ordered)
