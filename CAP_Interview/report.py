"""Create local teaching reports without persistence or model calls."""
from datetime import datetime
from io import BytesIO
import re
from flask import Blueprint, request, abort, send_file
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from agent import LABELS, urgent, ALERT

reports=Blueprint('reports',__name__)
SECTIONS=[
 ('自述与病程',('chief','onset','trend')),
 ('呼吸道症状与体温',('temp','breath','chest','cough','sputum')),
 ('病史、用药与过敏',('history','meds','allergy'))]
MIME='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
def valid_text(s):
    return isinstance(s,str) and len(s)<=600 and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]',s)
def view(data):
    if not isinstance(data,dict):abort(400)
    records=data.get('records',{})
    if not isinstance(records,dict) or not all(k in LABELS and valid_text(v) for k,v in records.items()):abort(400)
    records={k:v.strip() for k,v in records.items() if v.strip()}
    skipped=data.get('skipped',[])
    if not isinstance(skipped,list) or len(skipped)>len(LABELS) or not all(isinstance(k,str) and k in LABELS for k in skipped):abort(400)
    trigger=data.get('trigger','')
    if not valid_text(trigger) or type(data.get('halt',False))!=bool:abort(400)
    if not records and not trigger and not skipped:abort(400)
    timestamp=data.get('timestamp') or datetime.now().strftime('%Y-%m-%d %H:%M')
    try:dt=datetime.strptime(timestamp,'%Y-%m-%d %H:%M')
    except (TypeError,ValueError):abort(400)
    alarm=data.get('halt',False) or any(urgent(v) for v in [trigger,*records.values()])
    groups=[]
    for title,keys in SECTIONS:
        rows=[]
        for k in keys:
            value=records.get(k)
            if not value:value='已跳过' if k in skipped else '未提供'
            rows.append([LABELS[k],value])
        groups.append(dict(title=title,rows=rows))
    return dict(title='成人呼吸道症状问诊报告',timestamp=dt.strftime('%Y-%m-%d %H:%M'),
        info=f'教学模拟　　已记录 {len(records)} / {len(LABELS)} 项',
        warning=('问诊已暂停。'+ALERT) if alarm else '',
        trigger=trigger if alarm else '',groups=groups,
        note='首轮自述保留初始说法，后续更正以各项最新记录为准。未提供或跳过不表示没有症状。内容未经临床核验，仅供教学练习。')

def element(tag,**attrs):
    node=OxmlElement('w:'+tag)
    for k,v in attrs.items():node.set(qn('w:'+k),str(v))
    return node
def make_docx(report):
    doc=Document()
    doc.core_properties.title=report['title']
    doc.core_properties.author='CAP 教学问诊'
    doc.core_properties.comments=''
    sec=doc.sections[0]
    sec.page_width=Inches(8.5);sec.page_height=Inches(11)
    sec.left_margin=sec.right_margin=sec.top_margin=sec.bottom_margin=Inches(1)
    for key,size in [('Normal',12),('Heading 1',15),('Title',18),('Footer',10)]:
        st=doc.styles[key]
        st.font.name='Times New Roman';st.font.size=Pt(size)
        st.font.color.rgb=RGBColor.from_string('000000')
        st.font.bold=key in ('Title','Heading 1')
        f=st.element.get_or_add_rPr().rFonts
        for attr in list(f.attrib):
            if 'theme' in attr.lower():del f.attrib[attr]
        f.set(qn('w:eastAsia'),'微软雅黑' if st.font.bold else '宋体')
        st.paragraph_format.line_spacing=1.1
        st.paragraph_format.space_after=Pt(6)
        st.paragraph_format.space_before=Pt(10 if key=='Heading 1' else 0)
        for border in st.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
    doc.add_paragraph(report['title'],'Title')
    meta=doc.add_paragraph(report['info']+'　　生成时间 '+report['timestamp'])
    meta.runs[0].font.size=Pt(10.5)
    if report['warning']:
        r=doc.add_paragraph().add_run(report['warning']);r.bold=True;r.font.color.rgb=RGBColor.from_string('972F17')
        if report['trigger']:doc.add_paragraph('暂停前的回答　'+report['trigger'])
    for g in report['groups']:
        doc.add_heading(g['title'],1)
        table=doc.add_table(rows=0,cols=2)
        table.autofit=False
        widths=[Inches(1.45),Inches(5.05)]
        for c,w in zip(table.columns,widths):c.width=w
        props=table._tbl.tblPr
        borders=element('tblBorders')
        for side in ('top','bottom','left','right','insideH','insideV'):
            borders.append(element(side,val='single',sz=4,color='D9D9D9'))
        props.append(borders)
        margins=element('tblCellMar')
        for side,d in [('top',62),('bottom',62),('left',110),('right',110)]:
            margins.append(element(side,w=d,type='dxa'))
        props.append(margins)
        for i,(name,value) in enumerate(g['rows']):
            row=table.add_row()
            if len(value)<320:row._tr.get_or_add_trPr().append(element('cantSplit'))
            for j,(cell,t) in enumerate(zip(row.cells,[name,value])):
                cell.width=widths[j]
                cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if j==0:cell._tc.get_or_add_tcPr().append(element('shd',fill='E6F0F2'))
                p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0)
                p.paragraph_format.keep_together=False
                r=p.add_run(t)
                if j==0:r.bold=True;r.font.color.rgb=RGBColor.from_string('174C55')
                elif t in ['未提供','已跳过']:r.font.color.rgb=RGBColor.from_string('596870')
    p=doc.add_paragraph(report['note']);p.paragraph_format.space_before=Pt(10)
    p.runs[0].font.size=Pt(10.5)
    foot=sec.footer.paragraphs[0]
    foot.alignment=1
    foot.add_run('教学模拟　　第 ');foot._p.append(element('fldSimple',instr='PAGE'));foot.add_run(' 页')
    out=BytesIO();doc.save(out);out.seek(0)
    return out

@reports.post('/report')
def preview():return view(request.get_json())
@reports.post('/report.docx')
def download():
    report=view(request.get_json())
    stamp=re.sub(r'\D','',report['timestamp'])
    return send_file(make_docx(report),mimetype=MIME,as_attachment=True,download_name=f'模拟问诊报告_{stamp}.docx')

