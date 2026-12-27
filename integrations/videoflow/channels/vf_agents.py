"""Channel-bound identity, wakeup and delivery for the existing VideoFlow ledger."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import team

D = team.DIR
FLAG = D / 'vf-parked.flag'
DAEMON = D.parent / 'daemon'
CLI = D.parent / 'cli/node_modules/@getpaseo/cli/bin/paseo'
COMMANDS = {'invest':'paseo-team.cmd', 'instashop':'paseo-ig.cmd','curation3d':'paseo-3d.cmd'}
LABELS = {'invest':'투자 챔피언','instashop':'인스타쇼핑','curation3d':'3D 큐레이션'}


def cli(*args,timeout=50):
    env = {k:v for k,v in os.environ.items() if not k.startswith('PASEO_')}
    env['PASEO_HOME'] = str(DAEMON)
    p = subprocess.run([str(team.NODE),str(CLI),*args,'--json'],cwd=D,env=env,capture_output=True,
                       timeout=timeout,creationflags=team.NO_WINDOW,check=True)
    return json.loads(p.stdout)


def cfg():
    p = team.obj('vf-plan')
    x = team.obj('vf-agents')
    expected = set(team.LOCAL)
    if D.name == 'instashop' and team.DESK:
        expected.add('08')
        team.require(p['slots']['08']['session'] == team.obj('queue-codex')['session'],'queue session')
    team.require(p['host']==team.HOST and p['channel']==D.name and D.name in COMMANDS
                 and p['workspace']==x['workspace']==team.PLAN['workspace']
                 and set(x['agents'])==set(p['slots'])==expected and len(set(x['agents'].values()))==len(expected),
                 'channel mismatch')
    for n in expected:
        m = team.obj('vf-agent-'+n)
        s = p['slots'][n]
        team.require(m['workspace']==x['workspace'] and m['id']==x['agents'][n] and m['n']==n
                     and m['session']==s['session'] and (n not in team.LOCAL or s['session']==team.LOCAL[n]['session']),
                     'session mismatch '+n)
    return x


def active():
    return not FLAG.exists()


def records():
    team.scope()
    ids = cfg()['agents']
    p = team.obj('vf-plan')
    listing = {s['id']:s for s in cli('ls') if not s['archivedAt'] and s['workspaceId']==p['workspace']}
    rows = {}
    for n, agent in ids.items():
        r = listing.get(agent)
        s = p['slots'][n]
        team.require(r and Path(r['cwd']).expanduser().resolve()==Path(p['cwd']).resolve()
                     and r['provider']==s['provider']+'/'+s['model'] and r['thinking']==s['effort'], 'model or workspace '+n)
        rows[n] = r
    return rows


def identity(expected):
    x = cfg()
    n = next((k for k,v in x['agents'].items() if v==os.getenv('PASEO_AGENT_ID')),None)
    team.require(n and n in team.LOCAL and (expected is None or n==expected) and active()
                 and os.getenv('PASEO_WORKSPACE_ID')==x['workspace'] and records()[n]['status']=='running',
                 'wrong channel, parked or inactive caller')
    return n


def deliver(n,mode,token):
    if not active():
        return 'offline'
    if n not in team.LOCAL:
        return 'identity'
    cmd = COMMANDS[D.name]
    if mode=='take' and n!=team.PD and re.fullmatch('[a-f0-9]{12}',token):
        text = f'정식 배정. PowerShell에서 {cmd} take {token} 실행 후 현재 건만 처리하세요. 착수와 근거를 원장에 보고하고 보류·권한 조건을 지키세요.'
    elif mode=='inbox' and n==team.PD:
        text = f'원장 알림. PowerShell에서 {cmd} inbox 실행 후 제출 근거와 지시를 대조하고 해당 건만 인수 또는 보완 요청하세요. 중복 배정 금지.'
    else:
        return 'identity'
    try:
        r = records()[n]
    except Exception:
        return 'offline'
    if r.get('pendingPermissions') or r.get('waitingOn') or r['status'] not in ('closed','idle','stopped','running'):
        return 'busy'
    if not active():
        return 'offline'
    try:
        resp = cli('send',r['id'],'--behavior','queue','--no-wait','['+LABELS[D.name]+'] '+text)
        if (resp.get('agentId')==r['id'] and resp.get('status') in ('sent','queued')
                and not resp.get('error') and resp.get('accepted',True) is True):
            return 'sent'
    except Exception:
        pass
    return 'uncertain'


def pending():
    rs = records()
    if any(x['status'] not in ('idle','closed','stopped') or x.get('waitingOn') or x.get('pendingPermissions')
           for x in rs.values()):
        return True
    c = team.connect()
    try:
        return bool(c.execute("select 1 from orders where state not in ('accepted','blocked','cancelled','submitted')").fetchone()
          or c.execute("select 1 from mail where state not in ('submitted','blocked','cancelled')").fetchone()
          or c.execute("select 1 from events where notify and seen is null").fetchone())
    finally:
        c.close()


def signal(state):
    print(state,team.HOST,D.name)
    raise SystemExit({'ERROR':3,'WAIT':2}.get(state,0))


def operate(op):
    if op in ('check','park'):
        if not active():
            signal('OFF')
        if pending():
            signal('WAIT')
        if op=='check':
            signal('READY')
        FLAG.write_text(team.kst(),encoding='utf8')
        try:
            if pending():
                FLAG.unlink()
                signal('WAIT')
        except Exception:
            FLAG.unlink(missing_ok=True)
            raise
        signal('PARKED')
    if op=='open' and not (D/'vf-configured.flag').exists():
        exe = D.parent/'channel-update'/'install_channels.py'
        result = subprocess.run([sys.executable,'-B','-X','utf8',str(exe),'apply'],
                                cwd=exe.parent,capture_output=True,creationflags=team.NO_WINDOW,timeout=220)
        if result.returncode:
            (D/'last-agent-setup.log').write_bytes(result.stdout+result.stderr)
            raise RuntimeError('Channel setup deferred until idle')
    rs = records()
    team.require(op in ('verify','open'),'action')
    if op=='open':
        team.require((D/'vf-configured.flag').exists(),'model setup incomplete')
        for n,r in rs.items():
            s = team.obj('vf-plan')['slots'][n]
            title = n+' '+s['title']+' · '+s['model']+' · '+s['effort']
            if r['name'] != title:
                cli('agent','update',r['id'],'--name',title)
        FLAG.unlink(missing_ok=True)
        if team.DESK:
            team.wake(team.connect())
            if D.name=='instashop':
                subprocess.Popen([sys.executable,'-B','-X','utf8',str(D/'ig_queue_service.py'),'agent'],
                                 cwd=D,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,creationflags=team.NO_WINDOW|0x200,close_fds=True)
    print('Paseo sessions running:',len(rs))


if __name__=='__main__':
    try:
        operate(sys.argv[1])
    except Exception as e:
        print(type(e).__name__, str(e)[:150],file=sys.stderr)
        signal('ERROR')
