"""Patch only known local runtime templates after a complete import. Back up before replacing."""
import os
import json
import shutil
import socket
import sqlite3
import contextlib
import time
import sys
import subprocess
import tempfile
from pathlib import Path
from sessions import BASE,HERE,CHANNELS,check,read

DAEMON = BASE/'daemon'
CLI = BASE/'cli/node_modules/@getpaseo/cli/bin/paseo'
NODE = shutil.which('node.exe')
DESK = '01' in read(BASE/'invest/vf-plan.json')['slots']
FILES = {}
LABEL = {'invest':'투자 챔피언','instashop':'인스타쇼핑','curation3d':'3D 큐레이션'}
CMD = {'invest':'paseo-team.cmd','instashop':'paseo-ig.cmd','curation3d':'paseo-3d.cmd'}


def text(p):
    return p.read_text('utf-8-sig')


def one(s,a,b):
    check(s.count(a)==1, 'unknown template '+a[:50])
    return s.replace(a,b)


def include(p,s):
    if p.suffix=='.py':
        compile(s,str(p),'exec')
    if p.suffix=='.ps1':
        s='\ufeff'+s
    content=s.encode('utf8')
    if not p.exists() or p.read_bytes()!=content:
        FILES[p]=content


def update_team(src):
    if '# VF Agent transport' in src:
        return src
    src=one(src,'def caller(expected=None):',"""def caller(expected=None):
    # VF Agent transport
    if (DIR/'vf-agents.json').exists():
        from vf_agents import identity
        return identity(expected)""")
    src=one(src,"    if n not in processes():return 'offline'", """    if (DIR/'vf-agents.json').exists():
        from vf_agents import deliver
        return deliver(n,mode,token)
    if n not in processes():return 'offline'""")
    if DESK:
        src=one(src,"terminal=obj('native-links')[ROSTER[PD]['key']]['id']","terminal=obj('vf-agents')['agents'][PD]")
        i=src.index("    saved,live=",src.index("def needed("))
        j=src.index("    return c.execute",i)
        src=src[:i]+"    if (DIR/'vf-parked.flag').exists():return False\n"+src[j:]
    for line in src.splitlines():
        if line.startswith("    if op=='health':return enc("):
            src=one(src,line,"""    if op=='health':
        import vf_agents as vf
        return enc(dict(host=HOST,configured=sorted(LOCAL),agents={n:r['status'] for n,r in vf.records().items()},parked=not vf.active()))""")
            break
    return src


def install_ig(d):
    p=d/'ig_intake.py'
    s=text(p)
    if 'vf-plan.json' not in s:
        s=one(s,"  path=Path(s['history'])","""  path=Path(s['history'])
  mapped=Path(__file__).parent/'vf-plan.json'
  if mapped.exists():
   slot=json.loads(mapped.read_text('utf8'))['slots'][k[2:]]
   if slot['session']!=sid:raise ValueError('wrong agent history')
   path=Path(slot['history'])""")
        include(p,s)
    if not DESK:
        return
    p=d/'ig_queue.py'
    s=text(p)
    if 'vf-parked.flag' not in s:
        include(p,one(s,'def parked():',"""def parked():
 if (HERE/'vf-agents.json').exists():return (HERE/'vf-parked.flag').exists()"""))
    p=d/'ig_queue_service.py'
    s=text(p)
    if 'vf-parked.flag' not in s:
        i=s.index('parent=int(sys.argv[1])')
        j=s.index("fd=(here/",i)
        s=s[:i]+"""# vf-parked.flag controls the headless collector on Agent channels.
agent=sys.argv[1]=='agent'
parent=0 if agent else int(sys.argv[1])
handle=None if agent else ctypes.windll.kernel32.OpenProcess(0x100000,False,parent)
if not agent and not handle:raise SystemExit(1)
"""+s[j:]
        s=one(s,'return ctypes.windll.kernel32.WaitForSingleObject(handle,0)==258 and not q.parked()',
             'return (agent or ctypes.windll.kernel32.WaitForSingleObject(handle,0)==258) and not q.parked()')
        s=one(s,'threading.Thread(target=gram,daemon=True).start()',"""threading.Thread(target=gram,daemon=True).start()
if agent:
 import ops_manager
 threading.Thread(target=ops_manager.monitor,args=(os.getpid(),),daemon=True).start()""")
        include(p,s)
    p=d/'ops_manager.py'
    s=text(p)
    if 'vf-parked.flag' not in s:
        i=s.index('   parked=t.DIR/')
        j=s.index('   if val(c):tick(c)',i)
        include(p,s[:i]+"   if (t.DIR/'vf-parked.flag').exists():break\n"+s[j:])


def patch():
    pl=BASE/'playlist'
    for ch in CHANNELS:
        d=BASE/ch
        p=read(d/'vf-plan.json')
        check(p['host']==os.environ['COMPUTERNAME'].upper(),'host')
        m=read(d/'vf-agents.json')
        check(p['workspace']==m['workspace'] and set(m['agents'])==set(p['slots']),'incomplete import')
        include(d/'vf_agents.py',text(HERE/'vf_agents.py'))
        include(d/'team.py',update_team(text(d/'team.py')))
        if ch=='instashop':
            install_ig(d)
        include(d/'Restore-Local.ps1',text(pl/'Restore-Local.ps1').replace('agent_workspace.py','vf_agents.py'))
        if DESK:
            fname={'invest':'Open-Invest-App.ps1','instashop':'Open-InstaShop-App.ps1','curation3d':'Open-Curation3D-App.ps1'}[ch]
            check((d/fname).is_file(),'launcher')
            include(d/fname,text(HERE/'Open-Channel.ps1'))
    p=pl/'channel-session.mjs'
    s=text(p)
    if 'vf_agents.py' not in s:
        include(p,one(s,"async function run(){",r"""async function run(){
 if(channel!=='playlist'&&fs.existsSync(path.join(dir,'vf-agents.json'))){
   const py=gram?path.join(os.homedir(),'AppData/Local/Programs/Python/Python312/python.exe'):'D:/Program Files/Python/Python312/python.exe';
   const {spawnSync}=await import('node:child_process');
   const result=spawnSync(py,['-B','-X','utf8',path.join(dir,'vf_agents.py'),mode],{...options,cwd:dir,timeout:45000});
   const line=(result.stdout||'').trim();
   if(!['READY','PARKED','WAIT','OFF'].some(v=>line===v+' '+host+' '+channel))throw Error('agent-check');
   console.log(line);process.exitCode=result.status;return;
 }"""))
    if DESK:
        p=pl/'Open-Playlist-App.ps1'
        s=text(p)
        if 'dashboard-channel.txt' not in s:
            include(p,one(s,'        $d=Show-PlaylistChief',"""        if(!(Test-ChannelRequest)){return}
        [IO.File]::WriteAllText((Join-Path (Split-Path -Parent $PSScriptRoot) 'dashboard-channel.txt'),'playlist',[Text.UTF8Encoding]::new($false))
        $d=Show-PlaylistChief"""))
        p=BASE/'Switch-VideoFlow.ps1'
        s=text(p)
        if '$channel -eq \'playlist\' -and $pc' in s:
            s=one(s,"$channel -eq 'playlist' -and $pc -eq 'gram'","$pc -eq 'gram'")
            s=s.replace('총괄 CLI','총괄 Agent').replace("'playlist desktop only, Gram status unavailable, remote state untouched'",'"$channel desktop only, Gram status unavailable, remote state untouched"')
            include(p,s)


def configs():
    for ch in CHANNELS:
        d=BASE/ch
        p=read(d/'vf-plan.json')
        m=read(d/'vf-agents.json')
        for n,s in p['slots'].items():
            agent=m['agents'][n]
            f,=(DAEMON/'agents').rglob(agent+'.json')
            x=read(f)
            c=x['config']
            check(x['workspaceId']==p['workspace'] and x['id']==agent and x['provider']==s['provider']
                  and x['persistence']['sessionId']==s['session'] and x['lastStatus'] in ('idle','stopped','closed')
                  and not x.get('archivedAt') and c['model']==s['model'] and c['thinkingOptionId']==s['effort'],
                  'check identity '+ch+' '+n)
            check(Path(x['cwd']).resolve()==Path(p['cwd']).resolve(),'agent cwd')
            k=s['id']
            env={}
            if s['provider']=='claude':
                settings=d/(k+'.settings.json')
                env=read(settings).get('env',{})
                opt=c.setdefault('providerOptions',{})
                opt.setdefault('extraArgs',{})['settings']=str(settings)
                if (d/(k+'.mcp.json')).is_file():
                    c['mcpServers']=read(d/(k+'.mcp.json'))['mcpServers']
                    opt['extraArgs'].update({'strict-mcp-config':None,'no-chrome':None})
                if Path(p['harness']).resolve()!=Path(p['cwd']).resolve():
                    opt['additionalDirectories']=[p['harness']]
            data=Path('F:/VideoFlowData') if DESK else Path.home()/'VideoFlow-Notebook/data'
            x['launchEnv']={**(x.get('launchEnv') or {}),**env,'VIDEOFLOW_DESKTOP_SLOT':k,'VIDEOFLOW_CHANNEL':ch,
                            'VIDEOFLOW_HOME':str(data),'VIDEOFLOW_HERDR_ROOT':str(data/'herdr')}
            prompt=f"""VideoFlow {LABEL[ch]} {n} {s['title']}. Paseo Agent에서 기존 대화와 원장을 이어간다.
현재 채널 {d}의 운영 문서와 작품 인계 기록을 먼저 확인한다. 다른 채널과 Herdr에 지시하지 않는다.
배정·착수·보고는 본인 PowerShell에서 {CMD[ch]}를 사용한다. 총괄만 배정·검토·인수한다.
신규 배정은 기존 작업을 취소하지 않고 우선 처리한다. 권한, 보류와 선행 조건, 완료 증거를 확인한다."""
            if ch=='instashop' and n=='08':
                prompt=f"""인스타쇼핑 08 운영관리. {d}의 운영 문서를 확인하고 paseo-ig-queue.cmd 로 접수 누락과 진행 상태를 점검한다. 배정과 인수는 01 총괄만 한다."""
            c['systemPrompt']=prompt
            include(f,json.dumps(x,ensure_ascii=False,indent=2))
        include(d/'vf-configured.flag','v1')


def daemon(*args):
    env={k:v for k,v in os.environ.items() if not k.startswith('PASEO_')}
    proc=subprocess.run([NODE,str(CLI),*args,'--json'],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,
                        env=dict(env,PASEO_HOME=str(DAEMON)),timeout=60)
    check(proc.returncode==0,'daemon '+args[0]+' '+proc.stderr.decode('utf8','replace')[:140])
    return json.loads(proc.stdout) if args[0]=='ls' else None


def online():
    host,port=read(DAEMON/'config.json')['daemon']['listen'].split(':')
    with socket.socket() as sock:
        sock.settimeout(2)
        return sock.connect_ex((host,int(port)))==0


def commit():
    store=Path('D:/Paseo-VideoFlow-Data/backup') if DESK else HERE
    folder=Path(tempfile.mkdtemp(dir=store,prefix='channels-'))
    print('backup',folder.name,flush=True)
    for f in FILES:
        if f.suffix=='.ps1':
            result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
              "$e=$null;$t=$null;$null=[Management.Automation.Language.Parser]::ParseInput(([IO.StreamReader]::new([Console]::OpenStandardInput(),[Text.Encoding]::UTF8,$true)).ReadToEnd(),[ref]$t,[ref]$e);if($e){exit 2}"],
              input=FILES[f],creationflags=subprocess.CREATE_NO_WINDOW,timeout=25)
            check(result.returncode==0,'launcher syntax '+f.name)
        check(f.is_relative_to(BASE) and not f.is_symlink(),'target')
        if f.exists():
            b=folder/f.relative_to(BASE)
            b.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(f,b)
    changed=[]
    try:
        for f,buf in FILES.items():
            t=f.with_name(f.name+'.installing')
            with t.open('xb') as out:
                out.write(buf)
            t.replace(f)
            changed.append(f)
        for ch in CHANNELS:
            for s in (BASE/ch).glob('Restore-Local.ps1'):
                check('vf_agents.py' in text(s),'restore')
    except Exception:
        for f in reversed(changed):
            b=folder/f.relative_to(BASE)
            if b.exists():
                shutil.copy2(b,f)
            else:
                f.unlink()
        raise


def main():
    patch()
    if sys.argv[1]=='runtime':
        for ch in CHANNELS:
            check((BASE/ch/'vf-parked.flag').is_file(),'channel must be parked')
        if FILES:
            commit()
        for ch in CHANNELS:
            subprocess.run([sys.executable,'-B','-X','utf8',str(BASE/ch/'vf_agents.py'),'verify'],check=True)
        return
    configs()
    print('verified',len(FILES),'files',flush=True)
    if sys.argv[1]=='plan' or not FILES:
        return
    check(sys.argv[1]=='apply','action')
    if all((BASE/ch/'vf-configured.flag').exists() for ch in CHANNELS):
        print('already configured')
        return
    def safe():
        for sub,fn in [('playlist','paseo-pli.sqlite'),('instashop','paseo-ig.sqlite'),
                       ('curation3d','paseo-3d.sqlite'),('invest','paseo-team.sqlite')]:
            with contextlib.closing(sqlite3.connect((BASE/sub/fn).as_uri()+'?mode=ro',uri=True)) as db:
                if db.execute("select 1 from orders where state not in ('accepted','cancelled','blocked','submitted')").fetchone():
                    return False
                if db.execute("select 1 from mail where state not in ('cancelled','blocked','submitted')").fetchone():
                    return False
                if DESK and db.execute("select 1 from events where notify and seen is null").fetchone():
                    return False
        return all(r['status'] in ('idle','stopped','closed') and not r.get('waitingOn')
                   and not r.get('pendingPermissions') for r in daemon('ls'))
    check(safe(),'busy agents or live ledger')
    time.sleep(2)
    check(safe(),'late work')
    check(online(),'offline')
    try:
        daemon('daemon','stop')
        for _ in range(35):
            if not online():
                break
            time.sleep(1)
        check(not online(),'daemon still running')
        FILES.clear()
        patch()
        configs()
        commit()
    finally:
        if not online():
            subprocess.run(['powershell.exe','-NoProfile','-Command',"Start-ScheduledTask -TaskName 'Paseo Connect - Private Host'"],
                           check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            for _ in range(60):
                if online():
                    break
                time.sleep(1)
        check(online(),'restart')
    time.sleep(3)
    for ch in CHANNELS:
        subprocess.run([sys.executable,'-B','-X','utf8',str(BASE/ch/'vf_agents.py'),'verify'],check=True)


if __name__=='__main__':
    main()
