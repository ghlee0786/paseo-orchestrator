"""Verify provider histories and attach them to the existing channel workspaces."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ['LOCALAPPDATA']) / 'Paseo-Connect'
CHANNELS = ('invest', 'curation3d', 'instashop')


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def read(p):
    return json.loads(p.read_text('utf-8-sig'))


def save(p, data):
    tmp = p.with_name(p.name + '.new')
    with tmp.open('x', encoding='utf8') as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    tmp.replace(p)


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def plan(ch):
    check(ch in CHANNELS, 'unknown channel')
    folder = BASE / ch
    conf = read(folder / 'native.json')
    roster = read(folder / 'roster.json')
    host = os.environ['COMPUTERNAME'].upper()
    check(host == conf['host'], 'host')
    jobs = {}
    for n, row in roster.items():
        if row['host'] != host:
            continue
        s = conf['slots'][row['key']]
        check(all(row[k] == s[k] for k in ('session', 'role', 'provider'))
              and s['id'] == row['key'] and row['ws'] == conf['workspace'], 'inconsistent slot')
        jobs[n] = dict(s)
    if ch == 'instashop' and '01' in jobs:
        q = read(folder / 'queue-codex.json')
        check(q['slot'] == 'ig08' and q['workspace'] == conf['workspace']
              and q['session'] == read(folder / 'queue-pane.json')['session'], 'queue mismatch')
        jobs['08'] = dict(q, id=q['slot'], dept='운영관리')
    check(len(jobs) == len({s['session'] for s in jobs.values()}) > 0, 'duplicated session')
    return dict(slots=jobs, workspace=conf['workspace'], host=host, channel=ch,
                cwd=str(Path(conf.get('directory', conf['cwd']))), harness=conf['cwd'])


def stage(ch, prepare):
    p = plan(ch)
    folder = BASE / ch
    desk = '01' in p['slots']
    store = Path('D:/Paseo-VideoFlow-Data/session') if desk else HERE / 'session'
    counts = {'active': 0, 'packed': 0}
    for n, s in p['slots'].items():
        f = Path(s['history'])
        check(f.name.endswith(s['session'] + '.jsonl'), 'transcript path '+n)
        check(re.fullmatch('[a-fA-F0-9-]{36}', s['session']), 'session')
        if not f.exists():
            src = f.with_suffix('.jsonl.zst')
            check(src.exists() and s['provider'] == 'codex', 'missing '+n)
            counts['packed'] += 1
            if prepare:
                store.mkdir(parents=True, exist_ok=True)
                backup = store / src.name
                if not backup.exists():
                    shutil.copy2(src, backup)
                check(digest(src) == digest(backup), 'compressed backup')
            continue
        check(f.stat().st_size > 0, 'empty '+n)
        counts['active'] += 1
        if s['provider'] != 'claude':
            continue
        name = re.sub('[^a-zA-Z0-9]', '-', p['cwd'])
        project = Path.home() / '.claude' / 'projects' / name
        if f.parent == project:
            continue
        if prepare:
            if desk and not project.exists():
                dest = store / name
                dest.mkdir(parents=True, exist_ok=True)
                script = "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:VF_JUNCTION -Target $env:VF_STORAGE|Out-Null"
                subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                               env=dict(os.environ,VF_JUNCTION=str(project),VF_STORAGE=str(dest)),
                               check=True, creationflags=subprocess.CREATE_NO_WINDOW)
                check(project.samefile(dest), 'history link')
            project.mkdir(parents=True, exist_ok=True)
            target = project / f.name
            if not target.exists():
                tmp = project / (f.name+'.preparing')
                check(not tmp.exists(), 'interrupted copy')
                shutil.copy2(f, tmp)
                check(digest(tmp) == digest(f), 'changed history')
                tmp.rename(target)
            if not (folder / ('vf-agent-'+n+'.json')).exists():
                check(digest(target) == digest(f), 'conflicting histories')
            extra = f.with_suffix('')
            if extra.is_dir() and not target.with_suffix('').exists():
                check(not any(x.is_symlink() or x.is_junction() for x in extra.rglob('*')), 'linked auxiliary files')
                shutil.copytree(extra, target.with_suffix(''))
        s['history'] = str(project / f.name)
    if prepare:
        check(not (folder / 'native.lock').exists(), 'restoring')
        save(folder / 'vf-plan.json', p)
    print(ch, len(p['slots']), counts, 'staged' if prepare else 'checked', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--prepare', action='store_true')
    args = ap.parse_args()
    for channel in CHANNELS:
        stage(channel, args.prepare)
