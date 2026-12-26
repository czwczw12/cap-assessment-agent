"""Local A4 export, using the same blocks as the Word renderer."""
from pathlib import Path
import io,sys,threading
from xml.sax.saxutils import escape
sys.path.append(str(Path(__file__).resolve().parent/'vendor_pdf'))
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak

mutex=threading.Lock()
def render(report):
    with mutex:
        return _render(report)

def _render(report):
    for key,file in [('CapText','msyh.ttc'),('CapBold','msyhbd.ttc')]:
        if key not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(key,'C:/Windows/Fonts/'+file))
    out=io.BytesIO()
    w,h=A4
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=38,rightMargin=38,topMargin=56,bottomMargin=52,title='成人肺炎智能辅助评估报告',author='CAP')
    navy=colors.HexColor('#15394e')
    teal=colors.HexColor('#006e65')
    def draw(canvas,doc):
        canvas.saveState()
        canvas.setFont('CapBold',10);canvas.setFillColor(teal)
        canvas.drawString(44,h-34,'CAP    /    肺炎智能辅助评估')
        canvas.drawRightString(w-44,h-34,report['mark'])
        canvas.setStrokeColor(colors.HexColor('#bbcfd6'));canvas.line(44,h-43,w-44,h-43)
        canvas.line(44,43,w-44,43)
        canvas.setFillColor(navy);canvas.setFont('CapText',8)
        canvas.drawString(44,27,'仅供研究    /    本地生成    '+report['created'].replace('T',' '))
        canvas.drawRightString(w-44,27,'第 '+str(doc.page)+' 页')
        canvas.restoreState()
    def para(t,size=9,color='24435A',bold=False,cell=False):
        style=ParagraphStyle('cap',fontName='CapBold' if bold else 'CapText',fontSize=size,leading=size*1.52,
             wordWrap='CJK',textColor=colors.HexColor('#'+color),spaceAfter=0 if cell else 6,keepWithNext=not cell and size>=14)
        return Paragraph(escape(str(t)).replace('\n','<br/>'),style)
    flow=[]
    for b in report['blocks']:
        if 'page' in b:
            flow.append(PageBreak())
        elif 'image' in b:
            import base64
            from reportlab.platypus import Image
            flow.append(Image(io.BytesIO(base64.b64decode(b['image'])),width=495,height=495*1790/1500))
        elif 'rows' in b:
            data=[[para(v,8.5,'FFFFFF' if i==0 else '173B51',i==0,True) for v in row] for i,row in enumerate(b['rows'])]
            widths=[x*(doc.width-13)/sum(b['widths']) for x in b['widths']]
            t=Table(data,colWidths=widths,repeatRows=1,splitByRow=1,splitInRow=1)
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),
                ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#eaf5f4'),colors.HexColor('#f5f8fb')]),
                ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
                ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]))
            flow.extend([t,Spacer(1,9)])
        else:
            flow.append(para(b['text'],b['size'],b['color'],b['bold']))
    doc.build(flow,onFirstPage=draw,onLaterPages=draw)
    out.seek(0)
    return out

