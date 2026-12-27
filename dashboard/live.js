"use strict";
const $ = id => document.getElementById(id);
const auth = location.hash.slice(1) || sessionStorage.getItem("live");
if (auth) sessionStorage.setItem("live",auth);
history.replaceState(null,"","/");
const labels = {idle:"대기",closed:"닫힘",stopped:"정지",permission:"승인 대기",error:"오류",running:"실행 중",
  identity:"등록 불일치",offline:"연결 확인 필요",parked:"채널 정지",checking:"확인 중",queued:"배정",sent:"전달",
  received:"접수",started:"착수",submitted:"검토 대기",accepted:"인수 완료",cancelled:"취소",blocked:"보류",
  waiting:"대기",cancelling:"취소 중",sending:"전달 중",uncertain:"확인 필요",busy:"사용 중",unavailable:"연결 불가"};
const phases=["queued","sent","received","started","submitted","accepted"];
const ready=["idle","closed","stopped","running"];
const transfer={sent:"전달됨",queued:"수신 대기열에 등록",uncertain:"수신 여부 미확인 · 재전송 전 대화 확인",refused:"전송 거부 · 장비와 원장 상태를 확인하세요"};
const el=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
const when=t=>t?new Date(typeof t==="number"?t*1000:t).toLocaleTimeString("en-GB",{hour12:false}):"–";
let snapshot=null,selected="01",pinned="",pending=false,connected=false,closed=false,opening=false,composition=false;
const rows={},agents={},devices={},tickboxes={};
let orders=[],orderKey="",receiptKey="";
async function api(path,body){
  const opt={headers:{"X-Dashboard":auth||""},signal:AbortSignal.timeout(body?90000:6500)};
  if(body) Object.assign(opt,{body:JSON.stringify(body),method:"POST",headers:{...opt.headers,"Content-Type":"application/json"}});
  const res=await fetch("/"+path,opt);
  if(!res.ok) throw new Error(String(res.status));
  return res.json();
}
function show(id,value){$(id).textContent=value}
function note(text,warning=false){show("feedback",text);$("feedback").className=warning?"warn":"ok"}
function state(o){
  if(!o)return "";
  if(phases.includes(o.state)){
    return phases.filter(p=>p===o.state||o.steps[p]).at(-1);
  }
  return o.state;
}
function stage(o){
  if(o.worker_submitted)return "그램 제출 · 수신 대기";
  return labels[state(o)]||o.state;
}
function orderBy(id){return orders.find(o=>o.id===id)}
function can(n){return connected && ready.includes(agents[n]?.state)}
function selectedDepts(){return Object.keys(tickboxes).filter(n=>tickboxes[n].checked)}
function controls(){
  const mode=$("mode").value,direct=mode==="direct",assign=mode==="assign",dest=direct?selected:"01";
  const depts=selectedDepts(),a=agents[selected];
  const watch=snapshot?.book && (snapshot.book.standby || snapshot.now-snapshot.book.heartbeat<100);
  $("direct").disabled=selected==="01";
  show("direct",selected+" "+(a?.title||"")+"에게 직접 전송");
  $("departments").hidden=!assign;
  $("msg").placeholder=assign?"부서별 업무와 완료 조건을 입력하세요":direct?"선택한 담당자에게 보낼 메시지":"총괄에게 보낼 메시지를 입력하세요";
  $("send").disabled=pending||!can(dest)||!$("msg").value.trim()||
    (assign&&(!watch||!depts.length||depts.some(n=>!can(n))));
  $("native").disabled=opening||!connected||!a||(!can(selected)&&a.state!=="permission");
  show("send",pending?"전송 확인 중…":assign?"01 총괄에 배정 요청":direct?selected+" 직접 전송":"01 총괄에게 전송");
  $("mode").disabled=$("msg").disabled=$("departments").disabled=pending;
  if(!a)return;
  show("selected",selected+" "+a.title);
  show("agentInfo",[devices[selected]==="desk"?"This Computer":"gram",a.model,a.effort,labels[a.state]||a.state].filter(Boolean).join(" · "));
  for(const [n,r] of Object.entries(rows))r.btn.setAttribute("aria-pressed",String(n===selected));
}
function createRow(n,side,a){
  const btn=el("button","","member"),task=el("span","","task"),tail=el("span","","tail");
  const main=el("span",""),status=el("span","","state"),ago=el("small","");
  main.style.minWidth="0";main.append(el("b",a.title),task);tail.append(status,ago);
  btn.append(el("small",n),main,tail);btn.id="pane"+n;
  btn.onclick=()=>{
    if(pending)return;
    selected=n;$("mode").value="chief";
    for(const [k,box] of Object.entries(tickboxes))box.checked=k===n;
    pinned=orders.find(o=>o.role===n)?.id||"";
    note("");controls();flow();receipts();
    if($("compose").getBoundingClientRect().top<0)$("compose").scrollIntoView({block:"center"});
  };
  $(side).append(btn);rows[n]={btn,task,status,ago};
  if(n==="01")return;
  const label=el("label",""),box=el("input","");box.type="checkbox";box.value=n;
  box.onchange=controls;tickboxes[n]=box;label.append(box,n+" "+a.title);$("checks").append(label);
}
function paintPane(n,side,a){
  agents[n]=a;devices[n]=side;
  if(!rows[n])createRow(n,side,a);
  const r=rows[n],s=a.state;
  const work=orders.find(o=>o.role===n&&!["accepted","cancelled","submitted","blocked"].includes(o.state));
  const last=work||orders.find(o=>o.role===n);
  r.task.textContent=last?((work?"":"최근 · ")+stage(last)+" · "+last.title):
    (n==="01"?"사용자 지시 · 부서 배정 · 결과 인수":snapshot.book?"최근 배정 없음":"원장 확인 불가");
  r.task.title=r.task.textContent;
  r.ago.textContent=a.updated?when(a.updated):"";
  r.ago.title="에이전트 마지막 변경 시각";
  if(r.status.dataset.state===s)return;
  r.status.dataset.state=s;r.status.className="state "+(ready.includes(s)?s:"warn");
  r.status.textContent=labels[s]||s;
  if(s==="running"){const eq=el("span","","eq");eq.append(el("i",""),el("i",""),el("i",""));r.status.prepend(eq)}
}
function flow(){
  const order=$("order");
  const missing=pinned&&!orderBy(pinned);
  const key=JSON.stringify([missing?pinned:"",orders.map(o=>[o.id,o.state,o.title])]);
  if(orderKey!==key){
    orderKey=key;order.replaceChildren(new Option(orders.length?"최근 · "+orders[0].title:"최근 업무 자동 추적",""));
    if(missing)order.add(new Option(pinned+" · 배정 확인 중",pinned));
    for(const o of orders)order.add(new Option(o.role+" · "+stage(o)+" · "+o.title,o.id));
  }
  order.value=pinned;
  const o=pinned?orderBy(pinned):orders[0];
  const count=o?phases.filter(p=>o.steps[p]&&(p!=="accepted"||o.state==="accepted")).length:0;
  show("ratio",o?count+"/6":"–");
  $("meter").setAttribute("stroke-dasharray",count/6*100+" 100");
  const waiting=pinned&&snapshot?.deliveries.find(d=>Object.values(d.tasks).includes(pinned));
  const delayed=waiting&&snapshot.now-waiting.at>180;
  show("phase",o?o.role+" · "+stage(o):!snapshot?.book?"원장 연결 확인":missing?
    (delayed?"미등록 · 총괄 대화 확인":"총괄의 원장 등록 대기"):"배정 없음");
  $("phase").className=(o&&["blocked","uncertain","cancelled"].includes(o.state))||(!o&&delayed)?"warn":"";
  show("orderTime",o?when(o.updated):"");
  const live=o&&connected&&can(o.role)&&snapshot.now-snapshot.book.heartbeat<100&&
    agents[o.role].state==="running"&&["started","sent","received"].includes(state(o));
  const stepKey=JSON.stringify([o?.id,o?.steps,!!live]);
  if($("steps").dataset.key!==stepKey){
    $("steps").dataset.key=stepKey;
    $("steps").replaceChildren(...phases.map((p,i)=>{
      const e=el("li",["배정","전달","접수","착수","제출","인수"][i],o?.steps[p]?"hit":live&&i===count?"next":"");
      const remote=o&&devices[o.role]==="gram"&&i>0&&i<5&&snapshot.book?.remote_events;
      e.title=o?.steps[p]?when(o.steps[p])+(remote?" · 그램 시차 보정 추정값":""):"미확인";return e;
    }));
  }
  const proof=o?o.id+" · "+o.title+"\n"+(o.alert&&!["accepted","submitted","cancelled"].includes(o.state)?o.alert+"\n":"")+(o.evidence?"[근거 등록] ":"")+(o.summary||"아직 제출된 결과가 없습니다."):"진행도는 원장에서 확인된 단계 수입니다.";
  if($("proof").textContent!==proof)show("proof",proof);
  const watch=snapshot?.book && snapshot.now-snapshot.book.heartbeat<100;
  show("watch",watch?"감시기 정상 · "+when(snapshot.book.heartbeat):snapshot?.book?.standby?"감시기 유휴":"감시기 확인 필요");
  $("watch").className=watch||snapshot?.book?.standby?"":"warn";
  const cnt=ss=>orders.filter(o=>ss.includes(o.state)).length;
  show("queue",snapshot?.book?"전체 원장   ·   진행 "+(orders.length-cnt(["accepted","cancelled","submitted","blocked"]))+
    "   ·   검토 대기 "+cnt(["submitted"])+"   ·   보류 "+cnt(["blocked"]):"업무 원장 연결 끊김");
}
function receipts(){
  const ds=snapshot.deliveries;
  const key=JSON.stringify([pinned,ds,orders.map(o=>[o.id,state(o)])]);
  if(receiptKey===key)return;receiptKey=key;
  $("receipts").replaceChildren();
  if(!ds.length)show("receipts","이 대시보드에서 보낸 메시지가 없습니다.");
  for(const d of ds){
    const registered=d.mode==="assign"&&Object.values(d.tasks).every(id=>orderBy(id));
    const r=el("div",when(d.at)+" · "+d.dest+" "+({assign:"배정 요청",chief:"총괄",direct:"직접"}[d.mode])+" · "+(registered?"원장 등록됨":transfer[d.status]||labels[d.status]||d.status));
    for(const [n,id] of Object.entries(d.tasks)){
      const o=orderBy(id),b=el("button",n+" "+(o?stage(o):"등록 확인"),pinned===id?"active":"");
      b.title=id;b.onclick=()=>{pinned=id;flow();receipts();$("flow").scrollIntoView({block:"center"})};r.append(b);
    }
    $("receipts").append(r);
  }
}
function draw(data){
  snapshot=data;orders=data.book?.orders||[];
  const warnings=[];
  let known=0;
  for(const [side,h] of Object.entries(data.hosts)){
    const list=Object.entries(h.panes).sort(([x],[y])=>x.localeCompare(y));
    for(const [n,a] of list)paintPane(n,side,a);
    if(h.at)known+=list.length;
    const running=list.filter(([,a])=>a.state==="running").length;
    show(side+"Time",h.ok?list.length+"개 · 실행 "+running+" · "+when(h.at):h.at?"마지막 확인 "+when(h.at):list[0][1].state==="offline"?"연결 실패":"조회 중");
    if(!h.ok)warnings.push((side==="desk"?"데스크톱":"그램")+" 상태 확인 중");
  }
  if(!data.book)warnings.push("원장 조회 실패");
  else if(data.hosts.gram.ok&&!data.book.remote_events)warnings.push("그램 원장 이력 확인 중");
  $("notice").hidden=!warnings.length;show("notice",warnings.join(" · "));
  const all=Object.values(agents);
  show("total",known);
  for(const s of ["idle","running","closed"])show(s,all.filter(a=>a.state===s||(s==="closed"&&a.state==="stopped")).length);
  show("other",all.filter(a=>!ready.includes(a.state)).length);
  $("sync").className=warnings.length?"":"ready";show("sync",(warnings.length?"연결 점검":"● 실시간")+" · "+when(data.now));
  controls();flow();receipts();
}
async function refresh(){
  if(closed)return;
  try{const data=await api("state");if(closed)return;connected=true;draw(data)}
  catch(e){
    connected=false;controls();
    $("notice").hidden=false;show("notice","상태 갱신 중단 · 아래는 마지막 기록입니다. 연결이 돌아오지 않으면 바탕화면에서 다시 여세요.");
    show("sync","연결 끊김");$("sync").className="";
    if(snapshot)flow();
    for(const r of Object.values(rows)){r.status.dataset.state="";r.status.textContent="확인 불가";r.status.className="state warn"}
    for(const id of ["running","idle","closed","other"])show(id,"–");
  }
  if(!closed)setTimeout(refresh,2300);
}
async function send(confirmed=false){
  if(pending||$("send").disabled)return;
  const mode=$("mode").value,text=$("msg").value.trim();
  if(mode==="direct"&&!confirmed){
    show("confirmText",selected+" "+agents[selected].title+"에게 보냅니다. 총괄에게는 전달되지 않습니다.\n\n"+text);
    $("confirm").showModal();$("cancel").focus();return;
  }
  const req={mode,role:selected,text,id:crypto.randomUUID().replaceAll("-","")};
  if(mode==="direct")req.confirm=selected;
  if(mode==="assign")req.departments=selectedDepts();
  pending=true;note("기존 대화와 수신자를 확인하고 있습니다.");controls();
  try{
    const reply=await api("send",req);
    const ok=["sent","queued"].includes(reply.status);
    if(ok){
      $("msg").value="";$("mode").value="chief";
      if(mode==="assign")pinned=Object.values(reply.tasks)[0];
    }
    note(reply.dest+" · "+(transfer[reply.status]||labels[reply.status]||reply.status)+(ok&&mode==="assign"?" · 원장 등록을 추적합니다.":""),!ok);
  }catch(e){note(e.message==="409"?transfer.refused:transfer.uncertain,true)}
  finally{pending=false;controls()}
}
$("send").onclick=()=>send();
$("ok").onclick=()=>{$("confirm").close();send(true)};
$("cancel").onclick=()=>$("confirm").close();
$("msg").oninput=controls;
$("msg").oncompositionstart=()=>{composition=true};
$("msg").oncompositionend=()=>{composition=false};
$("msg").onkeydown=e=>{
  if(e.key==="Enter"&&!e.shiftKey&&!composition&&!e.isComposing&&e.keyCode!==229){
    e.preventDefault();if(!e.repeat)send();
  }
};
$("mode").onchange=controls;
$("order").onchange=()=>{pinned=$("order").value;flow();receipts()};
$("native").onclick=async()=>{
  const n=selected;opening=true;controls();
  try{await api("open",{role:n});note(n+" 기존 대화창 열기 요청을 보냈습니다.")}
  catch{note("Paseo 연결과 해당 패널을 확인하세요.",true)}
  finally{opening=false;controls()}
};
$("exit").onclick=async()=>{
  if(pending||!confirm("대시보드 연결을 종료할까요? 진행 중인 Paseo 업무는 유지됩니다."))return;
  try{await api("exit",{});closed=true;sessionStorage.removeItem("live");$("po-console").replaceChildren(el("p","대시보드를 종료했습니다. 이 탭을 닫으셔도 됩니다."))}
  catch{note("연결을 확인해 주세요.",true)}
};
refresh();
