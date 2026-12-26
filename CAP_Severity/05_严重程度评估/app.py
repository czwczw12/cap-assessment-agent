"""Local, stateless module. No patient database or outbound requests."""
import io,sys,json,logging,threading,webbrowser,re
from pathlib import Path
from datetime import datetime
from flask import Flask,request,abort,send_file
from werkzeug.serving import make_server
from docx import Document
from docx.shared import Pt,Cm,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path(__file__).resolve().parent
E=ROOT.parent/'02_核心计算引擎'
sys.path.insert(0,str(E))
import engine as eg
if eg.digest(E/'engine.py')!='ed30b0296fd42c06084fe2f3484d4c611f7b9433bae77dbf4166c20a59e68863':
    raise RuntimeError('评分引擎版本已变化，请先核验')
PORT=8775
HOST=f'127.0.0.1:{PORT}'
URL='http://'+HOST
app=Flask(__name__,static_folder=None)
app.json.sort_keys=False
app.config['MAX_CONTENT_LENGTH']=64000
COLS='AW AX AY AZ BA BB BC BD AU AV'.split()
DEV={'IMV':'有创通气','NIMV':'无创通气','HFNC':'高流量鼻导管','mask':'面罩','nasal_cannula':'鼻导管','venturi':'文丘里'}
POLICY='方案 B 将 IMV、NIMV 和 HFNC 计为呼吸支持。P/F 低于 200 且设备不在该范围时，呼吸项最多计 2 分。'
LIMIT='按项目传统 SOFA 口径复算，医院版本未确认。循环、肾脏沿用原等级。评分用于成人 CAP 研究，不能单独判定重症肺炎或预测死亡。'
WINDOW='入组 24 小时内最差值。需核实采样时间窗及 PaO₂、FiO₂ 与设备是否对应同一时点。'
def meta():
    return dict(fields={v['column']:dict(key=k,name=v['name'],unit=v['unit'],group=v['group']) for k,v in eg.fields.items()},
                cols=COLS,labs=[eg.fields[k]['column'] for k in eg.labs],devices=DEV,
                example=json.loads((E/'模拟输入.json').read_text('utf-8-sig')))
def fmt(v):
    return '未提供' if v is None else str(eg.display(v))
def assess(obj):
    if not isinstance(obj,dict) or set(obj)-{'data','ranges','demo'}:raise ValueError('输入结构不正确')
    data=obj.get('data');ranges=obj.get('ranges',{})
    if not isinstance(data,dict) or not isinstance(ranges,dict) or type(obj.get('demo',False))!=bool:raise ValueError('输入格式不正确')
    for item in ranges.values():
        if (not isinstance(item,dict) or set(item)!={'source','low','high','unit'} or not isinstance(item['source'],str)
            or not item['source'].strip() or len(item['source'])>80 or re.search(r'[\x00-\x1f]',item['source'])):
            raise ValueError('请完整填写化验上下限和来源')
    if any(not isinstance(v,(str,int,float)) or isinstance(v,bool) or len(str(v))>64 for v in data.values()):
        raise ValueError('仅接受字典约定单位的单个数值或编码')
    result=eg.evaluate(data,ranges)
    values,_=eg.parse(data)
    def val(c):return values.get(eg.by_col[c])
    sofa=result['sofa'];b=sofa['scenarios']['B']
    issues={eg.fields[k]['column']:v for k,v in result['issues'].items()}
    def show(col):
        x=val(col);f=eg.fields[eg.by_col[col]]
        if col in issues:return '输入无效'
        if x is None:return '未提供'
        if col=='AW':return DEV[x]+' ('+x+')'
        return fmt(x)+' '+f['unit']
    parts=[];alerts=[]
    for r in eg.sofa['rules']:
        name=r['系统'];score=b['components'][name];cols=r['输入'].split('、')
        evidence=' · '.join(eg.fields[eg.by_col[c]]['name']+' '+show(c) for c in cols)
        if 'AW' in cols and sofa['pf_mmHg'] is not None:
            evidence+=f" · P/F ≈ {sofa['pf_mmHg']} mmHg"
        missing=[c for c in cols if val(c) is None]
        if score is None:
            rule='待补充或更正 '+ '、'.join(missing)
        else:
            rule=r[f'{score}分']
            if 'AW' in cols and score==2 and eg.pf_ratio(values)<200:rule+='，设备未纳入方案 B 支持范围'
            if score>0:alerts.append(f'{name} {score} 分')
        parts.append(dict(name=name,score=score,evidence=evidence,rule=rule,note=r['前提与限制']))
    labs=[]
    for k,l in result['laboratory'].items():
        c=eg.fields[k]['column']
        if l['value'] is None and c not in issues and 'lower_exclusive' not in l and k not in ranges:continue
        ref=l.get('reference')
        interval=f"{ref['low']} – {ref['high']}（{ref['source']}）" if ref else '未提供'
        if 'lower_exclusive' in l:
            issues.pop(c,None)
            value='>'+str(l['lower_exclusive'])
        else:value=fmt(l['value'])
        if l['status'] in ('偏低','偏高'):alerts.append(l['name']+' '+l['status'])
        labs.append(dict(column=c,name=l['name'],value=value,unit=l['unit'],status=l['status'],interval=interval))
    total=b['total'];au=sofa['recorded_total']
    if any(c in issues for c in COLS[:8]):total=None
    delta=total-au if total is not None and au is not None else None
    if delta:alerts.append(f'复算较 AU 相差 {delta:+} 分，请核对六项和时间窗')
    return dict(version=result['dictionary_version'],created=datetime.now().isoformat(timespec='seconds'),
        demo=obj.get('demo',False),method='传统 SOFA · 方案 B',window=WINDOW,policy=POLICY,limit=LIMIT,
        total=total,components=parts,pf=sofa['pf_mmHg'],support=sofa['support'],recorded=au,
        apache=result['apache_ii_recorded'],difference=delta,alerts=alerts,issues=issues,labs=labs,
        inputs={eg.fields[k]['column']:eg.display(v) for k,v in values.items() if v is not None},
        ranges=ranges)
def word(r):
    doc=Document();sec=doc.sections[0]
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=sec.right_margin=Cm(1.65);sec.top_margin=sec.bottom_margin=Cm(1.8)
    style=doc.styles['Normal'];style.font.name='Calibri';style.font.size=Pt(10)
    style._element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
    style.paragraph_format.space_after=Pt(5)
    def line(text,size=10,color='24435A',bold=False):
        run=doc.add_paragraph().add_run(text);run.font.size=Pt(size);run.bold=bold;run.font.color.rgb=RGBColor.from_string(color)
    def table(rows,widths):
        t=doc.add_table(rows=0,cols=len(widths));t.autofit=False
        for col,w in zip(t.columns,widths):col.width=Cm(w)
        for i,vals in enumerate(rows):
            row=t.add_row();pr=row._tr.get_or_add_trPr();pr.append(OxmlElement('w:cantSplit'))
            if not i:pr.append(OxmlElement('w:tblHeader'))
            for cell,v,w in zip(row.cells,vals,widths):
                cell.width=Cm(w);sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'184159' if not i else ('EEF5F6' if i%2 else 'F8FAFB'))
                cell._tc.get_or_add_tcPr().append(sh)
                p=cell.paragraphs[0];p.paragraph_format.space_before=Pt(4)
                run=p.add_run(str(v));run.font.size=Pt(9);run.bold=not i
                run.font.color.rgb=RGBColor.from_string('FFFFFF' if not i else '173B51')
    sec.footer.paragraphs[0].text='CAP     /     仅供研究使用     ·     本地生成     /     '+r['created'].replace('T',' ')
    line(('模拟示例   /   ' if r['demo'] else '')+'成人肺炎严重程度评估',19,'143952',True)
    score='未完成评分' if r['total'] is None else f"{r['total']} / 24 分"
    line(r['method']+'     '+score,15,'00776C',True)
    line(r['window'])
    line('医院 SOFA（AU） '+fmt(r['recorded'])+'     复算减 AU  '+fmt(r['difference'])+'     APACHE II（AV） '+fmt(r['apache']))
    line('得分项与异常提示',12,'00776C',True)
    line('  /  '.join(r['alerts']) or '暂无已识别提示，缺失项不作正常判断。')
    table([['系统','分值','输入依据','判分条件']]+[[p['name'],p['score'] if p['score']!=None else '待补',p['evidence'],p['rule']] for p in r['components']],[1.65,1.4,9,5.65])
    line(r['policy'],9);line(r['limit'],9)
    line('P/F 使用原始输入精确判分。肝脏按项目约定 µmol/L 阈值计算，204 的边界待院方确认。字典版本 '+str(r['version']),9)
    if r['labs']:
        doc.add_page_break()
        line('化验指标与参考区间',16,'00776C',True)
        line('仅按录入的双侧闭区间比较。未提供区间或仅有检测下界时不判定正常。')
        table([['指标','结果','单位','判定','参考区间与来源']]+[[x[k] for k in ['name','value','unit','status','interval']] for x in r['labs']],[3.4,2.2,2.1,3.4,6.6])
    f=io.BytesIO();doc.save(f);f.seek(0);return f
@app.before_request
def local():
    if request.host!=HOST:abort(403)
    if request.method=='POST' and (request.headers.get('Origin')!=URL or not request.is_json):abort(403)
@app.after_request
def safe(resp):
    resp.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"})
    return resp
@app.get('/')
def home():return send_file(ROOT/'index.html')
@app.get('/meta')
def schema():return meta()
@app.post('/assess')
@app.post('/word')
def api():
    try:
        obj=json.loads(request.get_data(),object_pairs_hook=eg.unique)
        r=assess(obj)
    except (ValueError,TypeError,ArithmeticError,KeyError,RecursionError):
        return {'error':'请核对字段、数值、参考区间上下限和来源。'},400
    if request.path=='/assess':return r
    if r['issues']:return {'error':'请先修正无效输入'},400
    return send_file(word(r),download_name='SOFA-B.docx',as_attachment=True)
if __name__=='__main__':
    logging.getLogger('werkzeug').disabled=True
    server=make_server('127.0.0.1',PORT,app,threaded=True)
    print(URL+'   Ctrl+C to stop',flush=True)
    if '--open' in sys.argv:threading.Timer(.5,lambda:webbrowser.open(URL)).start()
    server.serve_forever()

