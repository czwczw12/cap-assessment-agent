"""Local research engine. No network, no model calls, no patient storage."""
from pathlib import Path
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction
import hashlib,json,re,unicodedata

ROOT=Path(__file__).resolve().parent
DICT=ROOT.parent/'01_指标字典'/'标准化指标字典.json'
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
if digest(DICT)!='75d24a726c97af90bc54d916f627564b85c258fd58b75a6c58aa3e441a67a99d':
    raise RuntimeError('指标字典发生变化。需复核版本和边界后再运行。')
conf=json.loads(DICT.read_text('utf-8-sig'))
fields=conf['fields']
by_col={v['column']:k for k,v in fields.items()}
labs=[k for k,v in fields.items() if v['role']=='化验背景']
sofa=conf['sofa']
params=sofa['parameters']
scap=json.loads((ROOT/'scap.json').read_text('utf-8-sig'))
systems=('respiratory','coagulation','liver','cardiovascular','neurologic','renal')
names={k:v['系统'] for k,v in zip(systems,sofa['rules'])}
if len(labs)!=27 or len(fields)!=37:raise RuntimeError('字段不匹配')

def unit(s):
    return unicodedata.normalize('NFKC',str(s)).replace('μ','u').replace('^','').replace(' ','').replace('×','')
def number(raw):
    if isinstance(raw,bool):raise ValueError('不能接受布尔值')
    try:n=D(str(raw).strip())
    except InvalidOperation:raise ValueError('格式错误') from None
    if not n.is_finite() or n<0 or abs(n.as_tuple().exponent)>50 or len(n.as_tuple().digits)>50:
        raise ValueError('数值无效')
    return n

def normalize(k,raw):
    f=fields[k]
    if isinstance(raw,dict):
        if 'value' not in raw or unit(raw.get('unit'))!=unit(f['unit']):raise ValueError('单位不符或未注明')
        raw=raw['value']
    if raw is None or str(raw).strip().upper() in ('','NA','N/A','NULL','未测'):return None
    text=str(raw).strip()
    if 'values' in f:
        mapping={s.strip():v for s,v in f['values'].items()}
        if text in mapping:return mapping[text]
        if f['kind']=='枚举':
            if text in mapping.values():return text
            raise ValueError('设备名不明，不能只提供设备代号')
    v=number(raw)
    if f['kind'].startswith('整数') and v!=int(v):raise ValueError('须为整数')
    if f['kind']=='整数等级' and v not in f['values'].values():raise ValueError('分级超界')
    if k=='gcs' and not (params['neurologic']['valid_integer_range'][0]<=v<=params['neurologic']['valid_integer_range'][1]):
        raise ValueError('GCS超界')
    if k=='fio2' and not 21<=v<=fields[k]['ratio_divisor']:raise ValueError('FiO₂须使用21至100的百分数')
    if k=='pao2' and not v:raise ValueError('动脉氧分压应大于0')
    if k=='hematocrit' and v>100:raise ValueError('压积百分比超界')
    if f['column']==sofa['reference_total'] and v>params['range'][1]:raise ValueError('总分超界')
    return v

def parse(data):
    if not isinstance(data,dict):raise ValueError('输入必须为字段对象')
    values={};issues={};used=set()
    for key,raw in data.items():
        k=by_col.get(key,key)
        if k not in fields or k in used:raise ValueError('仅接受字典中的37项，禁止额外或重复字段')
        used.add(k)
        try:values[k]=normalize(k,raw)
        except ValueError as ex:issues[k]=str(ex)
    return values,issues

def display(v):
    if isinstance(v,D):return int(v) if v==int(v) else float(v)
    if isinstance(v,Fraction):return round(float(v),5)
    return v

def lab_report(values,issues,ranges):
    if not isinstance(ranges,dict) or not set(ranges)<=set(labs):raise ValueError('参考区间请按化验标准键输入')
    result={}
    for k in labs:
        f=fields[k];v=values.get(k);ref=ranges.get(k)
        row={'name':f['name'],'group':f['group'],'unit':f['unit'],'value':display(v)}
        if k in issues:status='不可用'
        elif v is None:status='缺失'
        elif ref is None:status='未提供参考区间'
        else:
            if not isinstance(ref,dict) or unit(ref.get('unit'))!=unit(f['unit']) or not ref.get('source'):
                raise ValueError(k+' 参考区间须注明匹配的单位及来源')
            lo,hi=number(ref.get('low')),number(ref.get('high'))
            if hi<=lo:raise ValueError('区间上界须大于下界')
            status='偏低' if v<lo else '偏高' if v>hi else '区间内'
            row['reference']={'low':display(lo),'high':display(hi),'source':ref['source']}
        result[k]={**row,'status':status}
    return result

def pf_ratio(v):
    r=params['respiratory']
    a,b=v.get(r['numerator']),v.get(r['denominator'])
    if a is None or b is None:return None
    return Fraction(a)*r['scale']/Fraction(b)

def score(v,pf,policy):
    support=v.get('respiratory_support')
    subs={}
    for name in systems:
        rule=params[name]
        if name=='respiratory':
            sub=None
            if pf is not None:
                grade=sum(pf<t for t in rule['lt'])
                restricted=rule['require_support_for_scores']
                if grade not in restricted:sub=grade
                elif support is not None:
                    sub=grade if support in sofa['support_scenarios'][policy] else min(restricted)-1
        else:
            x=v.get(rule['key'])
            if x is None:sub=None
            elif 'use_recorded' in rule:sub=int(x) if x in rule['use_recorded'] else None
            else:
                sub=sum(x<t for t in rule.get('lt',[]))+sum(x>=t for t in rule.get('ge',[]))+sum(x>t for t in rule.get('gt',[]))
        subs[names[name]]=sub
    missing=[k for k,vv in subs.items() if vv is None]
    total=None if missing else sum(subs.values())
    return {'components':subs,'unresolved':missing,'total':total}

def verdict(major,minor):
    if len(major)!=len(scap['major']) or len(minor)!=len(scap['minor']) or any(t is not None and type(t)!=bool for t in major+minor):
        raise ValueError('条件状态有误')
    if major.count(True)>=scap['thresholds']['major'] or minor.count(True)>=scap['thresholds']['minor']:
        return '已满足标准'
    if None in major+minor:return '信息不足'
    return '完整资料未达标准'

def check_scap(v,pf):
    evidence={'pf':pf,'bun':v.get('bun')}
    def check(spec):
        if len(spec)==2:return {'criterion':spec[0],'met':None,'reason':spec[1]}
        title,key,op,bound=spec;x=evidence[key]
        if x is None:return {'criterion':title,'met':None,'reason':'未提供有效值'}
        result=x<=bound if op=='<=' else x>=D(str(bound))
        return {'criterion':title,'met':result,'value':display(x)}
    out={g:[check(x) for x in scap[g]] for g in ('major','minor')}
    out['result']=verdict(*[[x['met'] for x in out[g]] for g in ('major','minor')])
    out['guideline']=scap['version']
    out['source']=scap['source']
    out['scope']='仅核对可观察项，时间窗和临床条件需确认。未判断非重症。'
    return out

def evaluate(data,ranges=None):
    v,issues=parse(data)
    lab=lab_report(v,issues,{} if ranges is None else ranges)
    raw=data.get('ferritin',data.get('V'))
    if isinstance(raw,dict) and unit(raw.get('unit'))==unit(fields['ferritin']['unit']):raw=raw.get('value')
    bound=re.fullmatch(r'[＞>]\s*(\d+(?:\.\d+)?)',str(raw).strip())
    if bound and len(bound[1])<=32:
        issues['ferritin']='仅有检测下界'
        lab['ferritin'].update(status='仅有下界',lower_exclusive=display(number(bound[1])))
    pf=pf_ratio(v)
    ab={p:score(v,pf,p) for p in sofa['support_scenarios']}
    same=ab['A']['total']==ab['B']['total']
    return {'dictionary_version':conf['version'],'purpose':'成人CAP教学研究，非诊断或预后预测',
            'laboratory':lab,
            'issues':issues,'unavailable':[k for k in fields if v.get(k) is None],
            'sofa':{'version':sofa['reference'],'window':sofa['window'],'hospital_version':sofa['hospital_version'],
                    'pf_mmHg':display(pf),'scenarios':ab,'common_total':ab['A']['total'] if same else None,
                    'policy_sensitive':not same,'recorded_total':display(v.get(by_col[sofa['reference_total']])),
                    'recorded_components':['BB','BD'],'support':v.get('respiratory_support')},
            'apache_ii_recorded':display(v.get(by_col[sofa['exclude']])),
            'scap':check_scap(v,pf)}

def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('JSON存在重复字段')
        d[k]=v
    return d

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='本地CAP指标核对。输入为JSON文件，标准输出为JSON结果。')
    parser.add_argument('file',type=Path,nargs='?',default=ROOT/'模拟输入.json')
    args=parser.parse_args()
    obj=json.loads(args.file.read_text('utf-8-sig'),parse_float=D,object_pairs_hook=unique)
    if not isinstance(obj,dict) or set(obj)-{'data','ranges'} or 'data' not in obj:parser.error('需要 data 和可选的 ranges')
    print(json.dumps(evaluate(obj['data'],obj.get('ranges')),ensure_ascii=False,indent=2,allow_nan=False))

