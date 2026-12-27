"""Read the existing playlist team ledger and address its registered Paseo agents."""
import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path(os.getenv("LOCALAPPDATA", ".")) / "Paseo-Connect" / "playlist"
SLOTS = dict(zip((f"{i:02}" for i in range(1, 14)), (
    "제작 총괄", "원장관리", "의사결정", "영상 편집", "전용 편집", "품질 감사", "검수 지원",
    "출력 독립검수", "동물 채널 조사", "여성 소재 조사", "원본 선정", "일본어 콘티", "성과 분석")))
SIDES = {"desk": list(SLOTS)[:8], "gram": list(SLOTS)[8:]}
SIDEBY = {n: s for s, ids in SIDES.items() for n in ids}


def probe(side, op="list", **data):
    if side == "desk":
        python = Path(sys.executable).with_name("python.exe")
        cmd = [str(python), "-I", "-B", "-X", "utf8", str(ROOT / "host_probe.py")]
    else:
        config = json.loads((HOME / "dashboard.local.json").read_text("utf-8-sig"))
        gram, alias = config["gram"], config["alias"]
        if not (re.fullmatch(r"\w[\w.-]*@[\w.-]+", gram) and re.fullmatch(r"\w[\w.-]*", alias)):
            raise ValueError("Invalid host")
        packed = base64.b64encode(zlib.compress((ROOT / "host_probe.py").read_bytes())).decode()
        code = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{packed}')))"
        cmd = ["ssh.exe", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "HostKeyAlias=" + alias, "-o", "ConnectTimeout=6", gram,
               'python.exe -I -B -X utf8 -c "' + code + '"']
    result = subprocess.run(cmd, input=json.dumps(dict(side=side, op=op, **data)).encode(),
                            capture_output=True, timeout=78 if op == "send" else 24,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(f"probe {side} exited {result.returncode}")
    return json.loads(result.stdout)
