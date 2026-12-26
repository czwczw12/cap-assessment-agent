from pathlib import Path
import sys,os,io,logging,json,threading,subprocess,atexit,webbrowser,importlib.util
from flask import Flask,request,abort,send_file
from werkzeug.serving import make_server
from docx import Document
from docx.shared import Pt,RGBColor,Cm
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT=Path(__file__).resolve().parent
HOST='127.0.0.1:8788'
URL='http://'+HOST
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
sys.path.insert(0,str(ROOT.parent/'CAP_Interview'))
iv=load('interview',ROOT.parent/'CAP_Interview/app.py')
import report as ir
import cap_guidance as guide
import clinical_notes as cn
def interview_view(data):
    report=guide.assess(data,ir.view(data))
    report['notes']=cn.build(data,report)
    return report
sev=load('severity',ROOT.parent/'CAP_Severity/05_严重程度评估/app.py')
eg=sev.eg
app=Flask(__name__,static_folder=None)
app.json.sort_keys=False
app.config['MAX_CONTENT_LENGTH']=90000
logging.getLogger('werkzeug').disabled=True
lock=threading.Lock()
proc=None
def stop():
    if proc and proc.poll() is None:proc.terminate()
atexit.register(stop)
def start():
    global proc
    proc=subprocess.Popen([sys.executable,'-B','-u',str(ROOT/'ml'/'worker.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding='utf8',cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW)
    keys=json.loads(proc.stdout.readline())
    if keys!=KEYS:stop();raise RuntimeError('模型字段不符')
def compute(d):
    if not (ROOT/"ml/M4_RF_0.joblib").is_file():raise ValueError("此功能需要本地授权的研究模型。")
    with lock:
        if not proc or proc.poll()!=None:start()
        proc.stdin.write(json.dumps(d,allow_nan=False)+'\n');proc.stdin.flush()
        res=json.loads(proc.stdout.readline())
        if 'prob' not in res:raise RuntimeError('预测失败')
        return res
META=sev.meta()
SOFA=META['cols'][:8]
LAB=[c for c in META['labs'] if c not in ('V','AM','AF','AN')]
KEYS=[eg.by_col[c] for c in LAB]+['pf','support_b']+[eg.by_col[c] for c in SOFA[3:]]
OPT='T U W X Y AK AO AR AS AT'.split()
MUST=SOFA+[c for c in LAB if c not in OPT]
EX=dict(zip(LAB,[42,0.38,1250,34,13,10,0.6,1.2,8,0.1,0.1,35,117,7.4,87,290,32,5,24,36,42,85,340]))
EX.update(AW='HFNC',AX=75,AY=50,AZ=130,BA=16,BB=0,BC=15,BD=1)
assert len(EX)==31
LIMIT='仅用于成人 CAP 研究，适用于入组满 24 小时仍存活者，预测至入组后第 28 天。未经独立外部验证，不用于临床处置。'
BANDS='研究示例分组：低分组 <25%，中分组 25% 至 <45%，高分组 ≥45%。低分组仍可能死亡，不代表安全。'
def band(p):return '低分组' if p<.25 else '中分组' if p<.45 else '高分组'
@app.before_request
def local():
    if request.host!=HOST or request.remote_addr!='127.0.0.1':abort(403)
    if request.method=='POST' and (not request.is_json or request.headers.get('Origin')!=URL):abort(403)
@app.after_request
def safe(resp):
    resp.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"})
    return resp
@app.get('/')
def home():return send_file(ROOT/'index.html')
@app.get('/ui.js')
def ui():return send_file(ROOT/'ui.js',mimetype='text/javascript')
@app.get('/schema')
def schema():
    return dict(fields=META['fields'],devices=sev.DEV,sofa=SOFA,labs=LAB,other=['AF','AN','V','AM','AU','AV'],optional=OPT,demo=EX,question=iv.SLOTS['chief'][1],labels=iv.LABELS,bands=BANDS,limit=LIMIT)
@app.get('/status')
def status():
    r=iv.status();return dict(kb=r['kb'],online=r['online'],model=bool(proc and proc.poll()==None))
@app.post('/turn')
def turn():
    d=request.get_json()
    if isinstance(d,dict) and isinstance(d.get('text'),str) and len(d['text'])<=500 and guide.extra_danger(d['text']):
        interview_view(dict(records=d.get('records',{}),trigger=d['text']))
        return dict(urgent=True,question=guide.EMERGENCY,records=d.get('records',{}),asked=d.get('asked',[]),active='',refs=[],kb='local',mode='safety')
    return iv.turn()
@app.post('/preview')
def preview():return interview_view(request.get_json())
@app.post('/interview.docx')
def interview_doc():
    data=request.get_json()
    report=interview_view(data)
    doc=Document(ir.make_docx(report))
    doc.add_page_break()
    for heading,rows in cn.sections(report):
        doc.add_heading(heading,1)
        for key,value in rows:
            p=doc.add_paragraph()
            run=p.add_run(key+'　');run.bold=True
            p.add_run(value)
    doc.add_paragraph(report['notes']['notice'])
    doc.add_page_break()
    doc.add_heading('问诊总结与就医建议',1)
    for key,val in report['guidance']['rows']:
        p=doc.add_paragraph()
        u=p.add_run(key+'　');u.bold=True;u.font.color.rgb=RGBColor.from_string('005D57')
        p.add_run(val)
    buf=io.BytesIO();doc.save(buf);buf.seek(0)
    return send_file(buf,mimetype=ir.MIME,as_attachment=True,download_name='CAP_interview.docx')
def evaluate(obj,predict):
    if not isinstance(obj,dict):abort(400)
    data=obj.get('data',{})
    if not isinstance(data,dict) or not set(data)<=set(META['fields']):abort(400)
    r=sev.assess(dict(data=data,ranges=obj.get('ranges',{}),demo=obj.get('demo',False)))
    r['risk']=None
    r['missing']=[c for c in MUST if c not in r['inputs']]
    r['impute']=[c for c in OPT if c not in r['inputs']]
    if not predict:return r
    if r['issues'] or r['missing'] or obj.get('eligible') is not True:raise ValueError('请核对必填项、单位及预测时间窗')
    if r['impute'] and obj.get('allow') is not True:raise ValueError('请先核实缺失项目及填补方式')
    vals,errors=eg.parse(data)
    d={k:eg.display(vals.get(k)) for k in KEYS}
    d['pf']=float(eg.pf_ratio(vals))
    d['support_b']=int(vals['respiratory_support'] in eg.sofa['support_scenarios']['B'])
    risk=compute(d);risk.update(band=band(risk['prob']),method='M4 随机森林 · 30 项 · 原始概率')
    for item in risk['rows']:
        k=item['key']
        if k=='pf':name,unit='氧合指数','mmHg'
        elif k=='support_b':name,unit='方案 B 呼吸支持','0/1'
        else:name,unit=eg.fields[k]['name'],eg.fields[k]['unit']
        item.update(name=name,unit=unit)
    r['risk']=risk
    return r
@app.post('/assess')
@app.post('/predict')
@app.post('/word')
@app.post('/pdf')
@app.post('/report-view')
def api():
    try:
        obj=json.loads(request.get_data(),object_pairs_hook=eg.unique)
        interview=interview_view(obj['interview']) if isinstance(obj,dict) and obj.get('interview') else None
        pred=request.path=='/predict' or (request.path in ('/word','/pdf','/report-view') and obj.get('includeRisk') is True)
        if pred and interview and interview['warning']:raise ValueError('问诊已触发安全提示，暂停预测')
        r=evaluate(obj,pred)
        if request.path in ('/assess','/predict'):return r
        if r['issues']:raise ValueError('请修正无效输入')
        if request.path!='/word':
            report=combined(r,interview,blocks_only=True)
            if request.path=='/report-view':return report
            try:
                from cap_pdf import render
                return send_file(render(report),mimetype='application/pdf',download_name='CAP.pdf',as_attachment=True)
            except Exception:
                return {'error':'PDF 生成失败，请检查本地 PDF 组件和微软雅黑字体。'},503
        return send_file(combined(r,interview),download_name='CAP.docx',as_attachment=True)
    except (ValueError,KeyError,TypeError,ArithmeticError,AttributeError):
        return {'error':'请核对输入、单位、参考区间、时间窗和缺失项确认。'},400
    except (OSError,RuntimeError,AssertionError):return {'error':'本机预测或核验失败，请重新启动服务。'},503
def combined(r,interview,blocks_only=False):
    blocks=[]
    def page_break():
        if blocks_only:blocks.append(dict(page=True))
        else:doc.add_page_break()
    doc=Document();sec=doc.sections[0]
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=sec.right_margin=Cm(1.7);sec.top_margin=sec.bottom_margin=Cm(1.8)
    st=doc.styles['Normal'];st.font.name='Calibri';st.font.size=Pt(10)
    st._element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
    st.paragraph_format.space_after=Pt(5);st.paragraph_format.line_spacing=1.2
    def line(text,size=10,color='24435A',bold=False):
        if blocks_only:blocks.append(dict(text=text,size=size,color=color,bold=bold));return
        p=doc.add_paragraph();u=p.add_run(text);u.bold=bold;u.font.size=Pt(size);u.font.color.rgb=RGBColor.from_string(color)
    def title(s):line(s,15,'00786D',True)
    def table(rows,widths):
        if blocks_only:blocks.append(dict(rows=rows,widths=widths));return
        tbl=doc.add_table(rows=0,cols=len(widths));tbl.autofit=False
        for col,w in zip(tbl.columns,widths):col.width=Cm(w)
        for j,vals in enumerate(rows):
            row=tbl.add_row();pr=row._tr.get_or_add_trPr()
            if max(len(str(x)) for x in vals)<480:pr.append(OxmlElement('w:cantSplit'))
            if j==0:pr.append(OxmlElement('w:tblHeader'))
            for cell,v,w in zip(row.cells,vals,widths):
                cell.width=Cm(w);sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'173B51' if not j else ('EDF6F5' if j%2 else 'F6F9FB'))
                cell._tc.get_or_add_tcPr().append(sh)
                p=cell.paragraphs[0];p.paragraph_format.space_before=Pt(3);p.paragraph_format.space_after=Pt(3)
                run=p.add_run(str(v));run.font.size=Pt(9);run.bold=not j
                run.font.color.rgb=RGBColor.from_string('FFFFFF' if not j else '173B51')
        doc.add_paragraph().paragraph_format.space_after=Pt(0)
    mark='模拟示例' if r['demo'] else '仅限研究'
    sec.footer.paragraphs[0].text='CAP     /     '+mark+'     ·     本地生成     /     '+r['created'].replace('T',' ')
    line('成人肺炎智能辅助评估报告',20,'15354C',True)
    line(mark+'    /    '+r['created'].replace('T',' ')+'    /    传统 SOFA 方案 B',10,'00786D',True)
    if interview and interview['warning']:line(interview['warning'],12,'AA4022',True)
    risk=r['risk']
    title('28 天死亡概率预测')
    if risk:
        line(f"{risk['prob']:.2%}     ·     {risk['band']}     /     {risk['method']}",14,'143953',True)
        line(LIMIT);line(BANDS)
        line(f"模型基线 {risk['base']:.2%}，30 项合计贡献 {(risk['prob']-risk['base'])*100:+.2f} 个百分点。未使用问诊文本、医院总分或结局信息。")
        line('主要贡献项    '+'   /   '.join(f"{i['name']} {100*i['shap']:+.2f}" for i in risk['rows'][:4]))
    else:line('本次未生成死亡概率。')
    title('SOFA 评估   ·   '+('未完成' if r['total']==None else str(r['total'])+' / 24 分'))
    line(r['window']);line(r['policy'],9)
    table([['系统','分值','输入依据','判分条件']]+[[p['name'],p['score'] if p['score']!=None else '待补',p['evidence'],p['rule']] for p in r['components']],[1.6,1.4,9,5.6])
    line('得分与异常提示    '+('  /  '.join(r['alerts']) or '暂无，缺失不判正常。'))
    line('医院 SOFA（AU） '+sev.fmt(r['recorded'])+'     复算减 AU  '+sev.fmt(r['difference'])+'     APACHE II（AV） '+sev.fmt(r['apache']),9)
    line(r['limit'],9)
    if interview:
        page_break();title('问诊记录')
        line('本页来自本次问诊，仅用于记录。问诊内容未经临床核验。')
        if interview['warning']:line(interview['warning']+'  '+interview['trigger'],11,'AA4022')
        for part in interview['groups']:table([['项目',part['title']],*part['rows']],[3.8,13.8])
        page_break()
        for heading,rows in cn.sections(interview):
            title(heading)
            table([['项目','记录内容']]+rows,[3.3,14.3])
        line(interview['notes']['notice'],9)
        page_break();title('问诊总结与就医建议')
        for name,value in interview['guidance']['rows']:
            line(name,11,'006658',True)
            line(value,10)
    if r['labs']:
        page_break();title('实验室检查')
        line('依据提供的双侧参考区间比较。缺少参考区间时不判断高低。未录入的化验不在此表展示。')
        table([['指标','结果','单位','提示','参考区间与来源']]+[[x[k] for k in ['name','value','unit','status','interval']] for x in r['labs']],[3.1,2.2,2,3.4,6.9])
    if risk:
        from cap_charts import charts
        import base64
        page_break();title('风险分层与个体解释')
        fig=charts(risk)
        if blocks_only:blocks.append(dict(image=fig))
        else:doc.add_picture(io.BytesIO(base64.b64decode(fig)),width=Cm(17.3))
        for start in [0,15]:
            page_break();title('个体 SHAP 解释    /    第 '+str(start+1)+'–'+str(start+15)+' 项')
            line('按绝对贡献降序排列。正值上调预测概率，负值下调，单位为概率百分点。贡献描述模型行为，不代表因果效应。')
            line('处理值为训练中位数填补或百分位截尾后的原尺度值，随后沿用训练时的变换和标准化。分项显示值经舍入。')
            table([['指标','单位','原值','处理值','处理','贡献']] + [[z['name'],z['unit'],sev.fmt(z['raw']),f"{z['used']:.5g}",'填补' if z['missing'] else '截尾' if z['clipped'] else '原值',f"{100*z['shap']:+.3f}"] for z in risk['rows'][start:start+15]],[4.1,2.1,3.3,3.1,2,3])
            line('方案 B 支持取值为 1（IMV、NIMV 或 HFNC）或 0（其他已知设备）。氧合指数按配对氧分压和吸氧浓度计算。',9)
            line('模型 M4_RF_0　·　分组五折验证 AUC 0.6849　·　不追加再校准。',9)
    if blocks_only:return dict(blocks=blocks,mark=mark,created=r['created'])
    buf=io.BytesIO();doc.save(buf);buf.seek(0);return buf
if __name__=='__main__':
    try:
        if '--open' in sys.argv and iv.call(URL+'/status').get('model'):
            webbrowser.open(URL);sys.exit()
    except Exception:pass
    http=make_server('127.0.0.1',8788,app,threaded=True)
    if (ROOT/'ml/M4_RF_0.joblib').is_file():start()
    threading.Thread(target=iv.start_kb,daemon=True).start()
    print('CAP local research system   '+URL+'   Ctrl+C to stop',flush=True)
    if '--open' in sys.argv:threading.Timer(0.6,lambda:webbrowser.open(URL)).start()
    try:http.serve_forever()
    finally:stop()

