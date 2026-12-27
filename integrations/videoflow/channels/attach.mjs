// Import only pre-existing provider sessions, never create a blank substitute.
import {DaemonClient} from "../cli/node_modules/@getpaseo/client/dist/daemon-client.js";
import path from "node:path";
import fs from "node:fs";
import os from "node:os";
import {fileURLToPath} from "node:url";
import {execFileSync} from "node:child_process";
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),".."), home=path.join(root,"daemon");
const read=p=>fs.readFileSync(p,"utf8").replace(/^\ufeff/,"").trim(), json=p=>JSON.parse(read(p));
function check(v,message){if(!v)throw Error(message)}
const addr=json(path.join(home,"config.json")).daemon.listen;
check(Object.values(os.networkInterfaces()).flat().some(x=>x.address===addr.split(":")[0]),"host");
const client=new DaemonClient({url:"ws://"+addr+"/ws",clientId:"vf-attach-"+process.pid,clientType:"cli",
 localCredential:()=>read(path.join(home,"local-credential")),connectTimeoutMs:9000,reconnect:{enabled:false}});
const cmd=process.argv[2], channels=process.argv.slice(3);
check(["attach","check"].includes(cmd)&&channels.length,"action");
const running=execFileSync("powershell.exe",["-NoProfile","-NonInteractive","-Command",
"Get-CimInstance Win32_Process -Filter \"Name='codex.exe' OR Name='claude.exe'\" | ForEach-Object {foreach($m in [regex]::Matches($_.CommandLine,'(?i)(?:--)?resume(?:\\s+|=)[^\\r\\n]*?([0-9a-f-]{36})')){$m.Groups[1].Value}}"],{windowsHide:true,timeout:25000,encoding:"utf8"});
async function prepare(channel){
 check(["invest","instashop","curation3d"].includes(channel),"channel");
 const dir=path.join(root,channel),p=json(path.join(dir,"vf-plan.json")),links=json(path.join(dir,"native-links.json"));
 check(p.host===os.hostname().toUpperCase()&&p.channel===channel,"wrong host");
 const terms=(await client.listTerminals(undefined,undefined,{workspaceId:p.workspace})).terminals;
 if(links.ig01)links.ig08=json(path.join(dir,"queue-pane.json"));
 const mapped={};
 for(const [n,s] of Object.entries(p.slots).sort()){
   const file=path.join(dir,"vf-agent-"+n+".json");
   check(!terms.some(t=>t.id===links[s.id]?.id)&&(fs.existsSync(file)||!running.includes(s.session)),"active terminal "+n);
   const title=n+" "+s.title+" · "+s.model+" · "+s.effort;
   let id;
   if(!fs.existsSync(file)){
     check(cmd==="attach","missing agent "+n);
     const a=await client.importAgent({cwd:p.cwd,workspaceId:p.workspace,provider:s.provider,sessionId:s.session,labels:{vfChannel:channel,vfRole:n}});
     check(a.id&&a.workspaceId===p.workspace&&a.persistence?.sessionId===s.session,"incorrect import "+n);
     id=a.id;
     fs.writeFileSync(file,JSON.stringify({id,n,session:s.session,workspace:p.workspace}),{flag:"wx",flush:true});
   }else{
     const a=json(file);check(a.n===n&&a.session===s.session&&a.workspace===p.workspace,"agent changed "+n);id=a.id;
   }
   mapped[n]=id;
   const snap=async()=>{const x=await client.fetchAgent(id);return x.agent??x};
   const initial=await snap();
   check(initial.persistence?.sessionId===s.session&&initial.workspaceId===p.workspace&&!initial.archivedAt,"session mismatch "+n);
   if(cmd==="attach"){
     check(["idle","closed","stopped"].includes(initial.status)&&!initial.waitingOn,"busy "+n);
     if((initial.title??initial.name)!==title)await client.updateAgent(id,{name:title});
     const config={modelId:s.model,thinkingOptionId:s.effort,modeId:s.provider==="codex"?"full-access":"bypassPermissions"};
     if(initial.model!==config.modelId||initial.thinkingOptionId!==config.thinkingOptionId||initial.currentModeId!==config.modeId)
      await client.applyAgentConfig(id,config,{expectedProvider:s.provider});
   }
   const a=await snap();
   const z=await client.fetchAgentTimeline(id,{limit:3,timeout:90000});
   console.log(channel,n,a.status,a.model,a.thinkingOptionId,"entries",z.entries.length);
   check(a.model===s.model&&a.thinkingOptionId===s.effort&&z.entries.length>0,"verification "+n);
 }
 const file=path.join(dir,"vf-agents.json");
 if(!fs.existsSync(file)&&cmd==="attach"){
   fs.writeFileSync(path.join(dir,"vf-parked.flag"),"prepared",{flag:"a"});
   fs.writeFileSync(file,JSON.stringify({workspace:p.workspace,agents:mapped}),{flag:"wx",flush:true});
 }
 const config=json(file);
 check(config.workspace===p.workspace&&Object.keys(mapped).every(n=>mapped[n]===config.agents[n]),"mapping");
}
try{await client.connect();for(const ch of channels){try{await prepare(ch)}catch(e){console.error(ch,(e.message||"failed").slice(0,160));process.exitCode=1}}}finally{await client.close()}
