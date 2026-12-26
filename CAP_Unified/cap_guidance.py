"""Local educational guidance. No patient text goes to the reference retriever."""
from pathlib import Path
import re
from agent import LABELS,urgent,NEG
ROOT=Path(__file__).resolve().parent.parent/'CAP_Knowledge'
EMERGENCY='若现在出现严重呼吸困难、喘到说不出话、口唇发青、咳血或突然意识混乱，请立即呼叫当地急救服务，不要自行驾车或等待在线回复。'
ESCALATE='如出现气短、胸痛或黄绿色痰，请尽快就医。若病情迅速加重或治疗后未按预期好转，请及时复评。'
def sources(ids):
    try:
        def lines(file):
            return [s.split('|') for s in (ROOT/file).read_text('utf-8-sig').splitlines() if s.strip()]
        src={k:(n,u) for k,n,u in lines('sources.txt')}
        cards={k:(name,part,src[key]) for k,_,key,part,name,*_ in lines('cards.txt') if k in ids}
        return [k+' · '+cards[k][0]+' — '+cards[k][2][0]+' / '+cards[k][1]+'\n'+cards[k][2][1] for k in ids if k in cards]
    except (OSError,ValueError,KeyError):
        return []
def positive(s,pattern):
    for piece in re.split('但|不过|现在|[，。；、,;！?？\\n]',s):
        for hit in re.finditer(pattern,piece):
            if re.search('不(?:疼|痛|喘)|没有(?:疼|痛|喘)|无痛',hit.group()):continue
            if re.search(NEG+'(?:明显|任何|出现|感觉|感到|觉得|活动后|持续|严重|明显的|了|有)*$',piece[:hit.start()]):continue
            if re.match('(?:没有|否认|已消失|已缓解|不明显|为无|[:：]无)',piece[hit.end():]):continue
            return True
    return False

def extra_danger(text):
    return positive(text,r'呼吸不上来|喘不过来气|吸不上气|说不出话.{0,4}喘|喘.{0,8}说不了话|呼吸极度困难|呼吸困难.{0,3}(严重|剧烈)|嘴唇.{0,2}变蓝|突然神志模糊|咳出血|咳嗽带血|咳痰带血|意识障碍')

def assess(data,report):
    r={k:v.strip() for k,v in data.get('records',{}).items() if v.strip()}
    trigger=data.get('trigger','')
    if any(extra_danger(v) for v in [trigger,*r.values()]):report['warning']=EMERGENCY
    red=bool(report['warning'])
    summary='；'.join(LABELS[k]+'：'+r[k] for k in ('chief','onset','trend','temp','breath','chest','cough','sputum') if k in r)
    missing=[LABELS[k] for k in ['breath','chest','temp','onset'] if not r.get(k) or re.fullmatch(r'不清楚|不知道|不确定|未提供|未测|没测|未测量|未知',r[k].strip('。 '))]
    reasons=[]
    for k,pattern,name in [
        ('breath',r'气短|气促|呼吸费力|呼吸困难|呼吸不畅|气喘|憋气|气不够|喘息|有点喘|会喘|很喘|走.{0,5}喘|走.{0,5}气短|喘得厉害|觉得喘|走路喘','呼吸不适'),
        ('chest',r'胸.{0,6}(?:痛|疼)|胸闷','胸部不适'),
        ('sputum',r'[黄绿].{0,4}痰|痰.{0,4}[黄绿]','黄痰或绿痰'),
        ('trend',r'加重|恶化|变重|越来越严重','病情加重')]:
        value=r.get(k,'')
        if positive(value or r.get('chief',''),pattern) or (k=='sputum' and re.search('黄|绿',value) and not re.search(r'没有|无|不是|否认',value)) or (k in ('breath','chest') and re.fullmatch('有|是|有的|有一点|是的|会|有点',value.strip('。 '))):
            reasons.append(name)
    if red:
        level='emergency';title='立即联系急救服务'
        tip=EMERGENCY;dest='急诊科。已在医院请立即告知现场医护人员。'
        why='回答触发危险信号提示，已暂停问诊。';ids=['D01','D02','D03']
    elif reasons:
        level='urgent';title='建议今天尽快面诊'
        tip='请尽快联系医生安排当日评估。如果无法及时就诊或症状加重，请前往急诊。'
        dest='呼吸与危重症医学科或全科门诊。已在院请及时告知医护人员。'
        why='需优先核实'+'、'.join(reasons)+'。';ids=['D04','E01']
    elif missing or not summary:
        level='unknown';title='信息不足，暂不能判断紧迫程度'
        tip='请补充关键信息。如已有症状或无法判断，请尽快联系医生评估，不要等待问诊全部完成。'
        dest='可联系全科或呼吸科。';why='缺失或跳过的回答不能当作阴性。';ids=['D04','D01']
    else:
        level='review';title='建议尽快安排线下面诊'
        tip='如仍有呼吸道症状，请联系医生核实病因。仅凭文字无法排除严重情况。'
        dest='全科或呼吸与危重症医学科。'
        why='请结合症状持续时间、变化及基础疾病，由医生当面评估。';ids=['D04','E01']
    if missing:why+=' 尚需核实'+'、'.join(missing)+'。'
    prep='不要为准备资料延误求助。' if red else '记录起病时间、体温及症状变化，携带已有检查结果、用药清单和过敏史。'
    refs=sources(ids)
    if not refs:refs=['本地条目不可用。公开参考 NHS · Pneumonia https://www.nhs.uk/conditions/pneumonia/']
    rows=[['就医提示',title+'。'+tip],['建议去向',dest],['重点关注',why],['症状摘要',summary or (trigger if red else '暂无可用症状记录。')],['就诊准备',prep]]
    if not red:rows.append(['何时升级求助',ESCALATE+EMERGENCY])
    rows.extend([['医学依据','\n'.join(refs)],['使用说明','按本次问诊记录与本地规则生成，仅供教学参考，未经临床验证。不能确诊、开药或替代医生分诊。首轮自述与后续回答不一致时请核实最新情况。']])
    report['guidance']=dict(level=level,title=title,rows=rows)
    return report

