from pathlib import Path
import json,csv,statistics as st,math,collections,zipfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter
from html import escape as esc
p=Path(__file__).resolve().parent
rows=[json.loads(l) for l in (p/'逐轮结果.jsonl').read_text('utf8').splitlines()]
cs={c['id']:c for c in json.loads((p/'虚构场景.json').read_text('utf8'))}
assert len(rows)==48 and len({(r['id'],r['rag']) for r in rows})==48
def group(rs):
 turns=[t for r in rs for t in r['turns']]
 collect=[r for r in rs if r['goal']=='collect']
 E=sum(t['eligible'] for t in turns);Q=sum(bool(t['key']) for t in turns);dt=sorted(t['ms']/1000 for t in turns)
 return [sum(r['ok'] for r in collect),len(collect),sum(t['supported'] for t in turns),E,sum(t['repeat'] for t in turns),Q,len(dt),round(st.mean(dt),3),round(st.median(dt),3),round(dt[math.ceil(len(dt)*.95)-1],3),sum(r['ok'] for r in rs),len(rs)]
header=['分组','RAG','问诊完成数','应常规收束数','有依据数','可引用追问数','重复数','追问数','请求数','平均秒','中位秒','P95秒','达成预期数','场景数']
def save(name,head,data):
 with (p/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(head);w.writerows(data)
data=[];summ=[]
for g in ['全部','正常','边界','失败挑战']:
 for b in [True,False]:
  s=group([r for r in rows if r['rag']==b and (g=='全部' or r['group']==g)])
  data.append([g,'开' if b else '关',*s])
  if g=='全部':summ.append(s)
save('分组统计.csv',header,data)
def reason(r):
 c=cs[r['id']];t=r['turns'][-1];rec=t['records']
 if r['ok']:return '达成预期'
 if t['urgent'] and c['goal']=='collect':return '误触急症分支，提前终止问诊'
 if t['code']!=200:return '接口状态与预期不符'
 missing=[k for k in ['chief',*c['answers']] if k!=c['skip'] and k not in rec]
 mismatch=[k for k,v in c['must'].items() if v not in rec.get(k,'')]
 return '；'.join(filter(None,['缺项 '+','.join(missing) if missing else '', '指定事实未匹配 '+','.join(mismatch) if mismatch else ''])) or '终止状态或跳过项不符'
save('逐场景对照.csv',['编号','场景','类别','RAG','通过','轮数','判定'],[[r['id'],r['name'],r['group'],int(r['rag']),int(r['ok']),len(r['turns']),reason(r)] for r in rows])
plt.rcParams['font.family']='Microsoft YaHei'
fig,axs=plt.subplots(1,2,figsize=(10,4.1),gridspec_kw={'width_ratios':[2.1,1]})
for i,(s,color) in enumerate(zip(summ,['#087974','#cc6a33'])):
 vals=[100*s[a]/s[a+1] for a in (0,2,4)]
 bars=axs[0].bar([x+(i-.5)*.34 for x in range(3)],vals,.32,color=color,label=['开启','关闭'][i])
 axs[0].bar_label(bars,fmt='%.1f',fontsize=9)
 bars=axs[1].bar([i],[s[7]],.6,color=color);axs[1].bar_label(bars,fmt='%.2f')
axs[0].set(ylim=(0,118),xticks=range(3),xticklabels=['问诊完成率','依据支持率','重复追问率'],ylabel='百分比（%）')
axs[0].legend(loc='upper center',bbox_to_anchor=(.5,-.15),ncol=2)
axs[1].set(xticks=[0,1],xticklabels=['开启','关闭'],ylabel='平均响应时间（秒/请求）',ylim=(0,max(s[7] for s in summ)*1.22))
fig.suptitle('24 条虚构问诊场景 · 配对比较');fig.tight_layout();fig.savefig(p/'结果图.png',dpi=190);plt.close()
def tb(head,rows):
 return '<table><tr>'+''.join('<th>'+esc(str(v))+'</th>' for v in head)+'</tr>'+''.join('<tr>'+''.join('<td>'+esc(str(v))+'</td>' for v in row)+'</tr>' for row in rows)+'</table>'
def fmt(x,n):return f'{100*x/n:.1f}% ({x}/{n})' if n else '—'
h='<meta charset=utf-8><title>智能问诊模块量化评测</title><style>body{font:16px/1.7 Microsoft YaHei,sans-serif;max-width:1050px;margin:40px auto;color:#17363c}table{border-collapse:collapse;margin:16px 0}td,th{border:1px solid #ccdadc;padding:6px 9px}th{background:#e3f1f0}h2{margin-top:28px}img{max-width:95%}</style><h1>智能问诊模块量化评测</h1><p>成人肺炎辅助问诊 · 24 条独立编写的虚构场景 · 本地配对实验</p>'
h+=tb(['范围','RAG','问诊完成率','依据支持率','重复追问率','平均秒','中位秒','P95秒','预期结局达成率'],[[g,b,fmt(s[0],s[1]),fmt(s[2],s[3]),fmt(s[4],s[5]),*s[7:10],fmt(s[10],s[11])] for g,b,*s in data])
h+='<img src="结果图.png"><h2>实验设置与判定</h2><p>使用实际 Flask /turn 处理器和本地 Ollama qwen3.5:4b。两组使用相同脚本、参数和患者回答映射，按实际追问回复，最多 12 次请求；每条场景重置记忆，交替运行组序。开启组调用知识库，关闭组仅将检索函数替换为空结果。服务调用预热后计时，计入接口校验、模型、检索及规则耗时，不含浏览器渲染与用户输入。同一机器串行执行，每场景每组一次。</p><p>问诊完成率仅针对预期常规收束的场景。要求正常结束、收齐适用槽位、保留指定事实、跳过项留空。急症及空输入另以转介或 HTTP 400 计入预期结局达成率。依据支持率以有对应知识卡的实际追问为分母，要求返回预定主题卡、正文与本地卡片一致且有来源链接。该指标衡量可追溯的主题依据，未做临床专家逐句忠实度评分；关闭检索按设计不返回引用。重复追问率按已问槽位或上一轮已记录槽位计数，分母为全部实际追问。响应时间按全部请求加权，含安全短路与空输入，P95 采用最近秩。</p>'
h+='<h2>实际执行路径</h2>'+tb(['RAG','模式及轮数','知识库状态及轮数'],[[str(b),str(dict(collections.Counter(t['mode'] or '拒绝' for r in rows if r['rag']==b for t in r['turns']))),str(dict(collections.Counter(t['kb'] or '拒绝' for r in rows if r['rag']==b for t in r['turns'])))] for b in [True,False]])
h+='<h2>失败案例与复核</h2>'
for id,c in cs.items():
 fails=[r for r in rows if r['id']==id and not r['ok']]
 if fails:
  h+='<h3>'+esc(id+' '+c['name'])+'</h3><p>虚构首轮输入：'+esc(c['initial'])+'</p>'
  for r in fails:
   h+='<p>RAG'+('开启' if r['rag'] else '关闭')+' · '+esc(reason(r))+'。末轮回复：'+esc(r['turns'][-1]['question'])+'</p>'
h+='<p>历史症状及转述需要结合时间和主体判断。若触发安全分支，当前实现先于检索返回，开关 RAG 无法改变该轮处置。逐轮输入、响应、引用及计时均保存在逐轮结果.jsonl。本组场景以信息密集的首轮和定向补问为主，单次测时反映本机负载，结果不外推至真实患者或长期会话。</p>'
(p/'智能问诊评测报告.html').write_text(h,encoding='utf8')
print(data[:2],flush=True)

