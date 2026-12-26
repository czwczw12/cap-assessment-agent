from PIL import Image,ImageDraw,ImageFont
import io,base64
def charts(r):
    im=Image.new('RGB',(1500,1790),'white')
    d=ImageDraw.Draw(im)
    ink='#12384e';green='#00766b';orange='#b54520'
    fonts={}
    def label(x,y,s,size=27,color=ink,anchor='lm'):
        if size not in fonts:fonts[size]=ImageFont.truetype('C:/Windows/Fonts/'+('msyhbd' if size>30 else 'msyh')+'.ttc',size)
        d.text((x,y),s,font=fonts[size],fill=color,anchor=anchor)
    prob=r['prob'];base=r['base']
    label(5,40,'28 天死亡概率    '+format(prob,'.2%')+'    /    '+r['band'],36)
    for a,b,c,t in [(0,.25,'#3bb49c','低分组'),(.25,.45,'#e7b74d','中分组'),(.45,1,'#df825c','高分组')]:
        d.rectangle((30+a*1440,95,30+b*1440,125),fill=c)
        label(30+720*(a+b),157,t,25,ink,'mm')
    x=30+1440*prob;d.rectangle((x-5,78,x+5,140),fill=ink)
    for p in [0,.25,.45,1]:label(30+1440*p,196,format(p,'.0%'),23,ink,'mm')
    rows=r['rows'][:10]
    tail=sum(z['shap'] for z in r['rows'][10:])
    pts=[base]
    for z in rows:pts.append(pts[-1]+z['shap'])
    pts.append(pts[-1]+tail)
    assert abs(pts[-1]-prob)<1e-8
    lo=min(pts);span=max(max(pts)-lo,1e-8)
    def pos(v):return 390+855*(v-lo)/span
    def bar(y,a,b,v):
        color=orange if v>0 else green
        d.rectangle((min(a,b),y-12,max(a,b),y+12),fill=color)
        label(1470,y,f'{v*100:+.3f}',27,color,'rm')
    label(5,272,'SHAP 瀑布图',34)
    label(1470,272,'基线 '+format(base,'.2%')+'   →   预测 '+format(prob,'.2%'),27,ink,'rm')
    for i,z in enumerate(rows+[dict(name='其余 20 项合计',shap=tail)]):
        y=342+i*56;label(5,y,z['name'])
        a=pos(pts[i]);b=pos(pts[i+1])
        if i:d.line((a,y-44,a,y-12),fill='#77959f',width=2)
        bar(y,a,b,z['shap'])
    label(5,1000,'特征贡献图    /    前 10 项',34)
    label(1470,1000,'负值降低预测    ·    正值提高预测',26,ink,'rm')
    top=max(max(abs(z['shap']) for z in rows),1e-10)
    d.line((820,1050,820,1640),fill='#8ba2ab',width=3)
    for i,z in enumerate(rows):
        y=1080+i*59;label(5,y,z['name'])
        bar(y,820,820+430*z['shap']/top,z['shap'])
    label(5,1708,'贡献单位为概率百分点。图中仅展示模型输出的分解，不代表因果效应。',26)
    label(5,1754,'按贡献绝对值排序。全部 30 项原始值和处理方式见后续明细。',26)
    buf=io.BytesIO();im.save(buf,format='PNG')
    return base64.b64encode(buf.getvalue()).decode('ascii')
