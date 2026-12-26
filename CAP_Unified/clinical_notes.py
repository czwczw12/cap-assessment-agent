"""Deterministic rendering of locally extracted fields. No diagnosis or treatment inference."""
import re
from agent import LABELS
QUESTIONS={
'chief':'这次主要有哪些不适？','breath':'休息时还是活动时气短？是否影响说话或走路？','chest':'有胸痛吗？部位在哪里，是否与呼吸或咳嗽有关？',
'onset':'请确认最早出现不适的时间，例如“5天前开始”。','trend':'和刚开始相比，症状有何变化？','temp':'是否发热？测过的最高体温是多少？没测过可以说明。',
'cough':'是否咳嗽？频率和性质如何？','sputum':'有痰吗？请说明颜色和痰量。','history':'既往有哪些疾病？没有或不清楚也请说明。',
'meds':'用过哪些药？请核对药名、每次剂量、频次和用药时间。','allergy':'是否有药物过敏史？如有，请说明药名和反应；不确定时请保留“不清楚”。'}
NO={'breath':'否认呼吸不适','chest':'否认胸痛','temp':'否认发热','cough':'否认咳嗽','sputum':'否认咳痰','history':'自述无已知既往疾病','meds':'自述近期未用药','allergy':'自述无已知药物过敏史'}
YES={'breath':'自述呼吸不适，程度及诱因待明确','chest':'自述有胸痛，部位及诱因待明确','temp':'自述有发热，体温未明确','cough':'自述有咳嗽，频率及性质待明确','sputum':'自述有痰，颜色及痰量待明确','history':'有既往疾病，病种待核实','meds':'有用药史，药名及剂量待核实','allergy':'有药物过敏史，药名及反应待核实'}
def classify(k,raw):
    v=raw.strip(' ，。；、！？.!?')
    def ok(msg):return '已明确',msg
    def partial(msg):return '待补充',msg
    def clarify(msg):return '需确认',msg
    if not v:return '未采集','未提供'
    if re.search('不清楚|不确定|不知道|记不清|不详|不记得|说不准|忘了|未知',v):
        return clarify(('药物过敏史不详' if k=='allergy' else LABELS[k]+'未明确')+'（自述“'+v+'”）')
    if v in ('未填写','未提供','未采集','已跳过','不适用','暂无资料','-'):return '未采集',v
    if v in ('没有','无','否','没','都没有的','没有的','没有过','都没有','没有了','没得','不是','没什么'):
        if k in NO and v not in ('没有了','没什么','不是'):return ok(NO[k])
        return clarify('需核实“'+v+'”所指内容')
    if v in ('有','有的','是的','是','有一点','会','有点','有过','有啊'):
        if k in YES:return partial(YES[k])
        return clarify('需核实“'+v+'”所指内容')
    if re.search('可能|好像|大概|也许|不太确定|似乎|[?？]',raw):return clarify(v+'（表述不确定）')
    if k=='chief':
        if re.fullmatch(r'(?:最近|这几天|近期)?(?:经常|频繁|反复)咳嗽[，, ]*(?:还有|伴有|伴|并有|以及|和)?(?:发烧|发热)',v):return ok('频繁咳嗽伴发热')
        if not re.search('咳|痰|热|烧|喘|胸|痛|寒|乏力|不适|气短|呼吸',v):return clarify('自述“'+v+'”，主诉待确认')
        return ok(v)
    if k=='onset':
        if re.fullmatch(r'[一二三四五六七八九十两半零0-9]+个?(天|周|日|小时|月|星期)(前|前开始|了|左右)?',v):return ok(v)
        if re.search('昨[天晚日]|今[早晨天]|前天|上周|天前|开始|起病|[0-9]+月[0-9]+日',v):return ok(v)
        return clarify('原文“'+v+'”，起病时间待确认')
    if k=='trend':
        if re.fullmatch('(?:比之前|比昨天|现在)?好(?:了)?(?:一点点|一点|些|一些)了?',v):return ok('症状较前轻度缓解')
        if re.search('加重|好转|减轻|变重|差不多|无变化|没变化|缓解|恶化|改善|更严重|反复',v):return ok(v)
    if k=='temp':
        if re.fullmatch('不发烧|不烧|没发烧|没有发烧|没有发热|无发热|否认发热',v):return ok(NO[k])
        if re.search('没量|没测|未测|未量',v):return partial(v+'（缺少实测体温）')
        if re.search(r'(?<!\d)(?:3\d|4[0-3])(?:[.点]\d+)?\s*(?:度|℃|°C|摄氏|$)',v):return ok(v)
        if v in ('发烧','发热','有发烧','有发热','还有发烧','仍在发烧'):return partial('自述发热，具体体温待明确')
        if re.search('发热|发烧|高烧|低烧',v):return partial(v+'（体温待核实）')
    if k=='breath':
        if re.fullmatch('没有气短|不喘|不气短|没有呼吸困难|无气短|无呼吸困难|呼吸正常',v):return ok(v)
        if re.search('气短|喘|呼吸|憋气|气促|气不够',v):return ok(v) if re.search('活动|走|卧|静|休息|上楼|说话|夜|平时',v) else partial(v)
    if k=='chest':
        if re.search('胸|肋',v):return ok(v) if re.search('无胸痛|没有胸痛|不痛|不疼|否认胸痛|咳|呼吸|左|右|胸骨',v) else partial(v)
    if k=='cough':
        if re.fullmatch('(?:最近|这几天|近期)?(?:经常|频繁)咳嗽',v):return ok('频繁咳嗽')
        if '咳' in v:return ok(v) if re.search('干咳|频繁|经常|无咳|不咳|没有咳|夜间|阵发|偶尔|偶有',v) else partial(v)
    if k=='sputum':
        if v in ('无痰','没有痰','没痰','不咳痰','无咳痰'):return ok(NO[k])
        if '干咳' in v and '痰' not in v:return clarify('提及干咳，未单独说明痰液情况')
        if v in ('有痰','有咳痰','咳痰'):return partial(YES[k])
        if re.search('痰|白|黄|绿|透明|黏|粘',v):return ok(v) if re.search('白|黄|绿|透明|血|褐',v) and re.search('量|多|少|毫升|ml',v,re.I) else partial(v)
    if k=='history' and re.search('病|高血压|哮喘|慢阻肺|健康|手术|冠心|肿瘤',v):return ok(v)
    if k=='meds':
        if v in ('没用药','未用药','没有用药','没吃药','未服药','没有吃药'):return ok(NO[k])
        if v in ('消炎药','吃了消炎药','吃消炎药','用了消炎药'):return partial('自述使用“消炎药”，药名、剂量及用法不详')
        return ok(v) if re.search('片|毫克|mg|克|毫升',v,re.I) and re.search('次|每日|每天',v) and re.search('药|[a-z]{4}|[\u4e00-\u9fff]{3}',v,re.I) else partial(v+'（请核对药名和用法）')
    if k=='allergy':
        if re.fullmatch('无已知药物过敏史|无药物过敏史|没有药物过敏|没有已知药物过敏|无过敏史',v):return ok(v)
        return ok(v) if re.search('皮疹|荨麻疹|肿胀|红疹|休克',v) and '过敏' in v else partial(v)
    return clarify('原文“'+v+'”，需核实')
def build(data,report):
    r=data.get('records',{})
    fields={}
    for k,label in LABELS.items():
        status,value=classify(k,r.get(k,''))
        if status=='未采集' and k in data.get('skipped',[]):value='已跳过'
        fields[k]=dict(name=label,status=status,value=value,question=QUESTIONS[k])
    for a,b in [('cough','sputum')]:
        if fields[a]['value'] in ('否认咳嗽','没有咳嗽','无咳嗽','不咳嗽') and re.search('有痰|黄痰|白痰|绿痰|有咳痰',r.get(b,'')) and not re.search('没有痰|没有咳痰',r.get(b,'')):
            for k in (a,b):
                fields[k].update(status='需确认',question='请分别核实是否咳嗽、是否有痰，两者是否出现在同一时间？')
    def join(keys):
        return '；'.join(fields[k]['name']+'：'+fields[k]['value'] for k in keys if r.get(k)) or '未采集'
    rows=[['主诉',fields['chief']['value']],['现病史',join(['onset','trend','temp','breath','chest','cough','sputum'])],
          ['既往史',fields['history']['value']],['用药史',fields['meds']['value']],['药物过敏史',fields['allergy']['value']]]
    pending=[k for k in ('breath','chest','onset','temp','sputum','meds','allergy','chief','trend','cough','history') if fields[k]['status']!='已明确']
    todo='、'.join(fields[k]['name']+'（'+fields[k]['status']+'）' for k in pending) or '未发现需要补充的项目，仍需医生核实。'
    summary=[['就医提示',report['guidance']['title']],['主诉及病程',join(['chief','onset','trend'])],['呼吸道与体温',join(['breath','chest','temp','cough','sputum'])],['病史与用药',join(['history','meds','allergy'])],['待核实项目',todo]]
    if report['warning']:summary.insert(0,['安全提示',report['warning']+' '+report['trigger']])
    return dict(fields=fields,standard=rows,summary=summary,pending=pending,notice='由问诊字段按规则整理，未经医生确认。未采集不表示否认，首轮自述保留初始说法。')

def sections(report):
    notes=report['notes']
    return [('规范化病历',notes['standard']),('医生接诊摘要',notes['summary'])]

