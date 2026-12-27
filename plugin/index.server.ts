import type {PluginServerContext} from "@getpaseo/plugin/server";
import {spawn} from "node:child_process";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {dashboard,type Request} from "./shared/rpc";

function run(input:Request): Promise<{data:string}> {
  const config=join(process.env.LOCALAPPDATA!, "Paseo-Connect", "playlist", "dashboard.plugin.local.json");
  const {python,entry}=JSON.parse(readFileSync(config,"utf8").replace(/^\uFEFF/,""));
  return new Promise((resolve,reject)=>{
    const p=spawn(python,["-B","-X","utf8",entry],{windowsHide:true, shell:false, stdio:["pipe","pipe","ignore"]});
    let buf="";
    const timeout=setTimeout(()=>p.kill(),input.op==="send"?110000:32000);
    p.stdout.setEncoding("utf8");
    p.stdout.on("data",(s:string)=>{buf+=s;if(buf.length>1500000)p.kill()});
    p.stdin.on("error",()=>{});
    p.on("error",()=>{clearTimeout(timeout);reject(new Error("플리 연결 도구 실행 실패"))});
    p.on("close",code=>{
      clearTimeout(timeout);
      if(code===0 && buf.length)resolve({data:buf});
      else reject(new Error("플리 연결 상태를 확인하세요."));
    });
    p.stdin.end(JSON.stringify(input));
  });
}
export default function register(server:PluginServerContext){
  let current:Promise<{data:string}>|undefined;
  server.handle(dashboard,async req=>{
    if(req.op!=="state")return run(req);
    if(!current)current=run(req).finally(()=>{current=undefined});
    return current;
  });
  return ()=>{};
}
