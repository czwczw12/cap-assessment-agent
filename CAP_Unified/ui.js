'use strict';
const $=id=>document.getElementById(id),text=(id,v)=>$(id).textContent=v;
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pct=p=>(p*100).toFixed(2)+'%',signed=v=>(v>=0?'+':'')+(v*100).toFixed(2);
let m,state,ans,risk,sim=false,revision=0,timer,waiting=false,ivseq=0,more=false,predicting=false;
function note(s=''){text('notice',s);$('notice').hidden=!s}
function show(i){
 for(let j=0;j<5;j++)$('tab'+j).hidden=i!=j;
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',Number(b.dataset.tab)===Number(i)));
 for(const b of document.querySelectorAll('[data-tab]'))if(b.classList.contains('active')){b.setAttribute('aria-current','page');text('pageName',b.textContent)}else b.removeAttribute('aria-current')
 $('export').hidden=Number(i)===4;
 if(Number(i)===4)previewReport();else clearReport();
 window.scrollTo(0,0)
}
async function post(path,obj,download=false){
 const res=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});
 if(!res.ok){let data=await res.json().catch(()=>({}));throw Error(data.error||'本地服务未能处理请求，请检查输入。')}
 return download?res.blob():res.json()
}
function field(c){
 const f=m.fields[c],opts=c==='AW'?Object.entries(m.devices).map(([k,v])=>[k,v+' · '+k]):['BB','BD'].includes(c)?[0,1,2,3,4].map(v=>[v,v+' 分']):null;
 return '<label class="'+(c==='AW'||c==='BD'?'wide':'')+'"><b>'+esc(f.name)+'</b><small>'+c+' · '+esc(f.unit)+'</small>'+(opts?'<select id="'+c+'"><option value="">未提供</option>'+opts.map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select>':'<input autocomplete="off" maxlength="32" inputmode="decimal" id="'+c+'" placeholder="'+({AY:'21 – 100',BC:'3 – 15'}[c]||'未填写')+'">')+'</label>'
}
function build(){
 buildSeverity();
 $('tab1').addEventListener('input',change);text('bands',m.bands);text('limit',m.limit)
}
function payload(rangeIssues=null){
 let data={},ranges={};
 for(let c of [...m.sofa,...m.labs,...m.other])if($(c).value.trim())data[c]=$(c).value.trim();
 for(let c of m.labs){
  let [low,high,source]=[1,2,3].map(i=>$(c+i).value.trim()),f=m.fields[c];
  if(low||high||source){
   if(!low||!high||!source||!(+low>=0&&+high>+low)||!Number.isFinite(+high)){
    const message='请填写有效的参考下限、上限与来源，或将三项全部留空。';
    if(!rangeIssues)throw Error(f.name+' '+message);
    rangeIssues[c]=message;continue
   }
   ranges[f.key]={low,high,source,unit:f.unit}
  }
 }
 return {data,ranges,demo:sim,eligible:$('eligible').checked,allow:$('allow').checked}
}
function ivdata(){
 return {records:state.records,skipped:state.skipped,trigger:state.trigger,halt:state.halt}
}
function hasIV(){return Boolean(Object.keys(state.records).length||state.skipped.length||state.trigger)}
function sync(){
 for(const b of document.querySelectorAll('[data-revise]'))b.disabled=waiting||state.halt||predicting;
 if(!$("tab4").hidden)queueReport();
 dashboard();
 $('predict').disabled=!(ans&&!Object.keys(ans.issues).length&&!ans.missing.length&&$('eligible').checked&&(!ans.impute.length||$('allow').checked)&&!waiting&&!state.halt&&!predicting);
 $('export').disabled=!ans||Object.keys(ans.issues).length>0||waiting||predicting||(!hasIV()&&!Object.keys(ans.inputs).length&&!ans.labs.length);
 $('ivword').disabled=!hasIV()||waiting;
 $('send').disabled=waiting||state.halt;$('skip').disabled=waiting||state.halt||!state.active;
 $('msg').disabled=waiting||state.halt;for(let b of document.querySelectorAll('[data-import]'))b.disabled=waiting||predicting
}
function wipe(){
 risk=null;more=false;resetChart();text('prob','—');text('band','待预测');$('needle').hidden=true;
 text('baseline','完成预测后展示 30 项输入的贡献及处理方式。');text('factors','');$('more').hidden=true
}
function change(){
 const rev=++revision;ans=null;wipe();clearTimeout(timer);note();$('allow').checked=$('eligible').checked=false;
 startScoreUpdate();for(const k of ['flags','delta','pf','done','labReport','policy'])text(k,'');
 $('scorebar').style.width='0';text('total','—');text('ready','正在核对输入…');$('fillbox').hidden=true;
 document.querySelectorAll('.bad').forEach(z=>z.classList.remove('bad'));sync();
 timer=setTimeout(async()=>{
  try{
   let rangeIssues={},obj=payload(rangeIssues),r=await post('assess',obj);Object.assign(r.issues,rangeIssues);
   if(rev!==revision)return;ans=r;
   text('total',r.total??'—');text('done',r.components.filter(x=>x.score!=null).length+' / 6 项');
   $('scorebar').style.width=(r.total??0)/24*100+'%';text('pf','P/F  '+(r.pf??'—')+' mmHg');
   text('delta',(r.total==null?'待补全分项':'已完成评分')+(r.recorded!=null?'　医院记录 '+r.recorded:'')+(r.difference!=null?'　差值 '+r.difference:'')+(r.apache!=null?'　APACHE II '+r.apache:''));
   renderSeverity(r);
   text('policy',r.policy);text('flags',r.alerts.join('　·　')||'暂无已识别提示。缺失不代表正常。');
   $('labReport').innerHTML=r.labs.map(x=>'<div class="info">'+esc(x.name)+'　'+esc(x.value)+' '+esc(x.unit)+'　<b>'+esc(x.status)+'</b>　'+esc(x.interval)+'</div>').join('')||'未提供参考区间时不判定高低。';

   const list=arr=>arr.map(c=>m.fields[c].name).join('、');
   text('ready',(r.missing.length?'需补充或修正 '+list(r.missing):'必要指标已齐全。')+(r.impute.length?' 待确认填补 '+list(r.impute):' 无需填补。'));
   $('fillbox').hidden=!r.impute.length;for(let c of Object.keys(r.issues))$(c).classList.add('bad');
   note(Object.entries(r.issues).map(([k,v])=>m.fields[k].name+' '+v).join(' · '));sync()
  }catch(e){if(rev===revision){scoreUnavailable();note(e.message);text('ready','请返回评分页面检查输入。')}}
 },140)
}
function factors(){
 let max=Math.max(...risk.rows.map(x=>Math.abs(x.shap)),1e-12);
 $('factors').innerHTML=risk.rows.slice(0,more?30:10).map(z=>{
  const width=Math.abs(z.shap)*49/max,positive=z.shap>=0,mark=z.missing?'填补至 '+z.used:z.clipped?'截尾至 '+Number(z.used.toPrecision(6)):'';
  return '<div class="shap"><div>'+esc(z.name)+'<br><small>'+esc(z.raw??'未测')+' '+esc(z.unit)+(mark?'<br>'+esc(mark):'')+'</small></div><div class="track"><i style="width:'+width+'%;left:'+(positive?50:50-width)+'%;background:'+(positive?'#c55324':'#008274')+'"></i></div><b class="'+(positive?'pos':'neg')+'">'+signed(z.shap)+'</b></div>'
 }).join('');
 displayGraph();$('more').hidden=false;text('more',more?'收起至前 10 项':'展开全部 30 项')
}
async function predict(){
 let rev=revision;predicting=true;wipe();sync();note();text('predict','本机计算中…');
 try{
  let o=payload();if(hasIV())o.interview=ivdata();
  const r=await post('predict',o);if(rev!==revision||state.halt)return;
  risk=r.risk;text('prob',pct(risk.prob));text('band',risk.band);
  $('needle').hidden=false;$('needle').style.left=(risk.prob*100)+'%';
  text('baseline','基线 '+pct(risk.base)+'　合计贡献 '+signed(risk.prob-risk.base)+' 个百分点　→　'+pct(risk.prob));factors()
 }catch(e){if(rev===revision)note(e.message)}
 finally{predicting=false;text('predict','计算死亡概率及 SHAP');sync()}
}
function chat(v,cls=''){
 let p=document.createElement('p');p.textContent=v;p.className=cls;$('chat').append(p);$('chat').scrollTop=$('chat').scrollHeight
}
function records(){
 resetNoteView();
 refreshAdvice();
 renderRecordMeta();
 text('recCount','已填写 '+Object.keys(state.records).length+' / '+Object.keys(m.labels).length+' 项');
 $('records').innerHTML=Object.entries(m.labels).map(([k,v])=>'<div class="info"><b>'+esc(v)+'</b>　'+esc(state.records[k]||(state.skipped.includes(k)?'已跳过':state.asked.includes(k)?'待补充':'未提供'))+'</div>').join('');
 $('alert').hidden=!state.halt;text('alert',state.halt?state.question:'');sync()
}
async function send(skip){
 let s=$('msg').value.trim();if(waiting||state.halt||(!s&&!skip))return;
 if(skip&&s){note('输入框中还有内容，请先发送或清除。');return}
 const id=ivseq,start=performance.now(),before=snapshotIV();waiting=true;note();sync();text('mode','本机处理中…');ivBusy();
 try{
  const r=await post('turn',{active:state.active,asked:state.asked,records:state.records,history:state.history.slice(-3),text:s,skip});
  if(id!==ivseq)return;
  chat(skip?'跳过':s,'me');$('msg').value='';if(skip)state.skipped.push(state.active);else state.history.push(s.slice(0,240));
  state={...state,records:r.records,asked:r.asked,active:r.active,halt:r.urgent,trigger:r.urgent?s:'',question:r.question};
  if(r.urgent){wipe();revision++;if(!ans)change()}
  text('mode',({rules:'本地规则',qwen:'Qwen 3.5',skip:'已跳过',safety:'安全提示'})[r.mode]||'本地问诊');
  chat(r.question,r.urgent?'alert':'');text('refs',r.notice||'');pushIV(before,r,performance.now()-start,skip?'跳过':s);records()
 }catch(e){if(id===ivseq){note(e.message);text('mode','请重试');ivError()}}
 finally{if(id===ivseq){waiting=false;sync()}}
}
async function download(only,pdf=false){
 try{
  note();if($('msg').value.trim())throw Error('问诊框有未发送的内容，请先发送或清空。');
  let obj=only?ivdata():payload();if(!only){obj.includeRisk=Boolean(risk);if(hasIV())obj.interview=ivdata()}
  if(!only&&!risk&&!confirm('尚未生成死亡概率，本次综合报告将不含预测结果。继续导出吗？'))return;
  const a=document.createElement('a'),rev=revision,id=ivseq,version=state;
  const blob=await post(only?'interview.docx':pdf?'pdf':'word',obj,true);if(rev!==revision||id!==ivseq||version!==state||waiting)return;
  a.href=URL.createObjectURL(blob);a.download=(sim?'模拟_':'')+(only?'问诊记录':'CAP综合评估')+'_'+Date.now()+(pdf?'.pdf':'.docx');a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 }catch(e){note(e.message)}
}
function reset(example,initial=false){
 if(!initial&&!confirm('清除当前所有模块的输入和结果，继续吗？'))return
 $('imported').hidden=true;text('sim','正在使用虚构的模拟病例。录入其他病例前请清空本次记录。');
 imported=false;ivseq++;waiting=false;sim=example;$('sim').hidden=!sim;
 state={active:'chief',records:{},history:[],asked:[],skipped:[],trigger:'',halt:false};
 document.querySelectorAll('main input,main select,main textarea').forEach(v=>{if(v.type==='checkbox')v.checked=false;else v.value=''});
 resetScoreUI();firstAnswers={};noteSelection='raw';deferredKeys.clear();clearIV();text('refs','');text('mode','本地问诊');text('chat','');chat(m.question);
 if(sim){
  for(let [k,v] of Object.entries(m.demo))$(k).value=v;
  state.records={chief:'干咳三天，未测体温。',cough:'干咳',onset:'三天前'};state.active='breath';state.asked=['chief'];chat(state.records.chief,'me');chat('静坐或活动时，呼吸比平时更费力吗？')
 }
 if(sim)seedIV('模拟载入');records();change();show(sim?1:3)
}
async function init(){
 m=await (await fetch('/schema')).json();build();reset(false,true);installCaseImport();
 for(let el of document.querySelectorAll('[data-tab],[data-next]'))el.onclick=()=>show(el.dataset.tab??el.dataset.next);
 $('demo').onclick=()=>reset(true);$('clear').onclick=()=>reset(false);
 $('send').onclick=()=>send(false);$('skip').onclick=()=>send(true);
 $('msg').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send(false)}};
 $('predict').onclick=predict;$('more').onclick=()=>{more=!more;factors()};
 for(let id of ['eligible','allow'])$(id).onchange=()=>{revision++;wipe();sync()};
 $('ivword').onclick=()=>download(true);$('export').onclick=()=>download(false);
 let info=await (await fetch('/status')).json();
}
let imported=false;
function dashboard(){
 const count=Object.keys(state.records).length,limit=Object.keys(m.labels).length;
 const n=ans?.components.filter(x=>x.score!=null).length||0;
 const issues=Object.keys(ans?.issues||{}).length,missing=ans?.missing.length||0;
 const labs=m.labs.filter(k=>$(k).value.trim()).length,used=hasIV()||[...m.sofa,...m.labs,...m.other].some(k=>$(k).value.trim());
 const kind=sim?'模拟病例':imported?'本地导入':used?'手动录入':'空白记录';
 text('caseKind',kind);$('caseKind').classList.toggle('mock',sim);
 text('caseId',used||imported?'当前病例':'新建病例');
 const iv=state.halt?'安全提示 · 已暂停':waiting?'正在处理':count===limit?'已填写，待核对':!state.active?'本轮已结束':hasIV()?'继续采集':'开始问诊';
 const score=!ans?'正在核对':n===6?'评分完成':n?'待补 '+(6-n)+' 个系统':'录入评分指标';
 const pred=state.halt?'问诊已暂停':predicting?'计算中':risk?risk.band:!ans?'正在核对':issues?'需修正 '+issues+' 项':missing?'待补 '+missing+' 项必填输入':!$('eligible').checked?'待核实时间窗':ans.impute.length&&!$('allow').checked?'待确认填补':'可以预测';
 text('value0',count+' / '+limit+' 项');text('value1',ans?.total==null?'待评估':ans.total+' / 24 分');text('value2',risk?pct(risk.prob):'待预测');
 [iv,n+' / 6 个器官系统已评分',pred].forEach((v,i)=>text('hint'+i,v));
 const next=state.halt||!used||(!imported&&!sim&&!n&&!labs&&state.active&&hasIV())?0:!ans||issues||missing||n<6?1:!risk?2:state.active&&count<limit?0:2;
 text('resume',state.halt?'查看安全提示':next===0?iv:next===1?'核对评分与化验':risk?'查看预测结果':'前往风险预测');$('resume').onclick=()=>show(next);
 $('steps').innerHTML=['问诊信息','器官评分','风险预测'].map((v,i)=>'<button class="step" data-open="'+i+'"><b>0'+(i+1)+'</b>'+v+'<span>'+esc([iv,score,pred][i])+'　›</span></button>').join('');
 $('steps').onclick=e=>{const b=e.target.closest('[data-open]');if(b)show(b.dataset.open)};
 $('summaryCase').innerHTML='<p>数据来源<b>'+ (sim&&imported?'本地导入 · 模拟':kind)+'</b></p><p>常规化验<b>'+labs+' / '+m.labs.length+' 项</b></p><p>预测模型<b>M4 随机森林</b></p>';
}

// Local display only. Each snapshot is separate from the Agent's request state.
let ivLog=[],ivView=0,ivPending=false,ivFail=false,ivSeqNo=0;
const ivNames={qwen:'Qwen 3.5 · 4B',rules:'本地规则回退',safety:'安全暂停',skip:'已跳过本题',seed:'载入记录'};
function snapshotIV(){
 return {active:state.active,records:{...state.records},asked:[...state.asked],skipped:[...state.skipped],history:state.history.slice(-3)}
}
function renderRecordMeta(){
 const n=Object.keys(state.records).length;
 $('recMeter').firstChild.style.width=100*n/Object.keys(m.labels).length+'%';
 text('currentTopic',state.halt?'已暂停问诊':state.active?'当前提问 · '+m.labels[state.active]:'已结束提问，可补充或更正');
}
function clearIV(){
 ivLog=[];ivView=0;ivPending=ivFail=false;ivSeqNo=0;
 $('turnSelect').replaceChildren(new Option('暂无轮次',''));$('turnSelect').disabled=true;paintIV()
}
function seedIV(name,before={records:{},history:[],active:''}){
 pushIV(before,{mode:'seed',label:name,urgent:state.halt,refs:[],question:state.question||$('chat').lastElementChild?.textContent},null,'')
}
function pushIV(before,r,ms,answer){
 const after=snapshotIV(),diff=Object.keys(m.labels).filter(k=>before.records[k]!==after.records[k]);
 const label=r.label||'第 '+(++ivSeqNo)+' 轮 · '+(m.labels[before.active]||'补充');
 const unit={before,after,diff,label,ms,answer,mode:r.mode,urgent:r.urgent,kb:r.kb,refs:r.refs||[],question:r.question,notice:r.notice};
 ivLog.push(unit);if(ivLog.length>60)ivLog.shift();
 ivFail=ivPending=false;
 $('turnSelect').replaceChildren(...ivLog.map((x,i)=>new Option(x.label,i)).reverse());
 $('turnSelect').disabled=false;paintIV()
}
function ivBusy(){$('adviceStage').textContent='正在更新，以下为上一轮建议';ivPending=true;ivFail=false;$('turnSelect').disabled=true;paintIV()}
function ivError(){$('adviceStage').textContent='本轮失败，保留上次建议';ivPending=false;ivFail=true;$('turnSelect').disabled=!ivLog.length;paintIV()}
const ivList=ks=>ks.map(k=>m.labels[k]).filter(Boolean).join('、')||'无';
function ivLine(label,body){return '<div class="ivStep"><b>'+esc(label)+'</b><p>'+esc(body)+'</p></div>'}
function ivRef(t){
 if(!t.refs.length)return '<p class="ivEmpty">'+(t.urgent?'安全提示优先，本次没有追问依据。':t.mode==='seed'?'载入记录未调用 RAG。':t.kb==='offline'?'本地知识库不可用，本轮未返回引用。':!t.after.active?'本轮未继续追问，没有关联引用。':'本轮没有返回与下一问关联的条目。')+'</p>';
 return t.refs.map(x=>'<div class="ivEvidence"><b>'+esc(x.id)+' · '+esc(x.title)+'</b><p>'+esc(x.body)+'</p><h3>知识库建议问法</h3><p>'+esc(x.ask)+'</p><h3>本轮实际追问</h3><p>'+esc(t.question)+'</p><div class="ivSource">'+esc(x.source.name)+' · '+esc(x.section)+'<details><summary>查看文献地址</summary>'+esc(x.source.url)+'</details></div></div>').join('')+'<p class="ivCaption">仅显示服务返回的关联条目。知识库摘要用于辅助追问，不能作为诊断结论。</p>'
}
function ivMemory(t){
 let out='<h3>本轮记录变化 · '+t.diff.length+' 项</h3>';
 for(const k of t.diff){
  const old=t.before.records[k],now=t.after.records[k];
  out+='<div class="ivChange"><b>'+esc(m.labels[k])+' · '+(!now?'移除':old?'更新':'新增')+'</b>'+(old?'<del>'+esc(old)+'</del>':'')+'<p>'+esc(now||'已从结构化记录中移除')+'</p></div>'
 }
 if(!t.diff.length)out+='<p>本轮没有修改结构化字段。</p>';
 out+='<h3>本轮请求携带的历史回答</h3>'+(t.mode==='seed'?'载入记录未发送问诊请求。':t.before.history.map((s,i)=>'<p class="ivQuote">'+(i+1)+'　'+esc(s)+'</p>').join('')||'此前没有可用的回答。');
 out+='<p class="ivCaption">请求携带最近 3 条非跳过回答，每条最多 240 字。结构化字段单独累积。</p>';
 out+='<details><summary>本轮结束时的记录 · '+Object.keys(t.after.records).length+' 项</summary>'+Object.entries(t.after.records).map(([k,v])=>'<p><b>'+esc(m.labels[k])+'</b>　'+esc(v)+'</p>').join('')+'</details>';
 out+='<p class="ivCaption">已问或导入并标记的字段　'+esc(ivList(t.after.asked))+'</p><p class="ivCaption">跳过且未填写　'+esc(ivList(t.after.skipped.filter(k=>!t.after.records[k])))+'</p>';
 return out
}
function paintIV(){
 const t=ivLog[Number($('turnSelect').value)],area=$('traceBody');
 const buttons=document.querySelectorAll('[data-view]');
 buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===ivView)));
 text('traceStatus',ivPending?'本轮处理中，完成后更新详情。':ivFail?'本轮请求失败，请重试。下方保留此前记录。':t?(ivNames[t.mode]||'本地问诊')+(t.ms==null?' · 无模型调用':'　·　整轮 '+(t.ms/1000).toFixed(2)+' 秒')+(t===ivLog.at(-1)?'　·　最新':'　·　历史回看'):'等待首轮回答');
 area.scrollTop=0;
 if(ivPending){area.innerHTML='<p class="ivEmpty" role="status">正在等待本机问诊服务返回结果…</p>';return}
 if(!t){
  area.innerHTML=[ivLine('安全检查','收到回答后检查危险信号。')+ivLine('信息提取与记忆','对比本轮回答与已有问诊记录。')+ivLine('知识检索与追问','返回后显示实际关联的知识条目和下一问。'),'<p class="ivEmpty">回答问题后，可在这里核对 RAG 引用的知识摘要、出处和章节。</p>','<p class="ivEmpty">尚无问诊记录。这里将显示字段变化和本轮请求携带的历史回答。</p>'][ivView];return
 }
 const kb=({hybrid:'混合检索',offline:'知识库离线',local:'本地流程',vector:'向量检索',keyword:'关键词检索'})[t.kb]||t.kb||'未返回检索模式';
 if(ivView===1){area.innerHTML=(t.mode!=='seed'&&!t.urgent?'<h3>RAG · '+esc(kb)+' · 关联 '+t.refs.length+' 条</h3>':'')+ivRef(t);return}
 if(ivView===2){area.innerHTML=ivMemory(t);return}
 let s=t.answer?'<details class="ivAnswer"><summary>本轮回答 · '+esc(m.labels[t.before.active]||'补充')+'</summary><p>'+esc(t.answer)+'</p></details>':'';
 if(t.urgent)s+=ivLine('触发安全提示',t.question);
 else{
  s+=t.mode==='seed'?ivLine('载入结构化记录','未运行问诊模型或知识检索。'):ivLine('安全检查','本轮未触发暂停。');
  s+=ivLine(t.mode==='skip'?'跳过当前提问':'结构化记录 · '+t.diff.length+' 项变化',t.notice|| (t.diff.length?ivList(t.diff):'未修改已记录的字段。'));
  if(t.mode!=='seed')s+=ivLine('RAG · '+kb,t.refs.length?t.refs.map(x=>x.id+' · '+x.title).join('、'):'没有返回本轮追问的关联引用。');
  s+=ivLine(t.after.active?'下一问 · '+m.labels[t.after.active]:'本轮结束',t.question)
 }
 area.innerHTML=s+(t.refs.length?'<button class="ivJump">查看检索依据 →</button>':'');
 const jump=area.querySelector('.ivJump');if(jump)jump.onclick=()=>{buttons[1].click();buttons[1].focus()}
}
$('turnSelect').onchange=paintIV;
for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{ivView=Number(b.dataset.view);paintIV()};


// Presentation only. Values, score, reference flags and rules come from /assess.
let scoreFilter='all',scoreGroups=[],scoreRows={},scoreFlags={},scoreStash=[],scoreBusy=false;
const organCols={'呼吸':['AW','AX','AY'],'凝血':['AZ'],'肝脏':['BA'],'循环':['BB'],'神经':['BC'],'肾脏':['BD']};
const filters={all:'全部',missing:'缺失',abnormal:'异常',invalid:'需修正'};
function buildSeverity(){
 const labs=new Map();
 for(const c of m.labs){
  const group=m.fields[c].group;
  if(!labs.has(group))labs.set(group,[]);
  labs.get(group).push(c)
 }
 const sets=[['SOFA 核心指标',m.sofa],...labs,['医院对照与补充化验',m.other]];
 function makeRow(c){
  const f=m.fields[c];
  if(!m.labs.includes(c))return '<div class="scoreField '+(['AW','BD'].includes(c)?'wide':'')+'" data-col="'+c+'">'+field(c)+'<span id="status'+c+'"></span></div>';
  return '<div class="scoreLab" data-col="'+c+'"><div class="labMain"><label for="'+c+'"><b>'+esc(f.name)+(m.optional.includes(c)?'':' *')+'</b><small>'+c+' · '+esc(f.unit)+'</small></label><input id="'+c+'" maxlength="30" placeholder="结果" inputmode="decimal" autocomplete="off" aria-label="'+esc(f.name)+'结果"><span id="status'+c+'"></span></div>'+
  '<details class="bounds"><summary>'+esc(f.name)+'参考区间</summary><div>'+['下限','上限','来源'].map((v,i)=>'<label>'+v+'<input id="'+c+(i+1)+'" aria-label="'+esc(f.name)+v+'" maxlength="'+(i===2?80:30)+'" '+(i===2?'':'inputmode="decimal"')+' autocomplete="off"></label>').join('')+'</div></details></div>'
 }
 $('labs').innerHTML=sets.map(([name,cols],i)=>{
  const core=i===0,extra=cols===m.other;
  const info=core?'氧分压、吸氧浓度和设备取同一时点。FiO₂ 填百分数，如 50 表示 50%。循环和肾脏沿用原分级。':extra?'仅供对照与展示，不进入预测模型。':'';
  return '<details class="scoreGroup"><summary><span>'+esc(name)+'</span><span class="groupCount"></span></summary>'+(info?'<p class="sub">'+info+'</p>':'')+'<div '+(core?'id="core" class="grid"':extra?'id="extra" class="grid"':'class="labGroup"')+'>'+cols.map(makeRow).join('')+'</div></details>'
 }).join('');
 scoreGroups=sets.map(([,cols],i)=>({cols,el:$('labs').children[i]}));
 for(const el of $('labs').querySelectorAll('[data-col]'))scoreRows[el.dataset.col]=el;
 for(const b of $('scoreFilters').children)b.onclick=()=>selectScoreFilter(b.dataset.filter);
 $('openGroups').onclick=()=>scoreGroups.forEach(g=>{if(!g.el.hidden)g.el.open=true});
 $('closeGroups').onclick=()=>scoreGroups.forEach(g=>g.el.open=false);
 $('labs').addEventListener('focusout',()=>setTimeout(()=>{if(!scoreBusy)filterFields()},0));
 $('org').onclick=e=>{
  const b=e.target.closest('[data-focuscol]');if(!b)return;
  const c=b.dataset.focuscol;
  selectScoreFilter('all');scoreRows[c].closest('.scoreGroup').open=true;
  $(c).focus({preventScroll:true});$(c).scrollIntoView({block:'center'})
 };
 $('mobileScore').onclick=()=>$('tab1').querySelector('.scoreRight').scrollIntoView({block:'start'});
 $('delta').setAttribute('aria-live','polite')
}
function resetScoreUI(){
 scoreFilter='all';scoreFlags={};scoreStash=[];
 scoreGroups.forEach((g,i)=>{g.el.open=i<2;g.el.hidden=false});
 for(const d of $('labs').querySelectorAll('.bounds'))d.open=false;
 $('org').replaceChildren();$('policy').parentElement.open=false;$('labReport').parentElement.open=false;
 filterFields()
}
function selectScoreFilter(k){
 if(scoreFilter==='all'&&k!=='all')scoreStash=scoreGroups.map(g=>g.el.open);
 if(k==='all'&&scoreFilter!=='all')scoreGroups.forEach((g,i)=>g.el.open=!!scoreStash[i]);
 scoreFilter=k;filterFields(true)
}
function filterFields(expand=false){
 let counts={all:0,missing:0,invalid:0,abnormal:0},shown=0,unrated=0;
 for(const {el,cols} of scoreGroups){
  let visible=0,filled=0,bad=0;
  for(const c of cols){
   const row=scoreRows[c],v=$(c).value.trim(),flag=scoreFlags[c]||{};
   const empty=!v,invalid=!!flag.issue,abnormal=!invalid&&['偏高','偏低'].includes(flag.status);
   const match={all:true,missing:empty,invalid,abnormal};
   for(const k of Object.keys(counts))if(match[k])counts[k]++;
   if(!empty)filled++;
   if(invalid||abnormal)bad++;
   if(!invalid&&flag.status==='未提供参考区间'&&v)unrated++;
   row.hidden=!match[scoreFilter]&&!row.contains(document.activeElement);
   if(!row.hidden)visible++;
   const badge=$('status'+c);
   badge.className=invalid?'invalidText':abnormal?'outText':'neutralText';
   badge.textContent=invalid?flag.issue:empty?'未填写':flag.status==='未提供参考区间'?'无参考区间':flag.status||'';
   $(c).setAttribute('aria-invalid',String(invalid));$(c).setAttribute('aria-describedby',badge.id);
   const ref=row.querySelector('.bounds summary');
   if(ref){
    const n=[1,2,3].filter(i=>$(c+i).value.trim()).length;
    ref.textContent=!n?'设置参考区间':n<3?'参考区间 · 待补全':flag.issue?.includes('参考下限')?'参考区间 · 需核对':'参考区间 · 已录入';
    ref.setAttribute('aria-label',m.fields[c].name+' '+ref.textContent);
   }
  }
  shown+=visible;el.hidden=!visible;
  if(visible&&scoreFilter!=='all'&&(expand||el.dataset.matches==='0'))el.open=true;
  el.dataset.matches=String(visible);
  const tag=el.querySelector('.groupCount');tag.textContent=scoreFilter==='all'?filled+' / '+cols.length+(bad?' · '+bad+' 项提示':''):visible+' 项';tag.classList.toggle('marked',bad>0)
 }
 for(const b of $('scoreFilters').children){
  const k=b.dataset.filter;b.setAttribute('aria-pressed',String(k===scoreFilter));b.textContent=filters[k]+' '+counts[k]
 }
 text('progress','常规化验 '+m.labs.filter(c=>$(c).value.trim()).length+' / '+m.labs.length+' 项');
 text('scoreHint',scoreFilter==='missing'?'显示未填结果，包含可选和对照项目。':scoreFilter==='invalid'?'核对数值、单位及参考区间。错误输入不等于化验异常。':'仅按已提供的参考区间标记偏高或偏低。'+(unrated?'另有 '+unrated+' 项无参考区间。':''));
 $('scoreEmpty').hidden=!!shown;
 text('scoreEmpty',scoreFilter==='abnormal'?'暂无明确偏高或偏低的化验，未判定不代表正常。':scoreFilter==='missing'?'所有结果均已填写。':'暂无需要修正的输入。')
}
function startScoreUpdate(){
 scoreBusy=true;text('mobileTotal','SOFA · 核对中…');$('org').setAttribute('aria-busy','true');text('delta','正在核对输入…');text('labCount','');
}
function scoreUnavailable(){
 scoreBusy=false;text('mobileTotal','SOFA · 暂不可用');scoreFlags={};filterFields();text('org','本次评分不可用，请检查本地服务及输入。');$('org').removeAttribute('aria-busy');text('delta','评分不可用');text('scoreHint','未取得有效结果，暂时无法判断异常。');$('scoreEmpty').hidden=true
}
function renderSeverity(r){
 text('mobileTotal','SOFA '+(r.total==null?'待补':r.total+' 分')+'　·　'+r.components.filter(x=>x.score!=null).length+'/6 项');
 scoreBusy=false;scoreFlags={};
 for(const x of r.labs)scoreFlags[x.column]={status:x.status};
 for(const [c,issue] of Object.entries(r.issues))scoreFlags[c]={issue};
 filterFields();
 text('labCount',' · '+r.labs.length+' 项');
 const opened=new Set([...$('org').querySelectorAll('details[open]')].map(d=>d.dataset.organ));
 const focused=document.activeElement;
 const oldFocus=$('org').contains(focused)?focused.closest('details')?.dataset.organ:null;
 $('org').innerHTML=r.components.map((x,i)=>{
  const cols=organCols[x.name]||[],points=x.score;
  const buttons=cols.map(c=>'<button data-focuscol="'+c+'">'+esc(m.fields[c].name)+' ↗</button>').join('');
  return '<details data-organ="'+i+'" '+(opened.has(String(i))?'open':'')+'><summary><b>'+esc(x.name)+'</b><span class="segments s'+(points??'x')+'" aria-hidden="true">'+[1,2,3,4].map(n=>'<i class="'+(points>=n?'lit':'')+'"></i>').join('')+'</span><strong>'+(points==null?'待补':points+' 分')+'</strong></summary><div class="why"><p>'+esc(x.evidence)+'</p><p><b>评分依据　</b>'+esc(x.rule)+'</p><div>'+buttons+'</div></div></details>'
 }).join('');
 $('org').removeAttribute('aria-busy');
 if(oldFocus!=null)$('org').children[Number(oldFocus)]?.querySelector('summary').focus({preventScroll:true})
}

// All values are from the existing M4 prediction. Never round before accumulating.
let waterfallMode=false,reportGeneration=0,reportTimer;
function resetChart(){
 $('chartArea').hidden=true;text('cascade','');
 for(const el of document.querySelectorAll('.tiers span'))el.classList.remove('selected');
 $('water').disabled=$('contrib').disabled=true
}
function displayGraph(){
 if(!risk)return;
 $('water').disabled=$('contrib').disabled=false;
 $('chartArea').hidden=false;
 for(const el of document.querySelectorAll('.tiers span'))el.classList.toggle('selected',el.textContent===risk.band);
 $('water').setAttribute('aria-pressed',String(waterfallMode));
 $('contrib').setAttribute('aria-pressed',String(!waterfallMode));
 $('cascade').hidden=!waterfallMode;$('factors').hidden=waterfallMode;
 text('graphTitle',(waterfallMode?'从基线到预测值':'对预测的影响')+'　·　'+(more?'全部 30 项':'前 10 项'));
 if(!waterfallMode)return;
 let rows=risk.rows.slice(0,more?30:10);
 if(!more)rows.push({name:'其余 20 项合计',shap:risk.rows.slice(10).reduce((s,z)=>s+z.shap,0)});
 const ends=[risk.base];
 for(const z of rows)ends.push(ends.at(-1)+z.shap);
 if(Math.abs(ends.at(-1)-risk.prob)>1e-8){text('cascade','贡献合计与预测不符，暂停展示。');return}
 const lo=Math.min(...ends),hi=Math.max(...ends),pad=Math.max((hi-lo)*.075,.001);
 const x=n=>100*(n-lo+pad)/(hi-lo+2*pad);
 const endpoint=(label,n)=>'<div class="wf end"><b>'+label+'</b><div><i style="left:'+x(n)+'%"></i></div><strong>'+pct(n)+'</strong></div>';
 $('cascade').innerHTML=endpoint('模型基线',risk.base)+rows.map((z,i)=>{
  const a=x(ends[i]),b=x(ends[i+1]),pos=z.shap>0;
  const desc=pct(ends[i])+' → '+pct(ends[i+1]);
  return '<div class="wf" title="'+desc+'"><div>'+esc(z.name)+'<small>'+desc+'</small></div><div class="wfPath"><i class="'+(pos?'up':'down')+'" style="left:'+Math.min(a,b)+'%;width:'+Math.abs(b-a)+'%"></i><em style="left:'+b+'%"></em></div><b class="'+(pos?'pos':'neg')+'">'+signed(z.shap)+'</b></div>'
 }).join('')+endpoint('个体预测',risk.prob)+'<p class="sub">各步按贡献依次累加，横向位置表示累计值。中间值仅用于分解模型输出。</p>';
}
$('water').onclick=()=>{waterfallMode=true;displayGraph()};
$('contrib').onclick=()=>{waterfallMode=false;displayGraph()};
function reportButtonState(block){
 $('docReport').disabled=$('pdfReport').disabled=block
}
function clearReport(){
 reportGeneration++;clearTimeout(reportTimer);reportButtonState(true);
 text('sheets','');text('reportIndex','');text('reportStatus','')
}
function queueReport(){
 clearReport();reportTimer=setTimeout(previewReport,80)
}
function reportTable(b){
 return '<div class="tableWrap"><table>'+b.rows.map((row,i)=>{
  const tag=i?'td':'th';
  return '<tr>'+row.map(v=>'<'+tag+'>'+esc(v??'—')+'</'+tag+'>').join('')+'</tr>'
 }).join('')+'</table></div>'
}
async function previewReport(){
 clearReport();
 if($('tab4').hidden)return;
 const gen=reportGeneration;
 if(waiting||predicting||!ans){text('reportStatus',!$('notice').hidden?'请修正输入后再预览。':'正在等待本次评估完成…');return}
 if($('msg').value.trim()){text('reportStatus','问诊框内还有未发送的内容，请先发送或清空。');return}
 if($('export').disabled){text('reportStatus',Object.keys(ans.issues).length?'请先在 SOFA 评分页修正输入。':'暂无记录。请先完成问诊或录入指标。');return}
 text('reportStatus','正在本机核对并生成预览…');
 try{
  const obj=payload();obj.includeRisk=!!risk;if(hasIV())obj.interview=ivdata();
  const data=await post('report-view',obj);
  if(gen!==reportGeneration)return;
  let pages=[[]];
  for(const b of data.blocks)if(b.page)pages.push([]);else pages.at(-1).push(b);
  $('sheets').innerHTML=pages.map((page,i)=>'<article class="paper" id="paper'+i+'"><div class="paperMark">CAP　 /　 '+esc(data.mark)+'</div>'+page.map(b=>b.image?'<img style="width:100%;height:auto" alt="风险分层、SHAP 瀑布图及特征贡献图" src="data:image/png;base64,'+b.image+'">':b.rows?reportTable(b):'<p class="type'+b.size+'" style="color:#'+b.color+';font-weight:'+(b.bold?700:400)+'">'+esc(b.text)+'</p>').join('')+'</article>').join('');
  $('reportIndex').innerHTML='<h3>报告目录</h3>'+pages.map((p,i)=>'<button data-paper="'+i+'">'+(i+1)+'　'+esc(i?p[0].text.replace('个体 SHAP 解释    /    第 ','SHAP · '):'综合评估')+'</button>').join('');
  text('reportStatus',data.mark+'　·　'+(hasIV()?'含问诊记录':'未问诊')+'　·　'+(ans.total==null?'SOFA 未完成':'SOFA '+ans.total+' 分')+'　·　'+(risk?'预测 '+pct(risk.prob):'未生成死亡概率'));
  reportButtonState(false)
 }catch(e){if(gen===reportGeneration)text('reportStatus','预览失败。'+e.message)}
}
$('reportIndex').onclick=e=>{const b=e.target.closest('[data-paper]');if(b)$('paper'+b.dataset.paper).scrollIntoView({block:'start'})};
$('refreshReport').onclick=previewReport;
async function exportCenter(pdf){
 const gen=reportGeneration;reportButtonState(true);
 const b=$(pdf?'pdfReport':'docReport'),title=b.textContent;text(b.id,'正在生成…');
 try{await download(false,pdf)}finally{text(b.id,title);if(gen===reportGeneration)reportButtonState(false)}
}
$('docReport').onclick=()=>exportCenter(false);
$('pdfReport').onclick=()=>exportCenter(true);


let adviceRev=0;
$('adviceLink').onclick=()=>{$('adviceCard').scrollIntoView({block:'start'});$('adviceText').querySelector('details')?.setAttribute('open','')};
async function refreshAdvice(){
 const rev=++adviceRev,box=$('adviceCard'),link=$('adviceLink');
 box.hidden=link.hidden=true;text('adviceText','');text('adviceLink','');text('adviceStage','');
 if(!hasIV())return;
 const end=!state.active||state.halt;
 try{
  const r=await post('preview',ivdata());if(rev!==adviceRev)return;
  if(r.notes)showNotes(r.notes);const a=r.guidance;if(!a)throw Error();
  const urgent=['urgent','emergency'].includes(a.level);
  box.hidden=link.hidden=false;
  box.dataset.level=link.dataset.level=a.level;
  text('adviceStage',state.halt?'安全暂停':end?'本轮结束':'阶段性建议');
  text('adviceLink',(end||urgent?a.title:'查看阶段性就医建议')+'　↓');
  const div=([title,value])=>'<div class="adviceItem"><b>'+esc(title)+'</b><p>'+esc(value)+'</p></div>';
  const rows=a.rows,warning=rows.find(x=>x[0]==='何时升级求助');
  $('adviceText').innerHTML='<div class="adviceLead"><strong>'+esc(a.title)+'</strong><p>'+esc(rows[0][1].slice(a.title.length+1))+'</p></div>'+div(rows[1])+div(rows[2])+
  (warning?div(warning):'')+'<details '+(end?'open':'')+'><summary>症状摘要与就诊准备</summary>'+div(rows[3])+div(rows[4])+'</details>'+
  '<details><summary>查看医学依据</summary><p class="adviceSources">'+esc(rows.at(-2)[1])+'</p></details><p class="sub space">'+esc(rows.at(-1)[1])+'</p>';
  if(end&&!deferredKeys.size&&!$('tab0').hidden&&document.visibilityState==='visible'&&!$('importDialog').open)box.scrollIntoView({block:'start'})
 }catch{
  if(rev!==adviceRev)return;
  box.hidden=false;text('adviceText','暂时无法生成总结。若出现严重呼吸困难、口唇发青、咳血或突然意识混乱，请立即联系当地急救服务。')
 }
}

let firstAnswers={},noteSelection='raw',notesNow=null,editKey='',editBusy=false;
const deferredKeys=new Set();
const grades=['已明确','待补充','需确认','未采集'];
function resetNoteView(){
 notesNow=null;
 for(const k of Object.keys(state.records))if(!Object.hasOwn(firstAnswers,k))firstAnswers[k]=state.records[k];
 for(const id of ['noteSources','noteBody','qualityBar','nextNote'])text(id,'');
 $('noteBody').hidden=$('notePanel').hidden=$('jumpNotes').hidden=true;
 $('records').hidden=false
}
function reviseBtn(k,caption){
 return '<button data-revise="'+k+'" '+(waiting||state.halt||predicting?'disabled':'')+'>'+esc(caption)+'</button>'
}
function showNotes(n){
 notesNow=n;
 $('notePanel').hidden=$('jumpNotes').hidden=false;
 const entries=Object.entries(n.fields),pending=n.pending;
 const grade=v=>'<span class="grade g'+grades.indexOf(v)+'">'+esc(v)+'</span>';
 $('qualityBar').innerHTML=grades.map(g=>'<span class="grade g'+grades.indexOf(g)+'">'+g+' '+entries.filter(([,v])=>v.status===g).length+'</span>').join('');
 text('jumpNotes',state.halt?'查看问诊记录 ↓':pending.length?'核对问诊记录 · '+pending.length+' 项待核实 ↓':'查看病历摘要 ↓');
 const k=pending.find(k=>!deferredKeys.has(k)&&!state.skipped.includes(k)&&!(k==='sputum'&&/无咳嗽|不咳嗽|没有咳嗽/.test(state.records.cough||'')));
 text('nextNote','');$('nextNote').hidden=!!state.active||state.halt||!k;
 if(!$('nextNote').hidden)$('nextNote').innerHTML='<div><b>建议补问 · '+esc(n.fields[k].name)+'</b><p>'+esc(n.fields[k].question)+'</p></div><div class="actions">'+reviseBtn(k,'补充回答')+'<button id="laterNote">暂时跳过</button></div>';
 if($('laterNote'))$('laterNote').onclick=()=>{deferredKeys.add(k);showNotes(n)};
 for(const b of document.querySelectorAll('[data-note]'))b.setAttribute('aria-pressed',String(b.dataset.note===noteSelection));
 $('records').hidden=noteSelection!=='raw';$('noteBody').hidden=noteSelection==='raw';
 $('records').innerHTML=entries.map(([k,f])=>{
  const v=state.records[k]||f.value;
  return '<div class="info"><div class="row"><b>'+esc(f.name)+'</b>'+grade(f.status)+'</div><p>'+esc(v)+'</p>'+(firstAnswers[k]&&firstAnswers[k]!==v?'<details><summary>首次记录</summary>'+esc(firstAnswers[k])+'</details>':'')+reviseBtn(k,state.records[k]?'核对 / 更正':'补充')+'</div>'
 }).join('');
 if(noteSelection!=='raw'){
  $('noteBody').innerHTML=n[noteSelection].map(([label,value])=>'<div class="adviceItem"><b>'+esc(label)+'</b><p>'+esc(value)+'</p></div>').join('')+'<div class="notePending">'+pending.map(k=>reviseBtn(k,n.fields[k].name+' · '+n.fields[k].status)).join('')+'</div><p class="sub space">'+esc(n.notice)+'</p>'
 }
 const turns=ivLog.filter(t=>t.answer&&t.mode!=='skip');
 $('noteSources').innerHTML=turns.length?'<details><summary>查看本页逐轮原话 · '+turns.length+' 条</summary>'+turns.map(t=>'<div class="info"><b>'+esc(t.label)+'</b>　'+esc(t.answer)+'</div>').join('')+'</details>':'';
}
$('jumpNotes').onclick=()=>document.querySelector('.recordCard').scrollIntoView({block:'start'});
document.querySelector('.recordCard').addEventListener('click',e=>{
 const v=e.target.closest('[data-note]'),btn=e.target.closest('[data-revise]');
 if(!notesNow)return;
 if(v){noteSelection=v.dataset.note;showNotes(notesNow);return}
 if(!btn||waiting||predicting||state.halt)return;
 if($('msg').value.trim()){note('请先处理问诊输入框中的内容。');$('msg').focus();return}
 editKey=btn.dataset.revise;const f=notesNow.fields[editKey];
 text('editTitle','核对 · '+f.name);text('editQuestion',f.question);
 $('editAnswer').value=state.records[editKey]||'';$('editError').hidden=true;$('editNote').showModal();$('editAnswer').focus()
});
$('cancelEdit').onclick=()=>$('editNote').close();
$('editNote').onclose=()=>{text('editError','');$('editAnswer').value='';editKey=''};
$('editNote').oncancel=e=>{if(editBusy)e.preventDefault()};
async function saveNote(){
 const k=editKey,v=$('editAnswer').value.trim(),before=snapshotIV(),id=ivseq;
 if(editBusy||!k||!v||state.halt){if(!v){$('editError').hidden=false;text('editError','请填写回答，或选择暂不明确。')}return}
 const recs={...state.records,[k]:v};
 editBusy=true;for(const b of $('editNote').querySelectorAll('button,textarea'))b.disabled=true;
 try{
  const result=await post('preview',{...ivdata(),records:recs});
  if(id!==ivseq)return;
  const active=state.active===k?'':state.active;
  state={...state,records:recs,history:[...state.history,v.slice(0,240)],asked:[...new Set([...state.asked,k])],skipped:state.skipped.filter(c=>c!==k),active,halt:!!result.warning,trigger:result.warning?v:''};
  if(result.warning){state.active='';state.question=result.warning;wipe();revision++;if(!ans)change()}
  else if(!active&&before.active){
   state.active=Object.keys(m.labels).find(c=>!state.asked.includes(c)&&!recs[c]&&!(c==='sputum'&&/无咳嗽|不咳嗽|没有咳嗽/.test(recs.cough||'')))||'';
   state.question=state.active?'请补充'+m.labels[state.active]+'。':'本轮提问结束，可继续核对记录。'
  }
  if(!state.question)state.question=$('chat').lastElementChild?.textContent||m.question;
  deferredKeys.add(k);text('mode',state.halt?'安全暂停':'已核对记录');text('refs','');
  chat(m.labels[k]+' · '+v,'me');chat(state.halt?state.question:'已更新'+m.labels[k]+'。'+(state.active?state.question:''),state.halt?'alert':'');
  pushIV(before,{mode:state.halt?'safety':'seed',label:'更正 · '+m.labels[k],question:state.question,refs:[],urgent:state.halt},null,v);
  $('editNote').close();records();
  if(state.halt)$('alert').scrollIntoView({block:'center'})
 }catch(e){text('editError',e.message);$('editError').hidden=false}
 finally{editBusy=false;for(const b of $('editNote').querySelectorAll('button,textarea'))b.disabled=false}
}
$('saveEdit').onclick=saveNote;
$('unsureEdit').onclick=()=>{$('editAnswer').value='不清楚';saveNote()};


init().catch(()=>note('无法连接本机服务，请检查启动窗口。'))


// Case import. All files are parsed locally, only selected inputs reach the loopback API.
function installCaseImport(){
 const dialog=$('importDialog'),get=id=>$(id).value,fieldList=[...m.sofa,...m.labs,...m.other];
 let rows=[],sheets=[],seq=0,pending=null;
 const modes={all:[...Object.keys(m.labels),...fieldList],iv:Object.keys(m.labels),score:[...m.sofa,...m.other,...m.labs],risk:[...m.sofa,...m.labs]};
 const trim=s=>String(s??'').trim(),norm=s=>trim(s).normalize('NFKC').toLowerCase().replace(/[\s_-]/g,'');
 const labels={...m.labels},aliases=new Map();
 for(let [k,v] of Object.entries(labels))for(let a of [k,v])aliases.set(norm(a),k);
 for(let c of fieldList){
  let f=m.fields[c];labels[c]=f.name+'（'+f.unit+'）';
  for(let a of [f.key,c,f.name,labels[c],c+' '+labels[c]])aliases.set(norm(a),c)
 }
 for(let [k,c] of Object.entries({'自述':'chief','主诉':'chief','开场白':'chief','症状描述':'chief','发热':'temp','体温':'temp','呼吸':'breath','咳痰':'sputum','病史':'history','用药':'meds','过敏史':'allergy','CRP':'T','D-dimer':'W','WBC':'Z','淋巴细胞计数':'AB','中性粒细胞计数':'AC','血小板计数':'AF','血小板(SOFA)':'AZ','总胆红素(SOFA)':'BA','呼吸支持':'AW','吸氧浓度':'AY','动脉氧分压':'AX','GCS评分':'BC','肾功能分级':'BD'}))aliases.set(norm(k),c);
 const devices=new Map();
 for(let [k,v] of Object.entries(m.devices))for(let n of [k,v])devices.set(norm(n),k);
 for(let [n,k] of Object.entries({'高流量':'HFNC','高流量鼻导管氧疗':'HFNC','无创':'NIMV','有创':'IMV','NIV':'NIMV','文丘里给氧':'venturi','文丘里':'venturi'}))devices.set(norm(n),k);
 function fail(s){throw Error(s)}
 function issue(s=''){text('importError',s);$('importError').hidden=!s}
 function invalidate(){seq++;pending=null;$('acceptCase').disabled=true;text('casePreview','');text('caseMeta','');issue()}
 function clearFile(){
  invalidate();rows=[];sheets=[];text('rowPick','');text('sheetPick','');$('sheetLine').hidden=$('rowLine').hidden=true
 }
 function tableRows(table){
  let names=table.findIndex(a=>a.some(v=>trim(v)));
  if(names<0)fail('文件为空。');
  let head=Array.from(table[names],trim);
  if(head.length>180)fail('最多支持 180 列，请使用模板。');
  if(head.length===2&&['字段','项目','指标','字段名'].includes(head[0])){
   return [table.slice(names+1).filter(a=>a.some(v=>trim(v))).map(a=>[trim(a[0]),trim(a[1])])]
  }
  return table.slice(names+1).filter(a=>a.some(v=>trim(v))).map(a=>{
   if(a.some((v,i)=>trim(v)&&!head[i]))fail('存在没有表头的数值，请检查数据列和分隔符。');
   return head.map((v,i)=>[v,trim(a[i])]).filter(a=>a[0])
  })
 }
 function csv(s,delim){
  let a=[],r=[],v='',q=false;
  for(let i=0;i<s.length;i++){
   let c=s[i];
   if(c==='"'){
    if(q&&s[i+1]==='"'){v+='"';i++}else q=!q
   }else if(!q&&c===delim){r.push(v);v=''}
   else if(!q&&(c==='\n'||c==='\r')){r.push(v);a.push(r);r=[];v='';if(c==='\r'&&s[i+1]==='\n')i++}
   else v+=c;
   if(a.length>2001||r.length>180||v.length>10000)fail('表格过大或格式异常。')
  }
  if(q)fail('CSV 引号未闭合。');r.push(v);a.push(r);return tableRows(a)
 }
 function parseText(s,ext){
  s=trim(s);if(!s)fail('没有可导入的内容。');
  if(ext==='json'||/^[{[]/.test(s)){
   let obj;try{obj=JSON.parse(s)}catch{fail('JSON 格式错误，请检查括号和引号。')}
   return (Array.isArray(obj)?obj:[obj]).map(o=>{
    if(!o||typeof o!=='object'||Array.isArray(o))fail('每条病例应为 JSON 对象。');
    const fields=[];
    function flatten(v){
     for(let [key,x] of Object.entries(v)){
      if(x&&typeof x==='object'&&!Array.isArray(x)){
       if(['data','inputs','records','interview'].includes(key)){flatten(x);continue}
       if('value'in x&&'unit'in x){fields.push([key,x.value,x.unit]);continue}
      }
      fields.push([key,x])
     }
    }
    flatten(o);return fields
   })
  }
  if(ext==='tsv'||s.split(/\r?\n/)[0].includes('\t'))return csv(s,'\t');
  if(ext==='csv'||(s.split(/\r?\n/)[0].includes(',')&&s.includes('\n')&&!/[：:]/.test(s.split(/\r?\n/)[0])))return csv(s,',');
  let lines=s.split(/\r?\n/).filter(x=>x.trim()),pairs=lines.map(line=>line.match(/^\s*[-*•]?\s*([^:：]{1,50})[:：]\s*(.*)$/));
  if(pairs.some(v=>v&&aliases.has(norm(v[1])))){
   if(pairs.some(x=>!x))fail('请每行填写「字段：值」，纯自述可直接粘贴。');
   return [pairs.map(x=>[x[1],x[2]])]
  }
  return [[['chief',s]]]
 }
 // Read OOXML literal cells only. Cap member sizes, reject encrypted, external and formula cells.
 async function book(buf){
  const view=new DataView(buf),u16=i=>view.getUint16(i,true),u32=i=>view.getUint32(i,true),bytes=new Uint8Array(buf);
  let last=bytes.length-22,entries=new Map(),dec=new TextDecoder('utf-8',{fatal:true});
  while(last>=0&&u32(last)!==0x06054b50)last--;
  if(last<0||u16(last+10)>800)fail('无法识别工作簿，请另存为未加密的 .xlsx。');
  let p=u32(last+16),total=0;
  for(let i=0;i<u16(last+10);i++){
   if(u32(p)!==0x02014b50||u16(p+8)&1)fail('不支持加密或异常工作簿。');
   let len=u16(p+28),name=dec.decode(bytes.slice(p+46,p+46+len)),size=u32(p+24);
   total+=size;if(total>32*1024*1024||entries.has(name))fail('工作簿解压后过大或条目重复。');
   entries.set(name,[u32(p+42),u32(p+20),size,u16(p+10),u32(p+16)]);
   p+=46+len+u16(p+30)+u16(p+32)
  }
  const crc=Uint32Array.from({length:256},(_,i)=>{for(let j=0;j<8;j++)i=(i>>>1)^((i&1)?0xedb88320:0);return i});
  async function xml(key){
   if(!entries.has(key))fail('工作簿缺少必要的表结构。');
   let [i,n,size,method,sum]=entries.get(key);
   if(u32(i)!==0x04034b50||![0,8].includes(method))fail('不支持这种压缩方式，请另存为 CSV。');
   i+=30+u16(i+26)+u16(i+28);let raw=bytes.slice(i,i+n);
   if(method===8){
    let stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    const out=new Uint8Array(size);let off=0;
    for await(const block of stream){out.set(block,off);off+=block.length}
    if(off!==size)fail('工作簿内容不完整。');raw=out
   }
   let v=0xffffffff;for(let b of raw)v=crc[(v^b)&255]^(v>>>8);
   if(((v^0xffffffff)>>>0)!==sum)fail('工作簿校验失败。');
   const str=dec.decode(raw);if(/<!DOCTYPE|<!ENTITY/i.test(str))fail('不支持自定义 XML 实体。');
   const doc=new DOMParser().parseFromString(str,'application/xml');
   if(doc.querySelector('parsererror'))fail('工作簿内容无法解析。');return doc
  }
  const tags=(node,key)=>[...node.getElementsByTagNameNS('*',key)];
  const content=node=>tags(node,'t').map(t=>t.textContent).join('');
  const rels=new Map(tags(await xml('xl/_rels/workbook.xml.rels'),'Relationship').filter(r=>!r.hasAttribute('TargetMode')&&r.getAttribute('Type').endsWith('/worksheet')).map(r=>[r.getAttribute('Id'),r.getAttribute('Target')]));
  const strings=entries.has('xl/sharedStrings.xml')?tags(await xml('xl/sharedStrings.xml'),'si').map(content):[];
  const styles=entries.has('xl/styles.xml')?await xml('xl/styles.xml'):null;
  const fmt=styles?new Map(tags(styles,'numFmt').map(r=>[r.getAttribute('numFmtId'),r.getAttribute('formatCode')])):new Map();
  const formats=styles?tags(tags(styles,'cellXfs')[0]||styles,'xf').map(x=>x.getAttribute('numFmtId')):[];
  return tags(await xml('xl/workbook.xml'),'sheet').filter(s=>!['hidden','veryHidden'].includes(s.getAttribute('state'))).map(s=>{
   const ref=rels.get(s.getAttribute('r:id'));if(!ref)return null;
   return {name:s.getAttribute('name'),load:async()=>{
    const sheet=await xml(ref.startsWith('/')?ref.slice(1):'xl/'+ref);
    const table=tags(sheet,'row').filter(r=>r.getAttribute('hidden')!=='1').map(row=>{
     let arr=[];
     for(let c of tags(row,'c')){
      let letters=c.getAttribute('r')?.match(/^[A-Z]+/)?.[0],j=letters?[...letters].reduce((a,b)=>a*26+b.charCodeAt(0)-64,0)-1:arr.length;
      if(j>=180)fail('列数过多，请另存为模板格式。');
      if(tags(c,'f').length)fail('工作表含公式，请粘贴为数值后再导入。');
      let type=c.getAttribute('t'),v=tags(c,'v')[0]?.textContent??'',id=formats[Number(c.getAttribute('s')||0)];
      if(type==='e')fail('请先处理 Excel 中的错误单元格。');
      if(type==='s')v=strings[Number(v)]??'';else if(type==='inlineStr')v=content(c);
      else if(v&&(!type||type==='n')&&(['9','10'].includes(id)||fmt.get(id)?.includes('%')))v=Number((Number(v)*100).toPrecision(14))+'%';
      arr[j]=v
     }return arr
    });return tableRows(table)
   }}
  }).filter(Boolean)
 }

 function mapRow(row){
  const scope=modes[get('scope')],seen=new Set(),data={},records={},ignored=[],preview=[];
  for(let [name,v,unit] of row){
   const k=aliases.get(norm(name));
   if(!scope.includes(k)){if(trim(v))ignored.push(name);continue}
   if(seen.has(k))fail('同一字段出现两次：'+labels[k]);seen.add(k);
   if(v===null||v===undefined||trim(v)==='')continue;
   if(!['string','number'].includes(typeof v))fail(labels[k]+' 需要单个数值或文字。');
   v=trim(v);
   if(Object.hasOwn(m.labels,k)){
    if(v.length>500)fail(labels[k]+' 超过 500 字，请缩短。');
    records[k]=v
   }else{
    const f=m.fields[k];
    if(/^(na|n\/a|null|未测|未提供|无数据)$/i.test(v))continue;
    if(unit!=null&&norm(unit)!==norm(f.unit))fail(f.name+' 单位不符，请换算为 '+f.unit);
    if(f.unit==='%')v=v.replace(/[%％]$/,'').trim();
    if(k==='AW')v=devices.get(norm(v.replace(/^\d+[.、]\s*/,'')))||v;
    if(k==='AW'&&!Object.hasOwn(m.devices,v))fail('呼吸支持需填写明确设备名称，不能只填数字编码。');
    if(v.length>30)fail(f.name+' 输入过长。');
    data[k]=v
   }
   preview.push([labels[k],k==='AW'?m.devices[v]+' · '+v:v])
  }
  if(!preview.length)fail('所选范围没有可识别的输入。请核对工作表、表头和导入范围。');
  return {data,records,ignored,preview}
 }
 function replaceMode(){return !$('same').checked}
 function dirty(){return hasIV()||!!$('msg').value.trim()||[...document.querySelectorAll('#tab1 input,#tab1 select')].some(i=>i.value)||sim||state.halt}
 function updatePolicy(){
  const present=dirty();$('mergeLine').hidden=!present||state.halt||sim;
  if($('mergeLine').hidden)$('same').checked=false;
  text('policyImport',present?(replaceMode()?'新病例导入将清空三个模块的当前内容和旧预测。':'仅补充同一病例。已填写的字段不会被静默替换，旧预测将清除。'):'确认后填入页面，预测需要再次核实时间窗。');
  $('acceptCase').disabled=!pending
 }
 async function preview(){
  invalidate();const token=seq;
  try{
   if(!rows.length)return;
   const r=mapRow(rows[Number(get('rowPick'))||0]);
   const warnings=[];
   if(r.ignored.length)warnings.push('已忽略 '+r.ignored.length+' 个非目标字段，包括 '+r.ignored.slice(0,5).map(k=>trim(k).slice(0,25)).join('、')+'。');
   let data={...r.data},recs={...r.records};
   if(!replaceMode()){
    const prev=payload().data;
    if($('msg').value.trim())fail('请先处理尚未发送的问诊内容，或取消补充模式。');
    const clashes=[];
    for(let [k,v] of Object.entries({...prev,...state.records})){
     let target=Object.hasOwn(m.labels,k)?recs:data;
     if(Object.hasOwn(target,k)&&target[k]!==v&&!(fieldList.includes(k)&&Number.isFinite(+v)&&+v===+target[k]))clashes.push(labels[k]);
     target[k]=v
    }
    if(clashes.length)fail('与当前记录冲突：'+clashes.join('、')+'。请先核对或清空冲突字段。')
   }
   let iv=null;
   if(Object.keys(recs).length)iv=await post('preview',{records:recs});
   if(token!==seq)return;
   if(iv?.warning)warnings.push(iv.warning);
   if(Object.keys(data).length){
    const result=await post('assess',{data});
    if(token!==seq)return;
    const errs=Object.entries(result.issues).map(([k,x])=>labels[k]+' '+x);
    if(errs.length)fail(errs.join('；'));
    for(let k of ['BD','BB'])if(k in r.data)r.data[k]=String(result.inputs[k]);
    if(get('scope')!=='iv')warnings.push('SOFA '+(result.total==null?'尚未完整':result.total+' 分')+'。'+(result.missing.length?'死亡风险预测还需补充 '+result.missing.length+' 项必填值。':'死亡风险预测必填值已齐全。'))
   }
   text('caseMeta','已识别 '+Object.keys(r.records).length+' 项问诊、'+Object.keys(r.data).length+' 项指标。'+warnings.join(' '));
   $('casePreview').innerHTML=r.preview.map(([k,v])=>'<div><b>'+esc(k)+'</b><span>'+esc(v)+'</span></div>').join('');
   pending={...r,recs,warning:iv?.warning||'',merge:!replaceMode()};updatePolicy()
  }catch(e){if(token===seq)issue(e.message)}
 }
 function selectRows(list){
  if(!list.length||list.length>2000)fail('请在表头下填写 1 至 2000 条记录。');
  rows=list;$('rowPick').replaceChildren(...list.map((r,i)=>{
   const id=r.find(([k])=>['studyid','编号','研究编号','病例编号','案例编号'].includes(norm(k)))?.[1];
   return new Option('记录 '+(i+1)+' / '+list.length+(id?'　'+trim(id).slice(0,40):''),i)
  }));$('rowLine').hidden=list.length<2;preview()
 }
 async function chooseSheet(){
  invalidate();let token=seq;rows=[];$('rowLine').hidden=true;
  try{const list=await sheets[Number(get('sheetPick'))].load();if(token===seq)selectRows(list)}
  catch(e){if(token===seq)issue('工作表读取失败。'+e.message)}
 }
 async function parseFile(){
  clearFile();let token=seq;
  const file=$('caseFile').files[0];if(!file)return;
  $('pasteCase').value='';
  try{
   if(file.size>5*1024*1024)fail('文件超过 5 MB，请拆分后再导入。');
   const ext=file.name.split('.').pop().toLowerCase(),buf=await file.arrayBuffer();
   if(token!==seq)return;
   if(ext==='xlsx'){
    const books=await book(buf);if(token!==seq)return;
    if(!books.length)fail('没有可读取的工作表。');
    sheets=books;$('sheetPick').replaceChildren(...sheets.map((v,i)=>new Option(v.name,i)));$('sheetLine').hidden=sheets.length<2;
    await chooseSheet()
   }else{
    if(!['txt','csv','tsv','json'].includes(ext))fail('请使用 .xlsx、.csv、.tsv、.txt 或 .json。');
    let s;try{s=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch{s=new TextDecoder('gb18030',{fatal:true}).decode(buf)}
    selectRows(parseText(s,ext))
   }
  }catch(e){if(token===seq)issue(e.message)}
 }
 function apply(){
  if(!pending||waiting||predicting)return;
  if(pending.merge&&$('training').checked){issue('演示数据不能补充到已有病例。请取消补充模式，单独导入。');return}
  const r=pending,scope=get('scope'),training=$('training').checked;
  if(dirty()&&!confirm(r.merge?'确认是同一病例并补充内容？旧预测将清除。':'确认清空三个模块当前输入并载入这条记录？'))return;
  dialog.close();
  if(!r.merge)reset(false,true);
  imported=true;
  if(training){sim=true;$('sim').hidden=false;text('sim','导入演示数据 · 不可与其他病例混用。')}
  if(Object.keys(r.records).length){
   const preImport=snapshotIV();state.records=r.recs;state.halt=Boolean(r.warning);state.trigger='';
   state.skipped=state.skipped.filter(k=>!state.records[k]);
   state.asked=[...new Set([...state.asked,...Object.keys(r.recs)])];
   const next=Object.keys(m.labels).find(k=>!state.asked.includes(k)&&!(k==='sputum'&&/无咳嗽|不咳嗽|没有咳嗽/.test(r.recs.cough||'')))||'';
   state.active=state.halt?'':next;
   state.question=r.warning||(next?questions[next]:'问诊项目已录入，可继续更正或补充。');
   text('mode',state.halt?'安全提示':'已导入问诊');
   if(!r.merge)text('chat','');
   chat('已导入 '+Object.keys(r.records).length+' 项问诊信息。');
   if(r.records.chief)chat(r.records.chief,'me');chat(state.question,state.halt?'alert':'');
   text('refs','');seedIV('导入问诊',preImport);records()
  }
  for(let [k,v] of Object.entries(r.data))$(k).value=v;
  if(Object.keys(r.data).length)selectScoreFilter('all');
  if(m.other.some(k=>k in r.data))$('extra').closest('details').open=true;
  change();show(state.halt||scope==='iv'||!Object.keys(r.data).length?0:scope==='risk'?2:1);
  $('imported').hidden=false;text('imported','已导入 '+r.preview.length+' 项。请核对病例、数值和单位。'+(r.ignored.length?'已忽略 '+r.ignored.length+' 个非目标字段。':''))
 }
 const questions={chief:m.question,breath:'静坐或活动时，呼吸比平时更费力吗？',chest:'胸口会疼吗？深呼吸或咳嗽时呢？',onset:'最早的不适是什么时候开始的？',trend:'症状在好转还是加重？',temp:'测过体温吗？最高多少？',cough:'有没有咳嗽？',sputum:'有痰吗？颜色和量如何？',history:'以前有哪些疾病？',meds:'最近用过什么药？',allergy:'有药物过敏史吗？'};
 function template(){
  const scope=get('scope'),cols=modes[scope],format=get('format');
  let s;
  if(format==='csv'){
   s='\ufeff'+cols.map(k=>'"'+labels[k].replaceAll('"','""')+'"').join(',')+'\r\n'
  }else{
   const r={records:{},data:{}};
   for(let k of cols)if(Object.hasOwn(m.labels,k))r.records[k]='';else r.data[m.fields[k].key]='';
   s=JSON.stringify(r,null,2)
  }
  const a=document.createElement('a');a.download='CAP_'+$('scope').selectedOptions[0].text+'_空白模板.'+format;a.href=URL.createObjectURL(new Blob([s],{type:format==='csv'?'text/csv;charset=utf-8':'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 }
 function open(scope){
  if(!m||waiting||predicting)return;
  clearFile();$('scope').value=scope;$('same').checked=false;$('training').checked=false;
  $('caseFile').value='';$('pasteCase').value='';updatePolicy();dialog.showModal()
 }
 const remap=()=>{updatePolicy();preview()};
 $('scope').onchange=remap;$('same').onchange=remap;$('rowPick').onchange=preview;$('sheetPick').onchange=chooseSheet;
 $('template').onclick=template;$('caseFile').onchange=parseFile;
 $('pasteCase').oninput=()=>{$('caseFile').value='';clearFile()};
 $('readPaste').onclick=()=>{clearFile();try{selectRows(parseText(get('pasteCase'),''))}catch(e){issue(e.message)}};
 $('acceptCase').onclick=apply;$('cancelCase').onclick=()=>dialog.close();
 dialog.onclose=()=>{clearFile();$('caseFile').value='';$('pasteCase').value=''};
 for(let el of document.querySelectorAll('[data-import]'))el.onclick=()=>open(el.dataset.import)
}

