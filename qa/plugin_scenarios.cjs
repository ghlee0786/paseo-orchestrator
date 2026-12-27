// Offline component contract test. Neither the app nor the agent transport is loaded.
const {buildSync}=require("esbuild");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const path=require("node:path");
const code=buildSync({
  entryPoints:[path.resolve(__dirname,"../plugin/index.client.tsx")],
  write:false,bundle:true,format:"cjs",packages:"external",jsx:"automatic"
}).outputFiles[0].text;
const roles=Array.from({length:13},(_,i)=>String(i+1).padStart(2,"0"));
const device=nums=>({ok:true,at:1,panes:Object.fromEntries(nums.map(n=>[n,
  {title:"역할"+n,state:"idle",model:"stub",effort:"medium"}]))});
const fixture={hosts:{desk:device(roles.slice(0,8)),gram:device(roles.slice(8))},now:1,
  book:{heartbeat:1,remote_events:true,orders:[]},deliveries:[]};
let state=[],effects=[],index=0,screen,item,tree;
const sent=[],opened=[];
const rpc=async r=>{
  r=contract.input.parse(r);
  if(r.op==="state")return {data:JSON.stringify(fixture)};
  if(r.op==="open")return {data:JSON.stringify({serverId:r.role<"09"?"local":"remote",agentId:r.role})};
  sent.push(r);
  return {data:JSON.stringify({status:"queued",dest:r.mode==="direct"?r.role:"01",tasks:{}})};
};
const jsx=(tag,props)=>({tag,props});
const exportsBox={};
let contract;
const fake={
  react:{
    useState(initial){const n=index++;if(!(n in state))state[n]=initial;
      return [state[n],v=>{state[n]=typeof v==="function"?v(state[n]):v}]},
    useEffect(fn){effects.push(fn)},
    useRef(initial){const n=index++;return state[n]??={current:initial}}
  },
  "react-native":Object.fromEntries(["View","Pressable","TextInput","ScrollView","Text"].map(k=>[k,k])),
  "react/jsx-runtime":{jsx,jsxs:jsx},
  "@getpaseo/plugin/client":{useRpc:()=>rpc},
  "@getpaseo/plugin/client/ui":{SidebarRow:"SidebarRow"},
  "@getpaseo/plugin":{defineRpc:x=>(contract=x)},zod:require("zod")
};
vm.runInNewContext(code,{module:exportsBox,require:id=>{assert.ok(fake[id],id);return fake[id]},
                         setTimeout:()=>0,clearTimeout:()=>{},setInterval:()=>0,clearInterval:()=>{}});
const register=exportsBox.exports.default;
const cleanup=register({
  addScreen:x=>{screen=x;return ()=>{screen=null}},
  addSidebarHeaderItem:x=>{item=x;return ()=>{item=null}}
});
let navigation;
item.Component({currentScreen:null,openScreen:r=>navigation=r}).props.onPress();
assert.equal(navigation.screenId,screen.id);
function draw(){
  index=0;effects=[];
  tree=screen.Component({theme:{colors:{}},layout:{compact:false},navigation:{openAgent:x=>opened.push(x)}});
}
function nodes(x){
  if(Array.isArray(x))return x.flatMap(nodes);
  if(!x?.props)return [];
  return [x,...nodes(x.props.children)];
}
function find(label){
  const n=nodes(tree).find(x=>x.props.accessibilityLabel===label);
  assert.ok(n,label);return n.props;
}
async function press(label){
  const p=find(label);assert.ok(!p.disabled,label);await p.onPress();draw();
}
async function main(){
  draw();effects[0]();await new Promise(r=>setImmediate(r));draw();
  for(const n of roles){
    await press(n+" 역할"+n);
    assert.ok(find("01 총괄에게 전송"));
    await press("대화로 이동");
    assert.equal(opened.at(-1).agentId,n);
    assert.equal(opened.at(-1).serverId,n<"09"?"local":"remote");
  }
  find("업무 내용").onChangeText("검증");draw();
  await press("13 직접");await press("직접 전송 확인");await press("취소");
  assert.equal(sent.length,0);
  await press("직접 전송 확인");await press("13 담당자에게만 전송");
  assert.equal(sent[0].confirm,"13");
  assert.ok(find("01 총괄에게 전송"));
  find("업무 내용").onChangeText("다시");draw();await press("01 총괄에게 전송");
  assert.equal(sent[1].mode,"chief");
  await press("02 역할02");await press("부서 배정");
  const box=nodes(tree).filter(x=>x.props.accessibilityLabel==="12 역할12")[0];
  box.props.onPress();draw();
  find("업무 내용").onChangeText("시간 검증");draw();
  const assign=find("01 총괄에 배정 요청");
  await Promise.all([assign.onPress(),assign.onPress()]);
  assert.equal(sent.length,3);
  assert.deepEqual(Array.from(sent[2].departments),["02","12"]);
  fixture.hosts.gram.panes["12"].state="offline";effects[0]();await new Promise(r=>setImmediate(r));draw();
  await press("12 역할12");assert.ok(find("대화로 이동").disabled);
  find("업무 내용").onChangeText("플리 작성 중");draw();
  const change=async (id,desk,gram,auxiliary=[])=>{
    fixture.channel=id;fixture.auxiliary=auxiliary;
    fixture.hosts={desk:device(desk),gram:device(gram)};
    effects[0]();await new Promise(r=>setImmediate(r));draw();
  };
  for(const [ch,local,remote] of [
    ["invest",roles.slice(0,5),roles.slice(5,8)],
    ["curation3d",roles.slice(0,10),roles.slice(10,11)],
    ["instashop",["01","02","03","08"],["04","05","06","07","09","10"]]
  ]){
    await change(ch,local,remote,ch==="instashop"?["08"]:[]);
    assert.equal(find("업무 내용").value,"");
    for(const n of [...local,...remote]){
      await press(n+" 역할"+n);await press("대화로 이동");
      assert.equal(opened.at(-1).agentId,n);
    }
    await press("부서 배정");
    if(ch==="instashop")assert.equal(nodes(tree).filter(n=>n.props.accessibilityLabel==="08 역할08").length,1);
    find("업무 내용").onChangeText("부서 확인");draw();
    await press("01 총괄에 배정 요청");
    assert.equal(sent.at(-1).channel,ch);
    assert.deepEqual(Array.from(sent.at(-1).departments),[remote.at(-1)]);
  }
  await change("playlist",roles.slice(0,8),roles.slice(8));
  assert.equal(find("업무 내용").value,"플리 작성 중");
  cleanup();assert.ok(!item&&!screen);
  console.log("PASS offline sidebar, 42 selections, channel-bound drafts, routing, direct confirmation, cancel, lead default, dual-host assignment, double press, offline, cleanup");
}
main().catch(err=>{console.error(err);process.exitCode=1});
