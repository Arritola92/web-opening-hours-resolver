"""Resolve explicit weekly hours conservatively using pinned time-zone data."""
from datetime import date,datetime,time,timedelta,timezone
from importlib.resources import files
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse,json,re
from bs4 import BeautifulSoup
from capture import load_pages,output_dir,dump,read_json,capture_one
ROOT=Path(__file__).parent

def zone(key):
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){0,3}',key):raise ValueError('invalid named time zone')
    try:
        with files('tzdata.zoneinfo').joinpath(*key.split('/')).open('rb') as stream:return ZoneInfo.from_file(stream,key=key)
    except (FileNotFoundError,ValueError):raise ValueError('unknown named time zone') from None

def clock(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',value):raise ValueError('expected HH:MM')
    return time.fromisoformat(value)

def daily(node):
    state=node.get('data-state');windows=[]
    if state not in {'open','closed','unknown'}:raise ValueError('unknown daily state')
    for item in node.select('[data-window]'):
        raw=item['data-window'];parts=raw.split('-')
        if len(parts)!=2:raise ValueError('invalid interval')
        start,end=map(clock,parts)
        if start==end:raise ValueError('equal endpoints do not declare 24-hour opening')
        windows.append([parts[0],parts[1]])
    if state=='open' and not 1<=len(windows)<=4:raise ValueError('open day needs 1 to 4 windows')
    if state!='open' and windows:raise ValueError('non-open day cannot contain windows')
    if len({tuple(w) for w in windows})!=len(windows):raise ValueError('duplicate window')
    return {'state':state,'windows':windows}

def parse(html,url,sha):
    soup=BeautifulSoup(html,'html.parser');nodes=soup.select('section[data-hours]')
    if len(nodes)!=1:raise ValueError('exactly one marked schedule required')
    node=nodes[0];tz=node.get('data-zone');zone(tz);week={};exceptions={}
    for item in node.select('[data-weekday]'):
        key=item.get('data-weekday')
        if key not in {str(x) for x in range(7)} or key in week:raise ValueError('invalid or repeated weekday')
        week[key]=daily(item)
    if set(week)!={str(x) for x in range(7)}:raise ValueError('all seven weekdays must be explicit')
    for item in node.select('[data-date]'):
        key=item.get('data-date')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',key or ''):raise ValueError('invalid exception date')
        date.fromisoformat(key)
        if key in exceptions or len(exceptions)>=30:raise ValueError('duplicate or excess dated exception')
        exceptions[key]=daily(item)
    return {'zone':tz,'week':week,'exceptions':exceptions,'source_url':url,'source_html_sha256':sha}

def instant(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})',value):raise ValueError('query needs an explicit second-precision UTC/offset instant')
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    return result.astimezone(timezone.utc)

def wall(naive,tz):
    choices={}
    for fold in [0,1]:
        aware=naive.replace(tzinfo=tz,fold=fold);utc=aware.astimezone(timezone.utc)
        if utc.astimezone(tz).replace(tzinfo=None)==naive:choices[utc]=aware
    if len(choices)!=1:raise ValueError('ambiguous_or_nonexistent_wall_boundary')
    return next(iter(choices))

def resolve(schedule,query):
    utc=instant(query);tz=zone(schedule['zone']);local=utc.astimezone(tz);day=local.date()
    explicit=schedule['exceptions'].get(day.isoformat())
    base={'query':query,'utc':utc.isoformat(),'local':local.isoformat(),'zone':schedule['zone'],'source_url':schedule['source_url'],'status':'review','evidence':[]}
    if explicit and explicit['state'] in {'closed','unknown'}:
        return dict(base,status='closed' if explicit['state']=='closed' else 'review',reason='dated_exception_overrides_all_carry',evidence=[{'date':day.isoformat(),'kind':'dated_exception','state':explicit['state']}])
    selected=[(day,explicit,'dated_exception')] if explicit else [(day,schedule['week'][str(day.weekday())],'weekly')]
    if not explicit:
        previous=day-timedelta(days=1);prior=schedule['exceptions'].get(previous.isoformat(),schedule['week'][str(previous.weekday())])
        selected.append((previous,prior,'previous_day'))
    uncertain=False
    for start_day,rule,kind in selected:
        if rule['state']=='unknown':uncertain=True;continue
        for start,end in rule['windows']:
            a,b=clock(start),clock(end);overnight=b<a
            if start_day<day and not overnight:continue
            entry={'date':start_day.isoformat(),'kind':kind,'window':[start,end]}
            try:
                left=wall(datetime.combine(start_day,a),tz);right=wall(datetime.combine(start_day+timedelta(days=int(overnight)),b),tz)
            except ValueError:uncertain=True;entry['boundary']='review';base['evidence'].append(entry);continue
            entry.update(start_utc=left.isoformat(),end_utc=right.isoformat());base['evidence'].append(entry)
            if left<=utc<right:return dict(base,status='open',reason='inside_declared_half_open_interval')
    return dict(base,status='review' if uncertain else 'closed',reason='uncertain_relevant_rule' if uncertain else 'outside_declared_intervals')

def run(manifest,queries,out):
    origin,pages,withheld=load_pages(manifest)
    if len(pages)!=1 or withheld:raise ValueError('one complete accepted schedule observation required')
    p=pages[0];schedule=parse(p['html'],p['url'],p['sha256']);values=read_json(queries)
    if not isinstance(values,list) or not 1<=len(values)<=20 or any(not isinstance(x,str) for x in values):raise ValueError('use 1 to 20 query instants')
    rows=[resolve(schedule,x) for x in values];summary={'queries':len(rows),'open':sum(x['status']=='open' for x in rows),'closed':sum(x['status']=='closed' for x in rows),'review':sum(x['status']=='review' for x in rows)}
    report={'origin':origin,'summary':summary,'tzdata_version':version('tzdata'),'status':'review' if summary['review'] else 'pass','queries':rows,'scope':'published schedule evaluation only; no real-time opening guarantee'}
    out=output_dir(out);dump(out/'schedule.json',schedule);dump(out/'report.json',report)
    lines=['# Published opening-hours evaluation','',report['scope'],'','| Query instant | Local time | Result |','|---|---|---|']+[f"| {x['query']} | {x['local']} | {x['status']} |" for x in rows]
    (out/'report.md').write_text('\n'.join(lines)+'\n');return report

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    for cmd in ['demo','resolve']:
        q=s.add_parser(cmd);q.add_argument('--manifest',default=str(ROOT/'fixtures/manifest.json'));q.add_argument('--queries',default=str(ROOT/'fixtures/queries.json'));q.add_argument('--out',required=True)
    q=s.add_parser('collect');q.add_argument('--url',required=True);q.add_argument('--out',required=True);a=p.parse_args()
    if a.command=='collect':r=capture_one(a.url,a.out);print(r['status']);return 0 if r['status']=='accepted-observation' else 2
    try:r=run(a.manifest,a.queries,a.out)
    except (ValueError,OSError,OverflowError):p.exit(1,'Schedule input or execution rejected.\n')
    print(json.dumps(r['summary'],sort_keys=True));return 0 if a.command=='demo' or r['status']=='pass' else 2
if __name__=='__main__':raise SystemExit(main())
