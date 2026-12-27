import type {PluginClientContext,PluginScreenProps,PluginSidebarItemProps} from "@getpaseo/plugin/client";
import {useRpc} from "@getpaseo/plugin/client";
import {SidebarRow} from "@getpaseo/plugin/client/ui";
import {useEffect,useRef,useState} from "react";
import {View,Pressable,ScrollView,Text,TextInput} from "react-native";
import {dashboard,type Request} from "./shared/rpc";

const title="VideoFlow 대시보드";
const phases=["queued","sent","received","started","submitted","accepted"];
const names=["배정","전달","접수","착수","제출","인수"];
const labels:Record<string,string>={running:"실행 중",closed:"닫힘",stopped:"정지",idle:"대기",offline:"연결 끊김",
  identity:"등록 불일치",parked:"채널 정지",permission:"승인 대기",error:"오류",uncertain:"확인 필요",blocked:"보류",
  queued:"배정",sent:"전달",received:"접수",started:"착수",submitted:"검토 대기",accepted:"인수 완료",cancelled:"취소"};
type Pane={title:string;state:string;model:string;effort:string};
type Order={id:string;role:string;state:string;title:string;steps:Record<string,number>;summary:string;
  evidence:boolean;alert:string;worker_submitted?:boolean};
type Host={ok:boolean;at:number;panes:Record<string,Pane>};
type Snapshot={channel?:string;label?:string;auxiliary?:string[];now:number;hosts:Record<string,Host>;book:null|{orders:Order[];heartbeat:number;standby:boolean;remote_events:boolean};
  deliveries:{id:string;tasks:Record<string,string>;at:number;dest:string;status:string;mode:string}[]};
const stamp=(t:number)=>t?new Date(t*1000).toLocaleTimeString("en-GB",{hour12:false}):"–";
const available=["running","closed","idle","stopped"];
function phase(o:Order){
  if(o.worker_submitted)return "그램 제출 · 수신 대기";
  const s=phases.includes(o.state)?phases.filter(k=>k===o.state||o.steps[k]).slice(-1)[0]:o.state;
  return labels[s]||s;
}
function Item({currentScreen,openScreen}:PluginSidebarItemProps){
  return <SidebarRow icon="LayoutDashboard" label={title} active={currentScreen?.screenId==="live"}
    onPress={()=>openScreen({screenId:"live"})}/>;
}

function Screen({theme,layout,navigation}:PluginScreenProps){
  const c=theme.colors,rpc=useRpc(dashboard);
  const [data,setData]=useState<Snapshot|null>(null),[err,setErr]=useState("");
  const [num,setNum]=useState("01"),[pin,setPin]=useState("");
  const [mode,setMode]=useState<"assign"|"direct"|"chief">("chief");
  const [msg,setMsg]=useState(""),[roles,setRoles]=useState<string[]>([]);
  const [confirmation,setConfirmation]=useState(false),[pending,setPending]=useState(false),[notice,setNotice]=useState("");
  const lock=useRef(false);
  const current=useRef("");
  const drafts=useRef<Record<string,string>>({});
  const [tick,setTick]=useState(0);
  useEffect(()=>{
    let closed=false,timer:ReturnType<typeof setTimeout>;
    async function update(){
      try{
        const fresh=JSON.parse((await rpc({op:"state"})).data);
        if(closed)return;
        if(!fresh.hosts)throw Error();
        const channel=fresh.channel||"playlist";
        if(current.current!==channel){
          if(lock.current){timer=setTimeout(update,750);return}
          current.current=channel;
          setNum("01");setMode("chief");setRoles([]);setPin("");setConfirmation(false);
          setMsg(drafts.current[channel]||"");setNotice("");
        }
        setData(fresh);setErr("");
      }catch{if(!closed)setErr("상태 확인 실패 · 이전 기록 표시 중 · 재연결 대기")}
      if(!closed)timer=setTimeout(update,4800);
    }
    update();
    return ()=>{closed=true;clearTimeout(timer)};
  },[rpc]);
  const panes={...data?.hosts.desk.panes,...data?.hosts.gram.panes};
  const ids=Object.keys(panes).sort();
  const running=ids.filter(n=>panes[n].state==="running").length;
  useEffect(()=>{
    if(!running||err)return;
    const timer=setInterval(()=>setTick(x=>(x+1)%4),380);
    return ()=>clearInterval(timer);
  },[running,err]);
  const text=(s:string,color=c.foreground,size=13,bold=false)=>
    <Text style={{color,fontSize:size,lineHeight:size+7,fontWeight:bold?"700":"400"}}>{s}</Text>;
  const btn=(label:string,press:()=>void,on=false,off=false)=>
    <Pressable accessibilityRole="button" accessibilityLabel={label} disabled={off} onPress={press}
      style={{paddingHorizontal:11,paddingVertical:7,borderRadius:8,opacity:off?0.48:1,
        borderColor:on?c.accent:c.border,borderWidth:1,backgroundColor:on?c.accent:c.surface1}}>
      {text(label,on?c.accentForeground:c.foreground,13,on)}
    </Pressable>;
  if(!data)return <View style={{padding:22}}>{text(err||"데스크톱과 그램의 상태를 확인하고 있습니다.",c.foreground,15)}</View>;
  const stack={backgroundColor:c.surface1,borderWidth:1,borderColor:c.border,borderRadius:12,padding:13,gap:9,minWidth:0};
  const row={flexDirection:"row" as const,alignItems:"center" as const,flexWrap:"wrap" as const,gap:7};
  const channel=data.channel||"playlist";
  const assignments=ids.filter(n=>n!=="01"&&!data.auxiliary?.includes(n));
  const orders=data.book?.orders||[];
  const last=(n:string)=>orders.find(o=>o.role===n&&!["accepted","submitted","blocked","cancelled"].includes(o.state))||orders.find(o=>o.role===n);
  const job=pin?orders.find(o=>o.id===pin):orders[0];
  const count=job?phases.filter(k=>job.steps[k]).length:0;
  const can=(n:string)=>!err&&available.includes(panes[n]?.state);
  const watch=data.book&&(data.book.standby||data.now-data.book.heartbeat<100);
  const ok=mode==="direct"?can(num):can("01")&&(mode!=="assign"||(watch&&roles.length>0&&roles.every(can)));
  function select(n:string){
    if(lock.current)return;
    setNum(n);setMode("chief");setRoles(assignments.includes(n)?[n]:[]);setConfirmation(false);
    setPin(last(n)?.id||"");setNotice("");
  }
  async function open(){
    if(lock.current||!navigation)return;
    lock.current=true;setPending(true);
    try{
      const target=JSON.parse((await rpc({op:"open",role:num,channel})).data);
      if(!target.agentId||!target.serverId)throw Error();
      navigation.openAgent({agentId:target.agentId,serverId:target.serverId});
    }catch{setNotice("Paseo 대화 연결을 확인하세요.")}
    finally{lock.current=false;setPending(false)}
  }
  async function send(){
    if(lock.current||!msg.trim()||!ok)return;
    if(mode==="direct"&&!confirmation){setConfirmation(true);return}
    lock.current=true;setPending(true);setConfirmation(false);setNotice("수신자 확인 중…");
    const id=Array.from({length:32},()=>Math.floor(Math.random()*16).toString(16)).join("");
    const request:Request={op:"send",mode,role:num,id,text:msg.trim(),channel};
    if(mode==="direct")request.confirm=num;
    if(mode==="assign")request.departments=roles;
    try{
      const reply=JSON.parse((await rpc(request)).data);
      if(["queued","sent"].includes(reply.status)){
        setNotice(reply.dest+" 수신 확인 · "+(mode==="assign"?"원장 등록 추적 중":"대기열 접수"));
        if(mode==="assign")setPin(reply.tasks[roles[0]]);
        drafts.current[channel]="";setMsg("");setMode("chief");
      }else setNotice(reply.status==="uncertain"?"전달 여부 미확인 · 다시 보내기 전 기존 대화를 확인하세요.":"전송 보류 · 연결과 패널 상태를 확인하세요.");
    }catch{setNotice("전달 여부 미확인 · 다시 보내기 전 기존 대화를 확인하세요.")}
    finally{lock.current=false;setPending(false)}
  }
  const device=(side:string,label:string)=>{
    const h=data.hosts[side],nums=Object.keys(h.panes).sort();
    return <View style={{...stack,flexGrow:1,flexBasis:310}}>
      <View style={row}>{text(label,c.foreground,15,true)}
        {text(h.ok?nums.length+"개 · 실행 "+nums.filter(n=>panes[n].state==="running").length+" · "+stamp(h.at):"연결 확인 필요",h.ok?c.foregroundMuted:c.statusWarning,12)}
      </View>
      {nums.map(n=>{
        const a=panes[n],o=last(n),s=err?"offline":a.state,active=s==="running";
        const tag=(active?["▁▃▆ ","▃▆▃ ","▆▃▁ ","▃▁▃ "][tick]:"")+(labels[s]||s);
        return <Pressable key={n} accessibilityRole="button" accessibilityLabel={n+" "+a.title}
          onPress={()=>select(n)} disabled={pending}
          style={{padding:9,gap:3,borderRadius:8,borderWidth:1,borderColor:n===num?c.accent:c.border,backgroundColor:n===num?c.surface2:c.surface0}}>
          <View style={{...row,justifyContent:"space-between"}}>
            {text(n+"  "+a.title,c.foreground,14,true)}
            {text(tag,active?c.statusSuccess:available.includes(s)?c.foregroundMuted:c.statusWarning,12,true)}
          </View>
          <Text numberOfLines={1} style={{color:c.foregroundMuted,fontSize:12}}>{o?phase(o)+" · "+o.title:n==="01"?"사용자 지시 · 배정 · 최종 인수":"최근 업무 없음"}</Text>
        </Pressable>
      })}
    </View>
  };
  return <ScrollView style={{flex:1,backgroundColor:c.surface0}} contentContainerStyle={{padding:layout.compact?10:18,gap:12}} keyboardShouldPersistTaps="handled">
    <View style={{...row,justifyContent:"space-between"}}>
      {text("VideoFlow  /  "+(data.label||"플리")+" 대시보드",c.foreground,19,true)}
      {text("등록 "+ids.length+"   ·   실행 "+(err?"–":running)+"   ·   "+stamp(data.now),c.foregroundMuted,13)}
    </View>
    {!!err&&text(err,c.statusWarning)}
    {(!watch||!data.book?.remote_events)&&text("원장 또는 그램 단계 기록 확인 필요",c.statusWarning)}
    <View style={{...row,alignItems:"stretch",gap:12}}>
      <View style={{...stack,flexGrow:1,flexBasis:340}}>
        <View style={row}>
          <View style={{width:94,height:94,alignItems:"center",justifyContent:"center"}}>
            {Array.from({length:36},(_,i)=>{
              const angle=i*Math.PI/18;
              return <View key={i} style={{position:"absolute",left:45+41*Math.sin(angle),top:42-41*Math.cos(angle),width:4,height:10,borderRadius:2,
                transform:[{rotate:(i*10)+"deg"}],backgroundColor:i<count*6?c.statusSuccess:c.border}}/>
            })}
            {text(job?count+"/6":"–",c.foreground,22,true)}
          </View>
          <View style={{flex:1,minWidth:140,gap:5}}>
            {text(job?job.role+" · "+phase(job):pin?"원장 등록 대기":"최근 배정 없음",c.foreground,15,true)}
            {text(job?.title||"",c.foregroundMuted,12)}
          </View>
        </View>
        <View style={row}>{phases.map((k,i)=><View key={k} style={{flex:1,alignItems:"center",borderTopWidth:3,paddingTop:4,borderColor:job?.steps[k]?c.statusSuccess:c.border}}>
          {text(names[i],c.foreground,12)}{text(job?.steps[k]?stamp(job.steps[k]):"–",c.foregroundMuted,10)}
        </View>)}</View>
        {job&&text(job.id+(job.evidence?"  ·  근거 등록":""),c.foregroundMuted,11)}
        {!!job?.alert&&!["accepted","cancelled","submitted"].includes(job.state)&&text(job.alert,c.statusWarning)}
        {!!job?.summary&&<Text selectable numberOfLines={4} style={{color:c.foreground,fontSize:13,lineHeight:20}}>{job.summary}</Text>}
        <View style={row}>{btn("최근 업무",()=>setPin(""),!pin)}
          {text("검토 대기 "+orders.filter(o=>o.state==="submitted").length+" · 보류 "+orders.filter(o=>o.state==="blocked").length,c.foregroundMuted,12)}</View>
      </View>
      <View style={{...stack,flexGrow:1,flexBasis:340}}>
        <View style={{...row,justifyContent:"space-between"}}>
          {text(num+" "+panes[num].title,c.foreground,15,true)}
          {btn("대화로 이동",open,false,pending||!navigation||(!can(num)&&panes[num].state!=="permission"))}
        </View>
        {text([panes[num].model,panes[num].effort].join(" · "),c.foregroundMuted,12)}
        <View style={row}>
          {btn("총괄 메시지",()=>{setMode("chief");setConfirmation(false)},mode==="chief",pending)}
          {btn("부서 배정",()=>{setMode("assign");setConfirmation(false)},mode==="assign",pending)}
          {num!=="01"&&btn(num+" 직접",()=>setMode("direct"),mode==="direct",pending)}
        </View>
        {mode==="assign"&&<View style={row}>{assignments.map(n=><View key={n}>
          {btn(n+" "+panes[n].title,()=>setRoles(r=>r.includes(n)?r.filter(i=>i!==n):[...r,n]),roles.includes(n),pending||!can(n))}
        </View>)}</View>}
        <TextInput multiline editable={!pending&&!confirmation} accessibilityLabel="업무 내용" maxLength={3200} value={msg}
          placeholder="보낼 내용 입력" placeholderTextColor={c.foregroundMuted} onChangeText={(s:string)=>{drafts.current[channel]=s;setMsg(s)}}
          style={{minHeight:82,maxHeight:200,borderRadius:8,borderWidth:1,borderColor:c.border,padding:10,fontSize:14,lineHeight:21,color:c.foreground,backgroundColor:c.surface0}}/>
        <View style={row}>
          {confirmation&&btn("취소",()=>setConfirmation(false))}
          {btn(confirmation?num+" 담당자에게만 전송":mode==="direct"?"직접 전송 확인":mode==="assign"?"01 총괄에 배정 요청":"01 총괄에게 전송",send,true,pending||!msg.trim()||!ok)}
          {confirmation&&text("총괄에게는 전달되지 않습니다.",c.statusWarning,12)}
        </View>
        {!!notice&&text(notice,c.foregroundMuted,12)}
      </View>
    </View>
    <View style={{...row,gap:12,alignItems:"flex-start"}}>{device("desk","This Computer")}{device("gram","gram")}</View>
    <View style={stack}>{text("최근 전송 기록",c.foreground,14,true)}
      {data.deliveries.slice(0,6).map(d=><View key={d.id} style={row}>
        {text(stamp(d.at)+" · "+d.dest+" · "+(d.mode==="assign"?"배정 요청":d.mode==="direct"?"직접":"총괄")+" · "+(d.status==="queued"?"대기열 접수":labels[d.status]||d.status),c.foregroundMuted,12)}
        {Object.entries(d.tasks).map(([n,id])=>{
          const o=orders.find(o=>o.id===id);
          return <View key={id}>{btn(n+" "+(o?phase(o):"등록 대기"),()=>setPin(id),pin===id)}</View>;
        })}
      </View>)}
    </View>
  </ScrollView>;
}
export default function contribute(client:PluginClientContext){
  const a=client.addScreen({id:"live",title,Component:Screen});
  const b=client.addSidebarHeaderItem({id:"live",title,Component:Item});
  return ()=>{b();a()};
}
